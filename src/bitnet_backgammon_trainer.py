"""Optional offline Core trainer. Requires the matching Core library. GPLv3."""

import hashlib
import json
import math
import os
from pathlib import Path
import random
import mmap
import shutil
import subprocess
import sys
import tempfile

from bitnet_backgammon_core import Player, engine

__version__ = "0.2.7"


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _validate(game):
    """Rebuild every field before accepting a game into the central dataset."""
    if type(game["generation"]) is not int or not 0 <= game["generation"] < 2**31:
        raise ValueError("Invalid generation")
    if type(game["experience_enabled"]) is not bool:
        raise ValueError("Invalid experience flag")
    board = engine.initial()
    winner = None
    turns = []
    for i, t in enumerate(game["turns"]):
        dice = t["dice"]
        if (
            winner
            or len(dice) != 2
            or any(type(d) != int or not 1 <= d <= 6 for d in dice)
        ):
            raise ValueError("Invalid roll or extra turn")
        if not i:
            if dice[0] == dice[1]:
                raise ValueError("Opening tie")
            side = 1 if dice[0] > dice[1] else -1
        moves = engine.legal(board, side, dice)
        choice = t["choice"]
        if type(choice) != int or not 0 <= choice < len(moves):
            raise ValueError("Invalid choice")
        move = moves[choice]
        actor = t["actor"]
        if actor not in ("bitnet", "external") or side == -1:
            actor = "bitnet"
        after = engine.advance(board, side, move)
        turns.append(
            dict(
                board=board,
                side=side,
                dice=dice,
                actor=actor if move else "pass",
                choice=choice,
                legal_moves=moves,
                move=move,
                after=after,
            )
        )
        if engine.off(after, side) == 15:
            winner = side
        board, side = after, -side
    if not winner:
        raise ValueError("Incomplete game")
    clean = dict(
        schema="bitnet-backgammon.game.v1",
        generation=game["generation"],
        experience_enabled=game["experience_enabled"],
        winner=winner,
        points=engine.points(board, winner),
        turns=turns,
    )
    if _canonical(game) != _canonical(clean):
        raise ValueError("Invalid replay or unrecognized fields")
    return hashlib.sha256(
        _canonical([(t["dice"], t["move"]) for t in turns]).encode()
    ).digest()


def aggregate(streams, train, heldout, *, generation, holdout_percent=20):
    """Rebuild both JSONL splits from current consent-filtered snapshots."""
    if (
        type(generation) != int
        or type(holdout_percent) != int
        or not 1 <= holdout_percent <= 99
        or train is heldout
    ):
        raise ValueError(
            "Supply a generation, two distinct outputs and a 1–99 percent split"
        )
    seen = set()
    counts = dict(train=0, heldout=0, duplicates=0)
    for stream in streams:
        for line in stream:
            game = json.loads(line)
            key = _validate(game)
            if game["generation"] != generation:
                raise ValueError("Mixed model generations")
            if key in seen:
                counts["duplicates"] += 1
                continue
            seen.add(key)
            test = int.from_bytes(key, "big") % 100 < holdout_percent
            (heldout if test else train).write(_canonical(game) + "\n")
            counts["heldout" if test else "train"] += 1
    return counts


def examples(stream):
    """Reconstruct the exact Core selection path without feeding future facts into prompts."""
    for line in stream:
        game = json.loads(line)
        _validate(game)
        for t in game["turns"]:
            if t["actor"] != "bitnet" or len(t["legal_moves"]) < 2:
                continue
            board = t["board"]
            moves = [tuple(map(tuple, m)) for m in t["legal_moves"]]
            if t["side"] == 1:
                board = [-v for v in reversed(board)]
                moves = [tuple((25 - a, 25 - b, d) for a, b, d in m) for m in moves]
            idx = t["choice"]
            pool = list(range(len(moves)))
            depth = 0
            answers = []
            while len(pool) > 26:
                keys = list(dict.fromkeys(moves[j][depth] for j in pool))
                step = moves[idx][depth]
                if len(keys) > 26:
                    dice_options = list(dict.fromkeys(key[2] for key in keys))
                    answers.append(dice_options.index(step[2]))
                    pool = [j for j in pool if moves[j][depth][2] == step[2]]
                    continue
                if len(keys) > 1:
                    answers.append(keys.index(step))
                    pool = [j for j in pool if moves[j][depth] == step]
                depth += 1
            answers.append(pool.index(idx))
            path = []

            def replay(prompt, count):
                target = answers.pop(0)
                if count > 1:
                    path.append((prompt, count, target))
                return chr(65 + target)

            if (
                Player(replay, lambda *args: None).choose(board, t["dice"], moves, "")
                != idx
                or answers
            ):
                raise ValueError("Selection path mismatch")
            reward = game["points"] * (1 if game["winner"] == t["side"] else -1)
            for prompt, count, target in path:
                yield prompt, count, target, reward / len(path)


def _load(base):
    import torch
    from transformers import BitNetConfig, BitNetForCausalLM

    config = json.loads((Path(base) / "config.json").read_text("utf8"))
    quant = config.pop("quantization_config", {})
    if (
        config.get("model_type") != "bitnet"
        or quant.get("quantization_mode", "online") != "online"
    ):
        raise ValueError("Expected BitNet master weights")
    model, info = BitNetForCausalLM.from_pretrained(
        base,
        config=BitNetConfig.from_dict(config),
        local_files_only=True,
        use_safetensors=True,
        dtype=torch.bfloat16,
        output_loading_info=True,
    )
    if any(info.values()):
        raise ValueError(f"Checkpoint mismatch: {info}")
    return model.eval().requires_grad_(False)


def _inputs(tokenizer, prompt, count):
    import torch

    ids = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}],
        add_generation_prompt=True,
        return_tensors="pt",
        return_dict=False,
    )
    choices = [
        tokenizer.encode(chr(65 + i), add_special_tokens=False) for i in range(count)
    ]
    if any(len(x) != 1 for x in choices) or len(set(x[0] for x in choices)) != count:
        raise ValueError("Each menu letter must encode to a distinct single token")
    return ids, torch.tensor([x[0] for x in choices])


def _digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fit(base, stream, output, *, rank=4, lr=0.001, epochs=1, seed=0, heldout=None):
    """CPU LoRA on the last attention output projection. Save a fresh merged checkpoint."""
    import torch
    from torch.nn import functional as F
    from transformers import AutoTokenizer

    def weight_quant(w):
        scale = w.float().abs().mean().clamp(min=1e-5)
        q = ((w.float() / scale).round().clamp(-1, 1) * scale).to(w.dtype)
        return w + (q - w).detach()

    def activation_quant(x):
        scale = x.abs().amax(-1, keepdim=True).clamp(min=1e-5) / 127
        q = (x / scale).round().clamp(-128, 127) * scale
        return x + (q - x).detach()

    from safetensors.torch import save_file

    if min(rank, epochs) < 1 or not math.isfinite(lr) or lr <= 0:
        raise ValueError("Invalid training parameters")
    base, output = Path(base), Path(output)
    if output.exists():
        raise FileExistsError(output)
    if not base.is_dir():
        raise FileNotFoundError(base)
    tokenizer = AutoTokenizer.from_pretrained(
        base,
        use_fast=not (base / "tokenizer.model").exists(),
        local_files_only=True,
        trust_remote_code=False,
    )
    model = _load(base)
    layer = model.model.layers[-1].self_attn.o_proj
    a = torch.nn.Parameter(
        torch.randn(
            rank, layer.in_features, generator=torch.Generator().manual_seed(seed)
        )
        * 0.02
    )
    b = torch.nn.Parameter(torch.zeros(layer.out_features, rank))
    optimizer = torch.optim.AdamW([a, b], lr=lr)
    original = layer.weight.detach().float()

    def adapted(x):
        w = (original + b @ a).to(x.dtype)
        return F.linear(activation_quant(x), weight_quant(w))

    for module in model.model.modules():
        if isinstance(module, torch.nn.Linear):
            if module is layer:
                module.forward = adapted
            else:
                module.weight.copy_(weight_quant(module.weight))
                module.register_forward_pre_hook(
                    lambda m, args: (activation_quant(args[0]),)
                )
    start = stream.tell()
    steps = 0
    total = 0.0

    def objective(prompt, count, target, reward):
        ids, letters = _inputs(tokenizer, prompt, count)
        if ids.shape[-1] > model.config.max_position_embeddings:
            raise ValueError("Decision exceeds context window")
        hidden = model.model(input_ids=ids, use_cache=False).last_hidden_state[0, -1]
        logits = F.linear(hidden, model.lm_head.weight[letters]).float()
        # Penalize the losing choice without picking an alternative.
        log_mass = (
            logits[target]
            if reward > 0
            else torch.logsumexp(logits[torch.arange(count) != target], 0)
        )
        return abs(reward) * (torch.logsumexp(logits, 0) - log_mass)

    @torch.no_grad()
    def score():
        heldout.seek(validation_start)
        losses = [objective(*item).item() for item in examples(heldout)]
        if not losses or not all(map(math.isfinite, losses)):
            raise ValueError("No usable validation loss")
        return sum(losses) / len(losses)

    metrics = {}
    if heldout is not None:
        validation_start = heldout.tell()
        seen = {_validate(json.loads(line)) for line in stream}
        if any(_validate(json.loads(line)) in seen for line in heldout):
            raise ValueError("Training and validation games overlap")
        metrics["validation_before"] = score()
    for _ in range(epochs):
        stream.seek(start)
        for item in examples(stream):
            optimizer.zero_grad(set_to_none=True)
            loss = objective(*item)
            loss.backward()
            torch.nn.utils.clip_grad_norm_([a, b], 1.0, error_if_nonfinite=True)
            optimizer.step()
            total += loss.item()
            steps += 1
    if not steps:
        raise ValueError("No BitNet decisions")
    merged = (original + b.detach() @ a.detach()).bfloat16()
    if not torch.isfinite(merged).all() or torch.equal(merged, original):
        raise ValueError("No usable parameter change")

    def codes(w):
        return (w.float() / w.float().abs().mean().clamp(min=1e-5)).round().clamp(-1, 1)

    changed = int((codes(merged) != codes(original)).sum())
    if not changed:
        raise ValueError("No ternary codes changed. Candidate rejected.")
    if heldout is not None:
        metrics["validation_after"] = score()
    del module, model, layer, loss
    import gc

    gc.collect()
    model = _load(base)
    model.model.layers[-1].self_attn.o_proj.weight.copy_(merged)
    output.mkdir(parents=True, exist_ok=False)
    save_file({"A": a.detach(), "B": b.detach()}, output / "adapter.safetensors")
    model.save_pretrained(
        output / "merged", safe_serialization=True, max_shard_size="6GB"
    )
    tokenizer.save_pretrained(output / "merged")
    if (base / "tokenizer.model").is_file():
        shutil.copyfile(base / "tokenizer.model", output / "merged/tokenizer.model")
    report = dict(
        **metrics,
        steps=steps,
        mean_loss=total / steps,
        changed_codes=changed,
        rank=rank,
        epochs=epochs,
        seed=seed,
        lr=lr,
        projection="last.self_attn.o_proj",
        adapter_sha256=_digest(output / "adapter.safetensors"),
    )
    (output / "fit.json").write_text(json.dumps(report, indent=2), "utf8")
    return report


def _verify_ternary(merged, candidate):
    """Confirm that the trained projection survived conversion byte for byte."""
    from safetensors import safe_open
    import torch

    config = json.loads((Path(merged) / "config.json").read_text("utf8"))
    name = f"model.layers.{config['num_hidden_layers']-1}.self_attn.o_proj.weight"
    with safe_open(Path(merged) / "model.safetensors", framework="pt") as tensors:
        w = tensors.get_tensor(name).float()
    scale = w.abs().mean().clamp(min=1e-5)
    digits = ((w / scale).round().clamp(-1, 1) + 1).byte().reshape(-1, 4, 32)
    payload = sum(digits[:, i] << (6 - 2 * i) for i in range(4)).numpy().tobytes()
    with (
        candidate.open("rb") as f,
        mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as buf,
    ):
        if buf[:4] != b"GGUF" or buf.find(payload) < 0:
            raise ValueError("Trained I2_S projection missing or mismatched")


def requantize(merged, bitnet, output):
    """Use Microsoft's trusted local converter and its matching GGUF fork."""
    output = Path(output).resolve()
    root = Path(bitnet).resolve()
    gguf = root / "3rdparty/llama.cpp/gguf-py"
    if not (gguf / "gguf").is_dir():
        raise FileNotFoundError(gguf)
    env = dict(os.environ, PYTHONPATH=str(gguf), NO_LOCAL_GGUF="1", HF_HUB_OFFLINE="1")
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        candidate = Path(work) / "candidate.gguf"
        subprocess.run(
            [
                sys.executable,
                str(root / "utils/convert-hf-to-gguf-bitnet.py"),
                str(Path(merged).resolve()),
                "--outtype",
                "i2_s",
                "--outfile",
                str(candidate),
            ],
            cwd=root,
            env=env,
            check=True,
        )
        _verify_ternary(merged, candidate)
        with candidate.open("rb") as source, output.open("xb") as destination:
            shutil.copyfileobj(source, destination, length=1024 * 1024)
    return _digest(output)


def evaluate(candidate, baseline, *, pairs, seed=0, max_turns=1000):
    """Run two actual inference callbacks with identical dice and reversed colors."""
    if type(pairs) != int or pairs < 1 or type(max_turns) != int or max_turns < 1:
        raise ValueError("Invalid benchmark size")
    players = [Player(fn, lambda *args: None) for fn in (baseline, candidate)]

    def leg(start, color):
        rng = random.Random(start)

        def roll():
            return [rng.randint(1, 6), rng.randint(1, 6)]

        dice = roll()
        while dice[0] == dice[1]:
            dice = roll()
        side = 1 if dice[0] > dice[1] else -1
        board = engine.initial()
        for _ in range(max_turns):
            view = board if side == -1 else tuple(-x for x in reversed(board))
            moves = engine.legal(view, -1, dice)
            if moves != [()]:
                index = players[side == color].choose(view, dice, moves, "")
                after = engine.advance(view, -1, moves[index])
                if engine.off(after, -1) == 15:
                    return engine.points(after, -1) * (1 if side == color else -1)
                board = after if side == -1 else tuple(-x for x in reversed(after))
            side, dice = -side, roll()
        raise RuntimeError("Unfinished validation game")

    scores = [[leg(seed + i, c) for c in (-1, 1)] for i in range(pairs)]
    margins = [sum(pair) / 2 for pair in scores]
    avg = sum(margins) / pairs
    se = (
        math.sqrt(sum((v - avg) ** 2 for v in margins) / (pairs * (pairs - 1)))
        if pairs > 1
        else None
    )
    return dict(
        seed=seed,
        pairs=pairs,
        candidate_points=scores,
        win_rate=sum(x > 0 for pair in scores for x in pair) / (2 * pairs),
        net_per_game=avg,
        paired_standard_error=se,
    )


def validate_generation(candidate, baseline, load, *, pairs, seed=0, max_turns=1000):
    """Check real artifacts via host-supplied context managers. Never replace a model."""
    candidate, baseline = Path(candidate), Path(baseline)
    new, old = _digest(candidate), _digest(baseline)
    if new == old:
        raise ValueError("Identical artifacts")
    with load(candidate) as challenger, load(baseline) as incumbent:
        result = evaluate(
            challenger, incumbent, pairs=pairs, seed=seed, max_turns=max_turns
        )
    if (_digest(candidate), _digest(baseline)) != (new, old):
        raise ValueError("Artifacts changed during validation")
    result.update(candidate_sha256=new, baseline_sha256=old)
    # A conservative screening heuristic, never an automatic promotion.
    result["review_for_promotion"] = (
        pairs >= 30 and result["net_per_game"] > 2 * result["paired_standard_error"]
    )
    return result

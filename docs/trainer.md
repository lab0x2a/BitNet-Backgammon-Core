# Core 0.2.2 experimental CPU trainer

The optional second library `bitnet_backgammon_trainer.py` lives in Core. The game library keeps its standard-library runtime. Install the wheel with the trainer extra or run `python -m pip install ".[trainer]"` from the checkout. The trainer uses local inputs. It does not fetch weights, accept uploads, host a service or automatically deploy a candidate.

## 1. Rebuild a central dataset

The host supplies current opt-in game.v1 snapshots from human games and dedicated self-play stores. Keep private inputs outside the repository. Rebuild after withdrawals and discard previous derivative files in accordance with the host's retention policy. De-identification cannot prevent linking a distinctive game to another copy. Core cannot verify consent from the exported bytes.

```python
from contextlib import ExitStack
import bitnet_backgammon_trainer as trainer

with ExitStack() as stack:
    sources = [stack.enter_context(open(p, encoding="utf8")) for p in snapshots]
    with open("train.jsonl", "x", encoding="utf8") as train, open(
        "heldout.jsonl", "x", encoding="utf8"
    ) as heldout:
        print(trainer.aggregate(sources, train, heldout, generation=0))
```

Use new files, discard partial output on any error and check both counts before training. Inputs must match one public generation. The library regenerates full legal menus and checks replay and fields. A deterministic hash of the complete dice and move sequence deduplicates trajectories and assigns whole games to disjoint splits. The default holdout is 20 percent by hash. Small inputs can give an empty split. The function streams games and retains one digest per unique trajectory.

## 2. Train and merge

Use a trusted local copy of [Microsoft's BF16 master checkpoint](https://huggingface.co/microsoft/bitnet-b1.58-2B-4T-bf16) with its tokenizer and chat template. The deployed weights.dat cannot serve as the training base. Verify the tokenizer's prompt wrapper against your inference adapter before a production run. Use Python 3.12 for the tested trainer configuration. Allow RAM for the BF16 model plus activations, optimizer and temporary tensors, and disk space for a separate merged copy and converted candidate.

```python
with open("train.jsonl", encoding="utf8") as train, open(
    "heldout.jsonl", encoding="utf8"
) as heldout:
    report = trainer.fit("bf16-base", train, "generation-1",
                         heldout=heldout, rank=4, epochs=1)
print(report)
```

The first CPU implementation freezes the backbone and trains a rank-four update to the last attention output projection. It simulates ternary weights and eight-bit activations with straight-through gradients. Only observed BitNet decisions are targets. Human turns supply context, passes are excluded, white self-play moves are mirrored, and the recorded prefix path is replayed through Core's actual menus. Personal memory and future outcomes are excluded from the prompt.

This is offline outcome-weighted training. For a win the objective increases the observed letter's probability among legal letters. For a loss it reduces that probability without selecting a replacement. Point magnitude weights each turn, divided across nontrivial menu decisions. A lucky win or an unlucky loss can mislabel a move. Holdout loss is a diagnostic for this objective. It cannot establish playing strength.

The output directory must be new. It contains adapter.safetensors (A and B, unit multiplier), fit.json and merged/ with a freshly loaded BF16 checkpoint plus B × A at the target layer. Neither original weights nor input files are replaced. Keep the merged master for future training. Zero changed ternary codes rejects the candidate.

## 3. Produce one inference file

Use a trusted local [Microsoft BitNet checkout](https://github.com/microsoft/BitNet/tree/0b341e582afbf9e1011f24744b554c96a3477eb5) including its pinned llama.cpp submodule. The converter runs as local Python code. Only utils and the matching 3rdparty/llama.cpp/gguf-py are needed for this step.

```python
digest = trainer.requantize("generation-1/merged", bitnet_checkout,
                            "generation-1/weights.dat")
```

This calls Microsoft's I2_S converter, verifies the GGUF signature and checks the packed trained tensor against the merged values before creating the destination. Existing files are protected. The candidate runs without an adapter file. Native loading, runtime compatibility and strength must still be checked before distribution.

## 4. Validate a generation

```python
result = trainer.validate_generation("generation-1/weights.dat", "original.dat",
                                     load, pairs=50, seed=1701)
```

Supply a host function `load(path)` returning a context manager whose value is Core's synchronous generate(prompt, count) callable for those exact weights. Both models must fit concurrently. Reset context between prompts and keep generation settings identical. Validation checks distinct file digests, plays both seats on each seed with no experience, and verifies digests again. Every choice comes from the corresponding model. Failure to generate or finish aborts the comparison.

Each pair records two signed candidate point margins. The report gives win rate, mean net points per game and standard error across pair means. The review flag requires at least 30 pairs and a mean more than two standard errors above zero. This is a screening heuristic. Use fresh seeds, check regressions and retain the baseline. No file is promoted automatically.

## Reproduce the small CPU experiment

After installing the trainer extra, run `python tools/test_cpu_trainer.py PATH_TO_BITNET`. Omit the path to test only training and merging. It uses a tiny randomly initialized BitNet, synthetic games, a toy tokenizer and temporary files. Tests cover CPU parameter updates, disjoint validation, exact merged weights and optional conversion. They make no claim about the full 2.4B checkpoint or the native application's playing strength.

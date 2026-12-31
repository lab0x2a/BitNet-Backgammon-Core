"""Opt-in offline integration test. Pass a local Microsoft BitNet checkout for I2_S."""

import io
import random
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import sentencepiece
import torch
from transformers import BitNetConfig, BitNetForCausalLM, PreTrainedTokenizerFast
from tokenizers import Tokenizer, models, pre_tokenizers
from safetensors.torch import load_file

from bitnet_backgammon_core import SQLiteStore, Table, engine, export_training
import bitnet_backgammon_trainer as trainer


def synthetic(seed):
    stream = io.StringIO()
    with (
        closing(SQLiteStore()) as store,
        patch.object(engine, "randbelow", side_effect=random.Random(seed).randrange),
    ):
        t = Table(store, lambda p, c: "A", "mock", training_enabled=True)
        t.self_play()
        export_training(store, stream, model="mock", generation=0)
    stream.seek(0)
    return stream


def run(root):
    torch.set_num_threads(2)
    torch.manual_seed(1)
    base = root / "base"
    base.mkdir()
    sentencepiece.SentencePieceTrainer.train(
        sentence_iterator=iter(["abc def ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789"] * 5),
        model_prefix=str(base / "tokenizer"),
        add_dummy_prefix=False,
        vocab_size=64,
        hard_vocab_limit=False,
        minloglevel=2,
    )
    sp = sentencepiece.SentencePieceProcessor(model_file=str(base / "tokenizer.model"))
    backend = Tokenizer(
        models.WordLevel(
            {sp.id_to_piece(i): i for i in range(len(sp))}, unk_token="<unk>"
        )
    )
    backend.pre_tokenizer = pre_tokenizers.Whitespace()
    tok = PreTrainedTokenizerFast(
        tokenizer_object=backend, unk_token="<unk>", bos_token="<s>", eos_token="</s>"
    )
    tok.chat_template = "{{ bos_token }}{{ messages[0]['content'] }} Answer:"
    tok.save_pretrained(base)
    BitNetForCausalLM(
        BitNetConfig(
            hidden_size=128,
            intermediate_size=256,
            num_hidden_layers=1,
            num_attention_heads=4,
            num_key_value_heads=2,
            vocab_size=len(tok),
            tie_word_embeddings=True,
            max_position_embeddings=4096,
        )
    ).save_pretrained(base)
    out = root / "out"
    report = trainer.fit(base, synthetic(123), out, heldout=synthetic(321))
    print(report)
    assert report["changed_codes"] > 0
    weights = load_file(base / "model.safetensors")
    adapted = load_file(out / "merged/model.safetensors")
    ab = load_file(out / "adapter.safetensors")
    for name, w in weights.items():
        expected = w.bfloat16()
        if name.endswith("o_proj.weight"):
            expected = (expected.float() + ab["B"] @ ab["A"]).bfloat16()
        assert torch.equal(expected, adapted[name]), name
    if len(sys.argv) > 1:
        print(trainer.requantize(out / "merged", sys.argv[1], root / "weights.dat"))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))

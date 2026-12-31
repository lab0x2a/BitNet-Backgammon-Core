import io
import json
import random
import tempfile
import unittest
from contextlib import closing, nullcontext
from pathlib import Path
from unittest.mock import patch

from bitnet_backgammon_core import Table, SQLiteStore, engine, export_training
import bitnet_backgammon_trainer as trainer


def mock(prompt, count):
    return chr(64 + count)


class Trainer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stream = io.StringIO()
        with (
            closing(SQLiteStore()) as store,
            patch.object(engine, "randbelow", side_effect=random.Random(123).randrange),
        ):
            t = Table(store, mock, "local", training_enabled=True)
            t.self_play()
            export_training(store, stream, model="local", generation=0)
        cls.line = stream.getvalue()

    def test_rebuild_and_deduplicate(self):
        a, b = io.StringIO(), io.StringIO()
        stats = trainer.aggregate(
            [io.StringIO(self.line), io.StringIO(self.line)], a, b, generation=0
        )
        self.assertEqual(stats["duplicates"], 1)
        self.assertEqual(stats["train"] + stats["heldout"], 1)
        self.assertEqual(json.loads(a.getvalue() + b.getvalue()), json.loads(self.line))
        for mutation in ({"player": "secret"}, {"points": 0}, {"generation": 1}):
            record = json.loads(self.line)
            record.update(mutation)
            with self.assertRaises(ValueError):
                trainer.aggregate([io.StringIO(json.dumps(record))], a, b, generation=0)

    def test_training_path(self):
        items = list(trainer.examples(io.StringIO(self.line)))
        self.assertTrue(items)
        self.assertTrue(any("next step" in p for p, *_ in items))
        for prompt, count, target, reward in items:
            self.assertEqual(target, count - 1)
            self.assertNotIn("winner", prompt)
            self.assertLessEqual(abs(reward), 3)
        self.assertEqual({r > 0 for *_, r in items}, {True, False})

    def test_compare_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "a", Path(folder) / "b"
            a.write_bytes(b"a")
            b.write_bytes(b"b")
            result = trainer.validate_generation(
                a, b, lambda path: nullcontext(mock), pairs=2
            )
            self.assertEqual(result["net_per_game"], 0)
            self.assertFalse(result["review_for_promotion"])
            with self.assertRaises(ValueError):
                trainer.validate_generation(
                    a, a, lambda path: nullcontext(mock), pairs=1
                )
        with self.assertRaises(ValueError):
            trainer.evaluate(lambda *args: "ZZ", mock, pairs=1)

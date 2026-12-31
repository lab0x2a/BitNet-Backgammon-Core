"""Synthetic games and mock inference only."""

import io
import json
import random
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch, Mock
from bitnet_backgammon_core import Table, SQLiteStore, engine, export_training

MODEL = "private-name@example.org"


def mock(prompt, count):
    return "A" if count else "Private reply"


class Training(unittest.TestCase):
    def setUp(self):
        self.store = SQLiteStore()
        self.addCleanup(self.store.close)
        dice = patch.object(
            engine, "randbelow", side_effect=random.Random(123).randrange
        )
        dice.start()
        self.addCleanup(dice.stop)

    def export(self, model=MODEL):
        out = io.StringIO()
        n = export_training(self.store, out, model=model, generation=7)
        lines = out.getvalue().splitlines()
        self.assertEqual(n, len(lines))
        return list(map(json.loads, lines))

    def test_choices_and_minimal_fields(self):
        t = Table(
            self.store, mock, MODEL, experience_enabled=False, training_enabled=True
        )
        t.chat("Secret player name")
        self.assertEqual(self.export(), [])
        with patch.object(t.h, "memory", side_effect=AssertionError):
            t.self_play()
        self.assertFalse(self.export("other"))
        [game] = self.export()
        self.assertEqual(
            set(game),
            {"schema", "generation", "experience_enabled", "winner", "points", "turns"},
        )
        self.assertEqual(game["schema"], "bitnet-backgammon.game.v1")
        self.assertEqual(game["generation"], 7)
        self.assertFalse(game["experience_enabled"])
        self.assertEqual(len(game["turns"]), t.ply)
        for secret in (MODEL, "Private reply", "Secret player name", t.game["created"]):
            self.assertNotIn(secret, json.dumps(game))
        for turn in game["turns"]:
            self.assertEqual(
                set(turn),
                {
                    "board",
                    "dice",
                    "side",
                    "actor",
                    "legal_moves",
                    "choice",
                    "move",
                    "after",
                },
            )
            self.assertEqual(turn["actor"], "bitnet" if turn["move"] else "pass")
            self.assertEqual(turn["legal_moves"][turn["choice"]], turn["move"])
            self.assertEqual(
                tuple(turn["after"]),
                engine.advance(turn["board"], turn["side"], turn["move"]),
            )
        t.forget()
        self.assertEqual(self.export(), [game])
        t.withdraw_training()
        self.assertFalse(t.snapshot()["training_enabled"])
        self.assertEqual(self.export(), [])
        self.assertEqual(t.replay()[-1], t.state)

    def test_default_resume_and_no_retroactive_consent(self):
        t = Table(self.store, mock, MODEL)
        self.assertTrue(t.experience_enabled)
        self.assertFalse(t.training_enabled)
        t.self_play()
        t = Table(self.store, mock, MODEL, training_enabled=True)
        self.assertFalse(t.training_enabled)
        t.new(training_enabled=True)
        while not t.state["winner"]:
            t.play(0 if t.state["side"] == 1 else None)
        [game] = self.export()
        self.assertIn("external", {r["actor"] for r in game["turns"]})
        t.new(enabled=False)
        self.assertFalse(t.training_enabled)
        self.assertFalse(t.experience_enabled)
        self.assertEqual(self.export(), [game])

    def test_withdraw_mid_match(self):
        t = Table(self.store, mock, MODEL, length=3, training_enabled=True)
        t.self_play()
        t.new()
        self.assertTrue(t.training_enabled)
        t.withdraw_training()
        t.self_play()
        t.new()
        self.assertFalse(t.training_enabled)
        self.assertEqual(self.export(), [])
        self.assertGreater(t.learning_report()["remembered_games"], 0)

    def test_old_database_defaults_off(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.db"
            with closing(SQLiteStore(path)) as s:
                Table(s, mock, MODEL).self_play()
                s.db.execute("ALTER TABLE games DROP COLUMN training_enabled")
            with closing(SQLiteStore(path)) as s:
                self.assertFalse(
                    Table(s, mock, MODEL, training_enabled=True).training_enabled
                )
                self.assertEqual(
                    export_training(s, io.StringIO(), model=MODEL, generation=0), 0
                )

    def test_reject_corruption_before_emitting_game(self):
        t = Table(self.store, mock, MODEL, training_enabled=True)
        t.self_play()
        self.store.db.execute("UPDATE turns SET choice=-1 WHERE ply=2")
        out = io.StringIO()
        with self.assertRaises(ValueError):
            export_training(self.store, out, model=MODEL, generation=1)
        self.assertEqual(out.getvalue(), "")

    def test_fail_closed(self):
        for value in ("true", 1, None):
            with self.assertRaises(TypeError):
                Table(self.store, mock, MODEL, training_enabled=value)
        with self.assertRaises(ValueError):
            Table(self.store, mock, MODEL, experience_enabled=True, enabled=False)
        with self.assertRaises(TypeError):
            export_training(Mock(), io.StringIO(), model=MODEL, generation=1)
        with self.assertRaises(ValueError):
            export_training(self.store, io.StringIO(), model=MODEL, generation=MODEL)

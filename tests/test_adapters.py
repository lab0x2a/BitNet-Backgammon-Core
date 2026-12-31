import random
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bitnet_backgammon_core import Table, History, engine
from bitnet_backgammon_core.adapters.sqlite import SQLiteStore


class Adapters(unittest.TestCase):
    def store(self, *args):
        store = SQLiteStore(*args)
        self.addCleanup(store.close)
        return store

    def test_sessions_and_errors(self):
        a, b = self.store(), self.store()
        broken = Mock(side_effect=RuntimeError("decoder"))
        with patch.object(engine, "roll", return_value=(1, 6)):
            left = Table(a, broken, "mock")
            right = Table(b, Mock(return_value="Nice roll!"), "other", enabled=False)
        left.chat("Hi")
        self.assertEqual(left.messages[-1], ["Chat error", "decoder"])
        self.assertEqual(right.messages, [])
        self.assertFalse(right.snapshot()["enabled"])
        with self.assertRaisesRegex(RuntimeError, "decoder"):
            left.play()
        self.assertEqual(left.snapshot()["invalid"], 1)
        self.assertEqual(right.snapshot()["calls"], 0)
        self.assertEqual(left.ply, 0)
        self.assertEqual(list(a.turns(1)), [])
        with patch.object(right.h, "memory", side_effect=AssertionError):
            right.player.generate = Mock(return_value="A")
            right.play()
        self.assertEqual(right.ply, 1)
        self.assertEqual(left.timeline, [])
        right.snapshot()["timeline"].clear()
        self.assertEqual(len(right.timeline), 1)

    def test_pass_skips_generator(self):
        generate = Mock(side_effect=AssertionError)
        t = Table(self.store(), generate, "mock")
        t.state.update(board=(-1, 2, 2) + (0,) * 23, side=-1, dice=[1, 2])
        t.play()
        generate.assert_not_called()
        self.assertEqual(t.state["last"], "Black pass")

    def test_rollback_and_migration(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "synthetic.db"
        s = self.store(path)
        rng = random.Random(123)
        with patch.object(engine, "randbelow", side_effect=rng.randrange):
            t = Table(s, lambda p, c: "A", "mock")
            for _ in range(500):
                choice = 0 if t.state["side"] == 1 else None
                if (
                    engine.off(
                        engine.advance(t.state["board"], t.state["side"], t.moves()[0]),
                        t.state["side"],
                    )
                    == 15
                ):
                    s.db.execute(
                        "CREATE TRIGGER fail BEFORE UPDATE ON games BEGIN SELECT RAISE(ABORT,'reject'); END"
                    )
                    before = t.state
                    with self.assertRaises(sqlite3.IntegrityError):
                        t.play(choice)
                    self.assertEqual(t.state, before)
                    self.assertEqual(len(list(s.turns(1))), t.ply)
                    s.db.execute("DROP TRIGGER fail")
                t.play(choice)
                if t.state["winner"]:
                    break
        self.assertTrue(t.state["winner"])
        frames = t.replay()
        black = next(f for f in frames if f["side"] == -1)
        args = black["board"], black["dice"]
        self.assertTrue(t.h.memory(*args, "mock"))
        self.assertFalse(t.h.memory(*args, "other"))
        for col in ("match_id", "length", "points"):
            s.db.execute("ALTER TABLE games DROP COLUMN " + col)
        s.close()
        restored = Table(self.store(path), Mock(), "mock")
        self.assertEqual(restored.replay(), frames)
        self.assertEqual(
            restored.snapshot()["points"],
            engine.points(t.state["board"], t.state["winner"]),
        )
        restored.forget()
        self.assertFalse(restored.h.memory(*args, "mock"))
        self.assertEqual(restored.replay(), frames)

    def test_non_sql_store_selection(self):
        store = Mock()
        store.experience.return_value = [
            dict(board=str([x] * 26), dice="[2, 1]", move="[[1, 2, 1]]", winner=-1)
            for x in (3, 1, 0)
        ]
        memory = History(store).memory((0,) * 26, [1, 2], "test")
        store.experience.assert_called_once_with("test", 2000)
        self.assertEqual([line[20] for line in memory.splitlines()], ["0", "1"])

    def test_metrics(self):
        h = History(self.store())
        for kind, ms in (("move", 2), ("move", 3), ("chat", 99)):
            h.log(1, 0, kind, ms / 1000, "reply", ms == 2)
        self.assertEqual(h.stats(1), dict(score=[0] * 4, calls=2, latency=3, invalid=1))

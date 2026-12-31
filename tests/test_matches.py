import random
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from bitnet_backgammon_core import History, SQLiteStore, Table, engine


class Matches(unittest.TestCase):
    def test_finish_rules(self):
        store = Mock()
        history = History(store)
        for mode, target, scores, done in (
            ("games", 2, [3], False),
            ("games", 2, [1, -1], True),
            ("points", 2, [1, -1], False),
            ("points", 2, [1, -1, 1], True),
            ("points", 4, [-2, 1, -3], True),
            ("points", 1, [3], True),
            ("points", 2, [1, None], False),
        ):
            with self.subTest(mode=mode, target=target, scores=scores):
                store.results.return_value = [
                    dict(
                        winner=None if s is None else (1 if s > 0 else -1),
                        points=abs(s or 0),
                    )
                    for s in scores
                ]
                match = history.match(dict(match_id=1, length=target, match_mode=mode))
                self.assertEqual(match["finished"], done)
                self.assertEqual(match["number"], len(scores))

    def test_points_resume_continue_and_switch(self):
        rng = random.Random(14)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(engine, "randbelow", side_effect=rng.randrange),
        ):
            path = Path(folder) / "synthetic.db"
            with closing(SQLiteStore(path)) as store:
                t = Table(
                    store,
                    lambda p, c: "A",
                    "mock",
                    enabled=False,
                    match_mode="points",
                    length=4,
                )
                self.finish_game(t)
                first = t.snapshot()["match"]
                self.assertFalse(first["finished"])
            with closing(SQLiteStore(path)) as store:
                t = Table(store, lambda p, c: "A", "mock")
                self.assertEqual(t.snapshot()["match"], first)
                for number in range(2, 8):
                    t.new(match_mode="games", length=1)
                    match = t.snapshot()["match"]
                    self.assertEqual(
                        (match["mode"], match["length"], match["number"]),
                        ("points", 4, number),
                    )
                    self.assertFalse(t.game["enabled"])
                    self.finish_game(t)
                    match = t.snapshot()["match"]
                    self.assertEqual(
                        match["finished"], max(match["white"], match["black"]) >= 4
                    )
                    if match["finished"]:
                        break
                self.assertTrue(match["finished"])
                t.new(length=2)
                self.assertEqual(
                    t.snapshot()["match"],
                    dict(
                        mode="games",
                        length=2,
                        number=1,
                        white=0,
                        black=0,
                        finished=False,
                    ),
                )
                self.finish_game(t)
                self.assertFalse(t.snapshot()["match"]["finished"])
                t.new()
                self.finish_game(t)
                self.assertTrue(t.snapshot()["match"]["finished"])
                t.new(match_mode="points", length=1)
                self.finish_game(t)
                self.assertTrue(t.snapshot()["match"]["finished"])

    def finish_game(self, t):
        for _ in range(500):
            t.play(0 if t.state["side"] == 1 else None)
            if t.state["winner"]:
                return
        self.fail("No winner")

    def test_legacy_match(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "legacy.db"
            with closing(SQLiteStore(path)) as store:
                t = Table(store, Mock(), "mock", length=3)
                before = t.snapshot()
                store.db.execute("ALTER TABLE games DROP COLUMN match_mode")
            with closing(SQLiteStore(path)) as store:
                t = Table(store, Mock(), "mock", match_mode="points", length=8)
                self.assertEqual(t.snapshot(), before)
                self.assertEqual(t.game["match_mode"], "games")

    def test_invalid_settings_create_no_game(self):
        with closing(SQLiteStore()) as store:
            for mode, length in [
                ("points", 0),
                ("points", 2.5),
                ("points", True),
                ("other", 1),
                (None, 2),
            ]:
                with self.assertRaises(ValueError):
                    Table(store, Mock(), "mock", match_mode=mode, length=length)
                self.assertIsNone(store.latest())

"""Synthetic histories and mock generators only. No native inference required."""

import json
import random
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from bitnet_backgammon_core import (
    History,
    SQLiteStore,
    Table,
    benchmark,
    engine,
    learning_report,
)


def first(prompt, count):
    return "A"


class Learning(unittest.TestCase):
    def setUp(self):
        self.store = SQLiteStore()
        self.addCleanup(self.store.close)
        self.h = History(self.store)
        self.board = engine.initial()
        self.dice = [1, 6]

    def past(
        self,
        score,
        *,
        choice=0,
        enabled=True,
        used=None,
        model="mock",
        board=None,
        dice=None,
    ):
        board = board or self.board
        dice = dice or self.dice
        move = engine.legal(board, -1, dice)[choice]
        game = self.store.create(model, enabled, -1, json.dumps(dice), 1, None)
        self.store.record(
            game["id"],
            0,
            -1,
            json.dumps(board),
            json.dumps(dice),
            choice,
            json.dumps(move),
            "[]",
            0,
            memory_used=used,
        )
        if score:
            with self.store.db:
                self.store.db.execute(
                    "UPDATE games SET winner=?, points=? WHERE id=?",
                    (-1 if score > 0 else 1, abs(score), game["id"]),
                )

    def memory(self):
        return self.h.memory(self.board, self.dice, "mock")

    def test_repeated_outcomes_are_scoped(self):
        self.past(3, enabled=False)
        self.past(-1)
        self.past(2, model="different")
        self.past(2, dice=[1, 5])
        self.past(None)
        memory = self.h.memory(self.board, [6, 1], "mock")
        self.assertIn("same board", memory)
        self.assertIn("all: 1W 1L +2 pts", memory)
        self.assertEqual(memory, self.memory())
        self.assertEqual(learning_report(self.store, "mock")["remembered_games"], 3)
        self.h.forget()
        self.assertEqual(self.memory(), "")
        self.assertEqual(learning_report(self.store, "mock")["remembered_turns"], 0)
        self.assertEqual(learning_report(self.store, "mock")["enabled"]["games"], 2)
        self.past(-3)
        self.assertIn("0W 1L -3 pts", self.memory())

    def test_similar_boards_show_historical_events_only(self):
        before = [0] * 26
        before[0], before[1], before[8], before[12] = -1, 1, -14, 14
        self.past(2, board=before)
        similar = before.copy()
        similar[12] -= 1
        similar[13] += 1
        text = self.h.memory(similar, self.dice, "mock")
        self.assertIn("hit: 1W 0L +2 pts", text)
        self.assertIn("entered: 1W 0L +2 pts", text)
        self.assertFalse(self.memory())

    def test_model_can_reject_successful_history(self):
        self.past(3)
        self.past(3)
        generate = Mock(return_value="B")
        with patch.object(engine, "roll", return_value=(1, 6)):
            self.h.start("mock", True)
            t = Table(self.store, generate, "mock")
            moves = t.moves()
            t.play()
        self.assertEqual(t.state["board"], engine.advance(self.board, -1, moves[1]))
        self.assertEqual(list(self.store.turns(t.game["id"]))[0]["choice"], 1)
        prompt, count = generate.call_args.args
        self.assertIn("2W 0L", prompt)
        self.assertEqual(count, len(moves))
        menu = "\n".join(
            f"{chr(65+i)} {engine.notation(move)}" for i, move in enumerate(moves)
        )
        self.assertTrue(prompt.endswith(menu))
        self.assertEqual(
            self.store.db.execute("SELECT used FROM retrievals").fetchone()[0], 1
        )
        self.assertEqual(t.learning_report()["enabled"]["games"], 2)

    def test_failed_decision_and_rollback_never_record_retrieval(self):
        self.past(1)
        with patch.object(engine, "roll", return_value=(1, 6)):
            self.h.start("mock", True)
        t = Table(self.store, Mock(return_value="invalid"), "mock")
        with self.assertRaises(ValueError):
            t.play()
        self.assertEqual(t.ply, 0)
        self.assertEqual(t.snapshot()["invalid"], 3)
        self.store.db.execute(
            "CREATE TRIGGER reject BEFORE INSERT ON retrievals BEGIN SELECT RAISE(ABORT,'reject'); END"
        )
        t.player.generate = first
        with self.assertRaises(sqlite3.IntegrityError):
            t.play()
        self.assertEqual(t.ply, 0)
        self.assertFalse(list(self.store.turns(t.game["id"])))
        self.assertFalse(list(self.store.db.execute("SELECT * FROM retrievals")))

    def test_statistics(self):
        for score, hit in [(-2, None), (-1, False), (3, True), (1, True)]:
            self.past(score, used=hit)
        self.past(-1, enabled=False)
        self.past(2, model="other")
        report = learning_report(self.store, "mock", 2)
        on = report["enabled"]
        self.assertEqual(on["win_rate"], 0.5)
        self.assertEqual(on["net_points_per_game"], 0.25)
        self.assertEqual(on["points_per_game"], 1)
        self.assertEqual(on["retrieval_rate"], 2 / 3)
        self.assertEqual(on["change"]["win_rate"], 1)
        self.assertEqual(on["change"]["net_points_per_game"], 3.5)
        self.assertEqual(report["enabled_minus_disabled"]["win_rate"], 0.5)
        self.assertIsNone(report["disabled"]["retrieval_rate"])
        self.assertIsNone(report["disabled"]["change"])
        self.assertIsNone(learning_report(self.store, "unknown")["enabled"]["win_rate"])
        with self.assertRaises(ValueError):
            learning_report(self.store, "mock", 0)

    def test_real_game_loop_learns_after_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "training.db"
            with closing(SQLiteStore(path)) as store:
                rng = random.Random(123)
                with patch.object(engine, "randbelow", side_effect=rng.randrange):
                    t = Table(store, first, "mock")
                    t.self_play()
                self.assertEqual(t.replay()[-1], t.state)
                self.assertEqual(t.learning_report()["enabled"]["hits"], 0)
                store.db.execute("DROP TABLE retrievals")  # simulate pre-0.2 history
            with closing(SQLiteStore(path)) as store:
                rng = random.Random(123)
                with patch.object(engine, "randbelow", side_effect=rng.randrange):
                    t = Table(store, first, "mock")
                    self.assertIsNone(t.learning_report()["enabled"]["retrieval_rate"])
                    t.new()
                    t.self_play()
                stats = t.learning_report()["enabled"]
                self.assertGreater(stats["hits"], 0)
                self.assertEqual(stats["retrieval_rate"], 1)
                self.assertEqual(stats["games"], 2)

    def test_benchmark_swaps_seats_without_polluting_history(self):
        self.past(1)
        before = list(self.store.db.iterdump())
        with patch.object(engine, "randbelow", side_effect=AssertionError):
            report = benchmark(self.store, first, "mock", pairs=2, seed=42)
        self.assertEqual(report["enabled_win_rate"], 0.5)
        self.assertEqual(report["pairs_tied"], 2)
        self.assertEqual(report["enabled_net_points_per_game"], 0)
        self.assertEqual([g["enabled_side"] for g in report["legs"]], [-1, 1, 1, -1])
        self.assertEqual([g["seed"] for g in report["legs"]], [42, 42, 43, 43])
        self.assertGreater(report["hits"], 0)
        with self.assertRaises(ValueError):
            benchmark(self.store, Mock(return_value="ZZ"), "mock", pairs=1)
        with self.assertRaises(RuntimeError):
            benchmark(self.store, first, "mock", pairs=1, max_turns=1)
        self.assertEqual(list(self.store.db.iterdump()), before)

    def test_mismatched_model_cannot_contaminate_original_game(self):
        with patch.object(engine, "roll", return_value=(1, 6)):
            self.h.start("original", True)
        generator = Mock(return_value="A")
        t = Table(self.store, generator, "other")
        with self.assertRaisesRegex(ValueError, "original model"):
            t.play()
        generator.assert_not_called()
        self.assertEqual(t.ply, 0)
        self.assertFalse(list(self.store.turns(t.game["id"])))

    def test_evidence_order_ignores_outcomes(self):
        self.past(3, choice=0)
        self.past(-1, choice=1)
        text = self.memory()
        self.assertLess(text.index("0W 1L"), text.index("1W 0L"))
        self.store.db.execute("UPDATE games SET winner=-winner")
        flipped = self.memory()
        self.assertLess(flipped.index("1W 0L"), flipped.index("0W 1L"))
        self.assertEqual(
            [x.split(":")[0] for x in text.split("; ")],
            [x.split(":")[0] for x in flipped.split("; ")],
        )

    def test_invalid_white_self_play_stops_before_recording(self):
        with patch.object(engine, "roll", return_value=(6, 1)):
            t = Table(self.store, Mock(return_value="ZZ"), "mock")
        with self.assertRaises(ValueError):
            t.self_play()
        self.assertEqual(t.ply, 0)
        self.assertEqual(t.snapshot()["calls"], 0)
        self.assertEqual(
            self.store.db.execute(
                "SELECT count(*) FROM calls WHERE kind='self_play_white' AND valid=0"
            ).fetchone()[0],
            3,
        )
        self.assertEqual(t.learning_report()["remembered_turns"], 0)

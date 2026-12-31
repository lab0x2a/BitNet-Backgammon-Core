import io
import json
import unittest
from unittest.mock import patch

from bitnet_backgammon_core import Player, engine
import bitnet_backgammon_trainer as trainer


class Branch(Exception):
    pass


class Overflow(unittest.TestCase):
    board = (0,) + (-1,) * 15 + (5, 0, 0, 0, 5, 0, 5, 0, 0, 0)

    def test_every_leaf_and_training_path(self):
        moves = engine.legal(self.board, -1, [1, 2])
        self.assertEqual(len(moves), 367)
        self.assertEqual(len({move[0] for move in moves}), 28)
        self.assertEqual(moves[366], ((15, 17, 2), (17, 18, 1)))
        leaves = []

        def walk(path):
            seen = []

            def generate(prompt, count):
                self.assertTrue(1 <= count <= 26)
                self.assertEqual(
                    len(prompt.split("ID only.\n")[-1].splitlines()), count
                )
                if len(seen) == len(path):
                    raise Branch(count)
                choice = path[len(seen)]
                seen.append((prompt, count, choice))
                return chr(65 + choice)

            try:
                idx = Player(generate, lambda *args: None).choose(
                    self.board, [1, 2], moves, ""
                )
            except Branch as branch:
                for child in range(branch.args[0]):
                    walk(path + [child])
                return
            leaves.append(idx)
            # The isolated fixture isn't a full game. Exercise the trainer's
            # path reconstruction independently of whole-game validation.
            turn = dict(
                actor="bitnet",
                side=-1,
                board=self.board,
                dice=[1, 2],
                legal_moves=moves,
                choice=idx,
            )
            stream = io.StringIO(json.dumps(dict(turns=[turn], winner=-1, points=1)))
            with patch.object(trainer, "_validate"):
                actual = [row[:3] for row in trainer.examples(stream)]
            self.assertEqual(actual, [item for item in seen if item[1] > 1])

        walk([])
        self.assertEqual(leaves, list(range(367)))

    def test_invalid_die_reply_never_selects_a_move(self):
        prompts = []

        def invalid(prompt, count):
            prompts.append(prompt)
            self.assertEqual(count, 2)
            return "C"

        moves = engine.legal(self.board, -1, [2, 1])
        with self.assertRaises(ValueError):
            Player(invalid, lambda *args: None).choose(self.board, [2, 1], moves, "")
        self.assertEqual(len(prompts), 3)
        self.assertTrue(prompts[0].endswith("A Die 2\nB Die 1"))

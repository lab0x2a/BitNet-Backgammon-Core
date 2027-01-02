from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import call, patch

from bitnet_backgammon_core import engine as e, player as ai, Table, SQLiteStore

MODEL = "mock"


def board(points):
    return tuple(points.get(i, 0) for i in range(26))


class Chat(unittest.TestCase):
    def reply(self, *answers):
        self.prompts = []
        replies = iter(answers)

        def generate(prompt, count):
            self.assertEqual(count, 0)
            self.prompts.append(prompt)
            return next(replies)

        return ai.Player(generate, lambda *args: None).chat(
            e.initial(),
            "Black 5/9 19/22",
            "don't be so sure",
            [("BitNet", "Looks like even the gods aren't on your side today.")],
        )

    def test_short_and_similar_replies(self):
        for answer in ("Really?", "Looks like even I underestimated you."):
            self.assertEqual(self.reply(answer), answer)
            self.assertEqual(len(self.prompts), 1)

    def test_echo_retries_with_new_context(self):
        self.assertEqual(
            self.reply("Don't be so sure!", "We shall see."), "We shall see."
        )
        self.assertNotEqual(*self.prompts)
        self.assertIn("don't be so sure", self.prompts[1])
        self.assertEqual(self.reply("Don't be so sure!", "don't be so sure"), "")

    def test_runtime_errors_are_visible(self):
        def broken(*args):
            raise RuntimeError("decode failed")

        with self.assertRaisesRegex(RuntimeError, "decode failed"):
            ai.Player(broken, lambda *args: None).chat(e.initial(), "", "Hello")


class TableTalk(unittest.TestCase):
    def table(self, answer):
        self.prompts = []

        def generate(prompt, count):
            if count:
                return "A"
            self.prompts.append(prompt)
            return answer

        store = SQLiteStore()
        self.addCleanup(store.db.close)
        return Table(store, generate, MODEL)

    def test_display_after_either_move(self):
        for side in (1, -1):
            for output, accepted in [
                ("You: Nice try, but I will be back!", False),
                ("Human (White): What luck!", False),
                ("BitNet: My turn!", False),
                ("Good roll!\nYou: Thanks!", False),
                ("You rolled well today!", True),
                ("PASS", False),
                ("[silent]", False),
                ("", False),
            ]:
                with self.subTest(side=side, output=output):
                    t = self.table(output)
                    t.state.update(side=side, dice=[2, 3])
                    t.play(0 if side == 1 else None, banter=True)
                    expected = [["BitNet", output]] if accepted else []
                    self.assertEqual(t.snapshot()["messages"], expected)
                    if output in ("PASS", "[silent]", ""):
                        self.assertEqual(len(self.prompts), 1)
                    t.chat("Hello")
                    self.assertEqual(
                        t.snapshot()["messages"], expected + [["You", "Hello"]]
                    )
                    actor = "Human (White)" if side == 1 else "BitNet (Black)"
                    for prompt in self.prompts:
                        self.assertIn(actor + " rolled 2 and 3.", prompt)

    def test_direct_reply(self):
        t = self.table("You rolled two sixes!")
        t.state.update(side=1, dice=[6, 6])
        t.play(0)
        t.chat("See that?")
        self.assertEqual(
            t.snapshot()["messages"],
            [["You", "See that?"], ["BitNet", "You rolled two sixes!"]],
        )

    def test_rejected_lines_never_reach_history(self):
        for bad in (
            "BitNet (Black) 0, Human (White) 0.",
            "BitNet (Black) 4, Human (White) 10.",
            "BitNet (Black) responds: Oh, but we have plenty to say.",
            "Human (White) says: I win.",
            "I rolled 6 and 6.",
            "You rolled two sixes!",
            "I have 7 checkers left.",
            "I have 5 match points, you have 9.",
            "Speak only as BitNet.",
        ):
            with self.subTest(bad=bad):
                t = self.table(bad)
                t.state.update(side=1, dice=[2, 3])
                t.play(0, banter=True)
                t.chat("can you speak?")
                self.assertEqual(t.messages, [["You", "can you speak?"]])
                t.player.generate = (
                    lambda prompt, count: self.prompts.append(prompt)
                    or "Ready when you are!"
                )
                t.chat("Hello")
                self.assertEqual(t.messages[-1], ["BitNet", "Ready when you are!"])
                self.assertNotIn(bad, ai.dialogue(t.messages))

    def test_starter_and_followup(self):
        for side, actor, other in [(-1, "I", "You"), (1, "You", "I")]:
            t = self.table("")
            t.game = dict(t.game, starter=side)
            t.state.update(side=side)
            replies = iter(
                [other + " go first.", actor + " go first.", actor + " move next."]
            )
            t.player.generate = lambda prompt, count: next(replies)
            t.chat("oh so you first?")
            self.assertEqual(t.messages[-1], ["BitNet", actor + " go first."])
            t.chat("what does that mean?")
            self.assertEqual(t.messages[-1], ["BitNet", actor + " move next."])

    def test_factual_answers(self):
        for side, actor, other in [(-1, "I", "You"), (1, "You", "I")]:
            t = self.table("")
            t.timeline = [dict(board=e.initial(), side=side, dice=[3, 5])]
            t.state.update(board=board({2: 4, 23: -8}), side=-side, dice=[4, 2])
            with patch.object(t.h, "match", return_value=dict(black=5, white=2)):
                for question, bad, good in [
                    (
                        "Score?",
                        "I have 2 points and you have 5.",
                        "I have 5 points and you have 2.",
                    ),
                    (
                        "Checkers left?",
                        "I have 8 points and you have 4.",
                        "I have 8 checkers left and you have 4.",
                    ),
                    (
                        "Last roll?",
                        other + " rolled 3 and 5.",
                        actor + " rolled 3 and 5.",
                    ),
                    (
                        "Current dice?",
                        other + " rolled 3 and 5.",
                        other + " rolled 4 and 2.",
                    ),
                    ("Whose turn?", actor + " move next.", other + " move next."),
                ]:
                    replies = iter([bad, good])
                    t.player.generate = lambda prompt, count: next(replies)
                    t.chat(question)
                    self.assertEqual(t.snapshot()["messages"][-1], ["BitNet", good])
                    self.assertNotIn(["BitNet", bad], t.messages[-2:])

    def test_event_ownership_in_both_prompts(self):
        for side, actor, other in [
            (1, "Human (White)", "BitNet (Black)"),
            (-1, "BitNet (Black)", "Human (White)"),
        ]:

            def orient(b):
                return b if side == 1 else tuple(-x for x in reversed(b))

            for start, end, event in [
                (
                    {6: 2, 4: -1, 20: -3},
                    {1: 1, 6: 1, 0: -1, 20: -3},
                    f"{actor} hit 1 of {other}'s checkers.",
                ),
                (
                    {1: 1, 20: -4},
                    {20: -4},
                    f"{actor} bore off 1 with 0 left. {actor} won the game.",
                ),
            ]:
                t = self.table("What a race!")
                b = orient(board(end))
                t.timeline = [dict(board=orient(board(start)), side=side, dice=[2, 3])]
                t.state.update(board=b, winner=side if e.off(b, side) == 15 else None)
                with patch.object(
                    t.h, "match", return_value=dict(black=5, white=2, length=7)
                ):
                    t._message()
                    t.chat("What happened?")
                self.assertGreaterEqual(len(self.prompts), 2)
                for prompt in self.prompts:
                    self.assertIn(event, prompt)
                    self.assertIn(
                        "Match points: BitNet (Black) 5, Human (White) 2.", prompt
                    )
                    n = 2 if 6 in start else 0
                    black, white = (4, n) if side == 1 else (n, 4)
                    self.assertIn(
                        f"Checkers remaining: BitNet (Black) {black}, Human (White) {white}.",
                        prompt,
                    )


class Rules(unittest.TestCase):
    def test_equivalent_bear_off_orders_and_reactions(self):
        b = board({1: 7, 2: 3, 18: -3, 19: -3, 20: -2, 21: -1, 22: -3, 23: -1, 24: -2})
        moves = e.legal(b, 1, [2, 6])
        self.assertEqual([e.notation(m) for m in moves], ["2/off 2/off"] * 2)
        after = e.advance(b, 1, moves[0])
        self.assertEqual(after, e.advance(b, 1, moves[1]))
        self.assertEqual(e.off(after, 1), 7)
        before = dict(board=b, side=1, dice=[2, 6])
        state = dict(board=after, winner=None, last="White 2/off 2/off")
        prompts = []

        def generate(prompt, count):
            prompts.append(prompt)
            self.assertEqual(count, 0)
            return "A tiny race!"

        player = ai.Player(generate, lambda *args: None)
        line = player.banter(before, state, [["You", "Feeling lucky?"]], set())
        self.assertEqual(line, "A tiny race!")
        self.assertIn("8 left", prompts[0])
        self.assertIn("Feeling lucky?", prompts[0])
        self.assertNotIn(line, prompts[0])
        self.assertFalse(player.banter(before, state, [], {line}))

    def test_points(self):
        for pieces, expected in [
            ({1: -14}, 1),
            ({7: -15}, 2),
            ({6: -1, 7: -14}, 3),
            ({0: -1, 17: -14}, 3),
        ]:
            b = board(pieces)
            self.assertEqual(e.points(b, 1), expected)
            self.assertEqual(e.points(tuple(-x for x in reversed(b)), -1), expected)
        with self.assertRaises(ValueError):
            e.points(e.initial(), 1)

    def test_opening_ties(self):
        # One discard, rejected double, then a new count and six discards.
        draws = [0, 3, 4, 2, 2, 5] + [1, 3] * 6 + [0, 5]
        with patch.object(e, "randbelow", side_effect=draws) as source:
            self.assertEqual(e.roll(True), (1, 6))
            self.assertEqual(source.call_args_list, [call(6)] * len(draws))

    def test_all_discard_counts_and_consecutive_doubles(self):
        for n in range(1, 7):
            with self.subTest(n=n):
                attempt = [n - 1] + [0, 4] * n + [5, 5]
                with patch.object(e, "randbelow", side_effect=attempt * 2) as source:
                    for _ in range(2):
                        self.assertEqual(e.roll(), (6, 6))
                self.assertEqual(source.call_args_list, [call(6)] * (2 * (3 + 2 * n)))

    def test_only_accepted_pairs_reach_game(self):
        store = SQLiteStore()
        self.addCleanup(store.close)
        prompts = []

        def generate(prompt, count):
            prompts.append(prompt)
            return "A"

        # Black starts, then White, then Black. Each discard is (6,6).
        draws = [0, 5, 5, 0, 3] + [1, 5, 5, 5, 5, 1, 2] + [0, 5, 5, 3, 4]
        with patch.object(e, "randbelow", side_effect=draws) as source:
            t = Table(store, generate, MODEL)
            with patch.object(t.h, "memory", wraps=t.h.memory) as memory:
                t.play()
                t.play(0)
                memory.assert_called_once_with(e.initial(), [1, 4], MODEL)
            self.assertEqual(source.call_args_list, [call(6)] * len(draws))
        self.assertTrue(prompts)
        for prompt in prompts:
            self.assertIn("Roll [1, 4]", prompt)
            self.assertNotIn("Roll [6, 6]", prompt)
        with patch.object(e, "randbelow", side_effect=AssertionError):
            restored = Table(store, generate, MODEL)
            self.assertEqual(restored.state, t.state)
            self.assertEqual(
                [f["dice"] for f in restored.replay()], [[1, 4], [2, 3], [4, 5]]
            )

    def test_opening_counts(self):
        self.assertEqual(
            len(
                {e.advance(e.initial(), 1, m) for m in e.legal(e.initial(), 1, (3, 1))}
            ),
            16,
        )
        for a in range(1, 7):
            for b in range(1, 7):
                moves = e.legal(e.initial(), 1, (a, b))
                self.assertEqual(len(moves), len(set(moves)))
                self.assertTrue(all(len(m) == (4 if a == b else 2) for m in moves))
                mirrored = {tuple((25 - x, 25 - y, d) for x, y, d in m) for m in moves}
                self.assertEqual(mirrored, set(e.legal(e.initial(), -1, (a, b))))

    def test_bar_and_hit(self):
        b = board({25: 1, 24: -2, 23: -1, 8: 1})
        moves = e.legal(b, 1, [1, 2])
        self.assertEqual(len(moves), 2)
        for move in moves:
            self.assertEqual(move[0], (25, 23, 2))
            self.assertEqual(e.advance(b, 1, move)[0], -1)
        self.assertEqual(e.legal(board({0: -1, 1: 2, 2: 2}), -1, [1, 2]), [()])

    def test_maximum_dice_then_higher(self):
        self.assertEqual(e.legal(board({2: 1}), 1, (1, 2)), [((2, 1, 1), (1, 0, 2))])
        self.assertEqual(e.legal(board({1: 1}), 1, (1, 6)), [((1, 0, 6),)])
        self.assertEqual(e.legal(board({25: 1, 22: -2}), 1, (1, 2)), [((25, 23, 2),)])

    def test_bearing_off(self):
        self.assertEqual(list(e.steps(board({7: 1, 3: 1}), 1, 5)), [(7, 2, 5)])
        self.assertEqual(list(e.steps(board({4: 1, 2: 1}), 1, 6)), [(4, 0, 6)])
        b = board({21: -1, 24: -1})
        m = e.legal(b, -1, (4, 4))
        self.assertEqual(m, [((21, 25, 4), (24, 25, 4))])
        self.assertEqual(e.off(e.advance(b, -1, m[0]), -1), 15)

    def test_blocked_doubles(self):
        self.assertEqual(
            e.legal(board({8: 1, 2: -2}), 1, (2, 2)), [((8, 6, 2), (6, 4, 2))]
        )


class Local(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def open_table(self, name, enabled, length=1, generate=lambda prompt, count: "A"):
        store = SQLiteStore(self.root / name)
        self.addCleanup(store.close)
        return Table(store, generate, MODEL, enabled=enabled, length=length)

    def test_fixed_dice_replay_restart_and_reset(self):
        rng = random.Random(123)
        with patch(
            "bitnet_backgammon_core.engine.randbelow",
            side_effect=lambda n: rng.randrange(n),
        ):
            table = self.open_table("Test", False)
            frames = []
            for _ in range(500):
                frames.append(table.state)
                if table.state["winner"]:
                    break
                table.play(0 if table.state["side"] == 1 else None, False)
        self.assertIn(table.state["winner"], [-1, 1])
        table.h.store.db.close()
        with patch("bitnet_backgammon_core.engine.roll", side_effect=AssertionError):
            table = self.open_table("Test", True)
            self.assertEqual(table.state, frames[-1])
            self.assertEqual(
                [dict(f, winner=f.get("winner")) for f in frames],
                [
                    {
                        k: v
                        for k, v in dict(f, winner=f.get("winner")).items()
                        if k != "play"
                    }
                    for f in table.h.frames(table.game)
                ],
            )
        h = table.h
        self.addCleanup(h.store.db.close)
        self.assertEqual(
            sum(h.stats(1)["score"][:2]),
            e.points(table.state["board"], table.state["winner"]),
        )
        black = next(f for f in frames if f["side"] == -1)
        args = black["board"], black["dice"], MODEL
        self.assertIn("Past black", h.memory(*args))
        h.forget()
        self.assertFalse(h.memory(*args))
        self.assertEqual(h.frames(table.game)[-1], table.state)
        h.store.db.execute("UPDATE turns SET choice=-1 WHERE ply=1")
        with self.assertRaises(ValueError):
            h.frames(table.game)

    def test_match_resume_and_next(self):
        for bad in (0, -1, 2**53, True, 2.5, "3"):
            with self.assertRaises(ValueError):
                t = self.open_table("Test", True, bad)
        rng = random.Random(14)
        with patch(
            "bitnet_backgammon_core.engine.randbelow",
            side_effect=lambda n: rng.randrange(n),
        ):
            t = self.open_table("Test", False, 3)
            points = {1: 0, -1: 0}
            for i in range(1, 4):
                for _ in range(500):
                    if t.state["winner"]:
                        break
                    t.play(0 if t.state["side"] == 1 else None, False)
                winner = t.state["winner"]
                points[winner] += e.points(t.state["board"], winner)
                t = self.open_table("Test", True, 7)
                self.assertEqual(
                    t.h.match(t.game),
                    dict(
                        mode="games",
                        number=i,
                        length=3,
                        white=points[1],
                        black=points[-1],
                        finished=i == 3,
                    ),
                )
                t.new(length=5, enabled=True)
                new = t.snapshot()
                self.assertEqual(new["match"]["length"], 3 if i < 3 else 5)
                self.assertEqual(bool(new["enabled"]), i == 3)
            self.assertEqual(new["match"]["white"] + new["match"]["black"], 0)
        t.h.store.db.close()

    def test_invalid_retries_and_input(self):
        prompts = []

        def invalid(p, count):
            prompts.append(p)
            return "ZZ"

        with patch("bitnet_backgammon_core.engine.roll", return_value=(1, 6)):
            t = self.open_table("Test", True, generate=invalid)
        self.addCleanup(t.h.store.db.close)
        with self.assertRaises(ValueError):
            t.play(0, False)
        with self.assertRaises(ValueError):
            t.play(None, False)
        self.assertIn("Invalid reply", prompts[1])
        self.assertEqual(t.h.stats(1)["invalid"], 3)
        self.assertEqual(t.ply, 0)
        self.assertEqual(t.state["board"], e.initial())

    def test_isolation(self):
        with patch("bitnet_backgammon_core.engine.roll", return_value=(6, 1)):
            t = self.open_table("One", True)
            for choice in (-1, None, True, 1000):
                with self.assertRaises(ValueError):
                    t.play(choice, False)
            t.play(0, False)
            t = self.open_table("Two", False)
            self.assertEqual(t.ply, 0)
            t = self.open_table("One", False)
            self.assertEqual(t.ply, 1)
            self.assertEqual(t.game["enabled"], 1)
        t.h.store.db.close()


if __name__ == "__main__":
    unittest.main()

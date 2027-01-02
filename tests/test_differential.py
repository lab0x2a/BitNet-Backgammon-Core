"""Offline Windows v1.0.3 fingerprints. Run directly with a Windows repo to regenerate."""

import hashlib
import json
import random
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

REV = "423b86a875ecbbcd2201b778f9d4a183857717cdd3e01e136d8f643a387d6a6e"
EXPECTED = {
    "board0": "e047bc1392fd91fa4fda2b486298f0848051d48e37c282ecb740bc0bfef07c92",
    "board1": "e1761ceb0de12c898acb4e479fd4001ae86be2f0ea43dc0697f561673affa3cc",
    "board2": "7216b0e0c8f35dbefca3bdb6a0c6aaee7500a0a26e09775d8950695857fb9e80",
    "board3": "ed617c6b9c3926cb30962e684b4e3b8152aa19b22b04bfc6a5f4d5353157b5b4",
    "board4": "4470efb6262031fe9d10540980fe0197dc79b2f53aa9e7f95608698890e12f38",
    "board5": "1615ceff04b903f86a6dd2cb1dca6d5748d4dc995d834aab4ade7b1ffca9c117",
    "tree": "dde79ba2e1df28e06848348a4014925b95c2e1971fbf5f111e6d33fc3c7f38c8",
    "invalid": "e6b2eb0cd9377a0b6bd11b87489c0a157d2ff5f29b5387ff0f3c354860cc48f8",
    "states": "7528cecf7cb648d8e7caece4ebbc8ce818e47b907f08a80465a10b85a9801534",
    "replay": "8fc99e6fd66af059607acbfe23a574f2e1a3f847d7be570135ab21986c6e582d",
    "choices": "110afd2b7ce5765f9f1e904e9b694d9d8ce64ace53ac3e4c973fba596cd3c35c",
    "prompts": "c627d9cee398e9770259debd899a3309bf8fbe2c3fb3be9564f174f8d21734ab",
    "score": "723d0e48328c111d3d92f60e1ceb60215c7fd73587fb153b5a7c2bc64b3db6f2",
}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def capture(e, ai, factory, folder):
    boards = [e.initial()]
    for points in (
        {25: 1, 24: -2, 23: -1, 8: 1},
        {1: 7, 2: 3},
        {0: -1, 1: 2, 2: 2},
        {8: 1, 2: -2},
        {1: 1},
    ):
        boards.append(tuple(points.get(i, 0) for i in range(26)))
    result = {}
    for i, b in enumerate(boards):
        result[f"board{i}"] = fingerprint(
            [
                [(m, e.advance(b, s, m), e.notation(m)) for m in e.legal(b, s, (x, y))]
                for s in (1, -1)
                for x in range(1, 7)
                for y in range(1, 7)
            ]
        )
    prompts = []

    def mock(prompt, count):
        prompts.append((prompt, count))
        return chr(64 + count) if count else "A close race!"

    p = ai.Player(mock, lambda *args: None)
    b = e.initial()
    idx = p.choose(b, [3, 3], e.legal(b, -1, [3, 3]), "sample memory")
    # Only move prompts match v1.0.3. Table talk has separate perspective tests.
    result["tree"] = fingerprint([idx, prompts])
    prompts.clear()

    def invalid(prompt, count):
        prompts.append((prompt, count))
        return "ZZ"

    try:
        ai.Player(invalid, lambda *args: None).choose(
            b, [6, 1], e.legal(b, -1, [6, 1]), ""
        )
    except ValueError as exc:
        result["invalid"] = fingerprint([str(exc), prompts])
    prompts.clear()
    rng = random.Random(45)
    human = random.Random(45)

    # Supply the same accepted dice as the historical Windows fixture.
    # Changes to entropy consumption must not change this replay comparison.
    def fixture_roll(opening=False):
        while True:
            a, b = rng.randrange(6) + 1, rng.randrange(6) + 1
            if not opening or a != b:
                return a, b

    with patch.object(e, "roll", side_effect=fixture_roll):
        t, db = factory(folder, mock)
        try:
            states = []
            for _ in range(500):
                states.append(t.state)
                if t.state["winner"]:
                    break
                t.play(
                    human.randrange(len(t.moves())) if t.state["side"] == 1 else None,
                    True,
                )
            else:
                raise AssertionError("No winner")
            frames = t.h.frames(db.execute("SELECT * FROM games").fetchone())
            if frames[-1] != t.state:
                raise AssertionError("Replay mismatch")
            result["states"] = fingerprint(states)
            result["replay"] = fingerprint(frames)
            result["choices"] = fingerprint(
                [r[0] for r in db.execute("SELECT choice FROM turns ORDER BY ply")]
            )
            result["prompts"] = fingerprint([p for p in prompts if p[1]])
            match = t.h.match(t.game)
            # Windows v1.0.3 predates the explicit match mode.
            if match.pop("mode", "games") != "games":
                raise AssertionError("Expected fixed-game scoring")
            result["score"] = fingerprint([t.h.stats(1)["score"], match])
        finally:
            db.close()
    return result


class Differential(unittest.TestCase):
    def test_windows(self):
        from bitnet_backgammon_core import engine, player, Table, SQLiteStore

        def factory(folder, generate):
            store = SQLiteStore()
            return Table(store, generate, "mock"), store.db

        self.assertEqual(capture(engine, player, factory, None), EXPECTED)


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for name in ("engine", "history", "inference", "game"):
            (root / (name + ".py")).write_bytes(
                subprocess.check_output(
                    ["git", "-C", sys.argv[1], "show", f"{REV}:{name}.py"]
                )
            )
        sys.path.insert(0, folder)
        import engine, inference, game

        def baseline(folder, generate):
            t = game.Table(folder, generate)
            t.open("Synthetic", True)
            return t, t.h.db

        print(json.dumps(capture(engine, inference, baseline, root), indent=4))

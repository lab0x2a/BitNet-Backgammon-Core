import json
from heapq import nsmallest
from . import engine as e
from .interfaces import Store
from .learning import evidence


class History:
    def __init__(self, store: Store):
        self.store = store

    def start(
        self,
        model,
        enabled,
        length=1,
        match_id=None,
        *,
        match_mode="games",
        training_enabled=False,
    ):
        if type(length) != int or length < 1 or length > 2**53 - 1:
            raise ValueError("Choose a whole number from 1 to 9007199254740991.")
        if match_mode not in ("games", "points"):
            raise ValueError("Choose games or points per match.")
        if type(training_enabled) is not bool:
            raise TypeError("training_enabled must be a boolean")
        if (
            training_enabled
            and getattr(self.store, "supports_training", False) is not True
        ):
            raise TypeError("Contributions require a TrainingStore")
        dice = e.roll(True)

        return self.store.create(
            model,
            enabled,
            1 if dice[0] > dice[1] else -1,
            json.dumps(dice),
            length,
            match_id,
            **({"training_enabled": True} if training_enabled else {}),
            # Existing fixed-game adapters accept the original six arguments.
            **({"match_mode": match_mode} if match_mode == "points" else {}),
        )

    def match(self, game):
        results = list(self.store.results(game["match_id"]))

        def points(side):
            return sum(r["points"] for r in results if r["winner"] == side)

        try:
            mode = game["match_mode"]
        except (KeyError, IndexError):
            mode = "games"  # Pre-0.1.2 store row
        white, black = points(1), points(-1)
        if mode == "points":
            finished = max(white, black) >= game["length"]
        else:
            finished = sum(r["winner"] is not None for r in results) >= game["length"]
        return dict(
            mode=mode,
            number=len(results),
            length=game["length"],
            white=white,
            black=black,
            finished=finished,
        )

    def frames(self, game):
        board = e.initial()
        side = game["starter"]
        dice = json.loads(game["opening"])
        last = "Opening roll"
        winner = None
        frames = []
        for t in self.store.turns(game["id"]):
            moves = e.legal(board, side, dice)
            if (
                winner
                or list(board) != json.loads(t["board"])
                or side != t["side"]
                or dice != json.loads(t["dice"])
                or not 0 <= t["choice"] < len(moves)
                or json.dumps(moves[t["choice"]]) != t["move"]
            ):
                raise ValueError("Saved turn failed replay validation")
            move = moves[t["choice"]]
            frames.append(
                dict(
                    board=board, side=side, dice=dice, last=last, play=e.notation(move)
                )
            )
            last = ("White" if side == 1 else "Black") + " " + e.notation(move)
            board = e.advance(board, side, move)
            if e.off(board, side) == 15:
                winner = side
            side, dice = -side, json.loads(t["next_roll"])
        if winner != game["winner"]:
            raise ValueError("Inconsistent game result")
        frames.append(dict(board=board, side=side, dice=dice, last=last, winner=winner))
        return frames

    def save(self, game, ply, state, choice, moves, *, memory_used=None):
        board, side, dice = state["board"], state["side"], state["dice"]
        if type(choice) != int or not 0 <= choice < len(moves):
            raise ValueError("Illegal turn")
        move = moves[choice]
        after = e.advance(board, side, move)
        won = e.off(after, side) == 15
        following = [] if won else list(e.roll())

        extra = {}
        if getattr(self.store, "supports_learning", False) is True:
            extra["memory_used"] = memory_used
        self.store.record(
            game,
            ply,
            side,
            json.dumps(board),
            json.dumps(dice),
            choice,
            json.dumps(move),
            json.dumps(following),
            e.points(after, side) if won else 0,
            **extra,
        )
        return dict(
            board=after,
            side=-side,
            dice=following,
            winner=side if won else None,
            last=("White" if side == 1 else "Black") + " " + e.notation(move),
        )

    def forget(self):
        self.store.forget()

    def memory(self, board, dice, model):
        if getattr(self.store, "supports_learning", False) is True:
            return evidence(board, self.store.outcomes(model, dice))
        # Original storage contract for existing third-party adapters.
        rows = self.store.experience(model, 2000)

        def nearby():
            for row in rows:
                if sorted(json.loads(row["dice"])) == sorted(dice):
                    b = json.loads(row["board"])
                    yield sum(abs(x - y) for x, y in zip(b, board)), b, row

        return "\n".join(
            f"Past black turn on {b}: {e.notation(json.loads(t['move']))}, game "
            + ("won" if t["winner"] == -1 else "lost")
            for _, b, t in nsmallest(2, nearby(), key=lambda x: x[0])
        )

    def log(self, game, ply, kind, seconds, reply, valid):

        self.store.log(game, ply, kind, round(seconds * 1000), reply, valid)

    def stats(self, game):
        scores = {(mode, side): 0 for mode in (0, 1) for side in (1, -1)}
        for row in self.store.results():
            if row["winner"] is not None:
                scores[row["enabled"], row["winner"]] += row["points"]
        total = invalid = count = 0
        for call in self.store.move_calls(game):
            total += call["ms"]
            invalid += 1 - call["valid"]
            count += 1
        latency = (2 * total + count) // (2 * count) if count else 0
        return dict(
            score=list(scores.values()), calls=count, latency=latency, invalid=invalid
        )

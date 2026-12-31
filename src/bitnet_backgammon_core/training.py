"""Local, opt-in JSON Lines export. Never serialize an adapter row directly."""

import json
from typing import TextIO
from . import engine as e
from .interfaces import TrainingStore


def _training_dice(raw):
    dice = json.loads(raw)
    if (
        not isinstance(dice, list)
        or len(dice) != 2
        or any(type(d) is not int or not 1 <= d <= 6 for d in dice)
    ):
        raise ValueError("Invalid training roll")
    return dice


def _training_game(game, rows, generation):
    dice = _training_dice(game["opening"])
    side = 1 if dice[0] > dice[1] else -1
    if dice[0] == dice[1] or game["starter"] != side:
        raise ValueError("Invalid opening roll")
    board = e.initial()
    turns = []
    winner = None
    for ply, row in enumerate(rows):
        if (
            winner
            or row["game"] != game["id"]
            or row["ply"] != ply
            or row["side"] != side
            or json.loads(row["board"]) != list(board)
            or _training_dice(row["dice"]) != dice
        ):
            raise ValueError("Training turn does not match replay")
        moves = e.legal(board, side, dice)
        choice = row["choice"]
        if (
            type(choice) is not int
            or not 0 <= choice < len(moves)
            or json.dumps(moves[choice]) != row["move"]
        ):
            raise ValueError("Invalid training choice")
        move = moves[choice]
        after = e.advance(board, side, move)
        actor = "bitnet" if side == -1 or row["self_play_white"] else "external"
        turns.append(
            dict(
                side=side,
                actor=actor if move else "pass",
                board=board,
                dice=dice,
                legal_moves=moves,
                choice=choice,
                move=move,
                after=after,
            )
        )
        if e.off(after, side) == 15:
            winner = side
            if json.loads(row["next_roll"]) != []:
                raise ValueError("Unexpected roll after win")
        else:
            dice = _training_dice(row["next_roll"])
        board, side = after, -side
    if (
        not winner
        or winner != game["winner"]
        or e.points(board, winner) != game["points"]
    ):
        raise ValueError("Invalid training result")
    return dict(
        schema="bitnet-backgammon.game.v1",
        generation=generation,
        experience_enabled=bool(game["enabled"]),
        winner=winner,
        points=e.points(board, winner),
        turns=turns,
    )


def export_training(
    store: TrainingStore, stream: TextIO, *, model: str, generation: int
) -> int:
    """Write one JSON line per eligible completed game. Return the game count."""
    if getattr(store, "supports_training", False) is not True:
        raise TypeError("Export requires a TrainingStore")
    if type(generation) is not int or not 0 <= generation <= 2**31 - 1:
        raise ValueError("Supply a nonnegative public model generation number")
    count = 0
    for game in store.training_games(model):
        if (
            game["training_enabled"] != 1
            or game["model"] != model
            or game["winner"] not in (-1, 1)
        ):
            continue
        record = _training_game(game, store.training_turns(game["id"]), generation)
        stream.write(json.dumps(record, separators=(",", ":")) + "\n")
        count += 1
    return count

"""Paired offline evaluation, isolated from production dice and stored games."""

import random
from . import engine as e
from .history import History
from .player import Player


def _perspective(board, side):
    return board if side == -1 else tuple(-x for x in reversed(board))


def _leg(history, player, model, seed, learner, max_turns):
    rng = random.Random(seed)

    def roll():
        return [rng.randint(1, 6), rng.randint(1, 6)]

    dice = roll()
    while dice[0] == dice[1]:
        dice = roll()
    side = 1 if dice[0] > dice[1] else -1
    board = e.initial()
    hits = lookups = 0
    for ply in range(max_turns):
        # Both seats use the identical black-oriented prompt and move generator.
        view = _perspective(board, side)
        moves = e.legal(view, -1, dice)
        if moves != [()]:
            memory = ""
            if side == learner:
                memory = history.memory(view, dice, model)
                lookups += 1
                hits += bool(memory)
            choice = player.choose(view, dice, moves, memory)
            board = _perspective(e.advance(view, -1, moves[choice]), side)
            if e.off(board, side) == 15:
                points = e.points(board, side)
                return dict(
                    seed=seed,
                    enabled_side=learner,
                    winner=side,
                    net_points=points if side == learner else -points,
                    turns=ply + 1,
                    lookups=lookups,
                    hits=hits,
                )
        side = -side
        dice = roll()
    raise RuntimeError("Benchmark turn limit reached without a winner")


def benchmark(store, generate, model, *, pairs, seed=0, max_turns=1000):
    """Play both seats of each seeded game with memory on versus off.

    Keep the store unchanged during evaluation. No games or calls are persisted.
    The generator must reset its context per prompt. Errors abort the evaluation.
    """
    if (
        any(type(n) is not int or n < 1 for n in (pairs, max_turns))
        or type(seed) is not int
    ):
        raise ValueError("Use an integer seed and positive whole pair and turn counts")
    history = History(store)
    calls = invalid = 0

    def log(kind, seconds, reply, valid):
        nonlocal calls, invalid
        calls += 1
        invalid += not valid

    player = Player(generate, log)
    legs = []
    for i in range(pairs):
        for side in ((-1, 1) if i % 2 == 0 else (1, -1)):
            legs.append(_leg(history, player, model, seed + i, side, max_turns))
    wins = sum(g["net_points"] > 0 for g in legs)
    hits = sum(g["hits"] for g in legs)
    lookups = sum(g["lookups"] for g in legs)
    margins = [a["net_points"] + b["net_points"] for a, b in zip(legs[::2], legs[1::2])]
    return dict(
        model=model,
        seed=seed,
        pairs=pairs,
        games=len(legs),
        enabled_wins=wins,
        disabled_wins=len(legs) - wins,
        enabled_win_rate=wins / len(legs),
        enabled_net_points_per_game=sum(margins) / len(legs),
        pairs_ahead=sum(m > 0 for m in margins),
        pairs_tied=margins.count(0),
        pairs_behind=sum(m < 0 for m in margins),
        hits=hits,
        lookups=lookups,
        retrieval_rate=hits / lookups if lookups else None,
        calls=calls,
        invalid=invalid,
        legs=legs,
    )

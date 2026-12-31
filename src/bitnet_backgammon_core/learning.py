"""Outcome summaries. This module never receives the current legal moves."""

from heapq import nsmallest
import json

from . import engine as e


def _events(before, move):
    after = e.advance(before, -1, move)
    if after[25] > before[25]:
        yield "hit"
    if after[0] > before[0]:
        yield "entered"
    if any(a <= -2 < b for a, b in zip(after[1:25], before[1:25])):
        yield "made point"
    if any(a == -1 and b != -1 for a, b in zip(after[1:25], before[1:25])):
        yield "new blot"
    if e.off(after, -1) > e.off(before, -1):
        yield "bore off"


def evidence(board, rows):
    """Use board distance and recency only. Outcome never determines inclusion."""

    def nearby():
        for row in rows:
            before = json.loads(row["board"])
            distance = sum(abs(a - b) for a, b in zip(board, before, strict=True))
            if distance <= 12:
                yield distance, before, row

    sample = nsmallest(32, nearby(), key=lambda item: item[0])
    if not sample:
        return ""
    exact = sample[0][0] == 0
    totals = {}
    for distance, before, row in sample:
        if exact and distance:
            break
        move = json.loads(row["move"])
        labels = [e.notation(move)] if exact else _events(before, move)
        for label in ("all", *labels):
            counts = totals.setdefault(label, [0, 0, 0])
            counts[0] += row["wins"]
            counts[1] += row["losses"]
            counts[2] += row["net"]

    def summary(label):
        wins, losses, net = totals[label]
        return f"{label}: {wins}W {losses}L {net:+d} pts"

    # Keep the same prompt budget when histories grow. Never attach current IDs.
    labels = (
        list(totals)[:5]
        if exact
        else [
            key
            for key in ("all", "hit", "entered", "made point", "new blot", "bore off")
            if key in totals
        ]
    )
    scope = "same board" if exact else "similar boards, events overlap"
    return (
        f"Past black turns ({scope}, same dice). Final outcomes by turn, not advice: "
        + "; ".join(map(summary, labels))
        + "."
    )


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _performance(rows):
    games = len(rows)
    wins = sum(row["winner"] == -1 for row in rows)
    earned = sum(row["points"] for row in rows if row["winner"] == -1)
    net = sum(-row["winner"] * row["points"] for row in rows)
    lookups = sum(row["lookups"] for row in rows)
    hits = sum(row["hits"] for row in rows)
    return dict(
        games=games,
        wins=wins,
        losses=games - wins,
        win_rate=_ratio(wins, games),
        points_per_game=_ratio(earned, games),
        net_points_per_game=_ratio(net, games),
        lookups=lookups,
        hits=hits,
        retrieval_rate=_ratio(hits, lookups),
    )


def _delta(a, b):
    return {
        k: a[k] - b[k] if a[k] is not None and b[k] is not None else None
        for k in ("win_rate", "points_per_game", "net_points_per_game")
    }


def learning_report(store, model, window=20):
    """Describe completed games, newest first. Rates are fractions, not percentages."""
    if type(window) is not int or window < 1:
        raise ValueError("Choose a positive whole number of games per window")
    if getattr(store, "supports_learning", False) is not True:
        raise TypeError("Learning reports require a LearningStore")
    rows = list(store.learning_results(model))
    report = dict(
        model=model,
        window=window,
        remembered_games=sum(
            bool(row["remembered"] and row["positions"]) for row in rows
        ),
        remembered_turns=sum(row["positions"] for row in rows if row["remembered"]),
    )
    for enabled, label in ((True, "enabled"), (False, "disabled")):
        cohort = [r for r in rows if bool(r["enabled"]) == enabled]
        recent = _performance(cohort[:window])
        previous = _performance(cohort[window : 2 * window])
        report[label] = dict(
            **_performance(cohort),
            recent=recent,
            previous=previous,
            change=_delta(recent, previous) if len(cohort) >= 2 * window else None,
        )
    report["enabled_minus_disabled"] = _delta(report["enabled"], report["disabled"])
    return report

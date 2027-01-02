"""Sample one million ordinary gameplay rolls using the installed Core."""

import json
import math
from bitnet_backgammon_core import engine


def independence(table):
    """Pearson independence test with estimated row and column margins."""
    rows = list(map(sum, table))
    cols = list(map(sum, zip(*table)))
    n = sum(rows)
    df = (len(rows) - 1) * (len(cols) - 1)
    stat = 0
    for row, total in zip(table, rows):
        for observed, col in zip(row, cols):
            expected = total * col / n
            stat += (observed - expected) ** 2 / expected
    # Upper chi-square tail via the incomplete gamma recurrence for odd df.
    # Both tables here have odd degrees of freedom (35 and 1225).
    x = stat / 2
    p = math.erfc(math.sqrt(x))
    if x:
        p += math.fsum(
            math.exp(k * math.log(x) - x - math.lgamma(k + 1))
            for k in (i + 0.5 for i in range(df // 2))
        )
    return dict(chi_square=round(stat, 6), df=df, p=round(p, 8))


def study():
    table = [[0] * 36 for _ in range(36)]
    previous = None
    reverse = [[0] * 36 for _ in range(36)]
    for _ in range(500_000):
        a, b = engine.roll()
        c, d = engine.roll()
        first = (a - 1) * 6 + b - 1
        second = (c - 1) * 6 + d - 1
        table[first][second] += 1
        if previous is not None:
            reverse[previous][first] += 1
        previous = second
    positions = [list(map(sum, table)), list(map(sum, zip(*table)))]
    counts = list(map(sum, zip(*positions)))
    pairs = [counts[i : i + 6] for i in range(0, 36, 6)]
    doubles = [pairs[i][i] for i in range(6)]
    return dict(
        accepted=sum(counts),
        die_1=list(map(sum, pairs)),
        die_2=list(map(sum, zip(*pairs))),
        ordered_pairs=pairs,
        doubles=doubles,
        total_doubles=sum(doubles),
        position_pair_counts=positions,
        position_vs_pair=independence(positions),
        first_to_second=independence(table),
        second_to_next_first=independence(reverse),
    )


if __name__ == "__main__":
    print(json.dumps(study(), indent=2))

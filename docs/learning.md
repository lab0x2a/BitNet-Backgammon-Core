# Experience learning and evaluation

Core 0.2.0 learns through retrieval. The host keeps the same BitNet weights. Play normally with `enabled=True` and a persistent SQLiteStore. Each completed game immediately supplies evidence for later decisions, including games completed with retrieval off. There is no background job. Core keeps the original board, dice, sequence index, move and outcome. The engine can reconstruct legal alternatives and the resulting position from that record.

## What reaches BitNet

On an enabled black decision, Core retrieves remembered black turns for this player, exact model ID and unordered dice. It excludes passes and unfinished games. It aggregates all occurrences of each board and move into counts of wins, losses and signed final points from black's perspective. Long histories can increase query cost. The SQLite adapter indexes black rolls.

Core compares **past boards** by summed absolute differences across the 26 signed counts. It takes up to 32 board and move groups within distance 12, breaking distance ties by recency. When identical positions exist, it uses only those. The prompt includes totals and up to four observed move notations in recency order. The total can include additional moves. Otherwise the prompt summarizes past events in a fixed order. Hits, bar entries, newly made points, newly exposed single checkers and bearing off can overlap. A turn can contribute to several events, and several turns may come from one game. The numbers describe associations with final outcomes. They do not establish which move caused a win.

The distance and group limits are initial heuristics to control relevance and prompt size. Outcomes never affect which records are included. Retrieval has no access to the current menu. It does not evaluate hypothetical moves, assign move scores, reorder or prune choices. BitNet selects every step of the normal letter menu, including large menus. The existing retry rules still apply. Only a forced pass skips generation.

## Measure ordinary play

```python
report = table.learning_report(window=20)
print(report["remembered_games"], report["remembered_turns"])
for mode in ("enabled", "disabled"):
    group = report[mode]
    print(mode, group["games"], group["win_rate"], group["net_points_per_game"])
    print(group["recent"], group["previous"], group["change"])
print(report["enabled_minus_disabled"])
```

You can also call `learning_report(store, model, window=20)` without opening a table. Results are JSON-compatible. Each mode reports completed games for that model in this store. Wins and points refer to black. Points per game counts earnings, while net points per game subtracts opponents' points. Rates range from 0 to 1. An undefined rate returns None. A win-rate change of 0.05 means five percentage points.

Each mode has two adjacent windows of completed games. Change is recent minus previous, available only when both windows are full. Enabled minus disabled compares the two lifetime groups. Both can reflect opponent strength, dice, time, earlier Core versions or different playing conditions. Use the paired benchmark to check whether retrieval helps.

Lookups count committed enabled black decisions where Core sought memory. Hits count those receiving nonempty evidence, once per turn even with multiple prompts. Retrieval rate is hits divided by lookups. Old games still contribute outcomes but have no lookup records. Forgetting clears eligibility for existing games, including the open game. Scores, reports and replay history remain intact.

## Paired benchmark

```python
from bitnet_backgammon_core import benchmark

result = benchmark(store, generate, model, pairs=10, seed=1701)
print(result["enabled_win_rate"], result["enabled_net_points_per_game"])
print(result["pairs_ahead"], result["pairs_tied"], result["pairs_behind"])
print(result["hits"], result["lookups"])
```

Supply the same BitNet callable for both seats, reset its context for each prompt and keep the store unchanged during the run. Each pair plays two games with the same seeded rolls by turn. Enabled and disabled swap sides. White sees a mirrored black-oriented position. With different moves the two games may end at different turns. Only evaluation uses a private seeded random source. Live play and saved self-play continue using OS randomness.

The benchmark writes no turns, scores, metrics or memories. It returns each leg's seed, enabled side, winner, signed point margin, turns and retrieval counts. Pair results compare summed signed points across both legs. Invalid inference or a turn limit aborts evaluation rather than counting a game as a loss. The default limit is 1,000 turns per leg.

For a before-and-after comparison, save the report, collect more games, then repeat with the same seeds, pair count, model and generation settings. Compare signed points per game, win rate and retrieval coverage. Check individual pairs and repeat with fresh seeds. Zero hits means the run never supplied evidence. A handful of games cannot establish improvement. Seeded dice alone cannot make a stochastic generator deterministic.

## Optional saved self-play

Use a dedicated store to avoid mixing automated and human results. This example assumes a fresh training store and a host-supplied BitNet callable.

```python
from bitnet_backgammon_core import Table

training = Table(training_store, generate, model, enabled=True)
for i in range(5):
    if training.state["winner"]:
        training.new(enabled=True)
    training.self_play()
print(training.learning_report())
```

`self_play()` finishes the current game and changes the supplied store. Both seats use BitNet. White uses a mirrored menu without memory. Black follows the match setting and supplies the learning examples. White inference is logged as self_play_white. A failed call leaves the rejected turn unplayed. If the turn limit is reached, the game remains resumable. Each store learns independently. No data transfers between stores automatically.

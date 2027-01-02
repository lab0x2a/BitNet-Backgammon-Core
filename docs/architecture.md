# Architecture

Windows and Web each embed one pinned copy of Core. Both provide a synchronous generator and a persistence adapter scoped to one player. Only the optional reference adapter imports sqlite3.

- `engine` uses signed tuples of length 26. White (+1) travels from bar 25 down to 1, black (−1) from bar 0 up to 24. Borne-off pieces are implicit. A turn is a tuple of (source, destination, die) steps. The empty tuple represents a pass. Each live roll uses secrets.randbelow(6) for a discard count of one to six and for each die of the discarded pairs and fresh gameplay pair. Opening ties repeat the entire process. See the [dice report](dice-0.2.7.md).
- `Table` owns a game's state, timeline, message list and banter cooldown. It obtains legal sequences directly from the engine. Indices must remain stable even when two turns share a notation or result.
- `Player` builds unranked menus and prompts. For large menus it filters by selected step prefixes until at most 26 full turns remain, then maps the letter back to the original index. A forced black pass skips generation.
- `History` validates saved turns by regenerating legal sequences and matching the recorded board, side, dice, choice, serialized move and final winner. It calculates game points, match totals and call statistics. It sends aggregate observations to the learning module for prompt construction.
- `Store` provides records and atomic writes. On a successful turn, History records the next roll and final result before Table changes the live board. Inference attempts are logged independently, including failed attempts.

Games mode plays every scheduled game, even if one player leads by more than the remaining games can yield. Points mode ends after a game brings either player to or past the target. Ordinary wins, gammons and backgammons earn 1, 2 and 3 points. Lifetime score order is white then black with experience off, followed by white then black with experience on.

The [learning module](learning.md) summarizes remembered turns with matching dice and model identity. Only completed games contribute. SQLite stores retrieval counts atomically with each enabled decision. Original adapters without LearningStore support retain the two nearest examples from the latest 2,000 turns. Disabled mode skips retrieval. Its games can still provide future experience. Forgetting clears eligibility for all existing games, including the current game, and retains scores and replays.

When a legal prefix has more than 26 distinct next steps, BitNet chooses a die first in original encounter order. Each die has at most 15 possible checker sources. Core keeps the original indices, revisits the same depth, and never ranks or removes choices before the model selects a branch. The trainer reconstructs the same menu path.

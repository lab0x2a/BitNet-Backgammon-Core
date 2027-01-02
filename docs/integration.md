# Integration contracts

## Session

Construct `Table(store, generate, model, enabled=True, length=1, match_mode="games")` with the last three arguments passed by keyword. This resumes the latest game, even if complete. Defaults apply only on creation. Treat internal state as read-only. Use `snapshot()` for a detached response.

For white pass the zero-based index from the snapshot's moves to `play(choice)`, including 0 for a pass. For black call `play()`. Use `banter=True` to allow post-turn comments. Call `chat(text)` with 1–180 trimmed characters. Read the last 40 messages in the snapshot. Use `replay()` for the last completed game or the current game if none is complete. Use `forget()` to reset remembered experience and `new(enabled=True, length=1, match_mode="games")` after a win. An unfinished match retains its target, match mode and experience setting.

Bind a host's Games per match / Points per match toggle to `match_mode` ("games" or "points"). Set the numeric input minimum and step to 1. The existing JSON-safe maximum is 9,007,199,254,740,991. A snapshot's `match.mode` determines whether `match.length` counts games or points. Display `match.number` as the current game number and use `match.finished` to choose between Next game and New match. `resume()` reloads the latest game and clears transient conversation.

The caller owns and closes resources, including after construction fails. Serialize access to each table and player store. Use one writer per player. Separate players need separate stores or tenant-scoped views. SQLiteStore accepts an explicit trusted path or defaults to an in-memory database. Keep it on its creating thread and call close() when done. Hosts schedule or lock shared inference resources.

## Inference

Supply a callable `generate(prompt, count) -> str`. For 1–26 constrain generation to one uppercase letter among the first count letters. Zero requests free text. Preserve the Windows inference.MODEL identifier verbatim when using that adapter. Keep model identity stable for an open game.

Each attempt logs kind, elapsed milliseconds, raw reply or exception text and validity. Protect these records as player data. Three invalid responses raise ValueError after corrective prompts. Adapter exceptions propagate immediately for moves. Conversation errors appear as Chat error messages. A banter failure leaves an already committed play intact. Echo suppression can discard a valid free-text response. Metrics include only move attempts, with average latency rounded to the nearest millisecond, halves up.

## Training contributions

Use the independent settings and [TrainingStore contract](training.md) for local JSON Lines export. Existing enabled arguments still control personal experience. Contribution defaults off. Reopening a game respects its saved flags.

## Storage

Implement [Store](../src/bitnet_backgammon_core/interfaces.py) with string-keyed rows. IDs increase within a player. Preserve JSON arrays, including Python json.dumps spacing for move equality.

| Operation | Contract |
| --- | --- |
| latest, create | Return id, model, enabled, starter, opening (JSON dice), winner (nullable), match_id, match_mode, length and points. latest returns None if absent and supports completed-only filtering. Create atomically defaults match_id to the new id and remembered to true. |
| results | Return winner, points and enabled for all games or a specified match, including unfinished games. |
| record, turns | Insert once per (game, ply), atomically setting winner to side and points when points are positive. Return turns in ascending ply with side, board, dice, choice, move and next_roll. Board, dice, move and next_roll are JSON strings. |
| experience | Return board, dice, move and winner for eligible turns in descending game then ply order, applying the supplied limit before dice matching. See [selection rules](architecture.md). |
| forget | Atomically clear remembered flags across this player's games. |
| log, move_calls | Persist each attempt. Return ms and valid (0 or 1) for move attempts in the requested game. |

## LearningStore extension

SQLiteStore includes all [experience learning and evaluation](learning.md) features. The API exports LearningStore, benchmark and learning_report in both formats. To upgrade a custom store, keep the Store methods, set `supports_learning = True` and implement the following contract.

- `outcomes(model, dice)` yields black turns for completed remembered games of this model with matching unordered dice. Exclude passes. Group by serialized board and move, newest observations first. Return board and move as JSON, wins and losses as counts, and net as summed black points minus white points across those observations.
- `record(..., memory_used=None)` persists an optional boolean atomically with its turn. None means no lookup, False means no evidence and True means evidence reached the prompt.
- `learning_results(model)` yields completed games newest first with enabled, winner, points, remembered, positions (non-pass black turns), lookups (non-null flags) and hits (true flags).

Older adapters retain the original memory retrieval behavior and can run the paired benchmark. Reports require the extension.

See the [optional trainer](trainer.md) for dataset aggregation and weight training. Ordinary gameplay requires only the Core module.

## Consumer builds

For a single-file build, vendor the v0.2.7 standalone file `bitnet_backgammon_core.py` alongside the importing application module. Verify its checksum before bundling. Import `Table`, `History`, `Player`, `engine`, `player`, `Generate`, `Store` and `SQLiteStore` directly from `bitnet_backgammon_core`. The standalone engine and player names reference the same module. Keep using the package if your host relies on nested module imports. SQLite loads only when constructing SQLiteStore.

Place the reviewed wheel in a trusted wheelhouse. Pin `bitnet-backgammon-core==0.2.7` in the build requirements. In the Windows build environment run `python -m pip install --no-index --find-links wheelhouse bitnet-backgammon-core==0.2.7` before PyInstaller. Use ordinary imports in the application so PyInstaller includes Core in its existing one-file build. Keep native loading and weights in Windows.

For Web, include the wheel during image construction, for example

```dockerfile
COPY wheelhouse/ /tmp/wheels/
RUN python -m pip install --no-index --find-links=/tmp/wheels bitnet-backgammon-core==0.2.7
```

Web supplies authenticated tenant mapping, storage, request concurrency and inference scheduling. Both hosts run from bundled code offline without a separate Core process.

## Table talk

Use Table.chat(message) and display the messages from Table.snapshot(). The generator callback and inference log contain raw attempts, including rejected text. Only the message list represents accepted dialogue.

Core recognizes common English questions about the starter, current turn, last and current rolls, remaining checkers and match points. It gives the model the relevant values from the live table and checks the generated subject, units and values. It may try up to four generations for these questions. No replacement dialogue is supplied if all attempts fail. General conversation and optional taunts use conservative filtering and may omit legitimate phrasing. Calling Player.chat with a board alone cannot establish the starter, turn history or score.

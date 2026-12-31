# Windows migration

Keep profile listing, reserved-name checks, path validation, symlink rejection and ownership checks in the host. Open SQLiteStore only after validating the selected path. Back up existing databases before migration. The adapter preserves games, turns and calls. For pre-match games it adds match_id, length and points in one transaction, assigning each game a single-game match and replaying completed games to recover points.

Replace the old request dispatcher with a consumer wrapper. Under a per-profile lock, validate the client's version against `[name, table.game["id"], table.ply]` before actions. Map open to construction or resume, play to play, chat to chat, forget to forget and new to new. Return `dict(table.snapshot(), name=name, version=version)` with the updated version. For replay return `dict(frames=table.replay())`. Close the previous store after successfully switching profiles. Route SQLite work to its owner thread.

## Core 0.2.0

SQLite adds a retrievals table and a partial index on black dice. Existing game, turn and call layouts are unchanged. Older games immediately contribute eligible observations. Their original retrieval rates are unknown. Keep using the exact model ID that began an active game. Core rejects black inference with a mismatched ID before any move can be attributed to the wrong model. See the [adapter extension](integration.md#learningstore-extension) for custom storage.

## Core 0.1.2

SQLite adds a match_mode column with a default of games. Existing scores, rolls and game IDs are unchanged. Custom stores can continue supporting fixed games with the previous create signature. To support points, accept the match_mode keyword on create and return it on game rows. Use a mode-aware client for points databases. Older clients interpret the target as a game count.

## Inherited behavior and limitations

- Resumed timeline entries have play notation but lack the steps field present immediately after live play. Conversation and banter history reset on reopen.
- Replay checks recorded choices and results but trusts the opening and subsequent rolls as inputs. It does not authenticate records or check for gaps in ply numbering.
- Model identity is supplied by the host. Core cannot verify which weights a generator actually runs.
- Different legal die orders can display identical notation. Preserve their separate IDs.
- The storage contract streams results and call rows to Python for portable aggregation. Large deployments should measure snapshot costs.

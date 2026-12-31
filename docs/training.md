# Training contributions

Core 0.2.1 separates personal retrieval from permission to include a completed game in a local training export. It does no uploading or weight training.

| experience_enabled | training_enabled | Behavior |
| --- | --- | --- |
| True | False | Default. Retrieve personal experience only. |
| True | True | Retrieve experience and permit export. |
| False | True | Permit export without retrieving experience. |
| False | False | Neither retrieve nor contribute. |

The host owns the participation choice, the player-scoped store and the destination. Pass the player's current permission explicitly at creation. The existing enabled argument and snapshot field still refer to personal retrieval. Snapshot also returns both explicit flags. Personal retrieval follows the original match rules. Both modes keep local history for scores, replay and later personal learning.

```python
from bitnet_backgammon_core import Table, export_training

table = Table(store, generate, model, experience_enabled=True,
              training_enabled=player_opted_in)
# After games finish, export to a caller-owned UTF-8 text stream.
count = export_training(store, output, model=model, generation=0)
```

## Eligibility and withdrawal

Existing databases migrate with every game ineligible. Reopening a saved game always respects its stored flags. Enabling contributions cannot include previous games or a game already in progress. Pass training_enabled to table.new() to set the next game's permission. If omitted, subsequent games within a match inherit the flag and a fresh match defaults to off.

For immediate withdrawal, call `table.withdraw_training()` and turn off future opt-ins in the host. This clears eligibility for **all** existing games in that player store, including the active game, across models. It preserves scores and personal memory. Conversely, table.forget() clears personal memory eligibility only. Setting training_enabled=False on a new game alone does not revoke earlier opt-ins.

Serialize writes, withdrawal and export per player. Each export is a full snapshot. Replace prior datasets instead of appending duplicates. On error discard partial output. Withdrawal cannot retract files already copied elsewhere or reverse prior training. The host must handle those separately.

## JSON Lines format

Each line contains one complete, replay-validated game following [game-v1.schema.json](game-v1.schema.json). Supply the exact private model key for filtering and a public numeric generation shared by all contributors using that model. Never use a user ID as a generation. The raw model key is omitted.

- Winner and side are +1 for white and −1 for black. Points are the unsigned final award. Experience indicates the game setting, regardless of retrieval hits.
- Turns follow play order. Board and after are signed 26-element arrays with bars at indices 0 and 25. Dice retain their roll order. Each step contains source, destination and die.
- Choice is the zero-based index into the complete, ordered legal_moves array. Move equals legal_moves[choice]. Equivalent sequences remain distinct. A forced pass has actor pass, legal_moves [[]], choice 0 and move [].
- Actor bitnet covers black and Core-generated self-play white turns. External means the host supplied the white choice. It makes no claim about whether the host used a human or another program.

For training, keep games intact across train/test splits. Exclude passes from decision targets. Keep move, choice, after, later turns and outcomes out of the decision input. No player name, internal game or match ID, date, chat, prompt, raw inference response, device information or model path is exported. A distinctive sequence of moves can still be linked to another copy of a game. Treat exports as sensitive.

## Storage

SQLiteStore implements TrainingStore. Custom stores must explicitly set supports_training=True, save the boolean atomically at game creation, return training_enabled on game rows, implement withdraw_training(), and supply training_games(model) and training_turns(game). Return only completed eligible games for that model and ordered replay rows including game, ply and self_play_white. Unsupported adapters retain local gameplay and reject opt-in and export.

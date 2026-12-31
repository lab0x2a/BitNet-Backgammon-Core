# Source and validation

Extracted from [lab0x2a/BitNet-Backgammon-Windows v1.0.3](https://github.com/lab0x2a/BitNet-Backgammon-Windows/tree/423b86a875ecbbcd2201b778f9d4a183857717cdd3e01e136d8f643a387d6a6e) at commit `423b86a875ecbbcd2201b778f9d4a183857717cdd3e01e136d8f643a387d6a6e`. Local and remote HEAD matched the handoff. Core's existing GPLv3 LICENSE matched the Windows file byte for byte.

| Windows | Core |
| --- | --- |
| engine.py | engine.py with formatting changes |
| inference.py | player.py with injected callable, no Native, download or model configuration |
| game.py | game.py with injected store and model, direct lifecycle methods and detached snapshots |
| history.py | history.py for replay, experience, scoring and metrics, adapters/sqlite.py for persistence and migration |
| test_game.py | 15 migrated tests grouped as upstream. Weight verification, profile listing and path rejection remain Windows responsibilities. |
| smoke.py | Full synthetic game with randomized white choices, mock black decisions, chat and replay in test_differential.py |

Browser UI, executable packaging, native bridge, weights, real inference and browser tests remain in Windows. No application binaries, player records or weights are required.

## Reproduce the reference comparison

Run `python tests/test_differential.py ../BitNet-Backgammon-Windows` against a trusted local clone containing the pinned revision. This exports four source files with git show into a temporary directory, executes the baseline with mock inference and prints SHA-256 fingerprints. Compare with EXPECTED in the test. Regular unittest discovery calculates the same fingerprints from Core without a Windows checkout or network.

Coverage includes all 36 rolls for both sides on six boards, exact ordered steps, notation, resulting boards, large-menu selection, invalid replies, chat, banter, a seeded full game, replay frames, choice indices and scores. The adapter tests also exercise isolation, legacy migration, rollback and metrics. These are representative comparisons, not exhaustive proof of equivalence.

Local validation used Windows and Python 3.12 with mock generators. CI targets Windows, Linux and macOS. Real BitNet behavior and single-file packaging require later consumer integration.

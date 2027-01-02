# Changelog

## 0.2.7

- Discard a random one to six two-dice rolls before each fresh gameplay roll. Opening doubles restart the entire process. No setting, storage change or replay migration is required. See the [dice report](docs/dice-0.2.7.md) for validation.

## 0.2.6

- Ground direct questions about the opening player, turn, dice, match points and remaining checkers in Core state. Check generated claims before adding them to the transcript. Reject speaker labels, metadata and prompt echoes in chat and taunts.

## 0.2.5

- Fix table talk so BitNet speaks as Black in chat and taunts. Attribute game events and scores by side, suppress speaker labels and respect silence.

## 0.2.4

- Update the optional trainer from PyYAML 6.0.3 to 6.0.5 and check the resolved pin during the dependency audit. Gameplay, replay formats and public APIs are unchanged.

## 0.2.3

- Split oversized first-step menus by die, preserving every original engine ID and the A–Z inference interface. Trainer reconstruction follows the same path.
- Gate releases on compatibility tests, dependency checks and CodeQL scans. Verify Sigstore signatures, checksums and build provenance before publication.

## 0.2.2

- Include the optional CPU training library in Core and distribute it as a second Python module.
- Validate, deduplicate and split games, train and merge LoRA weights, convert to I2_S with Microsoft BitNet, and compare generations with paired rolls.

## 0.2.1

- Separate personal experience from opt-in training contributions. All older games default to ineligible.
- Export validated games as de-identified JSON Lines with a versioned schema. Allow withdrawal without deleting replay history.


## 0.2.0

- Aggregate model-specific outcomes for identical and similar historical turns without scoring current options.
- Track retrieval usage, enabled and disabled game results, and recent changes in performance.
- Add opt-in saved BitNet self-play and a separate read-only paired benchmark.
- Extend SQLite with a retrieval log and dice index. Preserve older stores and replay formats.

## 0.1.2

- Accept even and odd match lengths and support first-to-points matches.
- Persist match mode across games and restarts. Existing SQLite matches default to games.

## 0.1.1

- Added a standalone Python module with an embedded GPLv3 license and optional SQLite support.
- Exposed the same top-level imports in the package and standalone module. Existing package imports remain supported.
- Run the compatibility suite against both distributions. Game rules, prompts and replay formats are unchanged.

## 0.1.0 — release candidate

- Extracted Windows v1.0.3 rules, replayable matches, BitNet decision prompts, conversation and model-specific experience.
- Added injectable generation and persistence contracts and an optional SQLite adapter with legacy migration.
- Added offline regression and differential tests, wheel and source packaging, and cross-platform CI.

See [migration notes](docs/migration.md) for inherited limitations.

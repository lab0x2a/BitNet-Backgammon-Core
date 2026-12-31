# Changelog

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

# BitNet Backgammon Core

Version 0.2.7 packages the Windows v1.0.3 game engine, match lifecycle, BitNet prompts, experience and replay for embedding in Python 3.11+ applications. Runtime dependencies are limited to the standard library. The host supplies inference and storage. Core has no network, model download or service startup step.

Every gameplay roll follows one to six randomly discarded two-dice rolls. Opening doubles restart the process. This change makes no claim of improved security or fairness. [Dice behavior and test results](docs/dice-0.2.7.md)

## Use the single file

Run `python tools/single_file.py` and copy `dist/bitnet_backgammon_core.py` beside your application script. For published builds, download the matching Python file from [GitHub Releases](https://github.com/lab0x2a/BitNet-Backgammon-Core/releases) and check its SHA-256 against the release checksums. No pip install is needed. The file includes the optional SQLite adapter and license. Supply your own BitNet runtime and model for real play.

Use the same top-level imports for the single file and the wheel. Choose one distribution per environment. Dotted submodule imports such as `bitnet_backgammon_core.adapters.sqlite` require the package.

## Try a turn offline

```python
from contextlib import closing
from bitnet_backgammon_core import SQLiteStore, Table

def mock_generate(prompt, count):  # Test fixture only
    return "A" if count else "Good luck!"

with closing(SQLiteStore()) as store:
    table = Table(store, mock_generate, "mock", length=3)
    table.play(0 if table.state["side"] == 1 else None)
    print(table.snapshot()["last"])
```

## Choose a match format

Pass `length=4, match_mode="games"` to `Table` or `table.new()` to play all four games and compare total points. Equal scores draw. Use `length=4, match_mode="points"` to play until either side earns at least four points. A gammon or backgammon can take the score over the target. Both modes accept positive whole numbers, including even numbers. Existing matches resume with their saved settings.

## Learn from play

With experience enabled, BitNet receives outcomes from completed games for the same model and player. Core supplies historical observations and the original unranked legal choices. BitNet makes every strategic decision. Model weights stay unchanged.

Call `table.learning_report(window=20)` for win rates, points per game, retrieval frequency and recent trends. Use `benchmark(store, generate, model, pairs=10, seed=1701)` for a read-only comparison with matched dice and swapped seats. For saved automated games, use `table.self_play()` on a dedicated training store. See the [learning and evaluation guide](docs/learning.md) for examples and limitations.

## Training contributions

Personal experience defaults on and training contributions default off. Set `experience_enabled` and `training_enabled` independently when creating a game. Use `export_training` for local, de-identified JSON Lines and `table.withdraw_training()` to revoke eligibility. See the [training contract and schema](docs/training.md).

## Optional CPU trainer

Core includes [a second Python library](docs/trainer.md) for merging eligible datasets, CPU LoRA fine-tuning, adapter merging, I2_S conversion and paired generation validation. The game runtime remains independent. Install the trainer extra only on the training machine. The builder writes both Python files into dist.

## Build and verify

From the repository root in a fresh virtual environment run

```sh
python tools/single_file.py --test
python -m pip install build
python -m build --sdist --wheel
python -m pip install --no-index --find-links dist bitnet-backgammon-core==0.2.7
python -m unittest discover -s tests -v
```

The build produces the standalone module, wheel and source archive in `dist/`. Tests use mock inference, synthetic data and temporary stores. They run offline against both the standalone module and installed wheel.

See [architecture](docs/architecture.md), [adapter contracts and packaging](docs/integration.md), [Windows migration](docs/migration.md), [source and validation](docs/provenance.md) and the [GPLv3 license](LICENSE).

See [release signature and provenance verification](SECURITY.md) before using downloaded artifacts.

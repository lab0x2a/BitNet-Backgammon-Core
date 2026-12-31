# BitNet Backgammon Core

Version 0.1.1 packages the Windows v1.0.3 game engine, match lifecycle, BitNet prompts, experience and replay for embedding in Python 3.11+ applications. Runtime dependencies are limited to the standard library. The host supplies inference and storage. Core has no network, model download or service startup step.

## Use the single file

Download [bitnet_backgammon_core.py](https://github.com/lab0x2a/BitNet-Backgammon-Core/releases/download/v0.1.1/bitnet_backgammon_core.py) from [v0.1.1](https://github.com/lab0x2a/BitNet-Backgammon-Core/releases/tag/v0.1.1) and place it beside your application script. Check its SHA-256 against the release checksums. No pip install is needed. The file includes the optional SQLite adapter and license. Supply your own BitNet runtime and model for real play.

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

## Build and verify

From the repository root in a fresh virtual environment run

```sh
python tools/single_file.py --test
python -m pip install build
python -m build --sdist --wheel
python -m pip install --no-index --find-links dist bitnet-backgammon-core==0.1.1
python -m unittest discover -s tests -v
```

The build produces the standalone module, wheel and source archive in `dist/`. Tests use mock inference, synthetic data and temporary stores. They run offline against the installed wheel.

See [architecture](docs/architecture.md), [adapter contracts and packaging](docs/integration.md), [Windows migration](docs/migration.md), [source and validation](docs/provenance.md) and the [GPLv3 license](LICENSE).

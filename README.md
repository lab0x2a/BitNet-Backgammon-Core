# BitNet Backgammon Core

Version 0.1.0 packages the Windows v1.0.3 game engine, match lifecycle, BitNet prompts, experience and replay for embedding in Python 3.11+ applications. Runtime dependencies are limited to the standard library. The host supplies inference and storage. Core has no network, model download or service startup step.

## Try a turn offline

```python
from contextlib import closing
from bitnet_backgammon_core import Table
from bitnet_backgammon_core.adapters.sqlite import SQLiteStore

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
python -m pip install build
python -m build --sdist --wheel
python -m pip install --no-index --find-links dist bitnet-backgammon-core==0.1.0
python -m unittest discover -s tests -v
```

The build produces a wheel and source archive in `dist/`. Tests use mock inference, synthetic data and temporary stores. They run offline against the installed wheel.

See [architecture](docs/architecture.md), [adapter contracts and packaging](docs/integration.md), [Windows migration](docs/migration.md), [source and validation](docs/provenance.md) and the [GPLv3 license](LICENSE).

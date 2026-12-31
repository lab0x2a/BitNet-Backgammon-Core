from .adapters.sqlite import SQLiteStore
from .interfaces import Generate, Store, LearningStore
from .benchmark import benchmark
from .learning import learning_report
from . import engine, player
from .game import Table
from .history import History
from .player import Player

__version__ = "0.2.0"
__all__ = [
    "Table",
    "History",
    "Player",
    "SQLiteStore",
    "Generate",
    "Store",
    "LearningStore",
    "benchmark",
    "learning_report",
    "engine",
    "player",
]

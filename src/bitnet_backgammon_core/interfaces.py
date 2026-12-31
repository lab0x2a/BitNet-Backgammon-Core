"""Consumer contracts. See docs/integration.md for record layouts."""

from typing import Protocol, Iterable, Any


class Row(Protocol):
    def __getitem__(self, key: str, /) -> Any: ...


class Generate(Protocol):
    def __call__(self, prompt: str, count: int, /) -> str: ...


class Store(Protocol):
    def latest(self, completed: bool = False) -> Row | None: ...
    def create(
        self,
        model: str,
        enabled: bool,
        starter: int,
        opening: str,
        length: int,
        match_id: int | None,
        *,
        match_mode: str = "games",
    ) -> Row: ...
    def results(self, match_id: int | None = None) -> Iterable[Row]: ...
    def turns(self, game: int) -> Iterable[Row]: ...
    def record(
        self,
        game: int,
        ply: int,
        side: int,
        board: str,
        dice: str,
        choice: int,
        move: str,
        next_roll: str,
        points: int,
    ) -> None: ...
    def experience(self, model: str, limit: int) -> Iterable[Row]: ...
    def forget(self) -> None: ...
    def log(
        self, game: int, ply: int, kind: str, ms: int, reply: str, valid: bool
    ) -> None: ...
    def move_calls(self, game: int) -> Iterable[Row]: ...


class LearningStore(Store, Protocol):
    """Optional extension for aggregated history and atomic lookup metrics."""

    supports_learning: bool

    def record(
        self,
        game: int,
        ply: int,
        side: int,
        board: str,
        dice: str,
        choice: int,
        move: str,
        next_roll: str,
        points: int,
        *,
        memory_used: bool | None = None,
    ) -> None: ...
    def outcomes(self, model: str, dice: list[int]) -> Iterable[Row]: ...
    def learning_results(self, model: str) -> Iterable[Row]: ...


class TrainingStore(Store, Protocol):
    """One player's eligible games and validated-export source rows."""

    supports_training: bool

    def create(
        self,
        model: str,
        enabled: bool,
        starter: int,
        opening: str,
        length: int,
        match_id: int | None,
        *,
        match_mode: str = "games",
        training_enabled: bool = False,
    ) -> Row: ...
    def withdraw_training(self) -> None: ...
    def training_games(self, model: str) -> Iterable[Row]: ...
    def training_turns(self, game: int) -> Iterable[Row]: ...

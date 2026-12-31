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

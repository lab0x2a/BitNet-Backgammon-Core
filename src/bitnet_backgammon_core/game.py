from copy import deepcopy
from . import engine as e, player as ai
from .interfaces import Generate, Store
from .history import History
from .learning import learning_report


def _experience(enabled, experience_enabled):
    if experience_enabled is None:
        return True if enabled is None else enabled
    if type(experience_enabled) is not bool:
        raise TypeError("experience_enabled must be a boolean")
    if enabled is not None and enabled != experience_enabled:
        raise ValueError("Conflicting experience settings")
    return experience_enabled


class Table:
    def __init__(
        self,
        store: Store,
        generate: Generate,
        model: str,
        *,
        enabled=None,
        experience_enabled=None,
        training_enabled=False,
        length=1,
        match_mode="games",
    ):
        self.h = History(store)
        self.model = model
        self.player = ai.Player(generate, self.log)
        self.resume(
            enabled,
            length,
            match_mode,
            experience_enabled=experience_enabled,
            training_enabled=training_enabled,
        )

    def resume(
        self,
        enabled=None,
        length=1,
        match_mode="games",
        *,
        experience_enabled=None,
        training_enabled=False,
    ):
        enabled = _experience(enabled, experience_enabled)
        latest = self.h.store.latest() or self.h.start(
            self.model,
            enabled,
            length,
            match_mode=match_mode,
            training_enabled=training_enabled,
        )
        frames = self.h.frames(latest)
        self.game = latest
        self.timeline = frames[:-1]
        self.last_banter = -3
        self.used_lines = set()
        self.state = frames[-1]
        self.ply = len(frames) - 1
        self.messages = []

    def log(self, *args):
        self.h.log(self.game["id"], self.ply, *args)

    def moves(self):
        s = self.state
        return [] if s["winner"] else e.legal(s["board"], s["side"], s["dice"])

    def _message(self, message=None):
        if message is None and self.ply - self.last_banter < 3:
            return
        recent = self.messages[-4:]
        if message:
            self.messages.append(["You", message])
        try:
            if message is None:
                reply = self.player.banter(
                    self.timeline[-1],
                    self.state,
                    recent,
                    self.used_lines,
                    self.h.match(self.game),
                )
            else:
                context = dict(
                    before=self.timeline[-1] if self.timeline else None,
                    turns=self.timeline,
                    starter=self.game["starter"],
                    side=None if self.state["winner"] else self.state["side"],
                    dice=self.state["dice"],
                    match=self.h.match(self.game),
                    after=self.state,
                )
                reply = self.player.chat(
                    self.state["board"], self.state["last"], message, recent, context
                )
            if reply:
                self.messages.append(["BitNet", reply])
                if message is None:
                    self.last_banter = self.ply
                    self.used_lines.add(reply)
        except Exception as err:
            self.messages.append(["Chat error", str(err)])

    def play(self, choice=None, banter=False):
        moves = self.moves()
        if not moves:
            raise ValueError("Game over")
        s = self.state
        used = None
        if s["side"] == -1:
            if choice is not None:
                raise ValueError("Black selects its own move")
            if moves == [()]:
                choice = 0
            else:
                if self.game["model"] != self.model:
                    raise ValueError(
                        "Resume with the original model to keep experience separate"
                    )
                memory = ""
                if self.game["enabled"]:
                    memory = self.h.memory(s["board"], s["dice"], self.model)
                    used = bool(memory)
                choice = self.player.choose(s["board"], s["dice"], moves, memory)
        self.state = self.h.save(
            self.game["id"], self.ply, s, choice, moves, memory_used=used
        )
        self.timeline.append(
            dict(s, play=e.notation(moves[choice]), steps=moves[choice])
        )
        self.ply += 1
        if banter:
            self._message()

    def self_play(self, *, max_turns=1000):
        """Finish this game with BitNet in both seats. Use a dedicated training store."""
        if type(max_turns) is not int or max_turns < 1:
            raise ValueError("Choose a positive turn limit")
        if self.game["model"] != self.model:
            raise ValueError("Resume with the original model")

        def log_white(kind, seconds, reply, valid):
            self.log("self_play_white", seconds, reply, valid)

        white = ai.Player(self.player.generate, log_white)
        for _ in range(max_turns):
            if self.state["winner"]:
                break
            if self.state["side"] == -1:
                self.play()
                continue
            moves = self.moves()
            if moves == [()]:
                self.play(0)
                continue
            # Mirror each step in place so the original engine indices stay valid.
            board = tuple(-x for x in reversed(self.state["board"]))
            menu = [tuple((25 - a, 25 - b, d) for a, b, d in move) for move in moves]
            self.play(white.choose(board, self.state["dice"], menu, ""))
        if not self.state["winner"]:
            raise RuntimeError("Self-play turn limit reached. Game saved for resume.")
        return self.snapshot()

    def chat(self, message):
        msg = message.strip()
        if not msg or len(msg) > 180:
            raise ValueError("Send 1–180 characters")
        self._message(msg)

    def learning_report(self, window=20):
        return learning_report(self.h.store, self.model, window)

    def forget(self):
        self.h.forget()

    @property
    def experience_enabled(self):
        return bool(self.game["enabled"])

    @property
    def training_enabled(self):
        return (
            getattr(self.h.store, "supports_training", False) is True
            and self.h.store.latest()["training_enabled"] == 1
        )

    def withdraw_training(self):
        """Revoke all existing contributions in this player store, including the current game."""
        if getattr(self.h.store, "supports_training", False) is not True:
            raise TypeError("Withdrawal requires a TrainingStore")
        self.h.store.withdraw_training()

    def new(
        self,
        *,
        enabled=None,
        experience_enabled=None,
        training_enabled=None,
        length=1,
        match_mode="games",
    ):
        enabled = _experience(enabled, experience_enabled)
        if not self.state["winner"]:
            raise ValueError("Finish this game first")
        match = self.h.match(self.game)
        if match["finished"]:
            self.h.start(
                self.model,
                enabled,
                length,
                match_mode=match_mode,
                training_enabled=(
                    False if training_enabled is None else training_enabled
                ),
            )
        else:
            self.h.start(
                self.model,
                self.game["enabled"],
                match["length"],
                self.game["match_id"],
                match_mode=match["mode"],
                training_enabled=(
                    self.training_enabled
                    if training_enabled is None
                    else training_enabled
                ),
            )
        self.resume()

    def replay(self):
        return self.h.frames(self.h.store.latest(completed=True) or self.game)

    def snapshot(self):
        return deepcopy(
            dict(
                **self.state,
                **self.h.stats(self.game["id"]),
                enabled=self.game["enabled"],
                experience_enabled=self.experience_enabled,
                training_enabled=self.training_enabled,
                ply=self.ply,
                moves=self.moves() if self.state["side"] == 1 else [],
                match=self.h.match(self.game),
                points=self.h.store.latest()["points"],
                timeline=self.timeline,
                messages=self.messages[-40:],
            )
        )

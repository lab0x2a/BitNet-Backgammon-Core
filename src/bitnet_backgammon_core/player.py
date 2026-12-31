import string
import time
from .engine import notation, off
from .interfaces import Generate

VOICE = (
    "Roleplay as my mischievous rival in backgammon. Speak directly to me, "
    "in character, one short line of dialogue only. "
)
GUIDE = (
    "You play black in backgammon. Bear off all 15 before white. "
    "Black moves up to 24, white down to 1. Enter from bar first. "
    "One checker can be hit, two or more block. Home is 19-24 for black. "
    "Choose your own strategy."
)


def position(board):
    pieces = " ".join(f"{i}:{n:+}" for i, n in enumerate(board) if n)
    return f"Point:count (+white -black, 0/25 bars) {pieces}. Off white {off(board,1)}, black {off(board,-1)}."


class Player:
    def __init__(self, generate: Generate, log):
        self.generate = generate
        self.log = log

    def ask(self, prompt, count, kind):
        valid = string.ascii_uppercase[:count]
        for _ in range(3):
            start = time.perf_counter()
            try:
                reply = self.generate(prompt, count)
            except Exception as exc:
                self.log(kind, time.perf_counter() - start, str(exc), False)
                raise
            ok = bool(reply) and (not count or (len(reply) == 1 and reply in valid))
            self.log(kind, time.perf_counter() - start, reply, ok)
            if ok:
                return reply
            prompt += (
                "\nInvalid reply. Give one ID from " + valid
                if count
                else "\nEmpty reply. Answer in words."
            )
        raise ValueError("BitNet returned three invalid replies. No decision accepted.")

    def choose(self, board, dice, moves, memory):
        base = f"{GUIDE}\n{position(board)}\nRoll {dice}. {memory}\n"
        pool = list(enumerate(moves))
        depth = 0
        # Use a prefix tree for large rolls. Every leaf is a full engine ID.
        while len(pool) > 26:
            keys = list(dict.fromkeys(m[depth] for _, m in pool))
            if len(keys) > 26:
                # At most 15 occupied sources per die. Preserve the original
                # sequence indices and revisit this depth after choosing a die.
                dice_options = list(dict.fromkeys(step[2] for step in keys))
                selected = self.pick(
                    base + "Select the die to play first.",
                    [f"Die {die}" for die in dice_options],
                )
                die = dice_options[selected]
                pool = [(i, m) for i, m in pool if m[depth][2] == die]
                continue
            if len(keys) > 1:
                options = [notation((step,)) for step in keys]
                selected = self.pick(
                    base
                    + "Already played "
                    + notation(pool[0][1][:depth])
                    + ". Select next step of a legal sequence.",
                    options,
                )
                pool = [(i, m) for i, m in pool if m[depth] == keys[selected]]
            depth += 1
        return pool[
            self.pick(
                base + "Select one complete legal turn.", [notation(m) for _, m in pool]
            )
        ][0]

    def pick(self, prompt, options):
        if not 1 <= len(options) <= 26:
            raise ValueError("Expected 1 to 26 letter choices")
        menu = "\n".join(f"{c} {m}" for c, m in zip(string.ascii_uppercase, options))
        answer = self.ask(
            prompt + " Reply with its letter ID only.\n" + menu, len(options), "move"
        )
        return ord(answer) - 65

    def chat(self, board, last, message, recent=(), context=""):
        facts = context or f"Last turn: {last}."
        position = (
            facts + f" I have {15-off(board,1)} checkers left, "
            f"you have {15-off(board,-1)}."
        )
        # A short retort or a familiar opening is fine in a direct conversation.
        seen = {normal(line) for _, line in recent}
        seen.add(normal(message))
        prompts = (
            VOICE + dialogue(recent) + position + "\nReply to my message: " + message,
            VOICE
            + position
            + "\nGive a fresh, brief response in your own words. I said: "
            + message,
        )
        for prompt in prompts:
            raw = self.ask(prompt, 0, "chat")
            line = raw.strip().splitlines()[0].strip(' :"“”') if raw.strip() else ""
            words = normal(line)
            if (
                words
                and words not in seen
                and not line.endswith(":")
                and not any(
                    part in words
                    for part in (
                        "roleplay as",
                        "reply to my message",
                        "bitnetassistant",
                    )
                )
                and len(set(words.split())) >= len(words.split()) * 0.6
            ):
                return line
        # Suppress an echo without treating the player's message as an error.
        return ""

    def banter(self, before, after, recent, used, match=None):
        facts = turn_facts(before, after, match)
        if not facts:
            return ""
        prompt = (
            VOICE
            + dialogue(recent)
            + facts
            + " Tease me about this play, or stay silent."
        )

        # Free vocabulary on every attempt. Never substitute text for a failed reply.
        seen = {normal(line) for line in used}
        seen.update(normal(line) for _, line in recent)
        for _ in range(2):
            raw = self.ask(prompt, 0, "banter")
            line = raw.strip(' :"“”').splitlines()
            line = line[0].strip() if line else ""
            words = normal(line)
            if "silent" in words or words in ("pass", "silence"):
                return ""
            if (
                words
                and words not in seen
                and words not in normal(prompt)
                and not line.endswith(":")
                and not any(words.split()[:3] == old.split()[:3] for old in seen)
                and not any(
                    part in words
                    for part in ("tease me", "witty sentence", "bitnetassistant")
                )
                and len(words.split()) >= 2
                and len(set(words.split())) >= len(words.split()) * 0.6
            ):
                return line
        return ""


def normal(line):
    return " ".join("".join(c.lower() if c.isalnum() else " " for c in line).split())


def dialogue(recent):
    return "".join(
        ("Me" if who == "You" else "You") + ": " + line[:100] + "\n"
        for who, line in recent[-4:]
        if who != "Chat error"
    )


def turn_facts(before, after, match=None):
    """Describe what happened, in the human speaker's perspective."""
    b, a, side = before["board"], after["board"], before["side"]
    actor, other, bar = ("I", "your", 25) if side == 1 else ("You", "my", 0)
    x, y = before["dice"]
    events = []
    if a == b:
        events.append("could not move")
    if abs(a[25 - bar]) > abs(b[25 - bar]):
        events.append(f"sent {other} checker to the bar")
    if abs(a[bar]) < abs(b[bar]):
        events.append("came off the bar")
    n = off(a, side) - off(b, side)
    if n:
        events.append(f"bore off {n} with {15-off(a,side)} left")
    if after["winner"]:
        events.append("won the game")
    if not events and x != y:
        return ""
    roll = f"double {x}" if x == y else f"{x} and {y}"
    facts = (
        actor + " rolled " + roll + "".join(" and " + event for event in events) + "."
    )
    if match and match["length"] > 1:
        facts += f" Match points: me {match['white']}, you {match['black']}."
    return facts

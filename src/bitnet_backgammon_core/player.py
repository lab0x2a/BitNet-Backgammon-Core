import re
import string
import time
from .engine import notation, off
from .interfaces import Generate

VOICE = (
    "You are BitNet (Black), a mischievous backgammon rival. Human (White) is your opponent. "
    "Use I for Black and you for White. Speak only as BitNet. "
    "Give one short line in your own words without speaker labels. Never write the human's lines.\n"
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
            ok = isinstance(reply, str) and (
                not count or (len(reply) == 1 and reply in valid)
            )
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
        position = facts + " " + _remaining(board)
        # A short retort or a familiar opening is fine in a direct conversation.
        seen = {normal(line) for _, line in recent}
        seen.add(normal(message))
        prompts = (
            VOICE
            + dialogue(recent)
            + position
            + "\nReply to Human (White): "
            + message,
            VOICE
            + position
            + "\nGive a fresh, brief response in your own words. Human (White): "
            + message,
        )
        for prompt in prompts:
            raw = self.ask(prompt, 0, "chat")
            line = _spoken_line(raw)
            if line is None:
                return ""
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
        prompt = (
            VOICE
            + dialogue(recent)
            + facts
            + " "
            + _remaining(after["board"])
            + " Tease Human (White) about this play or stay silent by returning PASS."
        )

        # Free vocabulary on every attempt. Never substitute text for a failed reply.
        seen = {normal(line) for line in used}
        seen.update(normal(line) for _, line in recent)
        for _ in range(2):
            raw = self.ask(prompt, 0, "banter")
            line = _spoken_line(raw)
            if line is None:
                return ""
            words = normal(line)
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


def _spoken_line(raw):
    """None means silence. An invalid speaker gets a fresh attempt."""
    lines = raw.strip().splitlines()
    if not lines:
        return None
    if len(lines) != 1:
        return ""
    line = lines[0].strip(' "\u201c\u201d')
    if re.search(
        r"(?:^|\s)[*_\[(']*(?:you|me|human|white|black|player(?: [12])?|opponent|user|assistant|bitnet)"
        r"(?:\s*\((?:black|white)\))?[\])_*]*\s*[:\uff1a]",
        line,
        re.I,
    ):
        return ""
    if normal(line) in ("", "silent", "silence", "pass", "stay silent"):
        return None
    return line


def dialogue(recent):
    return "".join(
        ("Human (White)" if who == "You" else "BitNet (Black)")
        + ": "
        + " ".join(line[:100].splitlines())
        + "\n"
        for who, line in recent[-4:]
        if who in ("You", "BitNet")
    )


def _remaining(board):
    return f"Checkers remaining: BitNet (Black) {15-off(board,-1)}, Human (White) {15-off(board,1)}."


def match_score(match):
    if not match:
        return ""
    return f" Match points: BitNet (Black) {match['black']}, Human (White) {match['white']}."


def turn_facts(before, after, match=None):
    """Describe the completed turn independently of the next player."""
    b, a, side = before["board"], after["board"], before["side"]
    names = {1: "Human (White)", -1: "BitNet (Black)"}
    actor, other = names[side], names[-side]
    bar = 25 if side == 1 else 0
    x, y = before["dice"]
    roll = f"double {x}" if x == y else f"{x} and {y}"
    events = [f"{actor} rolled {roll}."]
    if a == b:
        events.append(f"{actor} could not move.")
    hits = abs(a[25 - bar]) - abs(b[25 - bar])
    if hits:
        events.append(f"{actor} hit {hits} of {other}'s checkers.")
    if abs(a[bar]) < abs(b[bar]):
        events.append(f"{actor} came off the bar.")
    n = off(a, side) - off(b, side)
    if n:
        events.append(f"{actor} bore off {n} with {15-off(a,side)} left.")
    if after["winner"]:
        events.append(f"{names[after['winner']]} won the game.")
    return " ".join(events) + match_score(match)

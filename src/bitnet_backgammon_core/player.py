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


def _subject(side):
    return "I" if side == -1 else "You"


def _focus(message, board, state):
    """Select one engine fact. Human text selects the topic, never the values."""
    q = normal(message)
    if re.search(r"\b(checkers?|pieces?|men|how many left|remaining)\b", q):
        return ("checkers", 15 - off(board, -1), 15 - off(board, 1))
    if not state:
        return None
    if re.search(r"\b(scores?|points?|winning|ahead)\b", q):
        return ("points", state["match"]["black"], state["match"]["white"])
    if re.search(r"\b(first|starts?|started|starting|opens?)\b", q):
        return ("first", state["starter"])
    if re.search(r"\b(dice|roll|rolled|rolls)\b", q):
        prior = state["before"]
        if prior and re.search(r"\b(did|rolled|last|previous)\b", q):
            actor = (
                -1
                if re.search(r"\b(?:did you|you rolled|your last)\b", q)
                else (
                    1
                    if re.search(r"\b(?:did i|i rolled|my last)\b", q)
                    else prior["side"]
                )
            )
            turn = next(
                (t for t in reversed(state["turns"]) if t["side"] == actor), None
            )
            if turn:
                return ("rolled", actor, *turn["dice"])
            return (
                ("dice", state["side"], *state["dice"])
                if state["side"] == actor
                else None
            )
        if state["side"]:
            return ("dice", state["side"], *state["dice"])
    if state["side"] and re.search(
        r"\b(turn|who moves next|whose move|who goes next)\b", q
    ):
        return ("current", state["side"])
    return None


def _fact_prompt(fact, attempt):
    topic, who, *values = fact
    if topic in ("points", "checkers"):
        unit = "match points" if topic == "points" else "remaining checkers"
        return (
            f"Backgammon. Your {unit}: {who}. Opponent {unit}: {values[0]}. "
            "Tell your opponent this fact in one short sentence. Refer to yourself as I and your opponent as you. Use digits. No explanation."
        )
    subject = _subject(who)
    if topic in ("first", "current"):
        action = topic + " player"
        if attempt:
            action = "go first" if topic == "first" else "move next"
    else:
        action = f"rolled {values[0]} and {values[1]}"
    return (
        f"Write one short sentence in present tense. Subject: {subject}. Fact: {action}. Begin with {subject}. Keep the exact numbers. No explanation."
        if topic in ("first", "current")
        else f"Write one short sentence. Subject: {subject}. Action: {action}. Begin with {subject}. Keep the exact numbers. No explanation."
    )


_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split()


def _grounded(line, prompt, fact=None, previous=None):
    """Conservatively admit numeric assertions only for a verified question."""
    words = normal(line)
    if (
        not words
        or len(line) > 180
        or (" " + words + " ") in (" " + normal(prompt) + " ")
        or re.search(
            r"\b(bitnet|human|assistant|roleplay|metadata|responds|replies|narrator)\b",
            words,
        )
    ):
        return False
    if re.search(
        r"[:\uff1a]|\b(?:black|white|player|user|narrator)\s+(?:says?|responds?|replies|asks?)\b",
        line,
        re.I,
    ):
        return False
    if fact is None:
        if (
            previous
            and re.match(r"^(?:i|you) rolled ", words)
            and re.search(
                r"\d|\b(?:one|two|three|four|five|six|sixes|twos|ones|threes|fours|fives)\b",
                words,
            )
        ):
            fact = ("rolled", previous["side"], *previous["dice"])
            return _grounded(line, prompt, fact)
        if re.search(
            r"\b(?:i roll the dice|you roll the dice|go first|won|lost|leading|winning|ahead|behind|bore off|hit your|hit my|i start|you start|my move|your move)\b",
            words,
        ):
            return False
        return not re.search(
            r"\d|\b(?:zero|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|doubles?|aces|ones|twos|threes|fours|fives|sixes|rolled (?:a |an )?one|snake eyes|first|score|points?|checkers?|my turn|your turn)\b",
            words,
        )
    topic, side, *values = fact
    text = " ".join(
        str(_NUMBERS.index(w)) if w in _NUMBERS else w for w in words.split()
    )
    if topic in ("points", "checkers"):
        unit = (
            r"(?:match )?points?"
            if topic == "points"
            else r"(?:remaining )?checkers?(?: left| remaining)?"
        )
        return bool(
            re.fullmatch(
                rf"i (?:have|ve got) {side} {unit} (?:and |while )?you (?:only )?(?:have|ve got) (?:only )?{values[0]}(?: {unit})?",
                text,
            )
        )
    actor = _subject(side).lower()
    if topic in ("first", "current"):
        if topic == "current" and text in (
            ("my turn", "it s my turn")
            if side == -1
            else ("your turn", "it s your turn")
        ):
            return True
        verb = "am" if side == -1 else "are"
        action = (
            r"(?:go|went|move|play|start) first|start"
            if topic == "first"
            else r"(?:go|move|play) next"
        )
        return bool(
            re.fullmatch(
                rf"{actor} (?:{verb} the {topic} player|(?:will )?(?:{action}))(?: in (?:the |a |this )?game(?: of backgammon)?)?",
                text,
            )
        )
    x, y = values
    if x == y and 1 <= x <= 6:
        plural = _NUMBERS[x] + ("es" if x == 6 else "s")
        if text == f"{actor} rolled 2 {plural}":
            return True
    action = r"rolled(?: the dice and got)?"
    return bool(
        re.fullmatch(
            rf"{actor} (?:{action}) (?:a )?{x} (?:and |and then )?(?:a )?{y}", text
        )
    )


def _now(side, dice):
    if not side:
        return " Game over. No current roll."
    return f" Current turn: {'BitNet (Black)' if side==-1 else 'Human (White)'}. Current dice: {dice[0]} and {dice[1]}."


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
        state = context if isinstance(context, dict) else None
        fact = _focus(message, board, state)
        if (
            state
            and not state["before"]
            and normal(message)
            in ("what does that mean", "what do you mean", "meaning")
            and recent
            and recent[-1][0] == "BitNet"
            and "first" in normal(recent[-1][1]).split()
        ):
            fact = ("current", state["side"])
        if state:
            facts = (
                turn_facts(state["before"], state["after"], state["match"])
                if state["before"]
                else "Opening roll." + match_score(state["match"])
            )
            facts += " Opening player: " + (
                "Black." if state["starter"] == -1 else "White."
            )
            facts += _now(state["side"], state["dice"])
        else:
            facts = context or f"Last turn: {last}."
        position = facts + " " + _remaining(board)
        # A short retort or a familiar opening is fine in a direct conversation.
        seen = {normal(line) for _, line in recent}
        seen.add(normal(message))
        prompts = (
            VOICE
            + dialogue(recent)
            + position
            + "\nNo names, labels or numbers. Reply to Human (White): "
            + message,
            (position + "\n" if state and state["before"] else "")
            + "You are my playful backgammon rival. Reply in one short line without numbers or names. I ask: "
            + message,
        )
        # Conversation about communication needs no board dump.
        if re.search(
            r"\b(?:can|do|will) you (?:speak|talk|chat|hear|reply)\b", normal(message)
        ):
            prompts = (
                "You are chatting by text with a backgammon opponent. Answer in one short line about communication. "
                + message,
                "Reply conversationally in one sentence without speaker labels. "
                + message,
            )
        if fact:
            prompts = (_fact_prompt(fact, i) for i in range(4))
        for prompt in prompts:
            raw = self.ask(prompt, 0, "chat")
            line = _spoken_line(raw)
            if line is None:
                if fact:
                    continue
                return ""
            words = normal(line)
            if (
                _grounded(line, prompt, fact, state["before"] if state else None)
                and (words not in seen or fact and words != normal(message))
                and not line.endswith(":")
                and not any(
                    part in words
                    for part in (
                        "roleplay as",
                        "reply to my message",
                        "bitnetassistant",
                    )
                )
                and (fact or len(set(words.split())) >= len(words.split()) * 0.6)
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
            + (
                _now(after["side"], after["dice"])
                if after.get("dice") and not after.get("winner")
                else ""
            )
            + " Tease Human (White) about this play without numbers or labels, or return PASS to stay silent."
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
                _grounded(line, prompt, previous=before)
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
    if normal(line) in ("", "silent", "silence", "pass", "stay silent", "no response"):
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

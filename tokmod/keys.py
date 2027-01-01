"""Key names ("Meta+Shift+F") to the key codes of Qt and back."""

from . import Error

Sequence = tuple[int, int, int, int]  # up to four chords pressed one after the other, padded with 0

MODIFIERS = {"Meta": 0x10000000, "Ctrl": 0x04000000, "Alt": 0x08000000, "Shift": 0x02000000}
MODIFIER_MASK = 0xFE000000
NAMED = {
    "Escape": 0x01000000,
    "Tab": 0x01000001,
    "Backspace": 0x01000003,
    "Return": 0x01000004,
    "Enter": 0x01000005,
    "Insert": 0x01000006,
    "Delete": 0x01000007,
    "Pause": 0x01000008,
    "Print": 0x01000009,
    "Home": 0x01000010,
    "End": 0x01000011,
    "Left": 0x01000012,
    "Up": 0x01000013,
    "Right": 0x01000014,
    "Down": 0x01000015,
    "PageUp": 0x01000016,
    "PageDown": 0x01000017,
    "Search": 0x01000092,
    "ScreenSaver": 0x010000BA,
    "Dead_Circumflex": 0x01001252,  # left of 1 on German keyboards
    "Meta": 0x01000022,  # the key pressed alone
    "Space": 0x20,
    "Plus": 0x2B,
} | {f"F{n}": 0x01000030 + n - 1 for n in range(1, 36)}
NAMES = {code: name for name, code in NAMED.items()}


def parse(text: str) -> Sequence:
    *modifiers, key = text.split("+")
    code = 0
    for name in modifiers:
        if name not in MODIFIERS:
            raise Error(f"Unknown modifier '{name}' in '{text}' (known: {', '.join(MODIFIERS)})")
        code |= MODIFIERS[name]
    if key in NAMED:
        code |= NAMED[key]
    elif len(key) == 1 and "!" <= key <= "~":
        code |= ord(key.upper())
    else:
        raise Error(f"Unknown key '{key}' in '{text}'")
    return (code, 0, 0, 0)


def _chord(code: int) -> str:
    key = code & ~MODIFIER_MASK
    if key in NAMES:
        name = NAMES[key]
    else:
        name = chr(key) if 0x20 < key < 0x01000000 else hex(key)
    return "+".join([n for n, bit in MODIFIERS.items() if code & bit] + [name])


def show(sequences: list[Sequence]) -> str:
    return " or ".join(", ".join(_chord(c) for c in s if c) for s in sequences) or "none"

"""Lining up the numbers in a block of "Label: value" rows.

Telegram shows messages in a proportional font, so plain spaces can't line the
numbers up. Each label is measured in Roboto (Telegram for Android's font) and
padded with a mix of normal and narrower Unicode spaces to the widest label.
"""
from __future__ import annotations

from functools import lru_cache

# Roboto Regular advance widths, in ems (from Android's own font file).
_WIDTHS = {
    ' ': 0.248, '!': 0.2578, '"': 0.3203, '#': 0.6157, '$': 0.562, '%': 0.7324, '&': 0.6221,
    "'": 0.1748, '(': 0.3423, ')': 0.3481, '*': 0.4307, '+': 0.5674, ',': 0.1968, '-': 0.2764,
    '.': 0.2637, '/': 0.4126, '0': 0.562, '1': 0.562, '2': 0.562, '3': 0.562, '4': 0.562,
    '5': 0.562, '6': 0.562, '7': 0.562, '8': 0.562, '9': 0.562, ':': 0.2422, ';': 0.2114,
    '<': 0.5083, '=': 0.5488, '>': 0.5229, '?': 0.4727, '@': 0.8979, 'A': 0.6523, 'B': 0.623,
    'C': 0.6509, 'D': 0.6562, 'E': 0.5684, 'F': 0.5527, 'G': 0.6812, 'H': 0.7134, 'I': 0.272,
    'J': 0.5518, 'K': 0.6274, 'L': 0.5386, 'M': 0.873, 'N': 0.7134, 'O': 0.688, 'P': 0.6309,
    'Q': 0.688, 'R': 0.6162, 'S': 0.5938, 'T': 0.5967, 'U': 0.6484, 'V': 0.6367, 'W': 0.8872,
    'X': 0.627, 'Y': 0.6006, 'Z': 0.5991, '[': 0.2651, '\\': 0.4106, ']': 0.2651, '^': 0.418,
    '_': 0.4512, '`': 0.3091, 'a': 0.5439, 'b': 0.5615, 'c': 0.5234, 'd': 0.564, 'e': 0.5303,
    'f': 0.3477, 'g': 0.5615, 'h': 0.5508, 'i': 0.2432, 'j': 0.2393, 'k': 0.5068, 'l': 0.2432,
    'm': 0.877, 'n': 0.5522, 'o': 0.5703, 'p': 0.5615, 'q': 0.5684, 'r': 0.3389, 's': 0.5161,
    't': 0.3271, 'u': 0.5513, 'v': 0.4844, 'w': 0.7515, 'x': 0.4961, 'y': 0.4731, 'z': 0.4961,
    '{': 0.3384, '|': 0.2441, '}': 0.3384, '~': 0.6802, '\u2002': 0.5098, '\u2003': 1.02,
    '\u2007': 0.562, '\u2008': 0.2734, '\u2009': 0.2041, '\u200a': 0.1021, '−': 0.5718,
}
_EMOJI = 1.172    # Telegram for Android draws its own emoji, about a line high and wide
_OTHER = 0.55     # anything else (a letter outside ASCII): Roboto's average width
_PADS = ("\u2007", "\u2002", " ", "\u2008", "\u2009", "\u200a")  # figure, en, normal, punctuation, thin, hair


def width(text: str) -> float:
    """How wide `text` is, in ems."""
    total = 0.0
    for c in text:
        if c in _WIDTHS:
            total += _WIDTHS[c]
        elif c == "\ufe0f" or c == "\u200d":  # emoji variation selector / joiner: no width
            continue
        elif ord(c) > 0x2000:
            total += _EMOJI
        else:
            total += _OTHER
    return total


@lru_cache(maxsize=512)
def padding(gap: float) -> str:
    """Spaces as close as possible to `gap` ems wide (never much wider)."""
    best = (gap, "")

    def search(left: float, spaces: str, i: int) -> None:
        nonlocal best
        # Closest to the gap (to a hundredth of an em, well under a pixel), then the fewest spaces.
        if (round(abs(left), 2), len(spaces)) < (round(abs(best[0]), 2), len(best[1])):
            best = (left, spaces)
        if i == len(_PADS) or left < -0.03 or len(spaces) > 12:
            return
        w = _WIDTHS[_PADS[i]]
        for k in range(int(max(left, 0) // w) + 2):
            search(left - k * w, spaces + _PADS[i] * k, i + 1)

    search(round(gap, 3), "", 0)
    return best[1]


def align(labels: list[str]) -> list[str]:
    """Each label ("Copies:") followed by the spaces that bring its value in line with the others'."""
    col = max(width(l) for l in labels) + _WIDTHS[" "]
    return [l + padding(round(col - width(l), 3)) for l in labels]


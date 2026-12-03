"""What the user told us about duplicate and category suggestions, and what the scan learns from it.

Every answer is recorded against the *signal* that produced the suggestion (spelling, meaning, neighbours, ...).
A "no" (or undoing a merge) also goes into the existing "not the same" list, so that exact pair never comes back.
Once a signal has at least MIN_ANSWERS answers its threshold moves a little: lots of "no" makes it pickier, lots of
"yes" makes it more willing - never by more than MAX_SHIFT, so a few clicks can't break detection.
"""
from __future__ import annotations

from . import db, dupes

KEY = "dupe_feedback"          # settings: {signal: {"accept": n, "reject": n}}
SIGNALS = ("spelling", "words", "containment", "abbreviation", "person", "neighbours", "meaning", "shared_word", "category")
ACTIONS = ("accept", "reject", "undo")
MIN_ANSWERS = 5
MAX_SHIFT = 0.1


def _load() -> dict:
    d = db.get_setting(KEY, {})
    return d if isinstance(d, dict) else {}


def record(kind: str, action: str, signal: str, names: list[str]) -> None:
    if action not in ACTIONS:
        raise ValueError("action must be accept, reject or undo")
    sig = signal if signal in SIGNALS else "other"
    side = "accept" if action == "accept" else "reject"
    d = _load()
    row = d.setdefault(sig, {"accept": 0, "reject": 0})
    row[side] = int(row.get(side, 0)) + 1
    db.set_setting(KEY, d)
    if side == "reject":
        dupes.dismiss(kind, names)


def threshold_offset(signal: str) -> float:
    row = _load().get(signal if signal in SIGNALS else "other") or {}
    a, r = int(row.get("accept", 0)), int(row.get("reject", 0))
    if a + r < MIN_ANSWERS:
        return 0.0
    rate = (a + 1) / (a + r + 2)
    return max(-MAX_SHIFT, min(MAX_SHIFT, (0.5 - rate) * 0.4))


def stats() -> dict:
    return _load()


def reset() -> None:
    db.set_setting(KEY, {})

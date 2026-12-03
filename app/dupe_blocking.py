"""Cheap building blocks for the duplicate scan: which pairs are worth scoring, which words are too common to
merge on, and how alike two names' surroundings are. Pure functions, no database access.

Blocking: instead of scoring every pair of names (O(n^2)), only pairs that share *something* are scored - a stemmed
word, a run of three letters (so "Bela"/"Bella" meet), or an initials key ("ML"/"machine learning"). Blocks that
are huge ("every name containing 'the'") carry no information and are skipped.
"""
from __future__ import annotations

import math
import re

from . import dupes, graph

MAX_BLOCK = 200
MIN_TRIGRAM_SHARE = 0.4     # a trigram-only pair must share this fraction of the shorter name's trigrams


def _alnum(name: str) -> str:
    return re.sub(r"[^\w]", "", name.lower())


def _trigrams(name: str) -> set[str]:
    flat = _alnum(name)
    return {flat[i:i + 3] for i in range(len(flat) - 2)}


def _keys(name: str) -> tuple[set[str], set[str]]:
    """(keys that can be skipped when their block is huge, keys that always pair up)."""
    soft: set[str] = set()
    hard: set[str] = {"=" + name.strip().lower()}
    for t in graph._tokset(name):
        if len(t) >= 2:
            soft.add("t:" + t)
    soft |= {"g:" + g for g in _trigrams(name)}
    words = [w for w in re.findall(r"[^\W_]+", name.lower()) if w not in graph._STOP_TOK] or re.findall(r"[^\W_]+", name.lower())
    if len(words) >= 2:
        hard.add("a:" + "".join(w[0] for w in words))
    elif len(words) == 1 and 2 <= len(words[0]) <= 6:
        hard.add("a:" + words[0])
    return soft, hard


def blocked_pairs(names: list[str], max_block: int = MAX_BLOCK) -> set[tuple[str, str]]:
    """Sorted (a, b) pairs of names that share a word, a trigram, an initials key or an exact lowercase form."""
    word_idx: dict[str, list[str]] = {}
    gram_idx: dict[str, list[str]] = {}
    hard_idx: dict[str, list[str]] = {}
    grams: dict[str, int] = {}
    for n in names:
        soft, hard = _keys(n)
        for k in soft:
            (gram_idx if k.startswith("g:") else word_idx).setdefault(k, []).append(n)
        for k in hard:
            hard_idx.setdefault(k, []).append(n)
        grams[n] = len(_trigrams(n))
    out: set[tuple[str, str]] = set()
    for idx, limit in ((word_idx, max_block), (hard_idx, 10 ** 9)):
        for members in idx.values():
            if len(members) < 2 or len(members) > limit:
                continue
            for i, a in enumerate(members):
                for b in members[i + 1:]:
                    if a != b:
                        out.add((a, b) if a < b else (b, a))
    shared: dict[tuple[str, str], int] = {}
    for members in gram_idx.values():
        if len(members) < 2 or len(members) > max_block:
            continue
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if a != b:
                    k = (a, b) if a < b else (b, a)
                    shared[k] = shared.get(k, 0) + 1
    for (a, b), c in shared.items():
        if c >= MIN_TRIGRAM_SHARE * min(grams[a], grams[b]):
            out.add((a, b))
    return out


def generic_words(usage: dict[str, set], total_dumps: int, pct: float = 0.90, min_dumps: int = 3,
                  min_share: float = 0.05) -> set[str]:
    """Words that turn up in too many dumps to count as evidence two names are the same ("recipe", "plan").

    A word is generic when it is at or above the `pct` percentile of word frequency AND in at least `min_dumps`
    dumps AND in at least `min_share` of all dumps (so a flat vault does not label its top words generic).
    Always includes the hand-written seed list `dupes._GENERIC`."""
    seed = set(dupes._GENERIC)
    if total_dumps < min_dumps:
        return seed
    df: dict[str, set] = {}
    for name, dumps in usage.items():
        for w in graph._tokset(name):
            df.setdefault(w, set()).update(dumps)
    if not df:
        return seed
    counts = sorted(len(v) for v in df.values())
    p = counts[min(len(counts) - 1, int(pct * len(counts)))]
    bar = max(min_dumps, p, math.ceil(min_share * total_dumps))
    return seed | {w for w, v in df.items() if len(v) >= bar}


def idf_weights(around: dict[str, set[str]]) -> dict[str, float]:
    """Weight of each neighbour name: rarer neighbours say more about what a name is about."""
    n = len(around)
    df: dict[str, int] = {}
    for s in around.values():
        for x in s:
            df[x] = df.get(x, 0) + 1
    return {x: math.log((1 + n) / (1 + c)) + 1.0 for x, c in df.items()}


def neighbour_similarity(ca: set[str], cb: set[str], idf: dict[str, float]) -> float:
    """IDF-weighted Jaccard of two names' neighbour sets, 0..1."""
    if not ca or not cb:
        return 0.0
    w = lambda s: sum(idf.get(x, 1.0) for x in s)
    union = w(ca | cb)
    return w(ca & cb) / union if union else 0.0

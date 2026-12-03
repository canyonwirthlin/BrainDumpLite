"""Approximate nearest-neighbour search over unit vectors, standard library only (no numpy).

Comparing every pair of names is O(n^2). Instead each vector is hashed with a few sparse random hyperplanes
("signs of a handful of random coordinate sums"); only names that land in the same bucket in at least one table are
compared. Similar vectors collide often, unrelated ones rarely, so thousands of names cost a fraction of a second
of pure-Python work. Everything is seeded, so results are repeatable.
"""
from __future__ import annotations

import random
import time
from array import array

SAMPLE_DIMS = 48      # coordinates each hyperplane looks at (sparse, so hashing stays cheap on 768-dim vectors)
MAX_BUCKET = 300      # a bucket this big says nothing about similarity; skip it (other tables still catch the pair)
BACKGROUND_PAIRS = 2000
MIN_NAMES_ADAPT = 300  # below this many names the cutoff stays at the fixed floor


try:                                   # C speed on Python 3.12+; the pure-Python sum is the fallback
    from math import sumprod as _sumprod
except ImportError:                    # pragma: no cover
    _sumprod = None


def dot(a: array, b: array) -> float:
    return _sumprod(a, b) if _sumprod else sum(x * y for x, y in zip(a, b))


def _planes(dim: int, bits: int, tables: int, rnd: random.Random):
    k = min(dim, SAMPLE_DIMS)
    return [[(rnd.sample(range(dim), k), [rnd.choice((-1.0, 1.0)) for _ in range(k)]) for _ in range(bits)]
            for _ in range(tables)]


def candidate_pairs(vecs: dict[str, array], bits: int = 8, tables: int = 8, seed: int = 7) -> set[tuple[str, str]]:
    names = [n for n in vecs]
    if len(names) < 2:
        return set()
    dim = len(vecs[names[0]])
    names = [n for n in names if len(vecs[n]) == dim]   # never mix vector sizes
    rnd = random.Random(seed)
    out: set[tuple[str, str]] = set()
    for table in _planes(dim, bits, tables, rnd):
        buckets: dict[int, list[str]] = {}
        for n in names:
            v = vecs[n]
            key = 0
            for idx, sign in table:
                key = (key << 1) | (1 if sum(v[i] * s for i, s in zip(idx, sign)) >= 0 else 0)
            buckets.setdefault(key, []).append(n)
        for members in buckets.values():
            if len(members) > MAX_BUCKET:
                continue
            for i, a in enumerate(members):
                for b in members[i + 1:]:
                    out.add((a, b) if a < b else (b, a))
    return out


def _background_cutoff(vecs: dict[str, array], pct: float, seed: int = 11) -> float:
    """The similarity that `pct` of random pairs stay under: how alike unrelated names look to this embedding model."""
    names = list(vecs)
    if pct <= 0 or len(names) < MIN_NAMES_ADAPT:    # small vaults: the "random" pairs are mostly the real duplicates
        return -1.0
    rnd = random.Random(seed)
    sims = []
    for _ in range(min(BACKGROUND_PAIRS, len(names) * (len(names) - 1) // 2)):
        a, b = rnd.sample(names, 2)
        if len(vecs[a]) == len(vecs[b]):
            sims.append(dot(vecs[a], vecs[b]))
    if not sims:
        return -1.0
    sims.sort()
    return sims[min(len(sims) - 1, int(pct * len(sims)))]


def similar_pairs(vecs: dict[str, array], floor: float = 0.80, pct: float = 0.999,
                  budget_s: float = 5.0) -> dict[tuple[str, str], float]:
    """{(a, b): cosine} for candidate pairs at or above max(floor, the pct-th percentile of random-pair similarity)."""
    if len(vecs) < 2:
        return {}
    t0 = time.monotonic()
    cut = max(floor, _background_cutoff(vecs, pct))
    out: dict[tuple[str, str], float] = {}
    for a, b in sorted(candidate_pairs(vecs)):
        if time.monotonic() - t0 >= budget_s:
            break
        s = dot(vecs[a], vecs[b])
        if s >= cut:
            out[(a, b)] = s
    return out

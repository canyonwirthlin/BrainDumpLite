import random
from array import array

from app import vecsearch


def _unit(v):
    n = sum(x * x for x in v) ** 0.5
    return array("f", [x / n for x in v])


def _clustered(n=300, clusters=24, dim=64, noise=0.15, seed=1):
    rnd = random.Random(seed)
    centres = [[rnd.gauss(0, 1) for _ in range(dim)] for _ in range(clusters)]
    return {f"n{i}": _unit([x + rnd.gauss(0, noise) for x in centres[i % clusters]]) for i in range(n)}


def _brute(vecs, floor):
    names = sorted(vecs)
    return {(a, b): vecsearch.dot(vecs[a], vecs[b]) for i, a in enumerate(names) for b in names[i + 1:]
            if vecsearch.dot(vecs[a], vecs[b]) >= floor}


def test_recall_vs_bruteforce():
    vecs = _clustered()
    truth = _brute(vecs, 0.9)
    found = vecsearch.similar_pairs(vecs, floor=0.8, pct=0.0)
    assert len(truth) > 500
    assert len(set(truth) & set(found)) / len(truth) >= 0.95


def test_no_false_similarity():
    vecs = _clustered(n=120)
    for (a, b), s in vecsearch.similar_pairs(vecs, floor=0.8, pct=0.0).items():
        assert abs(s - vecsearch.dot(vecs[a], vecs[b])) < 1e-6
        assert a < b


def test_empty_and_single():
    assert vecsearch.similar_pairs({}) == {}
    assert vecsearch.similar_pairs({"a": _unit([1.0, 2.0, 3.0])}) == {}


def test_budget_zero_returns_quickly():
    assert isinstance(vecsearch.similar_pairs(_clustered(n=60), budget_s=0), dict)


def test_deterministic():
    vecs = _clustered(n=100)
    assert vecsearch.similar_pairs(vecs, pct=0.0) == vecsearch.similar_pairs(vecs, pct=0.0)


def test_adaptive_cutoff_rises_when_everything_looks_alike():
    rnd = random.Random(3)
    common = [3.0] + [0.0] * 31
    vecs = {f"w{i}": _unit([c + rnd.gauss(0, 0.2) for c in common]) for i in range(400)}   # model with a high baseline similarity
    plain = vecsearch.similar_pairs(vecs, floor=0.8, pct=0.0)
    adaptive = vecsearch.similar_pairs(vecs, floor=0.8, pct=0.999)
    assert len(plain) > 0 and len(adaptive) < len(plain)


def test_small_vault_is_not_adapted():
    # with few names the "random pairs" are mostly the real duplicates, so the cutoff must stay at the floor
    vecs = _clustered(n=60, clusters=20)
    assert vecsearch.similar_pairs(vecs, floor=0.8, pct=0.999) == vecsearch.similar_pairs(vecs, floor=0.8, pct=0.0)


def test_dot_matches_the_plain_sum():
    rnd = random.Random(8)
    a, b = _unit([rnd.gauss(0, 1) for _ in range(768)]), _unit([rnd.gauss(0, 1) for _ in range(768)])
    assert abs(vecsearch.dot(a, b) - sum(x * y for x, y in zip(a, b))) < 1e-6

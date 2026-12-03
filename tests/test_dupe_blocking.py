import random

from app import dupe_blocking as blk
from app import dupes

HAND = ["exercise plan", "excercise plan", "gym routine", "routine gym", "internships", "internship applications",
        "machine learning", "ML", "Bella", "Bela", "workout", "work out", "smoking break", "smoking cessation",
        "cooking", "sleep", "morning routine", "evening routine", "book club", "bookclub", "Café au lait", "cafe au lait",
        "NLP", "natural language processing", "pizza", "sushi", "budget", "budgeting", "job search", "job searching"]


def _syllable_names(n, seed=5):
    rnd = random.Random(seed)
    syl = [c + v for c in "bdfgklmnprstvz" for v in "aeiou"]
    out = set()
    while len(out) < n:
        out.add(" ".join("".join(rnd.choice(syl) for _ in range(rnd.randint(2, 3))) for _ in range(rnd.randint(1, 3))))
    return sorted(out)


def test_blocking_keeps_every_scored_pair():
    names = HAND + _syllable_names(120)
    pairs = blk.blocked_pairs(names)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if dupes._score_pair("concept", a, b):
                assert tuple(sorted((a, b))) in pairs, (a, b)


def test_acronyms_are_blocked_together():
    assert ("ML", "machine learning") in blk.blocked_pairs(["ML", "machine learning", "pizza"]) or \
           ("machine learning", "ML") in blk.blocked_pairs(["ML", "machine learning", "pizza"])


def test_blocking_shrinks_pair_count():
    names = _syllable_names(2000)
    total = len(names) * (len(names) - 1) // 2
    assert len(blk.blocked_pairs(names)) < 0.1 * total


def test_unicode_and_emoji_names_do_not_crash():
    names = ["🍕", "!!!", "é", "x" * 300, "Café au lait", "cafe au lait"]
    pairs = blk.blocked_pairs(names)
    assert tuple(sorted(("Café au lait", "cafe au lait"))) in pairs


def test_generic_words_by_percentile():
    usage = {"pasta recipe": {f"d{i}" for i in range(50)}, "soup recipe": {f"d{i}" for i in range(10)},
             "zebra crossing": {"d50", "d51"}}
    for i in range(30):
        usage[f"topic{i} thing{i}"] = {f"d{i}"}
    g = blk.generic_words(usage, total_dumps=60)
    assert "recipe" in g
    assert "zebra" not in g


def test_tiny_vault_has_only_seed_generic_words():
    usage = {"pasta recipe": {"d1", "d2"}, "soup recipe": {"d1"}}
    assert blk.generic_words(usage, total_dumps=2) == set(dupes._GENERIC)


def test_neighbour_similarity_weights_rare_neighbours():
    idf = {"rare": 3.0, "work": 1.0, "x": 1.0, "y": 1.0}
    rare = blk.neighbour_similarity({"rare", "x"}, {"rare", "y"}, idf)
    common = blk.neighbour_similarity({"work", "x"}, {"work", "y"}, idf)
    assert rare > common > 0
    assert blk.neighbour_similarity(set(), {"a"}, idf) == 0.0


def test_idf_weights_rarer_is_heavier():
    w = blk.idf_weights({"a": {"marlon", "work"}, "b": {"work"}, "c": {"work"}, "d": {"work"}})
    assert w["marlon"] > w["work"]


def test_a_couple_of_shared_trigrams_between_long_names_is_not_a_candidate():
    # 2 of 7 trigrams in common ("ran", "ant") is coincidence, not a near-duplicate spelling
    pairs = blk.blocked_pairs(["quaranteen", "rantipole"])
    assert ("quaranteen", "rantipole") not in pairs


def test_short_names_that_share_most_trigrams_still_pair():
    pairs = blk.blocked_pairs(["Bella", "Bela", "Sushi"])
    assert ("Bela", "Bella") in pairs
    assert not any("Sushi" in p for p in pairs)

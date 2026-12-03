import json
import random
import zlib

import pytest

from app import ai, db, dupe_feedback, dupes
from app.main import create_app


def _dump(did, concepts=(), people=()):
    db.execute("INSERT INTO dumps (id, created_at, mode, raw_text, title, status, concepts, people) VALUES (?,?,?,?,?,'ready',?,?)",
               (did, db.now_iso(), "freeform", "text", "t " + did, json.dumps(list(concepts)), json.dumps(list(people))))


@pytest.fixture
def data(monkeypatch):
    create_app()
    monkeypatch.setattr(ai, "available", lambda: False)
    _dump("d1", concepts=["excercise plan", "internships"], people=["Bela", "Liz", "Sam", "Samuel"])   # Sam + Samuel together
    _dump("d2", concepts=["exercise plan", "internship applications"], people=["Bella", "Elizabeth", "Marlon"])
    _dump("d3", people=["Marlon Funaki"])
    yield
    for d in ("d1", "d2", "d3"):
        db.execute("DELETE FROM dumps WHERE id=?", (d,))
    db.execute("DELETE FROM settings WHERE key=?", (dupes.DISMISS_KEY,))


def _sets(r):
    return [{m["name"].lower() for m in g["members"]} for g in r["groups"]]


def test_pair_signals():
    s = dupes._score_pair
    assert s("person", "Liz", "Elizabeth")[1] == "nickname"
    assert s("person", "J. Smith", "John Smith")
    assert s("concept", "gym routine", "routine gym")
    assert s("concept", "ML", "machine learning")[1] == "abbreviation"
    assert s("person", "Sam", "Dan") is None
    assert s("concept", "cooking", "sleep") is None


def test_people_scan(data):
    found = _sets(dupes.scan("person"))
    assert {"bela", "bella"} in found
    assert {"liz", "elizabeth"} in found
    assert {"marlon", "marlon funaki"} in found


def test_names_in_the_same_dump_are_not_merged(data):
    # "Sam" and "Samuel" are both in d1: probably two people, so the scan leaves them alone
    assert not any({"sam", "samuel"} <= g for g in _sets(dupes.scan("person")))


def test_concept_scan_and_dismiss(data):
    r = dupes.scan("concept")
    assert {"excercise plan", "exercise plan"} in _sets(r) or {"exercise plan", "excercise plan"} in _sets(r)
    assert {"internships", "internship applications"} in _sets(r)
    dupes.dismiss("concept", ["internships", "internship applications"])
    assert {"internships", "internship applications"} not in _sets(dupes.scan("concept"))


def test_ai_review_filters_candidates(data, monkeypatch):
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "embed", lambda t: None)
    seen = {}

    def fake(system, user, **kw):
        pay = json.loads(user)
        seen["n"] = len(pay)
        return {"verdicts": [{"id": p["id"], "same": False, "reason": "different"} for p in pay]}

    monkeypatch.setattr(ai, "chat_json", fake)
    r = dupes.scan("concept")
    assert seen["n"] >= 1 and r["groups"] == [] and r["ai_reviewed"]


def test_without_ai_a_note_explains(data):
    assert any("No AI model" in n for n in dupes.scan("concept")["notes"])


# ── strengths (smart duplicates) ─────────────────────────────────────────────────────────────────

@pytest.fixture
def clean5(monkeypatch):
    create_app()
    monkeypatch.setattr(ai, "available", lambda: False)
    db.execute("DELETE FROM name_vectors")
    yield
    db.execute("DELETE FROM dumps WHERE id LIKE 's5%'")
    db.execute("DELETE FROM name_vectors")
    for k in (dupes.DISMISS_KEY, dupe_feedback.KEY):
        db.execute("DELETE FROM settings WHERE key=?", (k,))


def _surroundings_vault():
    for i in range(2):
        _dump(f"s5a{i}", ["sleep hygiene"], ["Ann", "Bob", "Cy"])
        _dump(f"s5b{i}", ["bedtime habits"], ["Ann", "Bob", "Cy", "Dee"])
    for i, w in enumerate(["quartz", "violin", "harbor", "lantern", "meadow", "glacier", "tundra", "saffron", "ember", "orchid"]):
        _dump(f"s5n{i}", [w], [f"Person{i}"])


def _tag_embedder(monkeypatch, calls):
    def emb(text):
        calls.append(text)
        if text in ("marmalade jam", "citrus preserves"):
            return [1.0] + [0.0] * 63
        r = random.Random(zlib.crc32(text.encode()))
        return [r.gauss(0, 1) for _ in range(64)]
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "embed", emb)
    monkeypatch.setattr(ai, "config", lambda: {"provider": "local", "embed_model": "t"})


def test_light_strength_makes_no_model_calls(data, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("a model was called at light strength")
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "embed", boom)
    monkeypatch.setattr(ai, "chat_json", boom)
    r = dupes.scan("concept", strength="light")
    assert r["strength"] == "light"
    assert {"internships", "internship applications"} in _sets(r)


def test_light_finds_same_surroundings_pair(clean5):
    _surroundings_vault()
    r = dupes.scan("concept", strength="light")
    hit = [g for g in r["groups"] if {m["name"] for m in g["members"]} == {"sleep hygiene", "bedtime habits"}]
    assert hit and hit[0]["signal"] == "neighbours"


def test_balanced_covers_more_than_160_names(clean5, monkeypatch):
    rnd = random.Random(2)
    syl = [c + v for c in "bdfgklmnprstvz" for v in "aeiou"]
    names = set()
    while len(names) < 398:
        names.add("".join(rnd.choice(syl) for _ in range(4)))
    names = sorted(names) + ["marmalade jam", "citrus preserves"]
    for i, n in enumerate(names):
        _dump(f"s5c{i}", [n])
    calls = []
    _tag_embedder(monkeypatch, calls)
    r = dupes.scan("concept", strength="balanced")
    assert len(calls) == 400
    assert {"marmalade jam", "citrus preserves"} in _sets(r)
    assert r["strength"] == "balanced"


def test_embedder_none_falls_back_to_light_with_note(data, monkeypatch):
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "embed", lambda t: None)
    monkeypatch.setattr(ai, "config", lambda: {"provider": "local", "embed_model": "t"})
    r = dupes.scan("concept", strength="balanced")
    assert r["strength"] == "light"
    assert any("embeddings" in n for n in r["notes"])


def test_rejected_signal_raises_bar(clean5):
    _surroundings_vault()
    assert any(g["signal"] == "neighbours" for g in dupes.scan("concept", strength="light")["groups"])
    for i in range(20):
        dupe_feedback.record("concept", "reject", "neighbours", [f"x{i}", f"y{i}"])
    assert not any(g["signal"] == "neighbours" for g in dupes.scan("concept", strength="light")["groups"])


def test_empty_vault_returns_empty_groups(clean5):
    db.execute("DELETE FROM dumps")
    for kind in ("concept", "person"):
        for s in ("light", "balanced", "thorough"):
            r = dupes.scan(kind, strength=s)
            assert r["groups"] == [] and r["checked"] == 0


def test_every_group_has_signal(data):
    groups = dupes.scan("person")["groups"] + dupes.scan("concept")["groups"]
    assert groups and all(g["signal"] in dupe_feedback.SIGNALS + ("other",) for g in groups)


def test_unknown_strength_is_rejected(data):
    with pytest.raises(ValueError):
        dupes.scan("concept", strength="turbo")


def test_current_strength_defaults_to_light(clean5):
    assert dupes.current_strength() == "light"
    db.set_setting(dupes.STRENGTH_KEY, "balanced")
    assert dupes.current_strength() == "balanced"
    db.execute("DELETE FROM settings WHERE key=?", (dupes.STRENGTH_KEY,))


def test_dismiss_endpoint_records_feedback(clean5):
    from fastapi.testclient import TestClient
    c = TestClient(create_app())
    r = c.post("/api/merge/dismiss", json={"kind": "concept", "names": ["a", "b"], "signal": "meaning"})
    assert r.status_code == 200 and r.json()["dismissed"] == 1
    assert dupe_feedback.stats()["meaning"]["reject"] == 1


def test_undoing_a_merge_counts_as_not_the_same(clean5):
    from fastapi.testclient import TestClient
    c = TestClient(create_app())
    _dump("s5p1", concepts=["Pizza"])
    _dump("s5p2", concepts=["Pizzas"])
    m = c.post("/api/merge/undoable", json={"kind": "concept", "sources": ["Pizza", "Pizzas"], "target": "Pizza"}).json()
    assert c.post(f"/api/merge/undo/{m['undo_id']}").status_code == 200
    assert dupe_feedback.stats()["other"]["reject"] == 1
    assert f"concept:{dupes._pair_key('Pizza', 'pizzas')}" in dupes._dismissed()


def test_a_cluster_of_topics_is_not_called_duplicates(clean5):
    # three topics that always sit with the same people are related topics, not one thing said three ways
    for i in range(2):
        for name in ("roadmap", "pricing", "launch plan"):
            _dump(f"s5t{name[:2]}{i}", [name], ["Ann", "Bob", "Cy"])
    for i, w in enumerate(["quartz", "violin", "harbor", "lantern", "meadow", "glacier"]):
        _dump(f"s5n{i}", [w], [f"Person{i}"])
    r = dupes.scan("concept", strength="light")
    assert not any(g["signal"] == "neighbours" for g in r["groups"])


def test_an_unambiguous_pair_is_still_found(clean5):
    _surroundings_vault()
    r = dupes.scan("concept", strength="light")
    assert any(g["signal"] == "neighbours" and len(g["members"]) == 2 for g in r["groups"])


def test_ratio_floor_shortcut_agrees_with_the_full_comparison():
    rnd = random.Random(4)
    syl = [c + v for c in "bdfklmnprst" for v in "aeiou"]
    words = ["".join(rnd.choice(syl) for _ in range(rnd.randint(1, 4))) for _ in range(120)]
    words += [w[:-1] + "x" for w in words[:20]] + [w + "s" for w in words[:20]]      # near-misses and plurals
    for floor in (0.8, 0.85, 0.86):
        for a in words[:60]:
            for b in words:
                full = dupes._ratio(a, b)
                got = dupes._ratio(a, b, floor)
                assert (got >= floor) == (full >= floor)
                if full >= floor:
                    assert got == full


def test_odd_names_never_crash_the_scan_or_categories(clean5):
    from app import categories
    odd = ["🍕", "!!!", "é", "x" * 300, "Café au lait", "cafe au lait", "  ", "a", "AI", "artificial intelligence"]
    for i, n in enumerate(odd):
        _dump(f"s5o{i}", [n], ["Zoë", "🙂"])
    for s in ("light", "balanced", "thorough"):
        for kind in ("concept", "person"):
            assert "groups" in dupes.scan(kind, strength=s)
    assert isinstance(categories.suggest("light"), list)

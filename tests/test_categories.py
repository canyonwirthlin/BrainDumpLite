import json

import pytest

from app import ai, categories, db, dupe_feedback, dupes, graph, search
from app.main import create_app


def _dump(did, concepts=(), private=0, deleted=None):
    db.execute("INSERT INTO dumps (id, created_at, mode, raw_text, title, status, concepts, people, is_private, deleted_at) "
               "VALUES (?,?,?,?,?,'ready',?,?,?,?)",
               (did, db.now_iso(), "freeform", "text", "t " + did, json.dumps(list(concepts)), "[]", private, deleted))


def _concepts_json():
    return {r["id"]: r["concepts"] for r in db.query("SELECT id, concepts FROM dumps WHERE id LIKE 'cg%'")}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    create_app()
    monkeypatch.setattr(ai, "available", lambda: False)
    yield
    db.execute("DELETE FROM dumps WHERE id LIKE 'cg%'")
    db.execute("DELETE FROM name_vectors")
    for k in (categories.KEY, categories.REJECTED_KEY, dupes.DISMISS_KEY, dupe_feedback.KEY, graph.ALIAS_KEY):
        db.execute("DELETE FROM settings WHERE key=?", (k,))


def _recipes(n=5):
    names = ["pasta recipe", "pizza recipe", "soup recipe", "salad recipe", "stew recipe"][:n]
    for i, name in enumerate(names):
        _dump(f"cg{i}", [name])
    return names


def test_light_suggests_shared_head_word():
    names = _recipes(3)
    s = categories.suggest("light")
    assert len(s) == 1
    assert s[0]["name"] == "Recipe" and set(s[0]["members"]) == set(names) and s[0]["signal"] == "category"


def test_accept_keeps_members_and_dumps_unchanged():
    names = _recipes(3)
    before = _concepts_json()
    categories.accept("Meals", names)
    assert _concepts_json() == before
    cats = categories.list_categories()
    assert cats[0]["name"] == "Meals" and {m["name"] for m in cats[0]["members"]} == set(names)
    assert all(m["count"] == 1 for m in cats[0]["members"])


def test_rollup_count_excludes_private_and_trashed():
    _dump("cg1", ["pizza"])
    _dump("cg2", ["pizza", "sushi"])        # one dump with both counts once
    _dump("cg3", ["sushi"], private=1)
    _dump("cg4", ["pizza"], deleted=db.now_iso())
    categories.accept("Foods", ["pizza", "sushi"])
    assert categories.list_categories()[0]["count"] == 2


def test_remove_member_not_suggested_again():
    names = _recipes(5)
    categories.accept("Meals", names)
    categories.remove_member("Meals", "soup recipe")
    categories.delete("Meals")
    s = categories.suggest("light")
    assert s and "soup recipe" not in s[0]["members"] and len(s[0]["members"]) >= 3


def test_expand_is_case_insensitive_and_plain_name_unchanged():
    _dump("cg1", ["pizza"])
    _dump("cg2", ["sushi"])
    categories.accept("Foods", ["pizza", "sushi"])
    assert categories.expand("foods") == ["foods", "pizza", "sushi"]
    assert categories.expand("pizza") == ["pizza"]


def test_prune_drops_missing_concepts_and_follows_aliases():
    _dump("cg1", ["Pizza"])
    categories.accept("Foods", ["Pizza", "ghost"])
    assert categories.prune() == 1
    categories.accept("Dinner", ["Pizza", "pizzas"])          # "pizzas" is later merged into "Pizza"
    db.set_setting(graph.ALIAS_KEY, {"concept": {"pizzas": "Pizza"}})
    assert categories.prune() == 0
    dinner = [c for c in categories.list_categories() if c["name"] == "Dinner"][0]
    assert [m["name"] for m in dinner["members"]] == ["Pizza"]


def test_member_moves_between_categories():
    _dump("cg1", ["pizza"])
    _dump("cg2", ["sushi"])
    categories.accept("Foods", ["pizza", "sushi"])
    categories.accept("Dinner", ["pizza"])
    by = {c["name"]: [m["name"] for m in c["members"]] for c in categories.list_categories()}
    assert by == {"Foods": ["sushi"], "Dinner": ["pizza"]}


def test_balanced_clusters_with_stub_embedder(monkeypatch):
    for i, n in enumerate(["pizza", "sushi", "ramen", "bicycle"]):
        _dump(f"cg{i}", [n])
    vec = {"pizza": [1.0, 0.9, 0.0, 0.0], "sushi": [0.9, 1.0, 0.1, 0.0], "ramen": [1.0, 1.0, 0.0, 0.1], "bicycle": [0.0, 0.0, 1.0, 1.0]}
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "embed", lambda t: vec[t])
    monkeypatch.setattr(ai, "config", lambda: {"provider": "local", "embed_model": "t"})
    s = categories.suggest("balanced")
    assert len(s) == 1 and set(s[0]["members"]) == {"pizza", "sushi", "ramen"} and s[0]["name"] in s[0]["members"]


def test_for_concept_on_category_returns_member_dumps():
    _dump("cg1", ["pizza"])
    _dump("cg2", ["sushi"])
    _dump("cg3", ["bicycle"])
    categories.accept("Foods", ["pizza", "sushi"])
    assert {d["id"] for d in graph.for_concept("Foods")} == {"cg1", "cg2"}
    assert {d["id"] for d in graph.for_concept("pizza")} == {"cg1"}


def test_search_finds_category_and_its_members_dumps():
    _dump("cg1", ["pizza"])
    _dump("cg2", ["sushi"])
    categories.accept("Foods", ["pizza", "sushi"])
    r = search.search("foods")
    assert any(e["type"] == "concept" and e["name"] == "Foods" for e in r["entities"])
    assert {"cg1", "cg2"} <= {x["id"] for x in r["results"]}


def test_empty_vault_suggests_nothing():
    db.execute("DELETE FROM dumps")
    assert categories.suggest("light") == [] and categories.suggest("balanced") == [] and categories.list_categories() == []


def test_thorough_ai_names_and_vets_the_group(monkeypatch):
    for i, n in enumerate(["pizza", "sushi", "ramen", "bicycle", "tacos"]):
        _dump(f"cg{i}", [n])
    vec = {"pizza": [1.0, 0.9, 0.0, 0.0], "sushi": [0.9, 1.0, 0.1, 0.0], "ramen": [1.0, 1.0, 0.0, 0.1],
           "tacos": [1.0, 0.8, 0.1, 0.0], "bicycle": [0.0, 0.0, 1.0, 1.0]}
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "embed", lambda t: vec[t.split(". ")[0]])
    monkeypatch.setattr(ai, "config", lambda: {"provider": "local", "embed_model": "t"})
    monkeypatch.setattr(ai, "chat_json", lambda system, user, **kw: {"groups": [{"id": 0, "name": "Foods", "members": ["pizza", "sushi", "ramen", "not-in-group"]}]})
    s = categories.suggest("thorough")
    assert len(s) == 1 and s[0]["name"] == "Foods" and set(s[0]["members"]) == {"pizza", "sushi", "ramen"}


def test_accepted_feedback_and_rejection_recorded():
    _dump("cg1", ["pizza"])
    _dump("cg2", ["sushi"])
    categories.accept("Foods", ["pizza", "sushi"])
    assert dupe_feedback.stats()["category"]["accept"] == 1
    categories.remove_member("Foods", "sushi")
    assert dupe_feedback.stats()["category"]["reject"] == 1


def test_rejected_whole_suggestion_does_not_come_back():
    names = _recipes(3)
    s = categories.suggest("light")
    assert s
    dupe_feedback.record("concept", "reject", "category", s[0]["members"])
    assert categories.suggest("light") == []
    assert set(names) == set(s[0]["members"])

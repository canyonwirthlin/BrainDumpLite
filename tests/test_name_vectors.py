import json

import pytest

from app import ai, db, name_vectors
from app.main import create_app


def _dump(did, concepts=(), summary="", private=0, deleted=None):
    db.execute("INSERT INTO dumps (id, created_at, mode, raw_text, title, summary, status, concepts, people, is_private, deleted_at) "
               "VALUES (?,?,?,?,?,?,'ready',?,?,?,?)",
               (did, db.now_iso(), "freeform", "text", "t " + did, summary, json.dumps(list(concepts)), "[]", private, deleted))


@pytest.fixture
def env(monkeypatch):
    create_app()
    calls = []

    def fake_embed(text):
        calls.append(text)
        # deterministic, non-unit vector so normalisation is observable
        return [float(len(text) % 7 + 1), float(sum(map(ord, text)) % 5 + 1), 3.0]

    state = {"embed_model": "m1"}
    monkeypatch.setattr(ai, "embed", fake_embed)
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "config", lambda: {"provider": "local", "embed_model": state["embed_model"]})
    db.execute("DELETE FROM name_vectors")
    yield calls, state
    db.execute("DELETE FROM name_vectors")
    db.execute("DELETE FROM dumps WHERE id LIKE 'nv%'")


def test_fill_caches_and_get_returns_normalised_vectors(env):
    calls, _ = env
    r = name_vectors.fill("concept", ["pizza", "sushi"], "name", 5)
    assert r["done"] == 2 and r["left"] == 0
    got = name_vectors.get("concept", ["pizza", "sushi"], "name")
    assert set(got) == {"pizza", "sushi"}
    for v in got.values():
        assert abs(sum(x * x for x in v) - 1) < 1e-4
    n = len(calls)
    name_vectors.fill("concept", ["pizza", "sushi"], "name", 5)
    assert len(calls) == n


def test_model_change_invalidates(env):
    _, state = env
    name_vectors.fill("concept", ["pizza", "sushi"], "name", 5)
    state["embed_model"] = "m2"
    assert set(name_vectors.missing("concept", ["pizza", "sushi"], "name")) == {"pizza", "sushi"}
    assert name_vectors.purge_other_models() == 2


def test_embedder_none_stops_early(env, monkeypatch):
    calls = []
    monkeypatch.setattr(ai, "embed", lambda t: calls.append(t) or None)
    r = name_vectors.fill("concept", ["a1", "b2", "c3", "d4", "e5"], "name", 5)
    assert r["error"] and r["done"] == 0
    assert len(calls) <= 3


def test_context_mode_reembeds_when_snippet_changes(env):
    _dump("nv1", concepts=["pizza"], summary="Pizza night with friends.")
    before = name_vectors.ctx_hash("concept", "pizza", "context")
    name_vectors.fill("concept", ["pizza"], "context", 5)
    assert name_vectors.missing("concept", ["pizza"], "context") == []
    _dump("nv2", concepts=["pizza"], summary="Tried a new pizza place downtown.")
    after = name_vectors.ctx_hash("concept", "pizza", "context")
    assert after != before
    assert name_vectors.missing("concept", ["pizza"], "context") == ["pizza"]


def test_private_and_trashed_dumps_excluded_from_snippets(env):
    _dump("nv1", concepts=["pizza"], summary="visible pizza")
    _dump("nv2", concepts=["pizza"], summary="secret pizza", private=1)
    _dump("nv3", concepts=["pizza"], summary="trashed pizza", deleted=db.now_iso())
    assert name_vectors.snippets("concept", "pizza") == ["visible pizza"]


def test_name_mode_hash_is_empty(env):
    assert name_vectors.ctx_hash("concept", "pizza", "name") == ""


def test_budget_respected(env):
    r = name_vectors.fill("concept", ["a1", "b2", "c3"], "name", 0)
    assert r["done"] == 0 and r["left"] == 3

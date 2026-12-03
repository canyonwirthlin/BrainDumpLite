import json
import time

import pytest
from fastapi.testclient import TestClient

from app import ai, categories, dataio, db, dupe_background as bg, dupe_feedback, dupes
from app.main import create_app


def _dump(did, concepts=(), people=(), status="ready"):
    db.execute("INSERT INTO dumps (id, created_at, mode, raw_text, title, status, concepts, people) VALUES (?,?,?,?,?,?,?,?)",
               (did, db.now_iso(), "freeform", "text", "t " + did, status, json.dumps(list(concepts)), json.dumps(list(people))))


@pytest.fixture
def env(monkeypatch):
    create_app()
    monkeypatch.setattr(ai, "available", lambda: False)
    yield TestClient(create_app())
    db.execute("DELETE FROM dumps WHERE id LIKE 'bg%'")
    db.execute("DELETE FROM name_vectors")
    for k in (dupes.STRENGTH_KEY, bg.BG_KEY, bg.CACHE_KEY, dupes.DISMISS_KEY, dupe_feedback.KEY, categories.KEY, categories.REJECTED_KEY):
        db.execute("DELETE FROM settings WHERE key=?", (k,))


def _vault():
    _dump("bg1", ["internships", "gym routine"])
    _dump("bg2", ["internship applications", "routine gym"])


def _slow_embedder(monkeypatch, delay=0.05):
    def emb(text):
        time.sleep(delay)
        return [float(sum(map(ord, text)) % 13 + 1), 2.0, 3.0]
    monkeypatch.setattr(ai, "available", lambda: True)
    monkeypatch.setattr(ai, "embed", emb)
    monkeypatch.setattr(ai, "config", lambda: {"provider": "local", "embed_model": "t"})
    monkeypatch.setattr(ai, "chat_json", lambda system, user, **kw: {"verdicts": [], "groups": []})


def _wait(pred, timeout=10.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(0.05)
    return False


def test_settings_roundtrip_and_validation(env):
    assert env.get("/api/dupes/settings").json()["strength"] == "light"
    r = env.put("/api/dupes/settings", json={"strength": "balanced", "background": True})
    assert r.status_code == 200 and r.json()["strength"] == "balanced" and r.json()["background"] is True
    assert env.put("/api/dupes/settings", json={"strength": "turbo"}).status_code == 400
    assert env.get("/api/dupes/settings").json()["strength"] == "balanced"


def test_tick_does_nothing_when_background_off(env):
    _vault()
    assert bg.tick()["ran"] is False
    assert bg.cached("concept") == {}


def test_tick_skips_when_busy(env):
    _vault()
    _dump("bg3", ["x"], status="processing")
    db.set_setting(bg.BG_KEY, True)
    assert bg.is_busy() is True
    assert bg.tick() == {"ran": False, "why": "busy"}


def test_tick_caches_groups_when_on_then_stays_quiet(env):
    _vault()
    db.set_setting(bg.BG_KEY, True)
    assert bg.tick()["ran"] is True
    groups = bg.cached("concept")["groups"]
    assert any({m["name"] for m in g["members"]} == {"internships", "internship applications"} for g in groups)
    assert bg.tick() == {"ran": False, "why": "fresh"}
    assert env.get("/api/dupes/cached?kind=concept").json()["groups"]


def test_tick_with_nothing_to_do_on_an_empty_vault(env):
    db.execute("DELETE FROM dumps")
    db.set_setting(bg.BG_KEY, True)
    assert bg.tick(force=True)["ran"] is True
    assert bg.cached("concept")["groups"] == []


def test_deep_scan_runs_and_reports_result(env, monkeypatch):
    _vault()
    _slow_embedder(monkeypatch, delay=0)
    assert env.post("/api/dupes/deep-scan", json={"kind": "concept"}).json()["started"] is True
    assert _wait(lambda: not env.get("/api/dupes/deep-scan/status").json()["running"])
    st = env.get("/api/dupes/deep-scan/status").json()
    assert st["error"] == "" and st["result"] is not None and "groups" in st["result"]


def test_deep_scan_cancel_stops_early(env, monkeypatch):
    for i in range(60):
        _dump(f"bg{i}", [f"topic number {i}"])
    _slow_embedder(monkeypatch, delay=0.05)
    assert env.post("/api/dupes/deep-scan", json={"kind": "concept"}).json()["started"] is True
    env.post("/api/dupes/deep-scan/cancel")
    assert _wait(lambda: not env.get("/api/dupes/deep-scan/status").json()["running"])
    st = env.get("/api/dupes/deep-scan/status").json()
    assert st["phase"] == "cancelled" and st["result"] is None


def test_deep_scan_when_already_running_refuses(env, monkeypatch):
    for i in range(40):
        _dump(f"bg{i}", [f"topic number {i}"])
    _slow_embedder(monkeypatch, delay=0.05)
    assert env.post("/api/dupes/deep-scan", json={"kind": "concept"}).json()["started"] is True
    assert env.post("/api/dupes/deep-scan", json={"kind": "concept"}).json()["started"] is False
    env.post("/api/dupes/deep-scan/cancel")
    assert _wait(lambda: not env.get("/api/dupes/deep-scan/status").json()["running"])


def test_category_endpoints_flow(env):
    for i, n in enumerate(["pasta recipe", "pizza recipe", "soup recipe"]):
        _dump(f"bg{i}", [n])
    s = env.get("/api/categories/suggestions?strength=light").json()
    assert s and s[0]["name"] == "Recipe"
    assert env.post("/api/categories", json={"name": "Meals", "members": s[0]["members"]}).status_code == 200
    cats = env.get("/api/categories").json()
    assert cats[0]["name"] == "Meals" and cats[0]["count"] == 3
    assert env.post("/api/categories/Meals/members/remove", json={"member": "soup recipe"}).status_code == 200
    assert len(env.get("/api/categories").json()[0]["members"]) == 2
    assert env.delete("/api/categories/Meals").status_code == 200
    assert env.get("/api/categories").json() == []
    assert env.post("/api/categories", json={"name": "", "members": ["a"]}).status_code == 400


def test_feedback_endpoint_records_and_reset_clears(env):
    r = env.post("/api/dupes/feedback", json={"kind": "concept", "action": "reject", "signal": "meaning", "names": ["a", "b"]})
    assert r.status_code == 200 and dupe_feedback.stats()["meaning"]["reject"] == 1
    assert env.post("/api/dupes/feedback", json={"kind": "concept", "action": "nope", "signal": "meaning", "names": ["a", "b"]}).status_code == 400
    assert env.post("/api/dupes/feedback/reset").status_code == 200
    assert dupe_feedback.stats() == {}


def test_vectors_status_endpoint(env):
    _vault()
    r = env.get("/api/dupes/vectors/status").json()
    assert {"available", "model", "cached", "total", "missing"} <= set(r)


def test_suggestion_cache_excluded_from_data_export(env):
    db.set_setting(bg.CACHE_KEY, {"concept": {"groups": [1]}})
    assert bg.CACHE_KEY not in json.dumps(dataio.export_data())

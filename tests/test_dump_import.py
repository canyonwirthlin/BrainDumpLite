import json

import pytest
from fastapi.testclient import TestClient

from app import ai, db, dump_import, pipeline
from app.main import create_app


@pytest.fixture
def client(monkeypatch):
    app = create_app()
    db.execute("DELETE FROM dumps WHERE provider='import'")

    def boom(*a, **k):
        raise AssertionError("the AI/pipeline must not run for imported dumps")
    monkeypatch.setattr(ai, "chat", boom)
    monkeypatch.setattr(ai, "chat_json", boom)
    monkeypatch.setattr(ai, "embed", boom)
    monkeypatch.setattr(pipeline, "run_pipeline", boom)
    yield TestClient(app)
    db.execute("DELETE FROM dumps WHERE provider='import'")


def post(c, text, path="/api/import/dumps"):
    return c.post(path, json={"text": text})


def test_object_shape_full(client):
    payload = {"bdl_import": 1, "dumps": [{
        "title": "T1", "raw_transcript": "uno dos tres", "refined_transcript": "Uno, dos, tres.", "summary": "- s",
        "created_at": "2026-03-14T09:30:00Z", "tags": ["a", "b"], "people": ["Sam"], "mood": "calm", "source": "x",
        "items": ["Buy milk", {"text": "Call Bob", "due": "2026-04-01", "priority": 4, "type": "task", "est_minutes": 5, "tags": ["pc"], "done": True}]}]}
    r = post(client, json.dumps(payload)).json()
    assert r["created"] == 1 and r["items"] == 2 and r["failed"] == 0
    d = db.query_one("SELECT * FROM dumps WHERE id=?", (r["ids"][0],))
    assert d["status"] == "ready" and d["raw_text"] == "uno dos tres" and d["clean_text"] == "Uno, dos, tres."
    assert d["deleted_at"] is None and d["is_private"] == 0 and d["created_at"].startswith("2026-03-14T09:30")
    assert json.loads(d["concepts"]) == ["a", "b"] and json.loads(d["tone"])["label"] == "calm"
    items = db.query("SELECT * FROM items WHERE dump_id=? ORDER BY content", (d["id"],))
    assert [i["content"] for i in items] == ["Buy milk", "Call Bob"]
    bob = items[1]
    assert bob["done"] == 1 and bob["due_date"] == "2026-04-01" and bob["priority"] == 4
    assert db.query_one("SELECT 1 FROM dumps_fts WHERE id=?", (d["id"],))


def test_bare_array_single_object_jsonl(client):
    assert post(client, json.dumps([{"text": "bare one"}])).json()["created"] == 1
    assert post(client, json.dumps({"body": "single object body"})).json()["created"] == 1
    r = post(client, '{"original":"line one"}\n\n{"transcript":"line two"}\n').json()
    assert r["created"] == 2


def test_fenced_json_is_accepted(client):
    assert post(client, '```json\n{"text":"fenced dump"}\n```').json()["created"] == 1


def test_aliases_and_minimal(client):
    r = post(client, json.dumps([{"refined": "only refined"}, {"cleaned": "x cleaned"}, {"raw_transcript": "only raw words here"}])).json()
    assert r["created"] == 3
    d = db.query_one("SELECT * FROM dumps WHERE raw_text='only refined'")
    assert d["clean_text"] == "only refined" and d["title"] == "only refined"   # raw falls back to refined; title from first line
    d = db.query_one("SELECT * FROM dumps WHERE raw_text='only raw words here'")
    assert d["clean_text"] == "only raw words here"


def test_missing_text_is_an_error_not_a_crash(client):
    r = post(client, json.dumps([{"title": "no text"}, {"text": "fine one"}, 5])).json()
    assert r["created"] == 1 and r["failed"] == 2 and len(r["errors"]) == 2


def test_unknown_fields_and_bad_values_warn(client):
    r = post(client, json.dumps([{"text": "warn me", "weird": 1, "mood": "ecstatic", "created_at": "nope",
                                  "items": [{"text": "a", "colour": "red", "type": "zzz", "due": "tomorrow"}, {"nope": 1}]}]), "/api/import/dumps/preview").json()
    msgs = " ".join(w["message"] for w in r["warnings"])
    for frag in ("weird", "mood", "created_at", "colour", "zzz", "due date", "no text"):
        assert frag in msgs
    assert r["failed"] == 0 and r["valid"] == 1


def test_epoch_dates(client):
    r = post(client, json.dumps([{"text": "epoch s", "created_at": 1700000000}, {"text": "epoch ms", "created_at": 1700000000000}])).json()
    got = [db.query_one("SELECT created_at FROM dumps WHERE id=?", (i,))["created_at"] for i in r["ids"]]
    assert all(g.startswith("2023-11-14") for g in got)


def test_bad_json_empty_and_wrong_shape(client):
    assert post(client, "{not json").status_code == 400
    assert post(client, "   ").status_code == 400
    assert post(client, "[]").status_code == 400
    assert post(client, "42").status_code == 400
    assert post(client, "{}").json()["failed"] == 1   # an empty object is one dump with no text


def test_size_and_count_caps(client, monkeypatch):
    monkeypatch.setattr(dump_import, "MAX_BYTES", 200)
    assert post(client, json.dumps([{"text": "x" * 500}])).status_code == 400
    monkeypatch.setattr(dump_import, "MAX_BYTES", 10**7)
    monkeypatch.setattr(dump_import, "MAX_DUMPS", 2)
    assert post(client, json.dumps([{"text": "a1"}, {"text": "b2"}, {"text": "c3"}])).status_code == 400


def test_dedupe_by_text_id_and_within_file(client):
    body = json.dumps([{"text": "same thing"}, {"text": "  Same   THING "}, {"text": "other", "id": "imp-fixed-1"}])
    r = post(client, body).json()
    assert r["created"] == 2 and r["skipped"] == 1
    r2 = post(client, body).json()
    assert r2["created"] == 0 and r2["skipped"] == 3
    r3 = post(client, json.dumps([{"text": "different text", "id": "imp-fixed-1"}])).json()
    assert r3["skipped"] == 1
    # a trashed dump still counts as present (importing must not resurrect or duplicate it)
    db.execute("UPDATE dumps SET deleted_at=? WHERE id='imp-fixed-1'", (db.now_iso(),))
    assert post(client, json.dumps([{"text": "other"}])).json()["skipped"] == 1


def test_preview_writes_nothing(client):
    n = db.query_one("SELECT COUNT(*) c FROM dumps")["c"]
    r = post(client, json.dumps([{"text": "preview only dump"}]), "/api/import/dumps/preview").json()
    assert r["valid"] == 1 and r["created"] == 0
    assert db.query_one("SELECT COUNT(*) c FROM dumps")["c"] == n


def test_private_flag_and_exclusion(client):
    r = post(client, json.dumps([{"text": "secret stuff zebra", "private": True}, {"text": "public stuff zebra"}])).json()
    priv = db.query_one("SELECT * FROM dumps WHERE raw_text='secret stuff zebra'")
    pub = db.query_one("SELECT * FROM dumps WHERE raw_text='public stuff zebra'")
    assert priv["is_private"] == 1 and pub["is_private"] == 0 and priv["deleted_at"] is None
    ids = {x["id"] for x in db.query(f"SELECT id FROM dumps WHERE deleted_at IS NULL AND {db.PRIVATE_SQL}")}
    assert pub["id"] in ids and priv["id"] not in ids


def test_prompt_endpoint_and_examples_import_cleanly(client):
    b = client.get("/api/import/dumps/prompt").json()
    assert "ONLY the JSON" in b["prompt"] and "raw_transcript" in b["prompt"] and b["schema"]["definitions"]["dump"]
    for ex in (b["example"], b["example_minimal"]):
        r = post(client, json.dumps(ex), "/api/import/dumps/preview").json()
        assert r["valid"] == 1 and not r["errors"] and not any("ignored" in w["message"] for w in r["warnings"])

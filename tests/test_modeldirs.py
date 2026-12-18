import pytest
from fastapi.testclient import TestClient

from app import db, engine, modeldirs
from app.main import create_app


@pytest.fixture()
def client():
    c = TestClient(create_app())
    db.execute("DELETE FROM settings WHERE key IN ('extra_model_dirs', 'builtin_model')")
    modeldirs._cache["key"] = None
    yield c
    db.execute("DELETE FROM settings WHERE key IN ('extra_model_dirs', 'builtin_model')")
    modeldirs._cache["key"] = None


def _f(p, size=8):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"G" * size)
    return p


@pytest.fixture()
def lms(tmp_path):
    root = tmp_path / "models"
    _f(root / "lmstudio-community" / "Qwen3-8B-GGUF" / "Qwen3-8B-Q4_K_M.gguf", 100)
    _f(root / "lmstudio-community" / "Qwen3-8B-GGUF" / "mmproj-F16.gguf")
    _f(root / "lmstudio-community" / "Qwen3-8B-GGUF" / "partial.gguf.part")
    _f(root / "nomic-ai" / "nomic-embed-text-v1.5-GGUF" / "nomic-embed-text-v1.5.Q8_0.gguf")
    for i in (1, 2, 3):
        _f(root / "big" / f"Big-70B-0000{i}-of-00003.gguf", 10)
    _f(root / "a" / "b" / "c" / "d" / "e" / "too-deep.gguf")
    (root / "notes.txt").write_text("x")
    return root


def test_scan_nested_shards_and_skips(lms):
    s = modeldirs.scan_dir(lms)
    assert s["status"] == "ok"
    by = {m["label"]: m for m in s["models"]}
    assert set(by) == {"Qwen3-8B-Q4_K_M", "nomic-embed-text-v1.5.Q8_0", "Big-70B"}
    assert by["Big-70B"]["file"].endswith("00001-of-00003.gguf") and by["Big-70B"]["shards"] == 3 and by["Big-70B"]["size"] == 30
    assert by["nomic-embed-text-v1.5.Q8_0"]["embedding_only"] and not by["Qwen3-8B-Q4_K_M"]["embedding_only"]
    assert by["Qwen3-8B-Q4_K_M"]["subfolder"] == "lmstudio-community/Qwen3-8B-GGUF"
    assert all(m["id"].startswith("ext:") for m in s["models"])


def test_ids_are_stable_and_unique(lms):
    a = {m["label"]: m["id"] for m in modeldirs.scan_dir(lms)["models"]}
    b = {m["label"]: m["id"] for m in modeldirs.scan_dir(lms)["models"]}
    assert a == b and len(set(a.values())) == 3


def test_missing_and_file_paths_do_not_crash(tmp_path):
    assert modeldirs.scan_dir(tmp_path / "nope")["status"] == "missing"
    f = _f(tmp_path / "x.gguf")
    assert modeldirs.scan_dir(f)["status"] == "not_a_folder"


def test_endpoints_add_list_remove(client, lms, tmp_path):
    r = client.post("/api/modeldirs/validate", json={"path": str(lms)}).json()
    assert r["ok"] and r["count"] == 3
    assert client.post("/api/modeldirs", json={"path": str(lms)}).status_code == 200
    assert client.post("/api/modeldirs", json={"path": str(lms)}).status_code == 400  # duplicate
    d = client.get("/api/modeldirs").json()["dirs"]
    assert d == [{"path": str(lms), "status": "ok", "count": 3, "truncated": False}]
    assert len(client.get("/api/modeldirs/models").json()["models"]) == 3
    st = client.get("/api/engine/status").json()
    assert len(st["external_models"]) == 3
    assert client.post("/api/modeldirs/remove", json={"path": str(lms)}).status_code == 200
    assert client.post("/api/modeldirs/remove", json={"path": str(lms)}).status_code == 404
    assert client.get("/api/modeldirs/models").json()["models"] == []


def test_folder_vanishing_reports_missing(client, tmp_path):
    d = tmp_path / "gone"
    d.mkdir()
    client.post("/api/modeldirs", json={"path": str(d)})
    d.rmdir()
    assert client.get("/api/modeldirs").json()["dirs"][0]["status"] == "missing"


@pytest.mark.parametrize("bad", ["", "   ", "relative/dir", "..", "C:/x/../y" if False else "/a/../b", "a\x00b", 123, None])
def test_odd_paths_rejected(client, bad):
    assert client.post("/api/modeldirs", json={"path": bad}).status_code in (400, 422)
    assert client.get("/api/modeldirs").json()["dirs"] == []


def test_nonexistent_dir_cannot_be_added(client, tmp_path):
    assert client.post("/api/modeldirs", json={"path": str(tmp_path / "nope")}).status_code == 400
    f = _f(tmp_path / "file.gguf")
    assert client.post("/api/modeldirs", json={"path": str(f)}).status_code == 400


def test_engine_resolves_external_model_in_place(client, lms):
    client.post("/api/modeldirs", json={"path": str(lms)})
    m = next(m for m in modeldirs.list_models() if m["label"] == "Qwen3-8B-Q4_K_M")
    meta = engine._model_by_id(m["id"])
    assert meta and engine.model_path(meta) == lms / "lmstudio-community" / "Qwen3-8B-GGUF" / "Qwen3-8B-Q4_K_M.gguf"
    assert engine._file_ok(meta)
    assert engine._model_by_id("ext:doesnotexist") is None


def test_external_files_are_never_deleted_and_embedding_cannot_be_chat(client, lms):
    client.post("/api/modeldirs", json={"path": str(lms)})
    by = {m["label"]: m for m in modeldirs.list_models()}
    ok, msg = engine.delete_model(by["Qwen3-8B-Q4_K_M"]["id"])
    assert not ok and (lms / "lmstudio-community" / "Qwen3-8B-GGUF" / "Qwen3-8B-Q4_K_M.gguf").exists()
    ok, msg = engine.start_setup(by["nomic-embed-text-v1.5.Q8_0"]["id"])
    assert not ok and "embedding" in msg or not engine.SUPPORTED


def test_file_count_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(modeldirs, "MAX_FILES", 3)
    for i in range(6):
        _f(tmp_path / f"m{i}.gguf")
    s = modeldirs.scan_dir(tmp_path)
    assert len(s["models"]) == 3 and s["truncated"]

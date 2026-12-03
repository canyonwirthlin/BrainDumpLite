"""Duplicate detection that runs by itself, plus the one-shot "Deep scan".

Background detection (Settings -> "Background detection", off by default) is a low-priority thread that wakes
about once a minute. Each wake it does at most a small unit of work and then sleeps again:
  1. at Balanced/Thorough, embed a few more concept names (the cache in `name_vectors` fills a little at a time,
     so a slow PC just takes longer and never freezes);
  2. once the vault has changed (or a day has passed), run the same scan the user would, at the strength they picked,
     and keep the groups in the setting `dupe_suggestion_cache` (the word "cache" keeps it out of data exports).
It never works while a capture is still being processed.

The Deep scan is the same pipeline at Thorough, run once on demand in a thread, with progress and cancel.
"""
from __future__ import annotations

import threading
import time

from . import ai, categories, db, dupes, graph, name_vectors

BG_KEY = "dupe_background"
CACHE_KEY = "dupe_suggestion_cache"
TICK_S = 60.0           # idle wait between wakes
BUSY_TICK_S = 10.0      # wait after a wake that was still filling vectors
BATCH_S = 3.0           # seconds of embedding per wake
STALE_S = 86400

_stop = threading.Event()
_thread: threading.Thread | None = None
_lock = threading.Lock()
_cancel = threading.Event()
_job: dict = {"running": False, "phase": "", "done": 0, "total": 0, "result": None, "error": ""}


# ── settings ─────────────────────────────────────────────────────────────────────────────────────

def background_on() -> bool:
    return db.get_setting(BG_KEY, False) is True


def get_settings() -> dict:
    return {"strength": dupes.current_strength(), "background": background_on(), "available": ai.available(),
            "vectors": vectors_status()}


def set_settings(strength: str | None = None, background: bool | None = None) -> dict:
    if strength is not None:
        if strength not in dupes.STRENGTHS:
            raise ValueError("strength must be light, balanced or thorough")
        db.set_setting(dupes.STRENGTH_KEY, strength)
    if background is not None:
        db.set_setting(BG_KEY, bool(background))
    return get_settings()


def _mode(strength: str) -> str:
    return "context" if strength == "thorough" else "name"


def vectors_status() -> dict:
    names = [e["name"] for e in graph.concepts()]
    s = name_vectors.status()
    s["total"] = len(names)
    s["missing"] = len(name_vectors.missing("concept", names, _mode(dupes.current_strength()))) if s["available"] else 0
    return s


# ── background scheduler ─────────────────────────────────────────────────────────────────────────

def is_busy() -> bool:
    return db.query_one("SELECT 1 FROM dumps WHERE deleted_at IS NULL AND status IN ('pending','processing') LIMIT 1") is not None


def _signature() -> str:
    r = db.query_one(f"SELECT COUNT(*) AS n, COALESCE(MAX(created_at),'') AS last FROM dumps "
                     f"WHERE status='ready' AND deleted_at IS NULL AND {db.PRIVATE_SQL}")
    return f"{r['n']}:{r['last']}"


def cached(kind: str) -> dict:
    c = db.get_setting(CACHE_KEY, {})
    part = c.get(kind) if isinstance(c, dict) else None
    if not isinstance(part, dict):
        return {}
    out = dict(part)
    out["at"], out["strength"] = c.get("at"), c.get("strength")
    if kind == "concept":
        out["categories"] = c.get("categories", [])
    return out


def tick(force: bool = False) -> dict:
    """One unit of background work. Returns what happened (for tests and the status line)."""
    if not force and not background_on():
        return {"ran": False, "why": "off"}
    if is_busy():
        return {"ran": False, "why": "busy"}
    strength = dupes.current_strength()
    if strength != "light" and ai.available():
        names = [e["name"] for e in graph.concepts()]
        r = name_vectors.fill("concept", names, _mode(strength), BATCH_S)
        if r["left"] and not r["error"]:
            return {"ran": True, "phase": "vectors", "left": r["left"]}
    sig = _signature()
    old = db.get_setting(CACHE_KEY, {})
    old = old if isinstance(old, dict) else {}
    if not force and old.get("sig") == sig and old.get("strength") == strength and time.time() - old.get("ts", 0) < STALE_S:
        return {"ran": False, "why": "fresh"}
    out: dict = {"sig": sig, "ts": time.time(), "at": db.now_iso(), "strength": strength}
    for kind in ("concept", "person"):
        res = dupes.scan(kind, use_ai=strength != "light", strength=strength)
        out[kind] = {"groups": res["groups"], "notes": res["notes"], "checked": res["checked"]}
    out["categories"] = categories.suggest(strength, budget_s=BATCH_S)
    db.set_setting(CACHE_KEY, out)
    return {"ran": True, "phase": "scan"}


def _loop() -> None:
    _stop.wait(30)    # let startup finish
    while not _stop.is_set():
        wait = TICK_S
        try:
            r = tick()
            if r.get("phase") == "vectors":
                wait = BUSY_TICK_S
        except Exception as e:     # a background helper must never take the app down
            print(f"[dupes] background check skipped: {e}", flush=True)
        _stop.wait(wait)


def start_scheduler() -> None:
    """Called once from create_app(); idempotent."""
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True, name="dupe-background")
    _thread.start()


def stop_scheduler() -> None:
    _stop.set()


# ── Deep scan ────────────────────────────────────────────────────────────────────────────────────

def deep_scan_status() -> dict:
    with _lock:
        return dict(_job)


def start_deep_scan(kind: str) -> tuple[bool, str]:
    if kind not in ("person", "concept"):
        raise ValueError("kind must be person or concept")
    with _lock:
        if _job["running"]:
            return False, "A deep scan is already running"
        _cancel.clear()
        _job.update(running=True, phase="starting", done=0, total=0, result=None, error="")
    threading.Thread(target=_run_deep, args=(kind,), daemon=True, name="dupe-deep-scan").start()
    return True, "started"


def cancel_deep_scan() -> None:
    _cancel.set()


def _set(**kw) -> None:
    with _lock:
        _job.update(kw)


def _run_deep(kind: str) -> None:
    try:
        if kind == "concept" and ai.available():
            names = [e["name"] for e in graph.concepts()]
            _set(phase="embedding", total=len(names))
            while not _cancel.is_set():
                left = len(name_vectors.missing("concept", names, "context"))
                _set(done=len(names) - left)
                if not left:
                    break
                r = name_vectors.fill("concept", names, "context", 0.5)
                if r["error"]:
                    break
            if _cancel.is_set():
                _set(phase="cancelled")
                return
        _set(phase="comparing")
        res = dupes.scan(kind, strength="thorough")
        if kind == "concept":
            res["categories"] = categories.suggest("thorough")
        if _cancel.is_set():
            _set(phase="cancelled")
            return
        _set(phase="done", result=res)
    except Exception as e:
        _set(phase="failed", error=str(e)[:200])
    finally:
        _set(running=False)

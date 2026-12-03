"""Cached meaning vectors for concept and person names (smart duplicate detection).

One L2-normalised float32 vector per name, stored in `name_vectors` so a scan only embeds names it has not seen
(or whose context changed). Vectors from different embedding models, or of different sizes, are never mixed: rows
are keyed by model, and `get` only returns rows for the model that is configured right now.

Two modes:
  "name"     the bare name ("pizza"). Cheap; used by Balanced.
  "context"  the name plus up to 3 short snippets from the dumps that mention it. Resolves ambiguous names
             ("will", "home"); used by Thorough. `ctx_hash` changes when the snippets do, so only those names are
             re-embedded. Private and trashed dumps never contribute.
"""
from __future__ import annotations

import hashlib
import re
import time
from array import array

from . import ai, db, graph

_COLUMN = {"person": "people", "concept": "concepts"}
_MAX_FAILS = 3


def model_key() -> str:
    c = ai.config()
    return f"{c.get('provider', '')}:{c.get('embed_model', '')}"


def _pack(vec: list[float]) -> tuple[bytes, int]:
    norm = sum(x * x for x in vec) ** 0.5 or 1.0
    return array("f", [x / norm for x in vec]).tobytes(), len(vec)


def _unpack(blob: bytes) -> array:
    a = array("f")
    a.frombytes(blob)
    return a


def snippets(kind: str, name: str, limit: int = 3, chars: int = 300) -> list[str]:
    """Short texts from visible dumps that mention `name` (summary first, else the sentence that contains it)."""
    col = _COLUMN[kind]
    want = name.strip().lower()
    out: list[str] = []
    rows = db.query(f"SELECT summary, clean_text, raw_text, {col} FROM dumps "
                    f"WHERE status='ready' AND deleted_at IS NULL AND {db.PRIVATE_SQL} AND {col} IS NOT NULL ORDER BY created_at DESC, id")
    for r in rows:
        if want not in {n.lower() for n in graph._names(r[col])}:
            continue
        text = (r["summary"] or "").strip()
        if not text:
            body = r["clean_text"] or r["raw_text"] or ""
            hit = next((s for s in re.split(r"(?<=[.!?])\s+|\n+", body) if want in s.lower()), "")
            text = hit.strip()
        if text:
            out.append(text[:chars])
        if len(out) >= limit:
            break
    return out


def ctx_hash(kind: str, name: str, mode: str) -> str:
    if mode != "context":
        return ""
    return hashlib.sha1("\n".join(snippets(kind, name)).encode("utf-8")).hexdigest()[:16]


def _text(kind: str, name: str, mode: str) -> str:
    if mode == "context":
        sn = snippets(kind, name)
        if sn:
            return name + ". " + " ".join(sn)
    return name


def get(kind: str, names: list[str], mode: str) -> dict[str, array]:
    """Fresh cached vectors (current model, current context) keyed by the name as given."""
    model = model_key()
    rows = {r["key"]: r for r in db.query("SELECT key, ctx_hash, vec FROM name_vectors WHERE kind=? AND model=?", (kind, model))}
    out: dict[str, array] = {}
    for n in names:
        r = rows.get(n.lower())
        if r is not None and r["ctx_hash"] == ctx_hash(kind, n, mode):
            out[n] = _unpack(r["vec"])
    return out


def missing(kind: str, names: list[str], mode: str) -> list[str]:
    have = get(kind, names, mode)
    return [n for n in names if n not in have]


def fill(kind: str, names: list[str], mode: str, budget_s: float) -> dict:
    """Embed the names that are missing, until the time budget runs out. Safe to call again to resume."""
    todo = missing(kind, names, mode)
    model = model_key()
    t0 = time.monotonic()
    done = fails = 0
    error = ""
    for n in todo:
        if time.monotonic() - t0 >= budget_s:
            break
        try:
            vec = ai.embed(_text(kind, n, mode))
        except Exception as e:
            vec, error = None, str(e)[:200]
        if not vec:
            fails += 1
            if done == 0 and fails >= _MAX_FAILS:
                error = error or "This AI provider can't create embeddings."
                break
            continue
        blob, dim = _pack(vec)
        db.execute("INSERT INTO name_vectors(kind, key, model, ctx_hash, dim, vec, updated_at) VALUES(?,?,?,?,?,?,?) "
                   "ON CONFLICT(kind, key, model) DO UPDATE SET ctx_hash=excluded.ctx_hash, dim=excluded.dim, "
                   "vec=excluded.vec, updated_at=excluded.updated_at",
                   (kind, n.lower(), model, ctx_hash(kind, n, mode), dim, blob, db.now_iso()))
        done += 1
    return {"done": done, "left": len(todo) - done, "error": error}


def purge_other_models() -> int:
    """Drop vectors made by any embedding model other than the current one."""
    model = model_key()
    n = db.query_one("SELECT COUNT(*) AS n FROM name_vectors WHERE model<>?", (model,))["n"]
    if n:
        db.execute("DELETE FROM name_vectors WHERE model<>?", (model,))
    return n


def status() -> dict:
    model = model_key()
    cached = db.query_one("SELECT COUNT(*) AS n FROM name_vectors WHERE model=?", (model,))["n"]
    return {"available": ai.available(), "model": model, "cached": cached}

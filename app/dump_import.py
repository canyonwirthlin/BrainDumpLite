"""Import dumps that were processed OUTSIDE the app (by any AI, or by hand).

Not the lossless vault export (app/dataio.py): this is a small, forgiving JSON shape meant to be written by an AI
following SYSTEM_PROMPT. Nothing is strictly required per field; a dump needs only some text. Imported dumps are stored
as already processed (status 'ready'), so the AI pipeline is never run and no model is called.

Accepted input: {"bdl_import":1,"dumps":[...]}, a bare array, a single dump object, or JSONL (one dump per line).
The prompt, the example and the JSON Schema live here so the UI, the endpoints and the tests share one copy.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from . import db, item_types

MAX_BYTES = 25 * 1024 * 1024
MAX_DUMPS = 5000
VERSION = 1

RAW_KEYS = ("raw_transcript", "transcript", "text", "original", "raw", "raw_text")
REFINED_KEYS = ("refined_transcript", "refined", "cleaned", "summary_text", "body", "clean_text")
KNOWN_KEYS = set(RAW_KEYS + REFINED_KEYS) | {
    "id", "title", "summary", "created_at", "date", "tags", "concepts", "topics", "people", "mood", "tone",
    "items", "tasks", "source", "private", "is_private", "mode"}
TONES = ["calm", "hopeful", "excited", "neutral", "reflective", "anxious", "frustrated", "overwhelmed", "low"]
ITEM_KEYS = {"text", "title", "content", "due", "due_date", "priority", "type", "kind", "est_minutes", "tags", "done", "detail", "note"}
EST_BUCKETS = [5, 15, 30, 60, 120, 240]


class ImportError_(ValueError):
    """The whole payload is unusable (bad JSON, empty, too big)."""


# ── Parsing ──────────────────────────────────────────────────────────────────

def parse_payload(text: str) -> list:
    """Text -> list of raw dump objects. Raises ImportError_ when nothing usable is in it."""
    if not isinstance(text, str):
        raise ImportError_("No data was sent")
    if len(text.encode("utf-8", "ignore")) > MAX_BYTES:
        raise ImportError_(f"That is more than {MAX_BYTES // 1048576} MB. Split it into smaller files.")
    text = text.lstrip("﻿").strip()
    if not text:
        raise ImportError_("It is empty. Paste some JSON or choose a file.")
    text = _strip_fence(text)
    try:
        data = json.loads(text)
    except ValueError:
        data = _jsonl(text)
        if data is None:
            raise ImportError_("That is not valid JSON (or JSONL). Check for a missing comma or quote, or text before or after the JSON.")
    if isinstance(data, dict):
        for k in ("dumps", "entries", "items_list"):
            if isinstance(data.get(k), list):
                data = data[k]
                break
        else:
            data = [data]
    if not isinstance(data, list):
        raise ImportError_("Expected an object, a list of objects, or one object per line.")
    if not data:
        raise ImportError_("The file has no dumps in it.")
    if len(data) > MAX_DUMPS:
        raise ImportError_(f"That has {len(data)} dumps; the limit is {MAX_DUMPS} at a time. Split the file.")
    return data


def _strip_fence(t: str) -> str:
    """AIs often wrap JSON in a ```json fence despite being told not to."""
    m = re.match(r"^```[a-zA-Z]*\s*\n(.*?)\n```\s*$", t, re.S)
    return m.group(1).strip() if m else t


def _jsonl(text: str):
    out = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            out.append(json.loads(ln))
        except ValueError:
            return None
    return out or None


def _pick(d: dict, keys) -> str:
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _str_list(v, limit: int, cap: int = 60) -> list[str]:
    if isinstance(v, str):
        v = [x for x in re.split(r"[,\n]", v)]
    out, seen = [], set()
    for x in v if isinstance(v, list) else []:
        s = str(x).strip().lstrip("#")[:cap]
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s)
    return out[:limit]


def _date(v) -> tuple[str | None, bool]:
    """-> (iso utc, understood). Epoch seconds or ms, or ISO 8601 / YYYY-MM-DD."""
    if v in (None, ""):
        return None, True
    try:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            n = float(v) / 1000 if v > 1e11 else float(v)
            return datetime.fromtimestamp(n, tz=timezone.utc).isoformat(), True
        s = str(v).strip()
        if re.fullmatch(r"\d{9,13}(\.\d+)?", s):
            return _date(float(s))
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.astimezone()   # no zone given: the user's own local time
        return dt.astimezone(timezone.utc).isoformat(), True
    except (ValueError, OverflowError, OSError):
        return None, False


def _item(raw, warn: list) -> dict | None:
    if isinstance(raw, str):
        raw = {"text": raw}
    if not isinstance(raw, dict):
        warn.append("an item was not text or an object and was skipped")
        return None
    content = _pick(raw, ("text", "title", "content"))
    if not content:
        warn.append("an item had no text and was skipped")
        return None
    for k in raw:
        if k not in ITEM_KEYS:
            warn.append(f"item field '{k}' was ignored")
    kinds = item_types.enum()
    kind = str(raw.get("type") or raw.get("kind") or "task").strip().lower()
    if kind not in kinds:
        if raw.get("type") or raw.get("kind"):
            warn.append(f"item type '{kind}' is not one of your item types; saved as {'task' if 'task' in kinds else 'note'}")
        kind = "task" if "task" in kinds else "note"
    due = raw.get("due") or raw.get("due_date")
    due = str(due)[:10] if isinstance(due, str) and re.match(r"\d{4}-\d{2}-\d{2}", due) else None
    if raw.get("due") and not due:
        warn.append("an item's due date was not YYYY-MM-DD and was ignored")
    p = raw.get("priority")
    if isinstance(p, str):
        p = {"low": 1, "medium": 3, "normal": 3, "high": 4, "urgent": 5}.get(p.lower(), p)
    prio = int(p) if isinstance(p, (int, float)) and not isinstance(p, bool) and 1 <= p <= 5 else None
    est = raw.get("est_minutes")
    est = int(est) if isinstance(est, (int, float)) and not isinstance(est, bool) and est > 0 else None
    done = raw.get("done") is True
    return {"kind": kind, "content": content[:500], "detail": (_pick(raw, ("detail", "note")) or None), "priority": prio,
            "due_date": due, "est_minutes": est, "tags": _str_list(raw.get("tags"), 8, 30), "done": done}


def normalize(d) -> tuple[dict | None, list[str], str | None]:
    """One raw entry -> (clean dump | None, warnings, error). Never raises."""
    if not isinstance(d, dict):
        return None, [], "Not an object"
    warn: list[str] = []
    raw = _pick(d, RAW_KEYS)
    refined = _pick(d, REFINED_KEYS)
    if not raw and not refined:
        return None, [], "Needs some text: raw_transcript or refined_transcript"
    for k in d:
        if k not in KNOWN_KEYS:
            warn.append(f"field '{k}' was ignored")
    shown = refined or raw
    title = (_pick(d, ("title",)) or "").strip()
    if not title:
        first = next((ln.strip() for ln in shown.splitlines() if ln.strip()), "")
        title = " ".join(first.split()[:8])[:80] or "Untitled dump"
        warn.append("no title; made one from the first line")
    created, ok = _date(d.get("created_at", d.get("date")))
    if not ok:
        warn.append("created_at was not understood; used now")
    created = created or db.now_iso()
    summary = _pick(d, ("summary",)) or None
    mood = d.get("mood", d.get("tone"))
    tone = None
    label = (mood.get("label") if isinstance(mood, dict) else mood)
    if isinstance(label, str) and label.strip().lower() in TONES:
        tone = {"label": label.strip().lower(), "valence": 0, "energy": 1}
        if isinstance(mood, dict):
            for key, lo, hi in (("valence", -2, 2), ("energy", 0, 2)):
                v = mood.get(key)
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    tone[key] = max(lo, min(hi, int(v)))
    elif mood:
        warn.append(f"mood must be one of: {', '.join(TONES)}; ignored")
    items = []
    for it in d.get("items", d.get("tasks")) or []:
        x = _item(it, warn)
        if x:
            items.append(x)
    if "items" in d and not isinstance(d["items"], list):
        warn.append("items must be a list; ignored")
    concepts = _str_list(d.get("tags"), 12) + _str_list(d.get("topics"), 12) + _str_list(d.get("concepts"), 12)
    seen, uniq = set(), []
    for c in concepts:
        if c.lower() not in seen:
            seen.add(c.lower())
            uniq.append(c)
    did = d.get("id")
    did = did.strip()[:64] if isinstance(did, str) and re.fullmatch(r"[\w.\-]{1,64}", did.strip() or " ") else None
    return {"id": did, "raw": raw or refined, "clean": refined or None, "title": title[:80], "summary": summary,
            "created_at": created, "concepts": uniq[:20], "people": _str_list(d.get("people"), 12), "tone": tone,
            "items": items, "private": 1 if (d.get("private") is True or d.get("is_private") is True) else 0,
            "source": (str(d["source"]).strip()[:40] if d.get("source") else None)}, warn, None


def _hash(n: dict) -> str:
    return hashlib.sha1(re.sub(r"\s+", " ", n["raw"]).strip().lower().encode("utf-8", "ignore")).hexdigest()


def _exists(n: dict) -> str | None:
    if n["id"] and db.query_one("SELECT 1 FROM dumps WHERE id=?", (n["id"],)):
        return "same id already in the vault"
    if db.query_one("SELECT 1 FROM dumps WHERE raw_text=?", (n["raw"],)):
        return "same text already in the vault"
    return None


# ── Preview / commit ─────────────────────────────────────────────────────────

def _run(text: str, commit: bool) -> dict:
    entries = parse_payload(text)
    res = {"total": len(entries), "valid": 0, "created": 0, "skipped": 0, "failed": 0, "items": 0,
           "warnings": [], "errors": [], "skipped_detail": [], "ids": []}
    seen: set[str] = set()
    for i, d in enumerate(entries, 1):
        n, warn, err = normalize(d)
        label = f"Dump {i}"
        for w in warn:
            res["warnings"].append({"dump": i, "message": f"{label}: {w}"})
        if err:
            res["failed"] += 1
            res["errors"].append({"dump": i, "message": f"{label}: {err}"})
            continue
        h = _hash(n)
        why = "repeated inside this file" if h in seen else _exists(n)
        seen.add(h)
        if why:
            res["skipped"] += 1
            res["skipped_detail"].append({"dump": i, "message": f"{label}: skipped, {why}"})
            continue
        res["valid"] += 1
        res["items"] += len(n["items"])
        if commit:
            try:
                res["ids"].append(_store(n))
                res["created"] += 1
            except Exception as e:   # one bad dump never aborts the batch
                res["failed"] += 1
                res["errors"].append({"dump": i, "message": f"{label}: could not be saved ({str(e)[:120]})"})
    return res


def preview(text: str) -> dict:
    return _run(text, commit=False)


def commit(text: str) -> dict:
    return _run(text, commit=True)


def _store(n: dict) -> str:
    did = n["id"] or db.new_id()
    captured = datetime.fromisoformat(n["created_at"]).astimezone().isoformat(timespec="seconds")
    shown = n["clean"] or n["raw"]
    summary = n["summary"] or ("• " + shown[:220].replace("\n", " "))
    db.execute(
        "INSERT INTO dumps (id, created_at, mode, raw_text, clean_text, title, summary, status, stage, people, concepts, tone, "
        "provider, captured_local, is_private, deleted_at) VALUES (?,?,?,?,?,?,?, 'ready', NULL, ?,?,?, 'import', ?, ?, NULL)",
        (did, n["created_at"], "freeform", n["raw"], shown, n["title"], summary, json.dumps(n["people"]),
         json.dumps(n["concepts"]), json.dumps(n["tone"]) if n["tone"] else None, captured, n["private"]))
    db.execute("INSERT INTO dumps_fts (id, body) VALUES (?,?)", (did, f"{n['title']}\n{summary}\n{shown}"))
    for it in n["items"]:
        iid = db.new_id()
        db.execute(
            "INSERT INTO items (id, dump_id, kind, content, detail, priority, due_date, status, done, created_at, est_minutes, tags) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (iid, did, it["kind"], it["content"], it["detail"], it["priority"], it["due_date"],
             "approved" if it["done"] else "suggested", 1 if it["done"] else 0, n["created_at"], it["est_minutes"],
             json.dumps(it["tags"]) if it["tags"] else None))
        db.execute("INSERT INTO items_fts (item_id, dump_id, body) VALUES (?,?,?)", (iid, did, f"{it['content']} {it['detail'] or ''}"))
    return did


# ── Prompt, example, schema (one copy for UI, endpoint and tests) ────────────

SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "BrainDump Lite pre-processed import",
    "description": "An object with a dumps list, a bare list of dumps, or one dump. Each dump needs raw_transcript or refined_transcript.",
    "type": "object",
    "properties": {
        "bdl_import": {"const": 1},
        "dumps": {"type": "array", "items": {"$ref": "#/definitions/dump"}},
    },
    "definitions": {"dump": {
        "type": "object",
        "anyOf": [{"required": ["raw_transcript"]}, {"required": ["refined_transcript"]}],
        "properties": {
            "raw_transcript": {"type": "string", "description": "The user's original words, untouched"},
            "refined_transcript": {"type": "string", "description": "Cleaned-up text (no filler words); shown in the app"},
            "title": {"type": "string"}, "summary": {"type": "string"},
            "created_at": {"type": ["string", "number"], "description": "ISO 8601 or epoch"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "people": {"type": "array", "items": {"type": "string"}},
            "mood": {"enum": TONES},
            "private": {"type": "boolean"},
            "source": {"type": "string"},
            "items": {"type": "array", "items": {"anyOf": [{"type": "string"}, {"type": "object", "properties": {
                "text": {"type": "string"}, "due": {"type": "string", "description": "YYYY-MM-DD"},
                "priority": {"type": "integer", "minimum": 1, "maximum": 5}, "type": {"type": "string"},
                "est_minutes": {"type": "integer"}, "tags": {"type": "array", "items": {"type": "string"}}, "done": {"type": "boolean"}},
                "required": ["text"]}]}},
        }}},
}

EXAMPLE_MINIMAL = {"bdl_import": 1, "dumps": [{"raw_transcript": "Need to call the dentist tomorrow and also think about the garden."}]}

EXAMPLE_FULL = {"bdl_import": 1, "dumps": [{
    "title": "Dentist and garden plans",
    "created_at": "2026-03-14T09:30:00Z",
    "raw_transcript": "um so I need to call the dentist tomorrow, and uh also I was thinking about maybe building a raised bed for tomatoes this spring",
    "refined_transcript": "I need to call the dentist tomorrow. I was also thinking about building a raised bed for tomatoes this spring.",
    "summary": "- Call the dentist\n- Consider a raised tomato bed",
    "tags": ["health", "garden"],
    "people": [],
    "mood": "hopeful",
    "private": False,
    "source": "chatgpt",
    "items": [
        {"text": "Call the dentist", "type": "task", "due": "2026-03-15", "priority": 4, "est_minutes": 5},
        {"text": "Build a raised bed for tomatoes", "type": "idea", "tags": ["garden"]},
        "Buy tomato seedlings",
    ]}]}


def system_prompt() -> str:
    types = ", ".join(item_types.enum())
    return f"""You turn a messy voice transcript or brain dump into JSON that BrainDump Lite can import. Output ONLY the JSON: no explanation, no markdown fence, nothing before or after it.

SHAPE
{{"bdl_import": 1, "dumps": [ ...one object per dump... ]}}

FIELDS (every field is optional except that each dump needs raw_transcript OR refined_transcript, ideally both)
- raw_transcript: the user's original words, copied exactly. Do not fix, shorten or reorder them.
- refined_transcript: the same content cleaned up (filler words and false starts removed, sentences fixed). Do not add anything that was not said.
- title: 3 to 8 words naming the main topic.
- summary: 1 to 4 short bullet lines.
- created_at: ISO 8601 (for example 2026-03-14T09:30:00Z) if a date or time is known. Leave it out if not.
- tags: 1 to 6 short lowercase topics.
- people: names of people actually mentioned.
- mood: one of {", ".join(TONES)}. Leave it out if unsure.
- private: true only if the user said it is private.
- source: the name of the tool or person that made this file.
- items: the actionable things the user mentioned. Each is either a short string or an object with "text" (required) and optional "type" (one of: {types}), "due" (YYYY-MM-DD), "priority" (1 lowest to 5 highest), "est_minutes", "tags", "done" (true only if already finished).

RULES
1. Never invent facts, names, dates, tasks or people. If something is not in the text, leave the field out.
2. Write each task as one short, concrete action starting with a verb ("Call the dentist"). Only include things the user actually meant to do, decide or remember.
3. Use a due date only when the text gives or clearly implies one. Work out relative dates ("tomorrow") from created_at if you know it, otherwise leave due out.
4. If the text covers clearly different topics, split it into several dumps, each with its own raw_transcript. If unsure, keep one dump.
5. Keep the user's language. Do not translate.
6. The JSON must be valid: double quotes, no trailing commas, no comments.

MINIMAL EXAMPLE
{json.dumps(EXAMPLE_MINIMAL, indent=1)}

FULL EXAMPLE
{json.dumps(EXAMPLE_FULL, indent=1)}

Now convert the text I give you next."""


def prompt_bundle() -> dict:
    return {"prompt": system_prompt(), "example": EXAMPLE_FULL, "example_minimal": EXAMPLE_MINIMAL, "schema": SCHEMA, "version": VERSION}

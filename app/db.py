"""SQLite storage — one file, no server, no Docker.

A single shared connection in WAL mode, guarded by an RLock. Fine for a
single-user local app; the pipeline runs in a background thread and the
lock serialises writes.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

# THE single "not private" predicate (dumps.is_private). Every read that feeds Ask, search, exports, duplicates,
# the Obsidian mirror, digest, graph or AI prompts appends `AND {PRIVATE_SQL}`; see app/private.py for the full list.
PRIVATE_SQL = "COALESCE(is_private,0)=0"
# Same rule for items: only those whose dump is not private.
PRIVATE_ITEM_SQL = "dump_id NOT IN (SELECT id FROM dumps WHERE COALESCE(is_private,0)=1)"

_conn: sqlite3.Connection | None = None
_lock = threading.RLock()


def default_data_dir(nt: bool | None = None, platform: str | None = None, environ=None, home: Path | None = None) -> Path:
    """Where the per-user data lives on each OS (parameters exist so tests can cover all three)."""
    nt = os.name == "nt" if nt is None else nt
    platform = sys.platform if platform is None else platform
    env = os.environ if environ is None else environ
    home = Path.home() if home is None else home
    if nt:
        return Path(env.get("LOCALAPPDATA", str(home))) / "BrainDumpLite"
    if platform == "darwin":
        return home / "Library" / "Application Support" / "BrainDumpLite"
    return home / ".braindump-lite"


def data_dir() -> Path:
    """Per-user data folder (NOT next to the exe, which may live in Downloads)."""
    override = os.environ.get("BRAINDUMP_LITE_DATA")
    p = Path(override) if override else default_data_dir()
    p.mkdir(parents=True, exist_ok=True)
    return p


SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dumps (
  id         TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  mode       TEXT NOT NULL DEFAULT 'freeform',
  raw_text   TEXT NOT NULL,
  clean_text TEXT,
  title      TEXT,
  summary    TEXT,
  reflection TEXT,                             -- unused; kept so old rows/exports stay readable
  status     TEXT NOT NULL DEFAULT 'pending',  -- pending|processing|ready|failed
  stage      TEXT,                             -- cleanup|classify|embed|link
  error      TEXT,
  embedding  TEXT,                             -- JSON float array; NULL when unavailable
  people     TEXT,                             -- JSON string array
  concepts   TEXT                              -- JSON string array
);
CREATE TABLE IF NOT EXISTS items (
  id         TEXT PRIMARY KEY,
  dump_id    TEXT NOT NULL REFERENCES dumps(id) ON DELETE CASCADE,
  kind       TEXT NOT NULL,                    -- task|goal|idea|concern|event|note
  content    TEXT NOT NULL,
  detail     TEXT,                             -- first_tiny_step / extra context
  priority   INTEGER,                          -- 1-5 (5 = today)
  due_date   TEXT,                             -- YYYY-MM-DD
  status     TEXT NOT NULL DEFAULT 'suggested',-- suggested|approved|rejected
  done       INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS links (
  dump_id    TEXT NOT NULL REFERENCES dumps(id) ON DELETE CASCADE,
  related_id TEXT NOT NULL REFERENCES dumps(id) ON DELETE CASCADE,
  score      REAL NOT NULL,
  PRIMARY KEY (dump_id, related_id)
);
CREATE TABLE IF NOT EXISTS reflections (
  period_key TEXT PRIMARY KEY,                 -- 'daily:2026-07-17' | 'weekly:2026-W29'
  content    TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS dumps_fts USING fts5(id UNINDEXED, body, tokenize='porter unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS item_types (
  id      TEXT PRIMARY KEY,
  label   TEXT NOT NULL,
  icon    TEXT NOT NULL DEFAULT '',
  color   TEXT NOT NULL,                       -- token name (accent|green|amber|red|blue|dim) or #rrggbb
  hint    TEXT NOT NULL DEFAULT '',            -- one-line rule shown to the model
  builtin INTEGER NOT NULL DEFAULT 0,
  enabled INTEGER NOT NULL DEFAULT 1,
  sort    INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS runs (                -- one row per model call (Phase 7 Stats reads it)
  id TEXT PRIMARY KEY, dump_id TEXT, stage TEXT NOT NULL, provider TEXT, model TEXT,
  started_at TEXT NOT NULL, ms INTEGER NOT NULL, prompt_tokens INTEGER, completion_tokens INTEGER,
  ok INTEGER NOT NULL, error TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(item_id UNINDEXED, dump_id UNINDEXED, body, tokenize='porter unicode61 remove_diacritics 2');
CREATE TABLE IF NOT EXISTS sessions (          -- Phase 4 conversational capture
  id         TEXT PRIMARY KEY,
  mode       TEXT NOT NULL,                    -- therapy|brainstorm
  started_at TEXT NOT NULL,
  ended_at   TEXT,
  transcript TEXT NOT NULL DEFAULT '[]',       -- JSON [{role, content, at}]
  dump_id    TEXT,
  status     TEXT NOT NULL DEFAULT 'active'    -- active|ended
);
CREATE TABLE IF NOT EXISTS stats_daily (            -- Phase 7: one sample per local day
  date TEXT PRIMARY KEY, dumps INTEGER NOT NULL, db_bytes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS suggestions (           -- Phase 8: the AI Suggestions inbox
  id          TEXT PRIMARY KEY,
  kind        TEXT NOT NULL,                        -- calendar_push|todoist_push|...
  title       TEXT NOT NULL,
  payload     TEXT NOT NULL DEFAULT '{}',           -- JSON, editable before accept
  source      TEXT NOT NULL DEFAULT 'pipeline',     -- pipeline|manual|plugin:<name>
  item_id     TEXT,
  dump_id     TEXT,
  status      TEXT NOT NULL DEFAULT 'pending',      -- pending|accepted|dismissed|failed
  result      TEXT,                                 -- JSON from the executor
  created_at  TEXT NOT NULL,
  resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_suggestions_status ON suggestions(status);
CREATE TABLE IF NOT EXISTS habits (               -- 0.21: lightweight habit tracker (Tasks -> Habits)
  id         TEXT PRIMARY KEY,
  title      TEXT NOT NULL,
  notes      TEXT,
  frequency  TEXT NOT NULL DEFAULT 'daily',        -- daily | weekly (weekly = `target` check-ins per week)
  target     INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  archived   INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS habit_log (
  habit_id TEXT NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
  day      TEXT NOT NULL,                          -- local YYYY-MM-DD
  PRIMARY KEY (habit_id, day)
);
CREATE TABLE IF NOT EXISTS task_folders (         -- 0.22: separate task lists
  id         TEXT PRIMARY KEY,
  name       TEXT NOT NULL,
  sort       INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS saved_searches (       -- 0.22: moves the localStorage lists into the vault
  id         TEXT PRIMARY KEY,
  query      TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recent_searches (
  query   TEXT PRIMARY KEY,
  used_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS dump_merges (          -- 0.22: lets "Undo merge" restore the originals
  id         TEXT PRIMARY KEY,
  target_id  TEXT NOT NULL,                       -- the dump that survived
  snapshot   TEXT NOT NULL,                       -- JSON: the dumps (and their items) that were folded in, plus the target's prior text
  created_at TEXT NOT NULL,
  undone     INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS session_items (     -- live preview items, dropped when the session ends
  id         TEXT PRIMARY KEY,
  session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  turn       INTEGER NOT NULL,
  kind       TEXT NOT NULL,
  content    TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS name_vectors (         -- smart duplicates: one normalised embedding per concept/person name
  kind       TEXT NOT NULL,
  key        TEXT NOT NULL,                       -- lowercased name
  model      TEXT NOT NULL,                       -- provider:embed_model the vector came from
  ctx_hash   TEXT NOT NULL DEFAULT '',            -- '' for bare-name vectors; hash of the dump snippets for context vectors
  dim        INTEGER NOT NULL,
  vec        BLOB NOT NULL,                       -- float32 array, L2-normalised
  updated_at TEXT NOT NULL,
  PRIMARY KEY (kind, key, model)
);
"""


POINTER = "vault-location.txt"


def vault_dir() -> Path:
    """Where braindump.db lives: the folder named in <data>/vault-location.txt
    (Settings → Data → Move…), else the data dir itself."""
    f = data_dir() / POINTER
    try:
        if f.exists():
            p = Path(f.read_text(encoding="utf-8").strip())
            if str(p) and p.is_dir():
                return p
    except OSError:
        pass
    return data_dir()


def db_path() -> Path:
    return vault_dir() / "braindump.db"


def set_vault_pointer(folder: Path | None) -> None:
    f = data_dir() / POINTER
    if folder is None:
        f.unlink(missing_ok=True)
    else:
        f.write_text(str(folder), encoding="utf-8")


def lock():
    """The connection lock (re-entrant), for multi-statement operations."""
    return _lock


def close() -> None:
    """Close the connection so the file can be swapped/moved; conn() reopens lazily."""
    global _conn
    with _lock:
        if _conn is not None:
            try:
                _conn.commit()
                _conn.close()
            except Exception:
                pass
            _conn = None


def conn() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            _conn = sqlite3.connect(str(db_path()), check_same_thread=False)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA foreign_keys=ON")
        return _conn


def init_db() -> None:
    with _lock:
        conn().executescript(SCHEMA)
        _migrate()
        conn().commit()
    backfill_items_fts()


def backfill_items_fts() -> None:
    """Index items created before items_fts existed (Phase 3). Idempotent."""
    with _lock:
        c = conn()
        missing = c.execute(
            "SELECT i.id, i.dump_id, i.content, i.detail FROM items i "
            "WHERE NOT EXISTS (SELECT 1 FROM items_fts f WHERE f.item_id = i.id)").fetchall()
        for r in missing:
            c.execute("INSERT INTO items_fts (item_id, dump_id, body) VALUES (?,?,?)",
                      (r["id"], r["dump_id"], f"{r['content']} {r['detail'] or ''}"))
        if missing:
            c.commit()


MANUAL_DUMP_ID = "manual-tasks"   # hidden holder for tasks typed in by hand (status 'manual' keeps it out of every listing)


def manual_dump() -> str:
    """The id of the hidden dump that owns hand-written tasks (items.dump_id is NOT NULL)."""
    with _lock:
        if not query_one("SELECT 1 FROM dumps WHERE id=?", (MANUAL_DUMP_ID,)):
            execute("INSERT INTO dumps (id, created_at, mode, raw_text, title, status) VALUES (?,?,?,?,?,'manual')",
                    (MANUAL_DUMP_ID, "1970-01-01T00:00:00+00:00", "freeform", "", "Added by hand"))
    return MANUAL_DUMP_ID


def _upgrade_fts() -> None:
    """Search indexes made before 0.20 used the plain tokenizer; rebuild them with porter
    stemming so "run" finds "running". Idempotent: only rebuilds an index that lacks it."""
    c = conn()
    for name, cols in (("dumps_fts", "id UNINDEXED, body"), ("items_fts", "item_id UNINDEXED, dump_id UNINDEXED, body")):
        row = c.execute("SELECT sql FROM sqlite_master WHERE name=?", (name,)).fetchone()
        if row and "porter" not in (row["sql"] or ""):
            c.execute(f"DROP TABLE {name}")
            c.execute(f"CREATE VIRTUAL TABLE {name} USING fts5({cols}, tokenize='porter unicode61 remove_diacritics 2')")
            if name == "dumps_fts":
                for r in c.execute("SELECT id, title, summary, clean_text, raw_text FROM dumps WHERE status='ready'").fetchall():
                    c.execute("INSERT INTO dumps_fts (id, body) VALUES (?,?)",
                              (r["id"], "\n".join([r["title"] or "", r["summary"] or "", r["clean_text"] or r["raw_text"] or ""])))


def _migrate() -> None:
    """Additive column migrations for dbs created before a schema addition."""
    _upgrade_fts()
    cols = {r["name"] for r in conn().execute("PRAGMA table_info(dumps)")}
    for col, typ in (("people", "TEXT"), ("concepts", "TEXT"), ("captured_local", "TEXT"),
                     ("tone", "TEXT"), ("provider", "TEXT")):
        if col not in cols:
            conn().execute(f"ALTER TABLE dumps ADD COLUMN {col} {typ}")
    # 0.20.1: dumps are no longer auto-linked to each other (people and concepts do the connecting).
    # Drop the links the old pipeline made (score < 1); links added by hand are stored with score 1.0.
    if get_setting("auto_links_removed") is None:
        conn().execute("DELETE FROM links WHERE score < 1.0")
        set_setting("auto_links_removed", True)
    # A vault that already had a provider configured before onboarding existed
    # skips the wizard — only a brand-new vault (no provider ever set) sees it.
    if get_setting("onboarded") is None:
        set_setting("onboarded", get_setting("provider") is not None)
    icols = {r["name"] for r in conn().execute("PRAGMA table_info(items)")}
    for col, typ in (("est_minutes", "INTEGER"), ("urgency", "INTEGER"), ("time_hint", "TEXT"),
                     ("snoozed_until", "TEXT")):   # 0.21: "not today" - hidden from the active lists until this date
        if col not in icols:
            conn().execute(f"ALTER TABLE items ADD COLUMN {col} {typ}")

    # 0.22 (34-feature batch). dumps.status gains the value 'queued' (captured while no AI was on; no column change).
    for col, typ in (("pinned", "INTEGER NOT NULL DEFAULT 0"), ("is_private", "INTEGER NOT NULL DEFAULT 0"),
                     ("deleted_at", "TEXT"),            # soft delete: 30-day trash
                     ("merged_into", "TEXT")):          # set while a dump is folded into another (see dump_merges)
        if col not in cols:
            conn().execute(f"ALTER TABLE dumps ADD COLUMN {col} {typ}")
    icols = {r["name"] for r in conn().execute("PRAGMA table_info(items)")}
    for col, typ in (("pinned", "INTEGER NOT NULL DEFAULT 0"), ("folder_id", "TEXT"),
                     ("recurrence", "TEXT"),            # JSON {"every":N,"unit":"day|week|month","from":"due|done"}
                     ("tags", "TEXT"),                  # JSON array: home|pc|errand
                     ("actual_minutes", "INTEGER")):
        if col not in icols:
            conn().execute(f"ALTER TABLE items ADD COLUMN {col} {typ}")
    conn().execute("CREATE INDEX IF NOT EXISTS idx_items_folder ON items(folder_id)")
    conn().execute("CREATE INDEX IF NOT EXISTS idx_dumps_deleted ON dumps(deleted_at)")



def query(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    with _lock:
        return conn().execute(sql, params).fetchall()


def query_one(sql: str, params: tuple = ()) -> sqlite3.Row | None:
    with _lock:
        return conn().execute(sql, params).fetchone()


def execute(sql: str, params: tuple = ()) -> None:
    with _lock:
        conn().execute(sql, params)
        conn().commit()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex


# ── Settings (key → JSON value) ──────────────────────────────────────────────

def get_setting(key: str, default=None):
    row = query_one("SELECT value FROM settings WHERE key=?", (key,))
    return json.loads(row["value"]) if row else default


def set_setting(key: str, value) -> None:
    execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )

"""Extra model folders: user-added directories (an LM Studio models folder, a llama.cpp folder...)
whose .gguf files are offered as chat models and loaded IN PLACE. Nothing is copied, moved,
downloaded or deleted. The folder list is the free-form settings key `extra_model_dirs`."""
from __future__ import annotations

import hashlib
import os
import re
import time
from pathlib import Path

from . import db

SETTING = "extra_model_dirs"
MAX_DEPTH = 4          # LM Studio is publisher/repo/file.gguf, so 4 levels below the root is plenty
MAX_FILES = 500        # .gguf files listed per folder
MAX_VISITED = 20000    # directory entries looked at per folder (a safety net for huge trees)
_SHARD = re.compile(r"^(?P<base>.+)-(?P<n>\d{5})-of-(?P<total>\d{5})\.gguf$", re.IGNORECASE)
_EMBED = re.compile(r"(nomic[-_]?embed|embed|bge[-_]|[-_]bge|(^|[-_/])e5[-_]|gte[-_]|snowflake-arctic-embed|minilm)", re.IGNORECASE)
_CACHE_S = 3.0
_cache: dict = {"at": 0.0, "key": None, "val": None}


def get_dirs() -> list[str]:
    v = db.get_setting(SETTING, [])
    return [d for d in v if isinstance(d, str) and d] if isinstance(v, list) else []


def normalize(raw) -> Path:
    """User text -> absolute path. Raises ValueError on anything that isn't a plain absolute folder path."""
    if not isinstance(raw, str):
        raise ValueError("Path must be text")
    s = raw.strip().strip('"').strip("'")
    if not s or "\x00" in s or len(s) > 1024:
        raise ValueError("Enter a folder path")
    p = Path(os.path.expandvars(s)).expanduser()
    if not p.is_absolute():
        raise ValueError("Use the full path to the folder (for example C:\\Users\\you\\.lmstudio\\models)")
    if ".." in p.parts:
        raise ValueError("Paths with '..' aren't allowed")
    return Path(os.path.normpath(str(p)))


def _is_projector(name: str) -> bool:
    n = name.lower()
    return "mmproj" in n or "projector" in n


def model_id(path: Path) -> str:
    key = os.path.normcase(str(path)).replace("\\", "/")
    return "ext:" + hashlib.sha1(key.encode("utf-8", "replace")).hexdigest()[:12]


def _label(stem: str) -> str:
    m = _SHARD.match(stem + ".gguf")
    return m.group("base") if m else stem


def scan_dir(root: Path) -> dict:
    """{path, status: ok|missing|not_a_folder|unreadable, models: [...], truncated}. Never raises."""
    out = {"path": str(root), "status": "ok", "models": [], "truncated": False}
    try:
        if not root.exists():
            out["status"] = "missing"
            return out
        if not root.is_dir():
            out["status"] = "not_a_folder"
            return out
        os.listdir(root)
    except (OSError, ValueError):
        out["status"] = "unreadable"
        return out
    visited = 0
    base_depth = len(root.parts)
    for cur, dirs, files in os.walk(root, followlinks=False, onerror=lambda e: None):
        visited += len(dirs) + len(files)
        if len(Path(cur).parts) - base_depth >= MAX_DEPTH:
            dirs[:] = []
        dirs.sort()
        if visited > MAX_VISITED:
            out["truncated"] = True
            break
        fset = set(files)
        for f in sorted(files):
            if not f.lower().endswith(".gguf") or _is_projector(f):
                continue
            sm = _SHARD.match(f)
            size_files = [f]
            if sm:
                if int(sm.group("n")) != 1:
                    continue  # list the first shard only; llama.cpp finds the rest itself
                total = int(sm.group("total"))
                size_files = [x for x in (f"{sm.group('base')}-{i:05d}-of-{sm.group('total')}.gguf"
                                          for i in range(1, total + 1)) if x in fset]
            if len(out["models"]) >= MAX_FILES:
                out["truncated"] = True
                break
            full = Path(cur) / f
            try:
                size = sum((Path(cur) / x).stat().st_size for x in size_files)
            except OSError:
                continue
            rel = Path(cur).relative_to(root).as_posix()
            label = _label(full.stem)
            out["models"].append({
                "id": model_id(full), "label": label, "file": f, "path": str(full), "size": size,
                "size_mb": size >> 20, "folder": str(root), "subfolder": "" if rel == "." else rel,
                "shards": len(size_files) if sm else 1,
                "embedding_only": bool(_EMBED.search(label)),
                "external": True, "source": "External folder",
            })
        if out["truncated"]:
            break
    return out


def scan_all(force: bool = False) -> list[dict]:
    dirs = get_dirs()
    now = time.monotonic()
    if not force and _cache["key"] == dirs and now - _cache["at"] < _CACHE_S:
        return _cache["val"]
    val = [scan_dir(Path(d)) for d in dirs]
    _cache.update(at=now, key=list(dirs), val=val)
    return val


def list_models(force: bool = False) -> list[dict]:
    seen, out = set(), []
    for s in scan_all(force):
        for m in s["models"]:
            if m["id"] not in seen:
                seen.add(m["id"])
                out.append(m)
    return out


def find_model(mid: str) -> dict | None:
    return next((m for m in list_models() if m["id"] == mid), None)


def add_dir(raw) -> dict:
    p = normalize(raw)
    info = scan_dir(p)
    if info["status"] != "ok":
        raise ValueError({"missing": "That folder doesn't exist", "not_a_folder": "That path isn't a folder"}.get(info["status"], "Can't read that folder"))
    dirs = get_dirs()
    if any(os.path.normcase(d) == os.path.normcase(str(p)) for d in dirs):
        raise ValueError("That folder is already added")
    dirs.append(str(p))
    db.set_setting(SETTING, dirs)
    scan_all(True)
    return info


def remove_dir(raw) -> bool:
    if not isinstance(raw, str):
        return False
    dirs = get_dirs()
    keep = [d for d in dirs if os.path.normcase(d) != os.path.normcase(raw.strip())]
    if len(keep) == len(dirs):
        return False
    db.set_setting(SETTING, keep)
    scan_all(True)
    return True

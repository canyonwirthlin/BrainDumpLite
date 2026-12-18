"""Extra model folders (LM Studio / llama.cpp style). Mounted under /api from main.py.
Folders are only ever read: models are loaded in place, never copied, moved, downloaded or deleted."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import modeldirs

router = APIRouter()


class PathBody(BaseModel):
    path: str


def _summary(s: dict) -> dict:
    return {"path": s["path"], "status": s["status"], "count": len(s["models"]), "truncated": s["truncated"]}


@router.get("/modeldirs")
def list_dirs():
    return {"dirs": [_summary(s) for s in modeldirs.scan_all(True)]}


@router.post("/modeldirs")
def add_dir(body: PathBody):
    try:
        info = modeldirs.add_dir(body.path)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return _summary(info)


@router.post("/modeldirs/remove")
def remove_dir(body: PathBody):
    if not modeldirs.remove_dir(body.path):
        raise HTTPException(404, "That folder isn't in the list")
    return {"removed": True}


@router.post("/modeldirs/validate")
def validate(body: PathBody):
    try:
        p = modeldirs.normalize(body.path)
    except ValueError as e:
        return {"ok": False, "status": "invalid", "message": str(e), "count": 0}
    s = modeldirs.scan_dir(p)
    return {"ok": s["status"] == "ok", "status": s["status"], "path": s["path"], "count": len(s["models"]), "truncated": s["truncated"]}


@router.get("/modeldirs/models")
def models():
    return {"models": modeldirs.list_models(True)}

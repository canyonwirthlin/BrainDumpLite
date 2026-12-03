"""Smarter duplicate detection: settings, Deep scan, background suggestions, categories and learned feedback.

  GET/PUT /api/dupes/settings            {strength, background}   (strength: light | balanced | thorough)
  POST    /api/dupes/deep-scan           {kind}     GET .../status    POST .../cancel
  GET     /api/dupes/vectors/status      how much of the name index is built
  GET     /api/dupes/cached?kind=        what background detection last found
  POST    /api/dupes/feedback            {kind, action, signal, names}      POST .../reset
  GET     /api/categories                GET /api/categories/suggestions?strength=
  POST    /api/categories                {name, members}      DELETE /api/categories/{name}
  POST    /api/categories/{name}/members/remove   {member}

Nothing here merges or rewrites a dump; categories are an overlay (see app/categories.py).
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import categories, dupe_background as bg, dupe_feedback, dupes

router = APIRouter()


class SettingsIn(BaseModel):
    strength: str | None = None
    background: bool | None = None


class KindIn(BaseModel):
    kind: str


class FeedbackIn(BaseModel):
    kind: str
    action: str
    signal: str = "other"
    names: list[str] = []


class CategoryIn(BaseModel):
    name: str
    members: list[str]


class MemberIn(BaseModel):
    member: str


@router.get("/dupes/settings")
def get_settings():
    return bg.get_settings()


@router.put("/dupes/settings")
def put_settings(body: SettingsIn):
    try:
        return bg.set_settings(body.strength, body.background)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/dupes/deep-scan")
def deep_scan(body: KindIn):
    try:
        ok, msg = bg.start_deep_scan(body.kind)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"started": ok, "message": msg, **bg.deep_scan_status()}


@router.get("/dupes/deep-scan/status")
def deep_scan_status():
    return bg.deep_scan_status()


@router.post("/dupes/deep-scan/cancel")
def deep_scan_cancel():
    bg.cancel_deep_scan()
    return bg.deep_scan_status()


@router.get("/dupes/vectors/status")
def vectors_status():
    return bg.vectors_status()


@router.get("/dupes/cached")
def dupes_cached(kind: str = "concept"):
    if kind not in ("person", "concept"):
        raise HTTPException(400, "kind must be person or concept")
    return bg.cached(kind)


@router.post("/dupes/feedback")
def feedback(body: FeedbackIn):
    try:
        dupe_feedback.record(body.kind, body.action, body.signal, body.names)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True, "stats": dupe_feedback.stats()}


@router.post("/dupes/feedback/reset")
def feedback_reset():
    dupe_feedback.reset()
    return {"ok": True}


@router.get("/categories")
def list_categories():
    return categories.list_categories()


@router.get("/categories/suggestions")
def category_suggestions(strength: str | None = None):
    s = strength or dupes.current_strength()
    if s not in dupes.STRENGTHS:
        raise HTTPException(400, "strength must be light, balanced or thorough")
    return categories.suggest(s)


@router.post("/categories")
def accept_category(body: CategoryIn):
    try:
        return categories.accept(body.name, body.members)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.delete("/categories/{name}")
def delete_category(name: str):
    categories.delete(name)
    return {"ok": True}


@router.post("/categories/{name}/members/remove")
def remove_member(name: str, body: MemberIn):
    try:
        categories.remove_member(name, body.member)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}

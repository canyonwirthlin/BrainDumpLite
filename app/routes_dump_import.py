"""Import dumps processed outside the app (see app/dump_import.py). Mounted under /api from main.py."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import dump_import

router = APIRouter()


class Payload(BaseModel):
    text: str = ""


@router.post("/import/dumps/preview")
def preview(p: Payload):
    try:
        return dump_import.preview(p.text)
    except dump_import.ImportError_ as e:
        raise HTTPException(400, str(e))


@router.post("/import/dumps")
def commit(p: Payload):
    try:
        return dump_import.commit(p.text)
    except dump_import.ImportError_ as e:
        raise HTTPException(400, str(e))


@router.get("/import/dumps/prompt")
def prompt():
    return dump_import.prompt_bundle()

"""App factory: API under /api, static SPA at /. No CORS needed (same origin)."""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import backup, db, dupe_background, engine, item_types, lock, obsidian, plugins, reprocess, stats
from .routes_smart_dupes import router as smart_dupes_router
from .routes_obsidian import router as obsidian_router
from .routes import oauth_router, router
from .routes_data import router as data_router
from . import routes_dumps
from . import routes_dump_import
from .routes_digest import router as digest_router
from . import routes_dumps, routes_followup
from . import routes_graph_export, routes_graph_links, routes_model_stats, routes_templates
from .routes_extra import router as extra_router
from .routes_focus import router as focus_router
from .routes_models import router as models_router
from .routes_modeldirs import router as modeldirs_router
from .routes_tasks import router as tasks_router
from .routes_pipeline import router as pipeline_router
from .routes_phone import router as phone_router
from .routes_search import router as search_router
from .routes_ask import router as ask_router
from .routes_private import router as private_router
from .routes_graph_insights import router as graph_insights_router
from .routes_graph_undo import router as graph_undo_router
from .routes_graph_cards import router as graph_cards_router


def static_dir() -> Path:
    # Prefer the static/ that ships NEXT TO this app package. When running from
    # a downloaded update bundle (<data>/code/<version>/app/), that's the
    # UPDATED frontend — without this, live updates ship new JS/HTML that never
    # gets served, because the exe keeps serving its baked-in _MEIPASS/static.
    # Resolves correctly in all cases: dev (repo root), frozen seed (app/ lives
    # under _MEIPASS), and update bundle (the versioned code folder).
    sibling = Path(__file__).resolve().parent.parent / "static"
    if (sibling / "index.html").exists():
        return sibling
    # Fallback: the PyInstaller bundle dir (onefile temp / onedir _internal).
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "static"


class _Static(StaticFiles):
    """Static files that the webview must revalidate on every load (ETag makes that a cheap 304).
    Without this the embedded browser keeps serving an old copy of the UI's JS after an update,
    because its module imports aren't versioned and Last-Modified alone lets it cache for hours."""

    async def get_response(self, path, scope):
        r = await super().get_response(path, scope)
        r.headers["Cache-Control"] = "no-cache"
        return r


def create_app() -> FastAPI:
    db.init_db()
    item_types.seed()
    stats.sample_daily()
    engine.autostart()  # warm the built-in AI servers (no-op unless configured)
    lock.boot()
    backup.start()      # hourly check; makes a daily copy of the vault (Settings -> Data)
    dupe_background.start_scheduler()   # idle-time duplicate detection (off unless Settings -> Background detection is on)
    plugins.load_all()  # a set passphrase means the app starts locked
    app = FastAPI(title="BrainDump Lite", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def app_lock_gate(request: Request, call_next):
        if lock.locked() and not lock.allowed(request.url.path):
            return JSONResponse({"detail": "locked"}, status_code=423)
        return await call_next(request)

    app.include_router(router, prefix="/api")
    app.include_router(extra_router, prefix="/api")
    app.include_router(digest_router, prefix="/api")
    app.include_router(models_router, prefix="/api")
    app.include_router(modeldirs_router, prefix="/api")
    app.include_router(tasks_router, prefix="/api")
    app.include_router(focus_router, prefix="/api")
    app.include_router(search_router, prefix="/api")
    app.include_router(ask_router, prefix="/api")
    app.include_router(private_router, prefix="/api")
    app.include_router(graph_cards_router, prefix="/api")
    app.include_router(pipeline_router, prefix="/api")
    app.include_router(obsidian_router, prefix="/api")
    app.include_router(routes_graph_export.router, prefix="/api")
    obsidian.start_watcher()  # live Obsidian mirror (no-op unless enabled)
    reprocess.start_watcher()  # processes dumps queued while no AI was on
    app.include_router(data_router, prefix="/api")
    app.include_router(phone_router, prefix="/api")
    app.include_router(routes_dumps.router, prefix="/api")
    app.include_router(routes_followup.router, prefix="/api")
    app.include_router(graph_insights_router, prefix="/api")
    app.include_router(routes_graph_links.router, prefix="/api")
    app.include_router(routes_templates.router, prefix="/api")
    app.include_router(routes_model_stats.router, prefix="/api")
    app.include_router(graph_undo_router, prefix="/api")
    app.include_router(smart_dupes_router, prefix="/api")
    app.include_router(routes_dump_import.router, prefix="/api")
    routes_dumps.purge_expired()  # trash older than 30 days goes for good
    app.include_router(oauth_router)
    app.mount("/", _Static(directory=static_dir(), html=True), name="static")
    return app

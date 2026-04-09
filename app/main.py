from __future__ import annotations

from pathlib import Path
import time

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.api.routes import router
from app.config import get_settings


settings = get_settings()
BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
STATIC_VERSION = int((BASE_DIR / "static" / "app.js").stat().st_mtime)

app = FastAPI(title=settings.app.title)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(router, prefix="/api")


@app.get("/", response_class=HTMLResponse)
def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "title": settings.app.title,
            "default_session": "session-demo-01",
            "default_user": "u1001",
            "static_version": STATIC_VERSION,
        },
    )

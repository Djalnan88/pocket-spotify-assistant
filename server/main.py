"""FastAPI application entrypoint."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from server.config import get_settings
from server.spotify.auth import router as auth_router
from server.spotify.routes import router as spotify_router
from server.setlist.routes import router as setlist_router
from server.festival.indistreet import router as festival_router

settings = get_settings()
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(
    title="Pocket Spotify Assistant",
    description="Review-first Spotify playlist assistant.",
    version="0.3.0",
)

app.include_router(auth_router)
app.include_router(spotify_router)
app.include_router(setlist_router)
app.include_router(festival_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    """Simple health endpoint for local and deployment checks."""
    return {"status": "ok", "environment": settings.app_env}


@app.get("/", include_in_schema=False)
async def root():
    """Serve the browser application."""
    return FileResponse(STATIC_DIR / "index.html")

"""FastAPI application entrypoint."""

from fastapi import FastAPI\nfrom fastapi.responses import FileResponse\nfrom fastapi.staticfiles import StaticFiles\nfrom pathlib import Path

from server.config import get_settings
from server.spotify.auth import router as auth_router
from server.spotify.routes import router as spotify_router\nfrom server.setlist.routes import router as setlist_router

settings = get_settings()

app = FastAPI(
    title="Pocket Spotify Assistant",
    description="Review-first Spotify playlist assistant.",
    version="0.2.0",
)

app.include_router(auth_router)
app.include_router(spotify_router)\napp.include_router(setlist_router)\n\nSTATIC_DIR = Path(__file__).resolve().parent.parent / "static"\napp.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health", tags=["system"])
async def health_check() -> dict[str, str]:
    """Simple health endpoint for local and deployment checks."""
    return {"status": "ok", "environment": settings.app_env}


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {
        "name": "Pocket Spotify Assistant",
        "docs": "/docs",
        "health": "/health",
        "spotify_login": "/auth/login",
        "spotify_status": "/auth/status",
    }

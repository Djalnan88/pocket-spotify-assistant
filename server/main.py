"""FastAPI application entrypoint."""

from fastapi import FastAPI

from server.config import get_settings

settings = get_settings()

app = FastAPI(
    title="Pocket Spotify Assistant",
    description="Review-first Spotify playlist assistant.",
    version="0.1.0",
)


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
    }

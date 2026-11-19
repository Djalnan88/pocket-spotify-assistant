"""Spotify account endpoints."""

from fastapi import APIRouter, HTTPException, Request
import httpx

from server.spotify.client import spotify_get

router = APIRouter(prefix="/spotify", tags=["spotify"])


@router.get("/me")
async def current_user(request: Request):
    """Return the connected Spotify account's basic profile."""
    try:
        profile = await spotify_get(request, "/me")
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="Spotify API request failed.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach Spotify.") from exc

    return {
        "id": profile.get("id"),
        "display_name": profile.get("display_name"),
        "country": profile.get("country"),
        "product": profile.get("product"),
    }

"""Spotify account and track-search endpoints."""

import httpx
from fastapi import APIRouter, HTTPException, Query, Request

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


@router.get("/search")
async def search_tracks(
    request: Request,
    q: str = Query(..., min_length=1, max_length=200, description="Track title, artist, or a combination"),
    limit: int = Query(10, ge=1, le=50),
    offset: int = Query(0, ge=0, le=1000),
    market: str | None = Query(None, min_length=2, max_length=2, pattern="^[A-Za-z]{2}$"),
):
    """Search Spotify tracks and return a compact, UI-friendly result list."""
    params = {
        "q": q.strip(),
        "type": "track",
        "limit": limit,
        "offset": offset,
    }
    if market:
        params["market"] = market.upper()

    try:
        result = await spotify_get(request, "/search", params=params)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail="Spotify track search failed. Check your connection and API access.",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not reach Spotify.") from exc

    track_page = result.get("tracks", {})
    tracks = []
    for item in track_page.get("items", []):
        artists = [
            {"id": artist.get("id"), "name": artist.get("name")}
            for artist in item.get("artists", [])
        ]
        album = item.get("album") or {}
        images = album.get("images") or []
        tracks.append(
            {
                "id": item.get("id"),
                "uri": item.get("uri"),
                "name": item.get("name"),
                "artists": artists,
                "artist_names": ", ".join(a["name"] for a in artists if a.get("name")),
                "album": album.get("name"),
                "album_image": images[0].get("url") if images else None,
                "release_date": album.get("release_date"),
                "duration_ms": item.get("duration_ms"),
                "explicit": item.get("explicit"),
                "is_playable": item.get("is_playable"),
                "spotify_url": (item.get("external_urls") or {}).get("spotify"),
            }
        )

    return {
        "query": q,
        "limit": limit,
        "offset": offset,
        "total": track_page.get("total", 0),
        "next": track_page.get("next"),
        "tracks": tracks,
    }

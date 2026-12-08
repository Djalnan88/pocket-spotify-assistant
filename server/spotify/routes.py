"""Spotify account, track-search, and playlist endpoints."""

import re

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from server.spotify.client import spotify_get
from server.services.playlist_builder import append_tracks_to_playlist, create_private_playlist

router = APIRouter(prefix="/spotify", tags=["spotify"])
TRACK_URI_RE = re.compile(r"^spotify:track:[A-Za-z0-9]+$")


class TrackSelection(BaseModel):
    uri: str
    name: str = ""
    artist_names: str = ""


class PlaylistDraft(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=300)
    tracks: list[TrackSelection] = Field(min_length=1, max_length=500)


def validate_draft(draft: PlaylistDraft) -> list[str]:
    name = draft.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="플레이리스트 이름을 입력해 주세요.")
    invalid = [track.uri for track in draft.tracks if not TRACK_URI_RE.fullmatch(track.uri)]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail={"message": "플레이리스트에 올바르지 않은 곡 정보가 포함되어 있습니다.", "invalid_uris": invalid[:10]},
        )
    return [track.uri for track in draft.tracks]


@router.get("/me")
async def current_user(request: Request):
    """Return the connected Spotify account's basic profile."""
    try:
        profile = await spotify_get(request, "/me")
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="Spotify 계정 정보를 불러오지 못했습니다. 다시 연결해 주세요.") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Spotify에 연결하지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도해 주세요.") from exc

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
    limit: int = Query(10, ge=1, le=10),
    offset: int = Query(0, ge=0, le=1000),
    market: str | None = Query(None, min_length=2, max_length=2, pattern="^[A-Za-z]{2}$"),
):
    """Search Spotify tracks and return a compact, UI-friendly result list."""
    params = {"q": q.strip(), "type": "track", "limit": limit, "offset": offset}
    if market:
        params["market"] = market.upper()

    try:
        result = await spotify_get(request, "/search", params=params)
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail="Spotify에서 곡을 검색하지 못했습니다. 잠시 후 다시 시도해 주세요.",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Spotify에 연결하지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도해 주세요.") from exc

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


@router.post("/playlists/preview")
async def preview_playlist(draft: PlaylistDraft):
    """Validate and preview a playlist draft without changing the Spotify account."""
    uris = validate_draft(draft)
    return {
        "approved": False,
        "message": "Preview only. No Spotify playlist has been created.",
        "name": draft.name.strip(),
        "description": draft.description.strip(),
        "track_count": len(draft.tracks),
        "tracks": [track.model_dump() for track in draft.tracks],
        "track_uris": uris,
    }


@router.post("/playlists/confirm")
async def confirm_playlist(request: Request, draft: PlaylistDraft):
    """Create a private playlist. Calling this endpoint is the user's final approval."""
    track_uris = validate_draft(draft)
    try:
        created = await create_private_playlist(
            request,
            name=draft.name.strip(),
            description=draft.description.strip(),
            track_uris=track_uris,
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Spotify rejected the playlist operation. If playlist creation already succeeded, "
                "check your Spotify account before retrying to avoid creating a duplicate."
            ),
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Spotify 플레이리스트 작업 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.") from exc

    return {
        "created": True,
        "message": "Private playlist created and tracks added in the submitted order.",
        **created,
    }



class PlaylistAppendDraft(BaseModel):
    tracks: list[TrackSelection] = Field(min_length=1, max_length=500)


@router.post("/playlists/{playlist_id}/items")
async def append_to_playlist(request: Request, playlist_id: str, draft: PlaylistAppendDraft):
    """Append new tracks to an existing playlist without replacing its contents."""
    if not re.fullmatch(r"[A-Za-z0-9]+", playlist_id):
        raise HTTPException(status_code=422, detail="플레이리스트 정보가 올바르지 않습니다.")
    invalid = [track.uri for track in draft.tracks if not TRACK_URI_RE.fullmatch(track.uri)]
    if invalid:
        raise HTTPException(
            status_code=422,
            detail={"message": "추가할 곡 정보가 올바르지 않습니다.", "invalid_uris": invalid[:10]},
        )
    try:
        result = await append_tracks_to_playlist(
            request, playlist_id=playlist_id, track_uris=[track.uri for track in draft.tracks]
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail="기존 플레이리스트에 곡을 추가하지 못했습니다. Spotify 계정과 플레이리스트 권한을 확인해 주세요.",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Spotify 플레이리스트 작업 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.") from exc
    return {"added": True, "id": playlist_id, **result}

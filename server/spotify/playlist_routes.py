"""Review-first playlist draft and creation endpoints.

Drafts live in memory and are bound to the browser's OAuth session. This is
suitable only for a single-process local prototype, not multi-worker hosting.
"""

from __future__ import annotations

import secrets
import time
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from server.spotify.auth import get_access_token

router = APIRouter(prefix="/playlists", tags=["playlists"])
API_BASE_URL = "https://api.spotify.com/v1"
DRAFT_TTL_SECONDS = 30 * 60
MAX_TRACKS_PER_DRAFT = 500

# draft_id -> draft data; local prototype only
_drafts: dict[str, dict[str, Any]] = {}


class DraftTrack(BaseModel):
    uri: str
    name: str = Field(min_length=1, max_length=300)
    artist_names: str = Field(default="Unknown artist", max_length=500)
    album: str | None = Field(default=None, max_length=300)
    spotify_url: str | None = None

    @field_validator("uri")
    @classmethod
    def validate_track_uri(cls, value: str) -> str:
        value = value.strip()
        if not value.startswith("spotify:track:") or not value.removeprefix("spotify:track:").isalnum():
            raise ValueError("Each item must be a Spotify track URI.")
        return value


class PlaylistPreviewRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=300)
    tracks: list[DraftTrack] = Field(min_length=1, max_length=MAX_TRACKS_PER_DRAFT)


async def _spotify_post(access_token: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{API_BASE_URL}{path}",
            json=payload,
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if response.is_error:
        # Keep Spotify's raw response out of the public error message.
        raise HTTPException(
            status_code=response.status_code,
            detail="Spotify rejected the playlist operation. Check permissions and try reconnecting.",
        )
    return response.json() if response.content else {}


def _session_id(request: Request) -> str:
    session_id = request.cookies.get("psa_session")
    if not session_id:
        raise HTTPException(status_code=401, detail="Connect Spotify before creating a playlist.")
    return session_id


def _purge_expired_drafts() -> None:
    now = time.time()
    for draft_id, draft in list(_drafts.items()):
        if draft["expires_at"] < now or draft.get("status") == "completed":
            _drafts.pop(draft_id, None)


@router.post("/preview")
async def preview_playlist(payload: PlaylistPreviewRequest, request: Request):
    """Create a temporary preview only; this endpoint does not modify Spotify."""
    access_token = await get_access_token(request)
    session_id = _session_id(request)
    _purge_expired_drafts()

    # Confirm that the access token is valid before issuing a preview draft.
    async with httpx.AsyncClient(timeout=20) as client:
        me_response = await client.get(
            f"{API_BASE_URL}/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if me_response.is_error:
        raise HTTPException(status_code=502, detail="Could not verify the connected Spotify account.")

    draft_id = secrets.token_urlsafe(24)
    tracks = [track.model_dump() for track in payload.tracks]
    _drafts[draft_id] = {
        "session_id": session_id,
        "name": payload.name.strip(),
        "description": payload.description.strip(),
        "tracks": tracks,
        "expires_at": time.time() + DRAFT_TTL_SECONDS,
        "status": "pending",
    }

    return {
        "draft_id": draft_id,
        "status": "awaiting_confirmation",
        "expires_in_seconds": DRAFT_TTL_SECONDS,
        "playlist": {
            "name": payload.name.strip(),
            "description": payload.description.strip(),
            "public": False,
            "track_count": len(tracks),
            "tracks": tracks,
        },
        "notice": "Preview only. Spotify has not been changed. Confirm explicitly to create the playlist.",
    }


@router.post("/{draft_id}/confirm")
async def confirm_playlist(draft_id: str, request: Request):
    """After explicit user confirmation, create a private playlist and add tracks in order."""
    access_token = await get_access_token(request)
    session_id = _session_id(request)
    _purge_expired_drafts()

    draft = _drafts.get(draft_id)
    if not draft or draft["expires_at"] < time.time():
        raise HTTPException(status_code=404, detail="Preview not found or expired. Create a new preview.")
    if not secrets.compare_digest(draft["session_id"], session_id):
        raise HTTPException(status_code=403, detail="This preview belongs to a different Spotify session.")
    if draft["status"] != "pending":
        raise HTTPException(status_code=409, detail="This preview has already been confirmed or is being processed.")

    # Lock the draft against duplicate/double-click confirmation.
    draft["status"] = "confirming"
    try:
        playlist = await _spotify_post(
            access_token,
            "/me/playlists",
            {
                "name": draft["name"],
                "description": draft["description"],
                "public": False,
                "collaborative": False,
            },
        )
        playlist_id = playlist.get("id")
        if not playlist_id:
            raise HTTPException(status_code=502, detail="Spotify created no playlist ID.")

        uris = [track["uri"] for track in draft["tracks"]]
        # Spotify accepts at most 100 items per Add Items request.
        for start in range(0, len(uris), 100):
            await _spotify_post(
                access_token,
                f"/playlists/{playlist_id}/items",
                {"uris": uris[start : start + 100]},
            )

        draft["status"] = "completed"
        _drafts.pop(draft_id, None)
        return {
            "status": "created",
            "playlist_id": playlist_id,
            "name": playlist.get("name", draft["name"]),
            "track_count": len(uris),
            "public": False,
            "spotify_url": (playlist.get("external_urls") or {}).get("spotify"),
            "message": "Private playlist created and tracks added in the previewed order.",
        }
    except Exception:
        # If Spotify created the playlist but a later batch failed, do not retry
        # automatically: doing so could create duplicate playlists.
        draft["status"] = "failed"
        raise

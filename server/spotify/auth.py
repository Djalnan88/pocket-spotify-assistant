"""Spotify OAuth authorization-code flow.

This first version is intended for a single-user local development instance.
OAuth state and tokens are held in process memory; use persistent encrypted
storage before deploying multiple workers or a public service.
"""

from __future__ import annotations

import secrets
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from server.config import get_settings

router = APIRouter(prefix="/auth", tags=["spotify-auth"])

AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
API_BASE_URL = "https://api.spotify.com/v1"

SCOPES = (
    "user-read-private "
    "playlist-modify-private"
)

# Temporary single-process stores. Do not use this storage for a public deployment.
_pending_states: dict[str, float] = {}
_sessions: dict[str, dict[str, Any]] = {}


def _settings_or_error():
    settings = get_settings()
    if not settings.spotify_client_id or not settings.spotify_client_secret:
        raise HTTPException(
            status_code=503,
            detail="Spotify 연결 설정이 완료되지 않았습니다. 앱 관리자에게 설정을 확인해 달라고 요청해 주세요.",
        )
    return settings


@router.get("/login")
async def login() -> RedirectResponse:
    """Start Spotify authorization and redirect the user to Spotify."""
    settings = _settings_or_error()
    state = secrets.token_urlsafe(32)
    now = time.time()

    # Remove expired states and keep this small local prototype bounded.
    for old_state, expires_at in list(_pending_states.items()):
        if expires_at < now:
            _pending_states.pop(old_state, None)

    _pending_states[state] = now + 600
    params = {
        "client_id": settings.spotify_client_id,
        "response_type": "code",
        "redirect_uri": settings.spotify_redirect_uri,
        "scope": SCOPES,
        "state": state,
    }
    return RedirectResponse(f"{AUTHORIZE_URL}?{urlencode(params)}", status_code=302)


@router.get("/callback")
async def callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Validate OAuth state, exchange the code, and store tokens in memory."""
    if error:
        raise HTTPException(status_code=400, detail="Spotify 계정 연결이 취소되었거나 완료되지 않았습니다. 다시 연결해 주세요.")
    if not code or not state:
        raise HTTPException(status_code=400, detail="Spotify 연결 정보가 올바르지 않습니다. 다시 연결해 주세요.")

    expires_at = _pending_states.pop(state, None)
    if expires_at is None or expires_at < time.time():
        raise HTTPException(status_code=400, detail="Spotify 연결 시간이 초과되었습니다. 상단의 Spotify 연결 버튼을 눌러 다시 연결해 주세요.")

    settings = _settings_or_error()
    auth = httpx.BasicAuth(settings.spotify_client_id, settings.spotify_client_secret)
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": settings.spotify_redirect_uri,
    }

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            TOKEN_URL,
            data=data,
            auth=auth,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    if response.is_error:
        raise HTTPException(
            status_code=502,
            detail="Spotify 계정 연결에 실패했습니다. 잠시 후 다시 시도하거나 앱 관리자에게 문의해 주세요.",
        )

    token_data = response.json()
    session_id = secrets.token_urlsafe(32)
    _sessions[session_id] = {
        **token_data,
        "expires_at": time.time() + int(token_data.get("expires_in", 3600)),
    }

    redirect = RedirectResponse("/", status_code=303)
    redirect.set_cookie(
        key="psa_session",
        value=session_id,
        httponly=True,
        secure=settings.app_env.lower() != "development",  # HTTPS on hosted deployments; HTTP locally.
        samesite="lax",
        max_age=60 * 60 * 24 * 7,
        path="/",
    )
    return redirect


async def get_access_token(request: Request) -> str:
    """Return a valid access token, refreshing it when possible."""
    session_id = request.cookies.get("psa_session")
    session = _sessions.get(session_id or "")
    if not session:
        raise HTTPException(status_code=401, detail="Spotify 계정 연결이 필요합니다. 상단의 'Spotify 연결' 버튼을 눌러주세요.")

    if session.get("expires_at", 0) <= time.time() + 60:
        refresh_token = session.get("refresh_token")
        if not refresh_token:
            _sessions.pop(session_id, None)
            raise HTTPException(status_code=401, detail="Spotify 연결이 만료되었습니다. 상단의 'Spotify 연결' 버튼을 눌러 다시 연결해 주세요.")

        settings = _settings_or_error()
        auth = httpx.BasicAuth(settings.spotify_client_id, settings.spotify_client_secret)
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                TOKEN_URL,
                data={"grant_type": "refresh_token", "refresh_token": refresh_token},
                auth=auth,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

        if response.is_error:
            _sessions.pop(session_id, None)
            raise HTTPException(status_code=401, detail="Spotify 연결을 갱신하지 못했습니다. 상단의 'Spotify 연결' 버튼을 눌러 다시 연결해 주세요.")

        refreshed = response.json()
        session.update(refreshed)
        session["refresh_token"] = refreshed.get("refresh_token", refresh_token)
        session["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600))

    return str(session["access_token"])


@router.get("/status")
async def auth_status(request: Request) -> dict[str, Any]:
    """Report whether the local browser session is connected to Spotify."""
    try:
        access_token = await get_access_token(request)
    except HTTPException:
        return {"connected": False}

    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            f"{API_BASE_URL}/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )

    if response.is_error:
        return {"connected": False}

    profile = response.json()
    return {
        "connected": True,
        "display_name": profile.get("display_name"),
        "id": profile.get("id"),
    }


@router.post("/logout")
async def logout(request: Request) -> dict[str, bool]:
    """Remove the local session and clear its browser cookie."""
    session_id = request.cookies.get("psa_session")
    if session_id:
        _sessions.pop(session_id, None)

    response = RedirectResponse("/", status_code=303)
    response.delete_cookie("psa_session", path="/")
    return response

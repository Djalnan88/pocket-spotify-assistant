"""Small authenticated Spotify Web API client."""

from typing import Any

import httpx

from server.spotify.auth import get_access_token

API_BASE_URL = "https://api.spotify.com/v1"


async def spotify_get(request, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Make an authenticated GET request to Spotify."""
    token = await get_access_token(request)
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            f"{API_BASE_URL}{path}",
            params=params,
            headers={"Authorization": f"Bearer {token}"},
        )

    if response.status_code == 401:
        raise httpx.HTTPStatusError(
            "Spotify rejected the access token.",
            request=response.request,
            response=response,
        )
    response.raise_for_status()
    return response.json()

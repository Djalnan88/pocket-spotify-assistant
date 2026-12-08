"""Spotify playlist creation helpers."""

from typing import Any

import httpx

from server.spotify.auth import get_access_token

API_BASE_URL = "https://api.spotify.com/v1"


async def spotify_post(request, path: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Make an authenticated JSON POST request to Spotify."""
    token = await get_access_token(request)
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            f"{API_BASE_URL}{path}",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
        )
    response.raise_for_status()
    if response.status_code == 204 or not response.content:
        return {}
    return response.json()


async def create_private_playlist(
    request,
    *,
    name: str,
    description: str,
    track_uris: list[str],
) -> dict[str, Any]:
    """Create a private playlist, then append tracks in their requested order."""
    playlist = await spotify_post(
        request,
        "/me/playlists",
        {
            "name": name,
            "description": description,
            "public": False,
        },
    )
    playlist_id = playlist["id"]

    # Spotify accepts at most 100 track URIs per add-items request.
    for start in range(0, len(track_uris), 100):
        batch = track_uris[start : start + 100]
        await spotify_post(
            request,
            f"/playlists/{playlist_id}/items",
            {"uris": batch},
        )

    return {
        "id": playlist_id,
        "name": playlist.get("name", name),
        "public": playlist.get("public", False),
        "spotify_url": (playlist.get("external_urls") or {}).get("spotify"),
        "track_count": len(track_uris),
    }



async def append_tracks_to_playlist(
    request,
    *,
    playlist_id: str,
    track_uris: list[str],
) -> dict[str, Any]:
    """Append tracks to an existing playlist in batches of at most 100."""
    for start in range(0, len(track_uris), 100):
        batch = track_uris[start : start + 100]
        await spotify_post(
            request,
            f"/playlists/{playlist_id}/items",
            {"uris": batch},
        )
    return {"track_count_added": len(track_uris)}

"""Small setlist.fm API and public-page client."""
import httpx
from fastapi import HTTPException

from server.config import get_settings

BASE_URL = "https://api.setlist.fm/rest/1.0"


def _headers() -> dict[str, str]:
    key = get_settings().setlistfm_api_key
    if not key:
        raise HTTPException(
            status_code=503,
            detail="setlist.fm API key is missing. Set SETLISTFM_API_KEY in your local .env file.",
        )
    return {"x-api-key": key, "Accept": "application/json"}


async def setlist_get(path: str, params: dict | None = None) -> dict:
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.get(
            f"{BASE_URL}{path}",
            params=params,
            headers=_headers(),
        )
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="No matching setlist was found.")
    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="setlist.fm rate limit reached. Please wait and try again.")
    if response.is_error:
        raise HTTPException(status_code=502, detail="setlist.fm request failed. Check your API key and query.")
    return response.json()

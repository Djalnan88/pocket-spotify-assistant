"""Small setlist.fm API and public-page client."""
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException

from server.config import get_settings

BASE_URL = "https://api.setlist.fm/rest/1.0"
_ALLOWED_PAGE_HOSTS = {"setlist.fm", "www.setlist.fm"}


class _PageTitleParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = ""
        self._in_title = False
        self.og_title = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "title":
            self._in_title = True
        if tag.lower() == "meta" and attrs.get("property", "").lower() == "og:title":
            self.og_title = attrs.get("content", "").strip()

    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data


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


async def setlist_page_title(url: str) -> str | None:
    """Read the public setlist.fm page title, which can expose its festival/event name."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in _ALLOWED_PAGE_HOSTS:
        return None
    try:
        async with httpx.AsyncClient(
            timeout=15,
            follow_redirects=True,
            headers={"User-Agent": "PocketSpotifyAssistant/1.0"},
        ) as client:
            response = await client.get(url)
        if response.is_error:
            return None
        parser = _PageTitleParser()
        parser.feed(response.text)
        return parser.og_title or parser.title.strip() or None
    except (httpx.HTTPError, ValueError):
        return None

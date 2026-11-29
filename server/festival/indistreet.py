"""Indistreet festival timetable scraper for Next.js RSC pages."""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/festival", tags=["festival"])
MAX_HTML_BYTES = 5_000_000
INDISTREET_HOSTS = {"indistreet.com", "www.indistreet.com"}


def _extract_call_argument(text: str, opening_paren: int) -> str | None:
    """Extract a balanced function-call argument while respecting JS strings."""
    depth = 0
    in_string = False
    escaped = False

    for index in range(opening_paren, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[opening_paren + 1:index]

    return None


def parse_indistreet_html(html: str) -> list[dict]:
    """Decode Next.js Flight payloads and extract performance records."""
    decoder = json.JSONDecoder()
    chunks: list[str] = []

    marker = "self.__next_f.push"
    for match in re.finditer(re.escape(marker) + r"\(", html):
        payload = _extract_call_argument(html, match.start() + len(marker))
        if not payload:
            continue
        try:
            data = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], str):
            chunks.append(data[1])

    performances: dict[str, dict] = {}
    for chunk in chunks:
        position = 0
        while True:
            start = chunk.find('{"date":', position)
            if start < 0:
                break
            try:
                record, consumed = decoder.raw_decode(chunk[start:])
            except json.JSONDecodeError:
                position = start + 1
                continue

            position = start + consumed
            if not isinstance(record, dict):
                continue
            gig = record.get("gig")
            item = record.get("item")
            if not isinstance(gig, dict) or not isinstance(item, dict):
                continue
            if item.get("type") != "PERFORMANCE":
                continue

            artists = item.get("artists") or []
            artist_names = [
                artist.get("defaultName", "").strip()
                for artist in artists
                if isinstance(artist, dict) and artist.get("defaultName")
            ]
            if not artist_names:
                continue

            performance_id = str(item.get("documentId") or "")
            key = performance_id or f"{record.get('date')}|{gig.get('stageName')}|{item.get('startTime')}|{','.join(artist_names)}"
            performances[key] = {
                "date": record.get("date"),
                "start_time": item.get("startTime"),
                "end_time": item.get("endTime"),
                "stage": gig.get("stageName") or gig.get("title") or "Unknown stage",
                "artists": artist_names,
                "order": item.get("order"),
            }

    return sorted(
        performances.values(),
        key=lambda row: (row.get("date") or "", row.get("start_time") or "", row.get("stage") or ""),
    )


class IndistreetTimetableRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)



async def fetch_indistreet_timetable(url: str) -> dict:
    """Fetch and parse a public Indistreet timetable URL."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in INDISTREET_HOSTS:
        raise HTTPException(status_code=422, detail="Only https://indistreet.com festival pages are supported.")

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0),
            follow_redirects=True,
            headers={"User-Agent": "PocketSpotifyAssistant/0.4"},
        ) as client:
            response = await client.get(url)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Indistreet 페이지를 가져오지 못했습니다.") from exc

    if response.url.host not in INDISTREET_HOSTS:
        raise HTTPException(status_code=422, detail="Unexpected redirect outside Indistreet.")
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Indistreet 페스티벌 페이지를 찾지 못했습니다.")
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Indistreet 응답 오류: HTTP {response.status_code}")
    if len(response.content) > MAX_HTML_BYTES:
        raise HTTPException(status_code=413, detail="Indistreet 페이지가 너무 큽니다.")

    performances = parse_indistreet_html(response.text)
    if not performances:
        raise HTTPException(status_code=404, detail="페이지에서 공연 타임테이블을 찾지 못했습니다.")

    title_match = re.search(r"<title[^>]*>(.*?)</title>", response.text, re.IGNORECASE | re.DOTALL)
    title = re.sub(r"\\s+", " ", title_match.group(1)).strip() if title_match else "Indistreet Festival"
    return {
        "festival_name": title,
        "source_url": str(response.url),
        "source": "Indistreet",
        "performances": performances,
        "performance_count": len(performances),
    }

@router.post("/indistreet/timetable")
async def get_indistreet_timetable(payload: IndistreetTimetableRequest):
    """Fetch an Indistreet festival page and return its structured timetable."""
    return await fetch_indistreet_timetable(payload.url)


class _ProgramLinkParser(HTMLParser):
    """Collect program-card links and their visible text."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self._current = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self._current = {"href": href, "text": []}

    def handle_data(self, data):
        if self._current is not None:
            self._current["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._current is not None:
            self.links.append({
                "href": self._current["href"],
                "title": " ".join(" ".join(self._current["text"]).split()),
            })
            self._current = None


class IndistreetFestivalSearchRequest(BaseModel):
    festival_name: str = Field(min_length=2, max_length=120)
    year: int | None = Field(default=None, ge=1950, le=2100)


@router.post("/indistreet/search")
async def search_indistreet_festivals(payload: IndistreetFestivalSearchRequest):
    """Search Indistreet's public program index by festival name."""
    index_url = "https://indistreet.com/en/programs"
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(20.0),
            follow_redirects=True,
            headers={"User-Agent": "PocketSpotifyAssistant/0.5"},
        ) as client:
            response = await client.get(index_url)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Indistreet 페스티벌 목록을 가져오지 못했습니다.") from exc

    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Indistreet 응답 오류: HTTP {response.status_code}")

    parser = _ProgramLinkParser()
    parser.feed(response.text)
    query = re.sub(r"[^a-z0-9가-힣]", "", payload.festival_name.casefold())
    candidates = {}
    for link in parser.links:
        href = urljoin(index_url, link["href"])
        parsed = urlparse(href)
        match = re.fullmatch(r"/(?:en/)?programs/([^/]+)/?", parsed.path)
        if not match:
            continue
        slug = match.group(1)
        if slug in {"", "new"}:
            continue
        title = link["title"]
        normalized = re.sub(r"[^a-z0-9가-힣]", "", title.casefold())
        if not normalized:
            continue
        if payload.year and str(payload.year) not in (title + " " + slug):
            continue
        if query in normalized or normalized in query:
            score = 1.0
        else:
            score = SequenceMatcher(None, query, normalized).ratio()
        if score < 0.48:
            continue
        timetable_url = href.rstrip("/") + "/timetable"
        candidates[timetable_url] = {
            "festival_name": title or slug,
            "program_url": href,
            "timetable_url": timetable_url,
            "score": round(score, 3),
        }

    ranked = sorted(candidates.values(), key=lambda item: item["score"], reverse=True)[:10]
    if not ranked:
        raise HTTPException(
            status_code=404,
            detail="Indistreet에서 해당 페스티벌을 찾지 못했습니다. 이름이나 연도를 확인해 주세요.",
        )
    return {
        "query": payload.festival_name,
        "candidates": ranked,
        "auto_selected": ranked[0] if len(ranked) == 1 or ranked[0]["score"] >= 0.92 else None,
        "source": "Indistreet",
        "source_url": index_url,
    }

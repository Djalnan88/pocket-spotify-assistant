"""Direct concert and setlist endpoints."""
import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from server.setlist.client import setlist_get
from server.setlist.matcher import match_song
from server.setlist.parser import extract_songs, summarize_setlist

router = APIRouter(prefix="/setlists", tags=["setlists"])


@router.get("/search")
async def search_setlists(
    artist: str | None = Query(None, min_length=1, max_length=100),
    city: str | None = Query(None, min_length=1, max_length=80),
    venue: str | None = Query(None, min_length=1, max_length=100),
    date: str | None = Query(None, pattern=r"^\d{2}-\d{2}-\d{4}$"),
    year: int | None = Query(None, ge=1950, le=2100),
    page: int = Query(1, ge=1, le=20),
):
    """Search concerts. Date format: dd-MM-yyyy."""
    if not any([artist, city, venue, date, year]):
        raise HTTPException(status_code=422, detail="검색 조건을 하나 이상 입력해 주세요.")
    params: dict[str, Any] = {"p": page}
    if artist:
        params["artistName"] = artist
    if city:
        params["cityName"] = city
    if venue:
        params["venueName"] = venue
    if date:
        params["date"] = date
    if year:
        params["year"] = year
    result = await setlist_get("/search/setlists", params)
    items = result.get("setlist") or []
    return {
        "total": result.get("total", 0),
        "page": result.get("page", page),
        "setlists": [summarize_setlist(item) for item in items],
        "attribution": "https://www.setlist.fm/",
    }


@router.get("/{setlist_id}")
async def get_setlist(setlist_id: str):
    """Fetch a complete setlist and preserve the original song order."""
    if not setlist_id or len(setlist_id) > 32:
        raise HTTPException(status_code=422, detail="셋리스트 정보가 올바르지 않습니다.")
    item = await setlist_get(f"/setlist/{setlist_id}")
    return {
        **summarize_setlist(item),
        "songs": extract_songs(item),
        "source_url": item.get("url") or "https://www.setlist.fm/",
        "attribution": "https://www.setlist.fm/",
    }



@router.get("/{setlist_id}")
async def get_setlist(setlist_id: str):
    """Fetch a complete setlist and preserve the original song order."""
    if not setlist_id or len(setlist_id) > 32:
        raise HTTPException(status_code=422, detail="셋리스트 정보가 올바르지 않습니다.")
    item = await setlist_get(f"/setlist/{setlist_id}")
    return {
        **summarize_setlist(item),
        "songs": extract_songs(item),
        "source_url": item.get("url") or "https://www.setlist.fm/",
        "attribution": "https://www.setlist.fm/",
    }



def _as_setlist_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _normalise_name(value: str) -> str:
    """Backward-compatible helper used by existing tests."""
    return normalize_name(value)


def _belongs_to_festival(item: dict[str, Any], festival_name: str) -> bool:
    return score_festival_match(item, festival_name) >= 0.86


async def _search_artist_candidates(artist: str, year: int | None):
    """Fetch every available artist/year search page and return deduplicated setlists."""
    params: dict[str, Any] = {"artistName": artist}
    if year:
        params["year"] = year

    candidates: dict[str, dict[str, Any]] = {}
    # setlist.fm exposes paginated search results. Twenty pages is the API's
    # documented upper bound and avoids silently dropping later performances.
    for page in range(1, 21):
        try:
            result = await setlist_get("/search/setlists", {**params, "p": page})
        except HTTPException as exc:
            if exc.status_code == 404:
                break
            raise
        items = _as_setlist_list(result.get("setlist"))
        for item in items:
            item_id = str(item.get("id") or "")
            if item_id:
                candidates[item_id] = item
        total = int(result.get("total") or 0)
        if not items or page * len(items) >= total:
            break

    def date_key(item: dict[str, Any]):
        try:
            return datetime.strptime(str(item.get("eventDate") or ""), "%d-%m-%Y")
        except ValueError:
            return datetime.min

    ranked = sorted(candidates.values(), key=date_key, reverse=True)
    return [summarize_setlist(item) for item in ranked[:30]]



async def _search_artist_candidates(artist: str, year: int | None):
    """Fetch every available artist/year search page and return deduplicated setlists."""
    params: dict[str, Any] = {"artistName": artist}
    if year:
        params["year"] = year

    candidates: dict[str, dict[str, Any]] = {}
    # setlist.fm exposes paginated search results. Twenty pages is the API's
    # documented upper bound and avoids silently dropping later performances.
    for page in range(1, 21):
        try:
            result = await setlist_get("/search/setlists", {**params, "p": page})
        except HTTPException as exc:
            if exc.status_code == 404:
                break
            raise
        items = _as_setlist_list(result.get("setlist"))
        for item in items:
            item_id = str(item.get("id") or "")
            if item_id:
                candidates[item_id] = item
        total = int(result.get("total") or 0)
        if not items or page * len(items) >= total:
            break

    def date_key(item: dict[str, Any]):
        try:
            return datetime.strptime(str(item.get("eventDate") or ""), "%d-%m-%Y")
        except ValueError:
            return datetime.min

    ranked = sorted(candidates.values(), key=date_key, reverse=True)
    return [summarize_setlist(item) for item in ranked[:30]]



class ConcertSearchRequest(BaseModel):
    artist: str = Field(min_length=1, max_length=100)
    year: int | None = Field(default=None, ge=1950, le=2100)


@router.post("/concert/by-artist/search")
async def search_artist_concerts(payload: ConcertSearchRequest):
    """Search setlist.fm directly for an artist's concert performances."""
    artist = payload.artist.strip()
    if not artist:
        raise HTTPException(status_code=422, detail="아티스트 이름을 입력해 주세요.")
    candidates = await _search_artist_candidates(artist, payload.year)
    return {
        "artist": artist,
        "year": payload.year,
        "status": "candidates_found" if candidates else "setlist_not_found",
        "candidates": candidates,
        "selection_required": True,
        "attribution": "https://www.setlist.fm/",
    }


class ConcertSelectionRequest(BaseModel):
    artist: str = Field(min_length=1, max_length=100)
    setlist_id: str = Field(min_length=6, max_length=32)


@router.post("/concert/selected-preview")
async def preview_selected_concert(request: Request, payload: ConcertSelectionRequest):
    """Match songs from one user-selected artist concert against Spotify."""
    artist = payload.artist.strip()
    if not artist:
        raise HTTPException(status_code=422, detail="아티스트 이름을 입력해 주세요.")
    if not re.fullmatch(r"[a-fA-F0-9]{6,32}", payload.setlist_id):
        raise HTTPException(status_code=422, detail="셋리스트 정보가 올바르지 않습니다.")

    try:
        setlist = await setlist_get(f"/setlist/{payload.setlist_id}")
    except HTTPException as exc:
        if exc.status_code == 404:
            raise HTTPException(status_code=422, detail="선택한 셋리스트를 찾을 수 없습니다.") from exc
        raise

    summary = summarize_setlist(setlist)
    songs = []
    matched, missing, review = [], [], []
    for song in extract_songs(setlist):
        result = await match_song(request, song["title"], artist)
        record = {**song, "artist": artist, "setlist_url": summary.get("url")}
        if result["status"] == "matched":
            entry = {**record, **result["track"], "match_score": result["score"], "status": "matched"}
            matched.append(entry)
        elif result["status"] == "review":
            entry = {**record, "candidate": result["candidate"], "match_score": result["score"], "status": "review"}
            review.append(entry)
        else:
            entry = {**record, "status": "missing"}
            missing.append(entry)
        songs.append(entry)

    performance = {
        "artist": artist,
        "status": "found",
        "event_date": summary.get("event_date"),
        "venue": summary.get("venue"),
        "city": summary.get("city"),
        "songs": songs,
        "setlist_url": summary.get("url"),
    }
    return {
        "concert_name": f'{artist} · {summary.get("event_date") or "공연"}',
        "artist": artist,
        "performances": [performance],
        "matched_tracks": matched,
        "needs_review": review,
        "missing_tracks": missing,
        "playlist_track_uris": [track["uri"] for track in matched],
        "attribution": "https://www.setlist.fm/",
    }


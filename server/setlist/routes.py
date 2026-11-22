"""Concert, festival timetable, and setlist endpoints."""
import asyncio
import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from server.setlist.client import setlist_get, setlist_page_title
from server.setlist.matcher import match_song
from server.setlist.parser import extract_songs, summarize_setlist
from server.setlist.nl_parser import parse_festival_request
from server.setlist.festival_matcher import festival_search_names, normalize_name, score_festival_match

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
        raise HTTPException(status_code=422, detail="Provide at least one search filter.")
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
        raise HTTPException(status_code=422, detail="Invalid setlist id.")
    item = await setlist_get(f"/setlist/{setlist_id}")
    return {
        **summarize_setlist(item),
        "songs": extract_songs(item),
        "source_url": item.get("url") or "https://www.setlist.fm/",
        "attribution": "https://www.setlist.fm/",
    }


class NaturalFestivalRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


@router.post("/festival/parse-request")
async def parse_natural_festival_request(payload: NaturalFestivalRequest):
    """Parse a Korean festival playlist request using deterministic rules."""
    return parse_festival_request(payload.text)


class FestivalArtistsRequest(BaseModel):
    festival_name: str = Field(min_length=1, max_length=120)
    artists: list[str] = Field(min_length=1, max_length=30)
    year: int | None = Field(default=None, ge=1950, le=2100)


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


async def _find_festival_setlist(artist: str, festival_name: str, year: int | None):
    """Return a confident match, or ranked artist/year candidates for user review."""
    base_params: dict[str, Any] = {"artistName": artist, "p": 1}
    if year:
        base_params["year"] = year

    search_params_list = [
        {**base_params, "venueName": name}
        for name in festival_search_names(festival_name)
    ]
    search_params_list.append(base_params)

    candidates: dict[str, dict[str, Any]] = {}
    for search_index, search_params in enumerate(search_params_list):
        page_limit = 1 if search_index < len(search_params_list) - 1 else 5
        for page in range(1, page_limit + 1):
            params = {**search_params, "p": page}
            try:
                result = await setlist_get("/search/setlists", params)
            except HTTPException as exc:
                if exc.status_code == 404:
                    break
                raise
            items = _as_setlist_list(result.get("setlist"))
            for item in items:
                item_id = str(item.get("id") or "")
                if not item_id:
                    continue
                score = score_festival_match(item, festival_name)
                previous = candidates.get(item_id)
                if previous is None or score > previous["_festival_score"]:
                    candidates[item_id] = {**item, "_festival_score": score}
            total = int(result.get("total") or 0)
            if not items or page * len(items) >= total:
                break

    if not candidates:
        return None

    # The API search record often exposes only the stage/venue. Fetch the
    # public performance page title to identify the festival itself.
    page_semaphore = asyncio.Semaphore(5)

    async def enrich_page_title(item: dict[str, Any]) -> None:
        url = item.get("url")
        if not url:
            return
        async with page_semaphore:
            title = await setlist_page_title(str(url))
        if title:
            item["_page_title"] = title
            item["_festival_score"] = score_festival_match(item, festival_name)

    await asyncio.gather(*(enrich_page_title(item) for item in candidates.values()))

    ranked = sorted(
        candidates.values(),
        key=lambda item: (
            item["_festival_score"],
            str(item.get("eventDate") or ""),
        ),
        reverse=True,
    )
    confident = [item for item in ranked if item["_festival_score"] >= 0.86]
    if confident:
        best = dict(confident[0])
        best.pop("_festival_score", None)
        return {"status": "found", "setlist": best, "candidates": []}

    # Artist/year results exist, but setlist.fm did not expose enough festival
    # metadata to safely identify which concert belongs to the requested event.
    review_candidates = []
    for item in ranked[:8]:
        summary = summarize_setlist(item)
        review_candidates.append({
            **summary,
            "festival_match_score": round(item["_festival_score"], 3),
        })
    return {"status": "uncertain", "setlist": None, "candidates": review_candidates}

@router.post("/festival/by-artists/preview")
async def preview_festival_by_artists(request: Request, payload: FestivalArtistsRequest):
    """Build a festival playlist in the exact artist order supplied by the user."""
    artists = [artist.strip() for artist in payload.artists if artist.strip()]
    if not artists:
        raise HTTPException(status_code=422, detail="Provide at least one artist name.")

    matched, missing_tracks, review = [], [], []
    performances = []
    missing_artists = []
    uncertain_artists = []

    for artist in artists:
        search_result = await _find_festival_setlist(artist, payload.festival_name, payload.year)
        if not search_result:
            missing_artists.append({
                "artist": artist,
                "status": "setlist_not_found",
                "message": "해당 아티스트와 연도의 셋리스트 검색 결과가 없습니다.",
            })
            performances.append({
                "artist": artist,
                "status": "setlist_not_found",
                "songs": [],
                "setlist_url": None,
                "candidates": [],
            })
            continue
        if search_result["status"] == "uncertain":
            uncertain_artists.append({
                "artist": artist,
                "status": "festival_match_uncertain",
                "candidates": search_result["candidates"],
            })
            performances.append({
                "artist": artist,
                "status": "festival_match_uncertain",
                "songs": [],
                "setlist_url": None,
                "candidates": search_result["candidates"],
            })
            continue

        setlist = search_result["setlist"]
        summary = summarize_setlist(setlist)
        songs = []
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
                missing_tracks.append(entry)
            songs.append(entry)

        performances.append({
            "artist": artist,
            "status": "found",
            "event_date": summary.get("event_date"),
            "venue": summary.get("venue"),
            "songs": songs,
            "setlist_url": summary.get("url"),
        })

    return {
        "festival_name": payload.festival_name,
        "year": payload.year,
        "ordering": "user_artist_order",
        "performances": performances,
        "missing_artists": missing_artists,
        "uncertain_artists": uncertain_artists,
        "matched_tracks": matched,
        "needs_review": review,
        "missing_tracks": missing_tracks,
        "playlist_track_uris": [track["uri"] for track in matched],
        "attribution": "https://www.setlist.fm/",
        "note": "Artists and songs retain the order supplied by the user. Only high-confidence Spotify matches are included.",
    }


class TimetableLine(BaseModel):
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    stage: str = Field(min_length=1, max_length=80)
    artist: str = Field(min_length=1, max_length=120)


class TimetableParseRequest(BaseModel):
    festival_name: str = Field(min_length=1, max_length=120)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    timezone: str = Field(default="Asia/Seoul", max_length=64)
    text: str = Field(min_length=1, max_length=30000)


def parse_timetable_text(raw: str) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Parse one performance per line: HH:MM | Stage | Artist."""
    entries: list[dict[str, str]] = []
    rejected: list[dict[str, str]] = []
    for line_number, raw_line in enumerate(raw.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [part.strip() for part in re.split(r"\s*[|\t]\s*", line, maxsplit=2)]
        if len(parts) != 3:
            rejected.append({"line": str(line_number), "text": line, "reason": "Use HH:MM | Stage | Artist"})
            continue
        time_value, stage, artist = parts
        if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", time_value):
            rejected.append({"line": str(line_number), "text": line, "reason": "Invalid 24-hour time"})
            continue
        if not stage or not artist:
            rejected.append({"line": str(line_number), "text": line, "reason": "Stage and artist are required"})
            continue
        entries.append({"time": time_value, "stage": stage, "artist": artist})
    entries.sort(key=lambda item: item["time"])
    return entries, rejected


@router.post("/festival/timetable/parse")
async def parse_festival_timetable(payload: TimetableParseRequest):
    """Parse pasted official timetable text without fetching arbitrary URLs."""
    try:
        datetime.strptime(payload.date, "%Y-%m-%d")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid festival date.") from exc
    entries, rejected = parse_timetable_text(payload.text)
    return {
        "festival_name": payload.festival_name,
        "date": payload.date,
        "timezone": payload.timezone,
        "performances": entries,
        "rejected_lines": rejected,
        "accepted_count": len(entries),
        "source_note": "Parsed from user-provided timetable text. Verify it against the festival's official schedule.",
    }


class FestivalPerformance(BaseModel):
    setlist_id: str = Field(min_length=1, max_length=32)
    start_time: datetime
    stage: str = Field(default="Unknown stage", max_length=80)
    include: bool = True

    @field_validator("start_time")
    @classmethod
    def timezone_required(cls, value: datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("start_time must include a timezone offset.")
        return value


class FestivalPreviewRequest(BaseModel):
    festival_name: str = Field(min_length=1, max_length=120)
    performances: list[FestivalPerformance] = Field(min_length=1, max_length=30)


@router.post("/festival/preview")
async def preview_festival(request: Request, payload: FestivalPreviewRequest):
    """Combine selected artist setlists in schedule order and match Spotify tracks."""
    included = [performance for performance in payload.performances if performance.include]
    if not included:
        raise HTTPException(status_code=422, detail="Select at least one performance.")

    schedule = []
    for performance in included:
        item = await setlist_get(f"/setlist/{performance.setlist_id}")
        schedule.append({
            "start_time": performance.start_time,
            "stage": performance.stage,
            "setlist": item,
            "summary": summarize_setlist(item),
        })

    schedule.sort(key=lambda row: row["start_time"])
    conflicts = []
    by_time: dict[datetime, list[str]] = {}
    for performance in schedule:
        by_time.setdefault(performance["start_time"], []).append(
            performance["summary"].get("artist") or "Unknown artist"
        )
    for start_time, artists in by_time.items():
        if len(artists) > 1:
            conflicts.append({"start_time": start_time.isoformat(), "performances": artists})

    matched, missing, review = [], [], []
    ordered_performances = []
    for performance in schedule:
        summary = performance["summary"]
        artist = summary.get("artist") or ""
        performance_songs = []
        for song in extract_songs(performance["setlist"]):
            result = await match_song(request, song["title"], artist)
            record = {
                **song,
                "artist": artist,
                "stage": performance["stage"],
                "start_time": performance["start_time"].isoformat(),
                "setlist_url": summary.get("url"),
            }
            if result["status"] == "matched":
                entry = {**record, **result["track"], "match_score": result["score"], "status": "matched"}
                matched.append(entry)
            elif result["status"] == "review":
                entry = {**record, "candidate": result["candidate"], "match_score": result["score"], "status": "review"}
                review.append(entry)
            else:
                entry = {**record, "status": "missing"}
                missing.append(entry)
            performance_songs.append(entry)
        ordered_performances.append({
            "artist": artist,
            "stage": performance["stage"],
            "start_time": performance["start_time"].isoformat(),
            "setlist_url": summary.get("url"),
            "songs": performance_songs,
        })

    return {
        "festival_name": payload.festival_name,
        "ordering": "chronological",
        "performances": ordered_performances,
        "matched_tracks": matched,
        "needs_review": review,
        "missing_tracks": missing,
        "conflicts": conflicts,
        "playlist_track_uris": [track["uri"] for track in matched],
        "attribution": "https://www.setlist.fm/",
        "note": "Only high-confidence matches are included. Review candidates and missing songs before approval.",
    }

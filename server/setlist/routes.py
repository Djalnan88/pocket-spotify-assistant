"""Concert, festival timetable, and setlist endpoints."""
import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from server.setlist.client import setlist_get
from server.setlist.matcher import match_song
from server.setlist.parser import extract_songs, summarize_setlist
from server.setlist.nl_parser import parse_festival_request
from server.setlist.festival_matcher import normalize_name, score_festival_match
from server.festival.indistreet import fetch_indistreet_timetable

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


@router.post("/festival/by-artists/search")
async def search_festival_artist_setlists(payload: FestivalArtistsRequest):
    """Find candidate performances for each artist; never guess which is the festival."""
    artists = [artist.strip() for artist in payload.artists if artist.strip()]
    if not artists:
        raise HTTPException(status_code=422, detail="Provide at least one artist name.")

    results = []
    for artist in artists:
        candidates = await _search_artist_candidates(artist, payload.year)
        results.append({
            "artist": artist,
            "status": "candidates_found" if candidates else "setlist_not_found",
            "candidates": candidates,
        })

    return {
        "festival_name": payload.festival_name,
        "year": payload.year,
        "artists": results,
        "selection_required": True,
        "attribution": "https://www.setlist.fm/",
        "note": "setlist.fm API search results do not reliably identify the festival. Select the correct performance for each artist.",
    }


class FestivalArtistsSelectionRequest(FestivalArtistsRequest):
    selected_setlists: dict[str, str] = Field(default_factory=dict)


@router.post("/festival/by-artists/selected-preview")
async def preview_selected_festival_setlists(request: Request, payload: FestivalArtistsSelectionRequest):
    """Fetch only user-selected performances, then match their songs to Spotify."""
    artists = [artist.strip() for artist in payload.artists if artist.strip()]
    if not artists:
        raise HTTPException(status_code=422, detail="Provide at least one artist name.")

    matched, missing_tracks, review = [], [], []
    performances = []
    not_selected = []

    for artist in artists:
        setlist_id = payload.selected_setlists.get(artist)
        if not setlist_id:
            not_selected.append(artist)
            performances.append({
                "artist": artist,
                "status": "not_selected",
                "songs": [],
                "setlist_url": None,
            })
            continue

        if not re.fullmatch(r"[a-fA-F0-9]{6,32}", setlist_id):
            raise HTTPException(status_code=422, detail=f"Invalid setlist id for {artist}.")

        try:
            setlist = await setlist_get(f"/setlist/{setlist_id}")
        except HTTPException as exc:
            if exc.status_code == 404:
                raise HTTPException(status_code=422, detail=f"Selected setlist no longer exists: {artist}.") from exc
            raise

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
            "city": summary.get("city"),
            "songs": songs,
            "setlist_url": summary.get("url"),
        })

    return {
        "festival_name": payload.festival_name,
        "year": payload.year,
        "ordering": "user_artist_order",
        "performances": performances,
        "not_selected_artists": not_selected,
        "matched_tracks": matched,
        "needs_review": review,
        "missing_tracks": missing_tracks,
        "playlist_track_uris": [track["uri"] for track in matched],
        "attribution": "https://www.setlist.fm/",
        "note": "Only user-selected performances are used. Artists and songs retain the supplied order.",
    }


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
        raise HTTPException(status_code=422, detail="Invalid setlist id.")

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


class IndistreetFestivalSearchRequest(BaseModel):
    timetable_url: str = Field(min_length=1, max_length=2000)
    artists: list[str] = Field(min_length=1, max_length=30)


@router.post("/festival/by-timetable/search")
async def search_festival_setlists_by_timetable(payload: IndistreetFestivalSearchRequest):
    """Match timetable performances to setlist.fm records on the exact performance date."""
    timetable = await fetch_indistreet_timetable(payload.timetable_url)
    requested_artists = [artist.strip() for artist in payload.artists if artist.strip()]
    if not requested_artists:
        raise HTTPException(status_code=422, detail="Provide at least one artist name.")

    schedule_by_artist: dict[str, list[dict[str, Any]]] = {}
    for performance in timetable["performances"]:
        for timetable_artist in performance["artists"]:
            key = normalize_name(timetable_artist)
            schedule_by_artist.setdefault(key, []).append(performance)

    results = []
    auto_selected: dict[str, str] = {}
    for artist in requested_artists:
        scheduled = schedule_by_artist.get(normalize_name(artist), [])
        if not scheduled:
            results.append({
                "artist": artist,
                "status": "not_in_timetable",
                "timetable_performance": None,
                "candidates": [],
            })
            continue

        # An artist may appear more than once in a festival schedule.
        # First try setlist.fm's exact-date filter. Some API responses omit
        # valid results for this filter, so fall back to artist+year search
        # and apply the exact date constraint locally.
        artist_candidates: dict[str, dict[str, Any]] = {}
        schedule_details = []
        scheduled_dates: set[str] = set()
        scheduled_years: set[int] = set()
        for performance in scheduled:
            try:
                parsed_date = datetime.strptime(performance["date"], "%Y-%m-%d")
                event_date = parsed_date.strftime("%d-%m-%Y")
            except (KeyError, TypeError, ValueError):
                continue

            schedule_details.append(performance)
            scheduled_dates.add(event_date)
            scheduled_years.add(parsed_date.year)
            try:
                response = await setlist_get("/search/setlists", {
                    "artistName": artist,
                    "date": event_date,
                    "p": 1,
                })
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                response = {}

            for item in _as_setlist_list(response.get("setlist")):
                summary = summarize_setlist(item)
                if summary.get("event_date") != event_date:
                    continue
                item_artist = normalize_name(summary.get("artist") or "")
                if item_artist and item_artist != normalize_name(artist):
                    continue
                if summary.get("id"):
                    artist_candidates[summary["id"]] = summary

        # Fallback: search by artist and year (a query pattern that has
        # worked reliably with setlist.fm), then keep only dates in this
        # artist's actual timetable entries.
        if not artist_candidates:
            for year in sorted(scheduled_years):
                year_candidates = await _search_artist_candidates(artist, year)
                for summary in year_candidates:
                    if summary.get("event_date") not in scheduled_dates:
                        continue
                    item_artist = normalize_name(summary.get("artist") or "")
                    if item_artist and item_artist != normalize_name(artist):
                        continue
                    if summary.get("id"):
                        artist_candidates[summary["id"]] = summary

        candidates = sorted(
            artist_candidates.values(),
            key=lambda item: datetime.strptime(item["event_date"], "%d-%m-%Y")
            if item.get("event_date") else datetime.min,
        )
        selected_id = candidates[0]["id"] if len(candidates) == 1 else None
        if selected_id:
            auto_selected[artist] = selected_id

        results.append({
            "artist": artist,
            "status": "auto_match" if selected_id else ("ambiguous" if candidates else "setlist_not_found"),
            "timetable_performance": schedule_details,
            "candidates": candidates,
            "auto_selected_id": selected_id,
        })

    return {
        "festival_name": timetable["festival_name"],
        "source_url": timetable["source_url"],
        "source": timetable["source"],
        "performance_count": timetable["performance_count"],
        "artists": results,
        "auto_selected_setlists": auto_selected,
        "selection_required": any(len(row["candidates"]) != 1 for row in results),
        "attribution": "https://www.setlist.fm/",
        "note": "Candidates are restricted to the exact timetable performance date. A unique result is preselected; multiple or missing results require review.",
    }


class FestivalAutoPreviewRequest(BaseModel):
    timetable_url: str = Field(min_length=1, max_length=2000)


@router.post("/festival/auto-preview")
async def auto_preview_festival_playlist(request: Request, payload: FestivalAutoPreviewRequest):
    """Automatically collect all timetable artists and high-confidence Spotify matches."""
    timetable = await fetch_indistreet_timetable(payload.timetable_url)
    schedule = sorted(
        timetable["performances"],
        key=lambda row: (row.get("date") or "", row.get("start_time") or "", row.get("stage") or ""),
    )

    performances = []
    matched_tracks = []
    missing_artists = []
    unmatched_songs = []
    seen_artists = set()

    for scheduled in schedule:
        try:
            event_date = datetime.strptime(scheduled["date"], "%Y-%m-%d").strftime("%d-%m-%Y")
        except (KeyError, ValueError):
            continue

        for artist in scheduled.get("artists", []):
            artist_key = normalize_name(artist)
            if not artist_key:
                continue
            # Preserve separate performances by the same artist if they occur on different dates/stages.
            try:
                response = await setlist_get("/search/setlists", {
                    "artistName": artist,
                    "date": event_date,
                    "p": 1,
                })
            except HTTPException as exc:
                if exc.status_code == 404:
                    response = {}
                else:
                    raise

            candidates = []
            for item in _as_setlist_list(response.get("setlist")):
                summary = summarize_setlist(item)
                if summary.get("event_date") != event_date:
                    continue
                if normalize_name(summary.get("artist") or "") != artist_key:
                    continue
                candidates.append((item, summary))

            chosen = None
            if len(candidates) == 1:
                chosen = candidates[0]
            elif len(candidates) > 1:
                stage_key = normalize_name(scheduled.get("stage") or "")
                venue_matches = [
                    pair for pair in candidates
                    if stage_key and stage_key in normalize_name(pair[1].get("venue") or "")
                ]
                if len(venue_matches) == 1:
                    chosen = venue_matches[0]

            if not chosen:
                if artist_key not in seen_artists:
                    missing_artists.append({
                        "artist": artist,
                        "date": scheduled.get("date"),
                        "stage": scheduled.get("stage"),
                        "reason": "setlist_not_found" if not candidates else "ambiguous_setlist",
                    })
                    seen_artists.add(artist_key)
                continue

            setlist, summary = chosen
            song_entries = []
            for song in extract_songs(setlist):
                result = await match_song(request, song["title"], artist)
                if result["status"] == "matched":
                    entry = {
                        **song,
                        **result["track"],
                        "artist": artist,
                        "event_date": event_date,
                        "stage": scheduled.get("stage"),
                        "setlist_url": summary.get("url"),
                        "status": "matched",
                    }
                    matched_tracks.append(entry)
                    song_entries.append(entry)
                else:
                    unmatched_songs.append({
                        "artist": artist,
                        "title": song["title"],
                        "status": result["status"],
                    })

            performances.append({
                "artist": artist,
                "event_date": event_date,
                "start_time": scheduled.get("start_time"),
                "stage": scheduled.get("stage"),
                "setlist_url": summary.get("url"),
                "matched_song_count": len(song_entries),
            })

    return {
        "festival_name": timetable["festival_name"],
        "source_url": timetable["source_url"],
        "performances": performances,
        "matched_tracks": matched_tracks,
        "missing_artists": missing_artists,
        "unmatched_songs": unmatched_songs,
        "performance_count": len(schedule),
        "artist_count": len({normalize_name(name) for row in schedule for name in row.get("artists", [])}),
        "ordering": "chronological",
        "attribution": "https://www.setlist.fm/",
    }

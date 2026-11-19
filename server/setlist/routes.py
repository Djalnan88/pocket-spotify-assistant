"""Concert and festival setlist endpoints."""
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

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
        raise HTTPException(status_code=422, detail="Provide at least one search filter.")
    params: dict[str, Any] = {"p": page}
    if artist: params["artistName"] = artist
    if city: params["cityName"] = city
    if venue: params["venueName"] = venue
    if date: params["date"] = date
    if year: params["year"] = year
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
    """Combine selected artist setlists in verified schedule order and match songs."""
    included = [p for p in payload.performances if p.include]
    if not included:
        raise HTTPException(status_code=422, detail="Select at least one performance.")

    # Fetch sequentially to avoid bursting setlist.fm's API.
    schedule = []
    for performance in included:
        item = await setlist_get(f"/setlist/{performance.setlist_id}")
        summary = summarize_setlist(item)
        schedule.append({
            "start_time": performance.start_time,
            "stage": performance.stage,
            "setlist": item,
            "summary": summary,
        })

    schedule.sort(key=lambda row: row["start_time"])
    conflicts = []
    for index in range(1, len(schedule)):
        if schedule[index]["start_time"] == schedule[index - 1]["start_time"]:
            conflicts.append({
                "start_time": schedule[index]["start_time"].isoformat(),
                "performances": [
                    schedule[index - 1]["summary"]["artist"],
                    schedule[index]["summary"]["artist"],
                ],
            })

    matched, missing, review = [], [], []
    ordered_performances = []
    for performance in schedule:
        summary = performance["summary"]
        artist = summary.get("artist") or ""
        songs = extract_songs(performance["setlist"])
        performance_songs = []
        for song in songs:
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
                performance_songs.append(entry)
            elif result["status"] == "review":
                entry = {**record, "candidate": result["candidate"], "match_score": result["score"], "status": "review"}
                review.append(entry)
                performance_songs.append(entry)
            else:
                entry = {**record, "status": "missing"}\n                missing.append(entry)\n                performance_songs.append(entry)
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
        "note": "Only high-confidence Spotify matches are included in playlist_track_uris. Review candidates and missing songs before approval.",
    }

"""Normalize setlist.fm responses into ordered performance records."""
from typing import Any


def _get_sets(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Support setlist.fm's documented nested 'sets.set' shape and legacy flat 'set'."""
    sets_data = item.get("sets")
    if isinstance(sets_data, dict):
        value = sets_data.get("set") or []
    else:
        value = item.get("set") or []
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return value
    return []


def summarize_setlist(item: dict[str, Any]) -> dict[str, Any]:
    artist = item.get("artist") or {}
    venue = item.get("venue") or {}
    city = venue.get("city") or {}
    return {
        "id": item.get("id"),
        "artist": artist.get("name"),
        "artist_mbid": artist.get("mbid"),
        "event_date": item.get("eventDate"),
        "venue": venue.get("name"),
        "city": city.get("name"),
        "country": (city.get("country") or {}).get("name"),
        "tour": (item.get("tour") or {}).get("name"),
        "url": item.get("url") or "https://www.setlist.fm/",
        "song_count": sum(len((part or {}).get("song") or []) for part in _get_sets(item)),
    }


def extract_songs(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Flatten sets in the exact order supplied by setlist.fm."""
    songs: list[dict[str, Any]] = []
    for set_index, part in enumerate(_get_sets(item), start=1):
        for song_index, song in enumerate(part.get("song") or [], start=1):
            title = (song.get("name") or "").strip()
            if not title:
                continue
            songs.append({
                "title": title,
                "set_name": part.get("name") or f"Set {set_index}",
                "set_index": set_index,
                "position": song_index,
                "tape": bool(song.get("tape", False)),
                "cover_artist": (song.get("cover") or {}).get("name"),
                "info": song.get("info"),
            })
    return songs

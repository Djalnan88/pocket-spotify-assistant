"""Conservative deterministic matching of setlist songs to Spotify tracks."""
import re
from difflib import SequenceMatcher

from fastapi import HTTPException, Request

from server.spotify.client import spotify_get


def _normalize(value: str) -> str:
    value = value.casefold()
    value = re.sub(r"\\([^)]*\\)", " ", value)
    value = re.sub(r"[^a-z0-9가-힣]+", " ", value)
    return " ".join(value.split())


def _similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, _normalize(left), _normalize(right)).ratio()


async def match_song(request: Request, title: str, artist: str) -> dict:
    query = f'track:"{title}" artist:"{artist}"'
    try:
        result = await spotify_get(request, "/search", params={
            "q": query, "type": "track", "limit": 10,
        })
    except HTTPException:
        raise
    tracks = (result.get("tracks") or {}).get("items") or []
    ranked = []
    for track in tracks:
        track_title = track.get("name") or ""
        artists = [a.get("name", "") for a in track.get("artists") or []]
        title_score = _similarity(title, track_title)
        artist_score = max((_similarity(artist, a) for a in artists), default=0.0)
        score = 0.72 * title_score + 0.28 * artist_score
        ranked.append((score, track, title_score, artist_score))
    ranked.sort(key=lambda x: x[0], reverse=True)
    if not ranked:
        return {"status": "missing", "source_title": title, "source_artist": artist}
    score, track, title_score, artist_score = ranked[0]
    if score < 0.78 or title_score < 0.72 or artist_score < 0.45:
        return {
            "status": "review",
            "source_title": title,
            "source_artist": artist,
            "score": round(score, 3),
            "candidate": {
                "uri": track.get("uri"),
                "name": track.get("name"),
                "artist_names": ", ".join(a.get("name", "") for a in track.get("artists") or []),
                "spotify_url": (track.get("external_urls") or {}).get("spotify"),
            },
        }
    return {
        "status": "matched",
        "source_title": title,
        "source_artist": artist,
        "score": round(score, 3),
        "track": {
            "uri": track.get("uri"),
            "name": track.get("name"),
            "artist_names": ", ".join(a.get("name", "") for a in track.get("artists") or []),
            "spotify_url": (track.get("external_urls") or {}).get("spotify"),
        },
    }

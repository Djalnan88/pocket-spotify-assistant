"""Conservative festival-name matching for setlist.fm records."""
import re
import unicodedata
from difflib import SequenceMatcher


def normalize_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value or "")).casefold()
    return re.sub(r"[^a-z0-9가-힣]", "", value)


# Known alternate spellings. Keep aliases explicit: fuzzy matching alone can
# confuse unrelated festivals with short or generic names.
_ALIAS_GROUPS = [
    ("pentaport", "펜타포트", "인천 펜타포트", "인천 펜타포트 록 페스티벌",
     "pentaport rock festival", "incheon pentaport rock festival",
     "monster energy stage", "kb kookmin card stage"),
    ("seoul jazz festival", "서울재즈페스티벌", "서울 재즈 페스티벌",
     "seoul jazz fest", "sjf"),
    ("busan international rock festival", "부산국제록페스티벌",
     "부산 국제 록 페스티벌", "부산록페스티벌", "busan rock festival"),
    ("grand mint festival", "그랜드 민트 페스티벌", "그민페", "gmf"),
    ("beautiful mint life", "뷰티풀 민트 라이프", "뷰민라", "bml"),
    ("dmz peace train", "디엠지 피스트레인", "dmz 피스트레인", "peace train festival"),
    ("jisan valley rock festival", "지산 밸리 록 페스티벌", "지산밸리록페스티벌"),
    ("have a nice day", "해브 어 나이스 데이", "핸데"),
]
_ALIAS_LOOKUP = {}
for group in _ALIAS_GROUPS:
    for alias in group:
        _ALIAS_LOOKUP.setdefault(normalize_name(alias), set()).update(
            normalize_name(value) for value in group
        )


def festival_search_names(query: str) -> list[str]:
    """Return user spelling plus known aliases, preserving stable order."""
    normalized = normalize_name(query)
    names = [query.strip()]
    aliases = _ALIAS_LOOKUP.get(normalized, set())
    for group in _ALIAS_GROUPS:
        if normalized in {normalize_name(value) for value in group}:
            names.extend(group)
            break
    result, seen = [], set()
    for name in names:
        key = normalize_name(name)
        if key and key not in seen:
            result.append(name)
            seen.add(key)
    return result


def _names_for_item(item: dict) -> list[tuple[str, float]]:
    festival = item.get("festival") or {}
    venue = item.get("venue") or {}
    festival_name = festival.get("name", "") if isinstance(festival, dict) else str(festival)
    venue_name = venue.get("name", "") if isinstance(venue, dict) else str(venue)
    values = []
    if festival_name:
        values.append((str(festival_name), 0.04))
    if venue_name:
        values.append((str(venue_name), 0.0))
    return values


def score_festival_match(item: dict, requested_name: str) -> float:
    """Score 0..1 using explicit aliases, normalized equality and conservative similarity."""
    requested = normalize_name(requested_name)
    if not requested:
        return 0.0
    requested_aliases = _ALIAS_LOOKUP.get(requested, {requested})
    best = 0.0
    for candidate_name, source_bonus in _names_for_item(item):
        candidate = normalize_name(candidate_name)
        if not candidate:
            continue
        if candidate in requested_aliases or requested in _ALIAS_LOOKUP.get(candidate, {candidate}):
            score = 1.0
        elif requested in candidate or candidate in requested:
            shorter = min(len(requested), len(candidate))
            score = 0.88 if shorter >= 8 else 0.0
        else:
            similarity = SequenceMatcher(None, requested, candidate).ratio()
            # Token overlap is intentionally not enough on its own.
            score = similarity if similarity >= 0.86 else 0.0
        best = max(best, min(1.0, score + source_bonus))
    return best

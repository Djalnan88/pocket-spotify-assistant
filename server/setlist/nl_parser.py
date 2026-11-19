"""Deterministic Korean request parser for festival playlist requests."""
import re


YEAR_RE = re.compile(r"(?<!\\d)((?:19|20|21)\\d{2})\\s*년?")
FESTIVAL_MARKERS = ("에서", "의", "에서 하는", "페스티벌에서")
REQUEST_END_RE = re.compile(
    r"(?:플레이리스트|플레이 리스트|플리|셋리스트|세트리스트|"
    r"목록|만들어(?:줘|주세요)?|생성해(?:줘|주세요)?|"
    r"추가해(?:줘|주세요)?|부탁해(?:요)?|해줘|해주세요).*$",
    re.IGNORECASE,
)
ARTIST_SPLIT_RE = re.compile(
    r"\\s*(?:,|，|、|\\+|/|&|그리고|및|다음에|그다음에|"
    r"이어서|\\bthen\\b|\\band\\b|랑|이랑|과|와)\\s*",
    re.IGNORECASE,
)


def parse_festival_request(text: str) -> dict:
    """Extract festival, optional year and ordered artist names.

    This parser intentionally uses explicit patterns rather than an LLM.
    It returns a clarification error instead of guessing when the request
    does not contain a recognizable festival marker or artist list.
    """
    original = " ".join((text or "").strip().split())
    if not original:
        return {"ok": False, "error": "요청 문장을 입력해 주세요."}
    if len(original) > 1000:
        return {"ok": False, "error": "요청은 1,000자 이하로 입력해 주세요."}

    year_match = YEAR_RE.search(original)
    year = int(year_match.group(1)) if year_match else None
    working = YEAR_RE.sub(" ", original, count=1)
    working = re.sub(r"\\s+", " ", working).strip()

    marker_match = re.search(r"(.+?)(?:에서|의)\\s*(.+)", working)
    if not marker_match:
        return {
            "ok": False,
            "error": "페스티벌 이름 뒤에 '에서'를 붙여 입력해 주세요. 예: 펜타포트에서 잔나비, 실리카겔 플레이리스트 만들어줘",
        }

    festival_name = marker_match.group(1).strip(" ,.!?。")
    artist_text = marker_match.group(2).strip()
    festival_name = re.sub(r"^(?:올해|이번|다가오는)\\s*", "", festival_name)
    festival_name = re.sub(r"\\s*(?:페스티벌|락페|록페)$", "", festival_name).strip()
    artist_text = REQUEST_END_RE.sub("", artist_text).strip(" ,.!?。")

    # Remove polite/request lead-ins while preserving the user-provided order.
    artist_text = re.sub(r"^(?:라인업은|아티스트는|출연진은|공연하는)\\s*", "", artist_text)
    artists = [
        part.strip(" \\t,，、.!?。")
        for part in ARTIST_SPLIT_RE.split(artist_text)
        if part.strip(" \\t,，、.!?。")
    ]
    # A final connective particle may remain when only one artist was named.
    artists = [re.sub(r"(?:이랑|랑|과|와)$", "", artist).strip() for artist in artists]
    artists = [artist for artist in artists if artist]

    if not festival_name:
        return {"ok": False, "error": "페스티벌 이름을 확인하지 못했어요."}
    if not artists:
        return {"ok": False, "error": "아티스트 목록을 확인하지 못했어요. 아티스트 이름을 쉼표로 구분해 주세요."}
    if len(artists) > 30:
        return {"ok": False, "error": "한 번에 최대 30팀까지 입력할 수 있어요."}

    # De-duplicate without changing the first occurrence/order.
    unique = []
    seen = set()
    for artist in artists:
        key = re.sub(r"\\s+", "", artist).casefold()
        if key not in seen:
            unique.append(artist)
            seen.add(key)

    return {
        "ok": True,
        "festival_name": festival_name,
        "year": year,
        "artists": unique,
        "ordering": "user_artist_order",
        "parser": "rule_based",
    }

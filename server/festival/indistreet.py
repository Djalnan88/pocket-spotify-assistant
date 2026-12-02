"""Indistreet festival timetable scraper for Next.js RSC pages."""
from __future__ import annotations

import asyncio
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
        raise HTTPException(status_code=422, detail="Indistreet 페스티벌 페이지 주소를 확인해 주세요.")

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
        raise HTTPException(status_code=422, detail="안전하지 않은 페이지로 이동되어 요청을 중단했습니다.")
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="Indistreet 페스티벌 페이지를 찾지 못했습니다.")
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Indistreet에서 목록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.")
    if len(response.content) > MAX_HTML_BYTES:
        raise HTTPException(status_code=413, detail="페이지 정보가 너무 커서 읽을 수 없습니다.")

    performances = parse_indistreet_html(response.text)
    if not performances:
        raise HTTPException(status_code=404, detail="해당 페이지에서 공연 타임테이블을 찾지 못했습니다.")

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
    """Collect program links and headings from the Indistreet index."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.headings = []
        self._anchor = None
        self._heading = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self._anchor = {"href": attrs["href"], "text": []}
        elif tag in {"h2", "h3", "h4"}:
            self._heading = []

    def handle_data(self, data):
        if self._anchor is not None:
            self._anchor["text"].append(data)
        if self._heading is not None:
            self._heading.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._anchor is not None:
            self.links.append({"href": self._anchor["href"], "title": " ".join(" ".join(self._anchor["text"]).split())})
            self._anchor = None
        elif tag in {"h2", "h3", "h4"} and self._heading is not None:
            title = " ".join(" ".join(self._heading).split())
            if title:
                self.headings.append(title)
            self._heading = None


class _PageTextParser(HTMLParser):
    """Collect visible text and metadata from an Indistreet detail page."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.meta: dict[str, str] = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            values = dict(attrs)
            key = values.get("property") or values.get("name")
            content = values.get("content")
            if key and content:
                self.meta[key.casefold()] = content

    def handle_data(self, data):
        value = data.strip()
        if value:
            self.text_parts.append(value)


def _extract_program_location(html: str) -> str:
    """Extract the venue/address, preferring the actual detail section over nav labels."""
    parser = _PageTextParser()
    parser.feed(html)
    parts = [part.strip() for part in parser.text_parts if part.strip()]
    text = " ".join(" ".join(parts).split())

    section_labels = {"장소", "location", "venue"}
    section_stops = {"소개", "about", "라인업", "lineup", "타임테이블", "timetable", "스테이지", "stages"}

    # HTMLParser preserves individual text nodes. The last standalone location
    # label is normally the actual section heading; the earlier one is the nav tab.
    for index in range(len(parts) - 1, -1, -1):
        if parts[index].casefold().strip(" #·:：") not in section_labels:
            continue
        following = []
        for part in parts[index + 1:]:
            normalized = part.casefold().strip(" #·:：")
            if normalized in section_stops:
                break
            following.append(part)
            if sum(len(value) for value in following) >= 240:
                break
        location = " ".join(following).strip(" ·|,")
        if location and _guess_region(location) != "지역 정보 없음":
            return location

    # Some Next.js responses flatten several labels into one text node.
    # Search from the end so the navigation tab cannot mask the real section.
    for label in ("장소", "Location", "Venue"):
        matches = list(re.finditer(re.escape(label), text, re.IGNORECASE))
        for match in reversed(matches):
            tail = text[match.end():].lstrip(" :：#·|-")
            tail = re.split(
                r"(?:소개|About|라인업|Lineup|타임테이블|Timetable|스테이지|Stages)",
                tail, maxsplit=1, flags=re.IGNORECASE,
            )[0]
            location = tail[:240].strip(" ·|,")
            if location and _guess_region(location) != "지역 정보 없음":
                return location

    # The English description often includes a reliable "Venue: ..., City" field.
    for key in ("og:description", "description"):
        value = parser.meta.get(key, "")
        if value:
            match = re.search(
                r"(?:Venue|Location|장소)\s*[:：]?\s*(.{3,180}?)(?=\s*(?:[|·]|Period\s*:|Date\s*:|$))",
                value, re.IGNORECASE,
            )
            if match:
                location = match.group(1).strip()
                if _guess_region(location) != "지역 정보 없음":
                    return location
    return ""


def _guess_region(text: str) -> str:
    """Classify a country using the actual venue/address."""
    value = text.casefold()
    groups = [
        ("대한민국", ("대한민국", "south korea", "republic of korea", "korea", "서울", "인천", "인천광역시", "부산", "대구", "대전", "광주", "울산", "세종", "제주", "수원", "송도", "연수구", "고양", "춘천", "전주", "포항")),
        ("일본", ("japan", "일본", "tokyo", "osaka", "sapporo", "chiba", "ibaraki", "nagoya", "fuji", "kyoto", "fukuoka", "yokohama", "kyoto", "fukuoka", "yokohama")),
        ("대만", ("taiwan", "대만", "taipei", "kaohsiung", "taichung", "tainan", "tainan")),
        ("태국", ("thailand", "태국", "bangkok", "pattaya", "pattaya")),
        ("싱가포르", ("singapore", "싱가포르")),
        ("인도네시아", ("indonesia", "인도네시아", "jakarta", "bali")),
        ("중국", ("china", "중국", "beijing", "shanghai")),
        ("홍콩", ("hong kong", "hongkong", "홍콩")),
        ("호주", ("australia", "호주", "sydney", "melbourne", "brisbane", "perth", "adelaide", "gold coast", "gold coast")),
        ("뉴질랜드", ("new zealand", "뉴질랜드", "auckland", "wellington")),
        ("영국", ("united kingdom", "great britain", "britain", "영국", "england", "scotland", "wales", "london", "glasgow", "manchester", "liverpool", "bristol", "leeds", "reading", "bristol", "leeds", "reading")),
        ("독일", ("germany", "독일", "berlin", "hamburg", "munich")),
        ("프랑스", ("france", "프랑스", "paris", "lyon")),
        ("스페인", ("spain", "스페인", "barcelona", "madrid")),
        ("네덜란드", ("netherlands", "holland", "네덜란드", "amsterdam")),
        ("벨기에", ("belgium", "벨기에", "brussels")),
        ("덴마크", ("denmark", "덴마크", "copenhagen")),
        ("스웨덴", ("sweden", "스웨덴", "stockholm")),
        ("핀란드", ("finland", "핀란드", "helsinki")),
        ("노르웨이", ("norway", "노르웨이", "oslo")),
        ("스위스", ("switzerland", "스위스", "zurich")),
        ("이탈리아", ("italy", "이탈리아", "rome", "milan")),
        ("포르투갈", ("portugal", "포르투갈", "lisbon")),
        ("체코", ("czech republic", "czechia", "체코", "prague")),
        ("폴란드", ("poland", "폴란드", "warsaw")),
        ("크로아티아", ("croatia", "크로아티아", "zagreb")),
        ("세르비아", ("serbia", "세르비아", "belgrade")),
        ("헝가리", ("hungary", "헝가리", "budapest")),
        ("오스트리아", ("austria", "오스트리아", "vienna")),
        ("아일랜드", ("ireland", "아일랜드", "dublin")),
        ("미국", ("united states", "usa", "u.s.a.", "미국", "new york", "california", "los angeles", "chicago", "texas", "miami", "austin", "las vegas", "san francisco", "miami", "austin", "las vegas", "san francisco")),
        ("캐나다", ("canada", "캐나다", "toronto", "montreal", "vancouver")),
    ]
    for label, tokens in groups:
        for token in tokens:
            if token.isascii() and len(token) <= 3:
                if re.search(rf"\b{re.escape(token)}\b", value):
                    return label
            elif token in value:
                return label
    return "지역 정보 없음"


async def _fetch_program_location(client: httpx.AsyncClient, url: str, semaphore: asyncio.Semaphore) -> str:
    """Fetch one detail page and extract its actual venue/address."""
    async with semaphore:
        try:
            response = await client.get(url)
            if response.is_error or len(response.content) > MAX_HTML_BYTES:
                return ""
            if response.url.host not in INDISTREET_HOSTS:
                return ""
            return _extract_program_location(response.text)
        except httpx.HTTPError:
            return ""


class IndistreetFestivalSearchRequest(BaseModel):
    festival_name: str = Field(default="", max_length=120)
    year: int = Field(ge=1950, le=2100)
    region: str | None = Field(default=None, max_length=80)


@router.post("/indistreet/search")
async def search_indistreet_festivals(payload: IndistreetFestivalSearchRequest):
    """List festival programs for a year, with optional keyword and region filters."""
    index_url = "https://indistreet.com/en/programs"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(25.0), follow_redirects=True,
            headers={"User-Agent": "PocketSpotifyAssistant/0.6"}) as client:
            response = await client.get(index_url)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Indistreet 페스티벌 목록을 가져오지 못했습니다.") from exc
    if response.is_error:
        raise HTTPException(status_code=502, detail=f"Indistreet에서 목록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.")

    parser = _ProgramLinkParser()
    parser.feed(response.text)
    program_links = []
    for link in parser.links:
        href = urljoin(index_url, link["href"])
        parsed = urlparse(href)
        if not re.fullmatch(r"/(?:en/)?programs/[^/]+/?", parsed.path):
            continue
        if href.rstrip("/") not in {item["program_url"] for item in program_links}:
            program_links.append({"program_url": href.rstrip("/"), "link_title": link["title"]})

    # Program cards commonly render their title outside the image anchor.
    # Pairing headings and program links by document order handles that markup.
    headings = [h for h in parser.headings if h.casefold() not in {"event series", "festivals"}]
    for index, item in enumerate(program_links):
        item["festival_name"] = item["link_title"] or (headings[index] if index < len(headings) else "")
    query = re.sub(r"[^a-z0-9가-힣]", "", payload.festival_name.casefold())
    candidates = []
    for item in program_links:
        title = item["festival_name"] or item["program_url"].rsplit("/", 1)[-1]
        haystack = title + " " + item["program_url"]
        if str(payload.year) not in haystack:
            continue
        normalized = re.sub(r"[^a-z0-9가-힣]", "", title.casefold())
        if query and query not in normalized and normalized not in query and SequenceMatcher(None, query, normalized).ratio() < 0.35:
            continue
        program_url = item["program_url"]
        candidates.append({
            "festival_name": title,
            "program_url": program_url,
            "timetable_url": program_url + "/timetable",
            "region": "지역 정보 없음",
            "location": "",
            "year": payload.year,
        })

    # Read actual venue information from each detail page before applying
    # the country filter. Limit concurrency to avoid overloading Indistreet.
    if candidates:
        semaphore = asyncio.Semaphore(8)
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(15.0), follow_redirects=True,
            headers={"User-Agent": "PocketSpotifyAssistant/0.7"},
        ) as detail_client:
            locations = await asyncio.gather(*(
                _fetch_program_location(detail_client, item["program_url"], semaphore)
                for item in candidates
            ))
        for item, location in zip(candidates, locations):
            item["location"] = location
            item["region"] = _guess_region(location) if location else "지역 정보 없음"

    if payload.region:
        candidates = [item for item in candidates if item["region"] == payload.region]
    candidates.sort(key=lambda item: (item["region"], item["festival_name"].casefold()))
    return {
        "year": payload.year,
        "region": payload.region,
        "candidates": candidates[:100],
        "source": "Indistreet",
        "source_url": index_url,
        "note": "지역은 각 페스티벌 상세 페이지의 실제 개최 장소를 기준으로 분류합니다. 장소를 확인할 수 없는 행사는 지역 정보 없음으로 표시됩니다.",
    }

"""Small setlist.fm API and public-page client."""
import httpx
from fastapi import HTTPException

from server.config import get_settings

BASE_URL = "https://api.setlist.fm/rest/1.0"


def _headers() -> dict[str, str]:
    key = get_settings().setlistfm_api_key
    if not key:
        raise HTTPException(
            status_code=503,
            detail="셋리스트 검색 설정이 누락되었습니다. 앱 관리자에게 문의해 주세요.",
        )
    return {"x-api-key": key, "Accept": "application/json"}


async def setlist_get(path: str, params: dict | None = None) -> dict:
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.get(
            f"{BASE_URL}{path}",
            params=params,
            headers=_headers(),
        )
    if response.status_code == 404:
        raise HTTPException(status_code=404, detail="조건에 맞는 공연 셋리스트를 찾지 못했습니다.")
    if response.status_code == 429:
        raise HTTPException(status_code=429, detail="셋리스트 검색 요청이 많아 잠시 제한되었습니다. 잠시 후 다시 시도해 주세요.")
    if response.is_error:
        raise HTTPException(status_code=502, detail="셋리스트 검색 중 문제가 발생했습니다. 잠시 후 다시 시도해 주세요.")
    return response.json()

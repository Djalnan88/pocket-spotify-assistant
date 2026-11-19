# Pocket Spotify Assistant

자연어 요청을 바탕으로 Spotify 트랙을 검색하고, 사용자가 확인한 뒤 플레이리스트를 만드는 개인용 서비스입니다.

## 핵심 흐름

1. 자연어 요청을 곡 검색 조건으로 정리합니다.
2. Spotify에서 후보 트랙을 검색합니다.
3. 곡 목록과 순서를 미리 보여줍니다.
4. 사용자가 승인하면 Spotify 플레이리스트를 생성하고 트랙을 추가합니다.
5. 추가하지 못한 곡과 이유를 결과로 알려줍니다.

초기 원칙은 **검색 → 미리보기 → 사용자 승인 → Spotify 반영**입니다. 승인 전에는 계정의 플레이리스트를 변경하지 않습니다.

## 주요 기능 계획

- 일반 플레이리스트: 분위기, 장르, 아티스트, 활동 등을 기준으로 트랙 검색
- Setlist Mode: 특정 공연의 셋리스트를 원래 순서대로 변환
- Festival Mode: 여러 아티스트의 셋리스트를 페스티벌 타임테이블 순서로 결합
- 누락 트랙 보고: Spotify에서 찾지 못한 곡은 기본적으로 건너뛰고 결과에 표시

## 기술 스택

- Python 3.11+
- FastAPI
- Spotify Web API (OAuth 2.0)
- HTTPX
- 추후 ChatGPT 연동용 MCP 서버 검토

## 프로젝트 구조

```text
server/
  main.py                 FastAPI 진입점
  config.py               환경 설정
  spotify/
    client.py             Spotify API 클라이언트
    auth.py               OAuth 관련 로직
  setlist/
    setlist_fm.py         setlist.fm 연동
    festival_schedule.py  페스티벌 타임테이블 처리
    parser.py             셋리스트 정규화
    matcher.py            Spotify 트랙 매칭
  services/
    playlist_builder.py   미리보기 및 플레이리스트 생성
tests/
docs/
```

## 로컬 실행

1. Python 3.11 이상을 설치합니다.
2. 저장소를 clone하고 가상환경을 만듭니다.
3. 의존성을 설치합니다.

   ```bash
   python -m venv .venv
   # Windows PowerShell
   .venv\\Scripts\\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

4. `.env.example`을 복사해 `.env`를 만들고 값을 채웁니다.
5. 개발 서버를 실행합니다.

   ```bash
   uvicorn server.main:app --reload
   ```

6. `http://127.0.0.1:8000/docs`에서 API 문서를 확인합니다.

현재 초기 스캐폴딩에는 상태 확인용 API만 포함되어 있습니다. Spotify 인증 및 플레이리스트 생성 기능은 다음 구현 단계에서 추가합니다.

## 보안

- 실제 `.env`, Spotify client secret, access token, refresh token은 절대 Git에 올리지 않습니다.
- Spotify 계정 변경 작업은 사용자 승인 이후에만 수행합니다.
- 플레이리스트는 기본적으로 비공개로 생성하는 방향을 기본값으로 삼습니다.

## Setlist 데이터 출처

setlist.fm API를 사용할 경우 API 이용약관과 출처 표시 조건을 준수해야 합니다. 페스티벌의 아티스트 공연 순서는 셋리스트 데이터만으로 확정할 수 없으므로, 공식 타임테이블 등 별도 근거를 사용합니다.

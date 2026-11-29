# Pocket Spotify Assistant

페스티벌이나 단독 공연의 셋리스트를 Spotify 곡과 매칭해 플레이리스트를 만드는 개인용 웹 앱입니다.

## 현재 기능

### 페스티벌
1. 연도와 지역을 선택해 Indistreet 페스티벌 목록을 검색합니다. 이름으로 추가 필터링할 수 있습니다.
2. 페스티벌을 선택하면 타임테이블을 불러와 아티스트 목록을 표시합니다.
3. 플레이리스트에 넣을 아티스트를 직접 선택합니다.
4. 각 아티스트의 setlist.fm 공연 후보를 확인하고 사용할 공연을 선택합니다.
5. 선택한 셋리스트의 곡을 Spotify와 매칭합니다.

### 단독 공연
1. 아티스트 이름과 선택적으로 연도를 입력해 setlist.fm 공연 기록을 검색합니다.
2. 공연 후보 중 원하는 공연을 선택합니다.
3. 해당 공연의 곡을 Spotify와 매칭합니다.

### 플레이리스트
- Spotify에서 자동 매칭된 곡, 추가 확인이 필요한 곡, 찾지 못한 곡을 구분해 표시합니다.
- 사용자가 플레이리스트에 포함할 곡을 선택할 수 있습니다.
- 셋리스트의 곡 순서를 유지해 비공개 Spotify 플레이리스트를 생성합니다.
- 최종 생성 전 미리보기와 확인 단계를 거칩니다.

## 필요한 계정 및 API 키

- Spotify 계정 및 [Spotify Developer Dashboard](https://developer.spotify.com/dashboard)에서 만든 앱
- [setlist.fm API key](https://api.setlist.fm/docs/1.0/ui/index.html)
- 페스티벌 목록과 타임테이블 조회에는 Indistreet 공개 페이지를 사용합니다.

## 로컬 실행

Python 3.11 이상을 권장합니다.

1. 저장소를 내려받고 프로젝트 폴더로 이동합니다.
2. 가상환경을 만들고 의존성을 설치합니다.

```bash
python -m venv .venv
# Windows PowerShell
.venv\\Scripts\\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

3. `.env.example`을 복사해 `.env`를 만들고 키를 입력합니다.

```env
APP_ENV=development
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8000/auth/callback
SETLISTFM_API_KEY=your_setlistfm_api_key
```

4. Spotify Developer Dashboard의 앱 설정에서 Redirect URI를 위 값과 정확히 동일하게 등록합니다.
5. 서버를 실행합니다.

```bash
uvicorn server.main:app --reload
```

6. 브라우저에서 `http://127.0.0.1:8000`에 접속하고 **Spotify 연결**을 누릅니다.

Codespaces 등 HTTPS 프록시 환경에서는 `SPOTIFY_REDIRECT_URI`를 해당 환경에서 제공하는 공개 HTTPS 주소의 `/auth/callback` 경로로 설정하고, Spotify 앱 설정에도 똑같이 등록해야 합니다.

## 주요 API

| Method | Path | 설명 |
|---|---|---|
| GET | `/health` | 서버 상태 |
| GET | `/auth/login` | Spotify 연결 시작 |
| GET | `/auth/callback` | Spotify 인증 콜백 |
| GET | `/auth/status` | Spotify 연결 상태 |
| POST | `/auth/logout` | Spotify 연결 해제 |
| POST | `/festival/indistreet/search` | Indistreet 페스티벌 검색 |
| POST | `/festival/indistreet/timetable` | 페스티벌 타임테이블 조회 |
| POST | `/setlists/festival/by-timetable/search` | 타임테이블 아티스트의 셋리스트 후보 검색 |
| POST | `/setlists/festival/by-artists/selected-preview` | 선택한 페스티벌 셋리스트의 곡 매칭 |
| POST | `/setlists/concert/by-artist/search` | 아티스트 공연 후보 검색 |
| POST | `/setlists/concert/selected-preview` | 선택한 공연의 곡 매칭 |
| POST | `/spotify/playlists/preview` | 플레이리스트 미리보기 |
| POST | `/spotify/playlists/confirm` | 비공개 플레이리스트 생성 |

API 상세 문서는 서버 실행 후 `/docs`에서 확인할 수 있습니다.

## 데이터 출처 및 주의사항

- 페스티벌 목록과 타임테이블: [Indistreet](https://indistreet.com/)
- 공연 셋리스트: [setlist.fm](https://www.setlist.fm/)
- 곡 검색 및 플레이리스트 생성: [Spotify Web API](https://developer.spotify.com/documentation/web-api)

setlist.fm의 공연 기록이 누락되었거나 아티스트·공연장 표기가 서로 다르면 검색 결과에 나타나지 않을 수 있습니다. 후보가 여러 개라면 사용자가 직접 올바른 공연을 선택해야 합니다. Spotify에서 찾지 못한 곡은 임의로 다른 곡으로 대체하지 않습니다.

각 서비스의 최신 API 정책과 이용약관을 준수해야 합니다. 특히 setlist.fm 데이터의 이용 조건은 실제 배포·상업적 이용 전에 별도로 확인하세요.

## 보안 및 현재 제한

- `.env`, API 키, Client Secret, access token 등 비밀정보를 Git에 올리지 마세요.
- 현재 Spotify OAuth 토큰과 세션은 서버 프로세스 메모리에 저장됩니다. 서버를 재시작하면 Spotify에 다시 연결해야 합니다.
- 현재 구조는 개인용 개발 환경을 위한 것입니다. 공개 배포 전에는 안전한 영속 세션 저장소, HTTPS, secure cookie, CSRF 보호 및 사용자별 세션 격리가 필요합니다.
- Spotify 플레이리스트 생성 도중 통신 오류가 발생하면 생성 여부를 먼저 Spotify 계정에서 확인한 뒤 재시도하세요. 중복 플레이리스트가 만들어질 수 있습니다.

# Pocket Spotify Assistant

자연어 요청을 바탕으로 Spotify 트랙을 검색하고, 사용자가 확인한 뒤 플레이리스트를 만드는 개인용 서비스입니다.

## 현재 구현

- FastAPI 서버 및 Spotify OAuth 2.0 Authorization Code 인증
- OAuth state 검증 및 access token 자동 갱신
- Spotify 계정 프로필 및 연결 상태 확인
- Spotify 트랙 검색 (현재 API 정책에 맞춰 요청당 최대 10개)
- 브라우저 기반 검색 및 플레이리스트 편집 화면 (곡 추가/삭제/순서 변경)
- setlist.fm 공연 검색 및 셋리스트 조회
- 페스티벌 공연 시작 시간 기준 정렬과 Spotify 곡 매칭 미리보기
- 플레이리스트 초안 검증/미리보기 API
- 명시적인 승인 요청 후 비공개 플레이리스트 생성 및 곡 추가
- 곡 순서 유지, 최대 500곡 입력 및 100곡 단위 Spotify API 요청

## Spotify 앱 설정

1. [Spotify Developer Dashboard](https://developer.spotify.com/dashboard)에 로그인합니다.
2. **Create app**을 눌러 앱을 만듭니다. 앱 이름은 `Pocket Spotify Assistant`로 지정하면 됩니다.
3. API/SDK 선택 화면에서 **Web API**를 선택합니다.
4. 앱 설정의 **Redirect URIs**에 아래 주소를 정확히 등록합니다.

   `http://127.0.0.1:8000/auth/callback`

5. 저장한 뒤 앱의 Client ID와 Client Secret을 확인합니다.

Spotify의 Redirect URI는 앱 설정과 인증 요청에서 정확히 일치해야 합니다.

## 로컬 실행

1. Python 3.11 이상을 설치합니다.
2. 저장소를 clone하고 가상환경을 만듭니다.

   ```bash
   python -m venv .venv
   # Windows PowerShell
   .venv\\Scripts\\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate
   ```

3. 의존성을 설치합니다.

   ```bash
   pip install -r requirements.txt
   ```

4. `.env.example`을 복사해 `.env`를 만들고 Spotify Client ID와 Client Secret을 입력합니다.

   ```env
   SPOTIFY_CLIENT_ID=your_client_id
   SPOTIFY_CLIENT_SECRET=your_client_secret
   SPOTIFY_REDIRECT_URI=http://127.0.0.1:8000/auth/callback
   ```

5. 서버를 실행합니다.

   ```bash
   uvicorn server.main:app --reload
   ```

6. 브라우저에서 `http://127.0.0.1:8000/auth/login`을 열고 Spotify 접근을 승인합니다.
7. `http://127.0.0.1:8000/docs`에서 API를 확인합니다.

## setlist.fm 설정 및 주의사항

1. [setlist.fm API 문서](https://api.setlist.fm/docs/1.0/ui/index.html)를 확인하고 API key를 신청합니다.
2. 로컬 `.env`의 `SETLISTFM_API_KEY`에 발급받은 키를 입력합니다. 키는 GitHub에 올리지 않습니다.
3. 웹 화면의 공연 검색에서 아티스트명/날짜로 공연을 찾고, 선택한 공연의 시작 시간과 무대를 입력합니다. 페스티벌 타임테이블은 현재 사용자가 직접 입력해야 합니다.

setlist.fm API 이용은 현재 비상업적 용도 조건이 적용됩니다. API 데이터를 사용하는 화면에는 setlist.fm 출처 링크를 표시해야 하며, 이 앱은 각 공연의 원본 링크와 setlist.fm 홈페이지 출처를 표시합니다. 실제 사용 전 최신 [이용약관](https://www.setlist.fm/help/terms)을 확인하세요.

## 주요 API

| Method | Path | 설명 |
|---|---|---|
| GET | `/health` | 서버 상태 |
| GET | `/auth/login` | Spotify 로그인 시작 |
| GET | `/auth/callback` | OAuth 콜백 |
| GET | `/auth/status` | 로그인 상태 |
| POST | `/auth/logout` | 로그아웃 |
| GET | `/spotify/me` | 연결 계정 확인 |
| GET | `/spotify/search?q=검색어` | 곡 검색 |
| POST | `/spotify/playlists/preview` | 초안 검증 및 미리보기 (Spotify 변경 없음) |
| POST | `/spotify/playlists/confirm` | 최종 승인 및 비공개 플레이리스트 생성 |
| GET | `/setlists/search` | setlist.fm 공연 검색 |
| GET | `/setlists/{setlist_id}` | 셋리스트 상세 조회 |
| POST | `/setlists/festival/timetable/parse` | 붙여넣은 페스티벌 시간표 텍스트 파싱 |
| POST | `/setlists/festival/preview` | 공연 일정 통합 및 곡 매칭 미리보기 |

### 미리보기/승인 흐름

먼저 `POST /spotify/playlists/preview`에 플레이리스트 이름, 설명, 곡 URI 목록을 보냅니다. 이 요청은 초안을 검증하고 미리보기만 반환하며 Spotify 계정을 변경하지 않습니다.

사용자가 곡과 순서를 확인한 뒤 같은 내용을 `POST /spotify/playlists/confirm`으로 보내면 실제 플레이리스트가 생성됩니다. **confirm 호출 자체가 최종 승인 행위**이므로 UI에서는 확인 버튼과 연결해야 합니다.

요청 예시:

```json
{
  "name": "My Setlist",
  "description": "Songs in performance order",
  "tracks": [
    {
      "uri": "spotify:track:4iV5W9uYEdYUVa79Axb7Rh",
      "name": "Track title",
      "artist_names": "Artist"
    }
  ]
}
```

## 요청 권한

- `user-read-private`: 연결 계정의 기본 프로필 확인
- `playlist-modify-private`: 비공개 플레이리스트 생성 및 수정

## 보안 및 현재 제한

- 실제 `.env`, Client Secret, access token, refresh token은 절대 Git에 올리지 않습니다.
- 토큰은 현재 개발용 단일 프로세스 메모리에만 저장됩니다. 서버 재시작 시 다시 로그인해야 합니다.
- 이 메모리 저장 방식은 공개 배포용이 아닙니다. 배포 전에는 암호화된 영속 저장소, HTTPS, secure cookie, CSRF/세션 정책을 적용해야 합니다.
- 플레이리스트 생성 도중 Spotify가 요청을 거부하면 이미 빈 플레이리스트가 만들어졌을 수 있습니다. 재시도 전에 Spotify 계정을 확인해 중복 생성을 피해야 합니다.
- 로컬 OAuth 쿠키 설정은 개발용 HTTP에 맞춰져 있습니다. 공개 배포 시 HTTPS와 secure cookie 설정이 필수입니다.

## 다음 단계

1. 검색 결과를 UI에서 선택하고 순서 변경/삭제하는 기능
2. 셋리스트 및 페스티벌 타임테이블 수집
3. 자동 곡 매칭 및 누락곡 보고
4. MCP 연결 및 배포 구조 검토


## 페스티벌 타임테이블 가져오기

현재 버전은 페스티벌 사이트의 URL을 서버가 무조건 직접 크롤링하는 방식 대신, 사용자가 공식 시간표에서 텍스트를 복사해 붙여넣고 파싱하는 안전한 MVP를 제공합니다. 페스티벌마다 사이트 구조와 데이터 제공 방식이 달라 범용 URL 크롤러는 정확도를 보장하기 어렵고, 임의 URL fetch는 SSRF 등 보안 위험도 만들 수 있기 때문입니다.

1. 공식 페스티벌 웹사이트에서 날짜별 타임테이블을 확인합니다.
2. 웹 화면의 타임테이블 입력란에 다음 형식으로 붙여넣습니다: `HH:MM | Stage | Artist`
3. 날짜를 선택하고 **일정표 읽기**를 누릅니다.
4. 인식된 시간·무대·아티스트와 인식 실패 행을 확인합니다.
5. 각 아티스트를 setlist.fm에서 검색해 해당 공연을 일정에 연결한 뒤, 기존 셋리스트 통합 미리보기를 진행합니다.

예시:

```text
18:00 | Main Stage | Artist A
19:15 | Second Stage | Artist B
20:30 | Main Stage | Artist C
```

파서 API: `POST /setlists/festival/timetable/parse`. 이 엔드포인트는 사용자가 제공한 텍스트만 처리하며 외부 URL을 요청하지 않습니다. 추출된 결과는 반드시 공식 시간표와 대조해야 합니다. 날짜가 바뀌는 심야 공연, 시간 범위(예: 18:00–18:40), 여러 아티스트가 한 줄에 표기된 경우는 수동 정리가 필요합니다.

향후 특정 페스티벌의 공식 API 또는 안정적인 JSON 데이터 소스를 확인하면, 해당 출처 전용 adapter를 추가해 URL 기반 자동 수집으로 확장할 수 있습니다.

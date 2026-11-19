# Pocket Spotify Assistant

자연어 요청을 바탕으로 Spotify 트랙을 검색하고, 사용자가 확인한 뒤 플레이리스트를 만드는 개인용 서비스입니다.

## 현재 구현

- FastAPI 서버 및 Spotify OAuth 2.0 Authorization Code 인증
- OAuth state 검증 및 access token 자동 갱신
- Spotify 계정 프로필 및 연결 상태 확인
- Spotify 트랙 검색 (현재 API 정책에 맞춰 요청당 최대 10개)
- 브라우저 기반 검색 및 플레이리스트 편집 화면 (곡 추가/삭제/순서 변경)
- setlist.fm 공연 검색 및 셋리스트 조회
- 규칙 기반 한국어 자연어 요청 해석 (페스티벌명/연도/아티스트 목록 및 입력 순서 추출)
- 사용자가 입력한 아티스트 순서대로 페스티벌 셋리스트 조회 및 Spotify 곡 매칭 미리보기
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
3. 자연어 입력란에 '2026년 펜타포트에서 잔나비, 실리카겔 순서로 플레이리스트 만들어줘'처럼 입력하거나, 아래 페스티벌/아티스트 입력란을 직접 사용합니다.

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
| POST | `/setlists/festival/parse-request` | 규칙 기반 자연어 요청 파싱 (LLM 미사용) |
| POST | `/setlists/festival/by-artists/preview` | 사용자 지정 아티스트 순서로 페스티벌 셋리스트 조회 및 Spotify 매칭 |
| POST | `/setlists/festival/preview` | (이전 방식) 공연 일정 통합 및 곡 매칭 미리보기 |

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


## 자연어 요청 해석 방식

자연어 입력은 외부 LLM/API를 호출하지 않는 규칙 기반 파서로 처리합니다. 페스티벌 이름 뒤의 '에서' 또는 '의'를 기준으로 페스티벌명을 분리하고, 연도 패턴과 쉼표/접속 표현을 이용해 아티스트 목록을 추출합니다. 추출된 아티스트의 순서는 입력 순서대로 유지되며 중복은 첫 등장 위치만 남깁니다.

지원 예시:
- `2026년 펜타포트에서 잔나비, 실리카겔, QWER 순서로 플레이리스트 만들어줘`
- `펜타포트에서 잔나비랑 실리카겔 그리고 QWER 플레이리스트 만들어줘`
- `Pentaport Festival에서 Jannabi, Silica Gel and QWER playlist 만들어줘`

파서가 페스티벌명이나 아티스트를 확실히 추출할 수 없는 문장은 임의로 추측하지 않고 오류를 반환합니다. 자연어 해석 결과는 입력란에 채워지고, 사용자는 직접 수정할 수 있습니다. 이 파서는 문장 이해 모델이 아니므로 다양한 표현이나 고유명사 표기를 모두 지원하지는 않습니다.

## 페스티벌 이름 매칭 방식

setlist.fm의 축제명/공연장명이 사용자가 입력한 이름과 다를 수 있어, 페스티벌 검색은 다음 순서로 동작합니다.

1. 이름을 Unicode NFKC 정규화하고 대소문자, 공백, 특수문자를 통일합니다.
2. 펜타포트, 서울재즈페스티벌, 부산국제록페스티벌, 그랜드 민트 페스티벌 등 자주 쓰이는 한글/영문 별칭을 함께 검색합니다.
3. setlist.fm 응답의 festival 이름과 venue 이름을 각각 비교합니다. festival 메타데이터 일치는 공연장 이름 일치보다 약간 높은 점수를 받습니다.
4. 명시적 별칭/정확 일치는 높은 신뢰도로 인정하고, 짧고 일반적인 단어의 부분 일치만으로는 통과시키지 않습니다.
5. 검색 결과가 기준 점수에 미치지 못하면 임의로 셋리스트를 선택하지 않고 미등록/확인 불가로 표시합니다.

별칭 사전은 `server/setlist/festival_matcher.py`의 `_ALIAS_GROUPS`에서 관리합니다. 새로운 페스티벌을 지원하려면 그곳에 공식명과 자주 쓰이는 표기를 추가하면 됩니다. 유사도 점수만으로 자동 선택하는 경우는 보수적으로 제한하며, 실제 API 응답에 대한 통합 검증은 로컬에서 setlist.fm API 키를 설정한 뒤 진행해야 합니다.

## 사용자가 지정한 순서로 페스티벌 플레이리스트 만들기

1. 웹 화면의 **페스티벌 플레이리스트**에서 페스티벌 이름을 입력합니다.
2. 개최 연도를 입력하면 해당 연도의 공연 기록을 우선 확인합니다. 연도는 선택 사항입니다.
3. 아티스트를 한 줄에 한 팀씩, 원하는 순서대로 입력합니다. 쉼표로 구분해도 됩니다.
4. **셋리스트 찾고 미리보기**를 누르면 각 아티스트의 setlist.fm 기록을 조회하고 Spotify 트랙과 매칭합니다.
5. 결과에서 셋리스트가 확인되지 않은 아티스트, Spotify에서 찾지 못한 곡, 매칭 확인이 필요한 곡을 구분해 보여줍니다.
6. **매칭된 곡을 플레이리스트 목록에 추가**를 누른 다음 곡 목록과 순서를 확인하고 일반 플레이리스트 미리보기 및 최종 승인 절차를 진행합니다.

아티스트 순서와 각 공연 셋리스트의 곡 순서는 사용자가 입력한 순서 그대로 유지됩니다. setlist.fm에 해당 페스티벌 공연이 등록되어 있지 않거나 검색 결과에서 확인할 수 없는 경우 임의의 곡으로 대체하지 않습니다. setlist.fm 검색은 축제명/공연장명과 아티스트 기록을 바탕으로 하므로, 페스티벌 이름 표기나 연도를 바꿔 다시 시도할 수 있습니다.

이전 타임테이블 파싱 및 시간순 통합 API는 기존 호출과의 호환성을 위해 남겨두었지만, 기본 웹 UI에서는 더 이상 사용하지 않습니다.

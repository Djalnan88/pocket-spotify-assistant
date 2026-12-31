# Pocket Spotify Assistant

공연 셋리스트를 Spotify 곡과 매칭해 개인 플레이리스트로 만드는 로컬 웹 앱입니다. 아티스트의 공연을 검색하고, 여러 공연의 곡을 모아 하나의 Spotify 플레이리스트로 저장할 수 있습니다.

## 주요 기능

### 공연 검색
- 아티스트 이름으로 setlist.fm의 공연 기록을 검색합니다.
- 연도를 지정하거나 **전체 연도**를 대상으로 검색할 수 있습니다.
- 공연 후보를 확인하고 원하는 공연을 선택합니다.
- 셋리스트가 확인되는 공연을 중심으로 후보를 표시합니다.

### 곡 확인 및 수정
- 공연 셋리스트의 곡을 Spotify 카탈로그와 자동으로 매칭합니다.
- 매칭 결과를 자동 매칭, 확인 필요, 미검색 곡으로 구분해 보여줍니다.
- 각 곡의 Spotify 검색 결과를 직접 찾아 선택할 수 있습니다.
- 자동 매칭된 곡이 잘못된 경우에도 직접 검색해 다른 곡으로 교체할 수 있습니다.
- 플레이리스트에 넣을 곡을 선택하고 원래 셋리스트 순서를 확인할 수 있습니다.

### 여러 공연을 하나의 플레이리스트로 구성
- 선택한 공연의 곡을 플레이리스트 구성에 추가합니다.
- 다른 아티스트나 공연을 계속 검색해 같은 구성에 이어서 추가할 수 있습니다.
- 기본 플레이리스트 이름은 곡을 추가한 아티스트 순서로 자동 생성됩니다.
- 기본 설명에는 공연의 아티스트, 공연장, 날짜가 표시됩니다.
- 플레이리스트 이름과 설명은 저장 전에 직접 수정할 수 있습니다.

### Spotify 저장
- 저장 전에 플레이리스트 이름, 설명, 곡 목록을 미리 확인합니다.
- 처음 저장할 때 비공개 Spotify 플레이리스트를 생성합니다.
- 같은 페이지에서 이후 공연을 추가해 다시 저장하면 새로 추가된 곡을 기존 플레이리스트 뒤에 이어 붙입니다.
- Spotify에 저장되는 플레이리스트는 비공개로 생성됩니다.

> 참고: 현재 생성한 플레이리스트 ID와 추가 진행 상태는 브라우저 페이지가 열려 있는 동안만 유지됩니다. 페이지를 새로고침하거나 서버 프로세스가 재시작되면 이 상태를 이어서 관리하지 못할 수 있습니다.

## 필요한 계정 및 API 키

- Spotify 계정
- [Spotify Developer Dashboard](https://developer.spotify.com/dashboard)에서 생성한 앱
- [setlist.fm API key](https://api.setlist.fm/docs/1.0/ui/index.html)

## 로컬 실행

Python 3.11 이상을 권장합니다.

1. 저장소를 내려받고 프로젝트 폴더로 이동합니다.
2. 가상환경을 만들고 의존성을 설치합니다.

```bash
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

3. `.env.example`을 복사해 `.env` 파일을 만들고 실제 키를 입력합니다.

```env
APP_ENV=development
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8000/auth/callback
SPOTIFY_DEFAULT_PUBLIC=false
SETLISTFM_API_KEY=your_setlistfm_api_key
```

4. Spotify Developer Dashboard의 앱 설정에서 Redirect URI를 `.env`의 `SPOTIFY_REDIRECT_URI`와 정확히 동일하게 등록합니다.
5. 프로젝트 루트에서 서버를 실행합니다.

```bash
# 가상환경을 활성화한 경우
uvicorn server.main:app --reload

# 가상환경을 활성화하지 않은 경우
# macOS / Linux
./.venv/bin/python -m uvicorn server.main:app --reload

# Windows
.venv\Scripts\python.exe -m uvicorn server.main:app --reload
```

6. 브라우저에서 [http://127.0.0.1:8000](http://127.0.0.1:8000)에 접속한 뒤 **Spotify 연결**을 누릅니다.

Codespaces 등 프록시 환경에서 실행할 때는 해당 환경에서 앱에 접속할 수 있는 주소와 OAuth 콜백 주소가 일치하도록 설정해야 합니다. `SPOTIFY_REDIRECT_URI`와 Spotify Developer Dashboard에 등록한 Redirect URI는 반드시 동일해야 합니다.

## Render 무료 배포

이 저장소에는 Render Blueprint 설정(`render.yaml`)이 포함되어 있습니다.

1. [Render](https://render.com/)에 로그인하고 GitHub 계정을 연결합니다.
2. **New → Blueprint**에서 이 저장소의 `main` 브랜치를 선택합니다.
3. Blueprint가 `render.yaml`을 읽어 Free Web Service를 생성하도록 진행합니다.
4. Render 서비스의 Environment 설정에서 다음 값을 입력합니다.
   - `SPOTIFY_CLIENT_ID`: Spotify Developer Dashboard의 Client ID
   - `SPOTIFY_CLIENT_SECRET`: Spotify Developer Dashboard의 Client Secret
   - `SPOTIFY_REDIRECT_URI`: `https://<Render 서비스 주소>/auth/callback`
   - `SETLISTFM_API_KEY`: setlist.fm API 키
5. Spotify Developer Dashboard의 앱 설정에 위 `SPOTIFY_REDIRECT_URI`를 Redirect URI로 정확히 등록합니다.
6. 배포가 끝나면 `https://<Render 서비스 주소>/health`에 접속해 `{"status":"ok"}` 응답을 확인합니다.

**중요**
- 실제 API 키와 Client Secret은 GitHub에 커밋하지 말고 Render의 Environment 화면에만 입력하세요. `render.yaml`은 해당 값들을 저장소에 기록하지 않도록 설정되어 있습니다.
- `SPOTIFY_REDIRECT_URI`는 Render에서 발급된 HTTPS 주소를 사용해야 하며, Spotify 대시보드에 등록한 값과 글자 단위로 일치해야 합니다.
- 무료 서비스는 일정 시간 요청이 없으면 잠들 수 있어, 다시 접속할 때 첫 요청에 시작 대기 시간이 생길 수 있습니다.
- 현재 OAuth 세션과 토큰은 서버 메모리에 저장됩니다. 서비스가 잠들거나 재시작되면 Spotify에 다시 연결해야 할 수 있습니다. 여러 인스턴스 운영은 지원하지 않습니다.
- 무료 인스턴스의 파일 시스템은 영구 저장소가 아닙니다. 이 앱은 API 키나 플레이리스트 데이터를 파일로 저장하지 않지만, 서버 메모리에만 있는 로그인 세션은 재시작 후 유지되지 않습니다.

## 주요 API

| Method | Path | 설명 |
|---|---|---|
| GET | `/health` | 서버 상태 확인 |
| GET | `/auth/login` | Spotify 연결 시작 |
| GET | `/auth/callback` | Spotify 인증 콜백 |
| GET | `/auth/status` | Spotify 연결 상태 |
| POST | `/auth/logout` | Spotify 연결 해제 |
| GET | `/setlists/search` | 일반 셋리스트 검색 |
| GET | `/setlists/{setlist_id}` | 셋리스트 상세 조회 |
| POST | `/setlists/concert/by-artist/search` | 아티스트 공연 후보 검색 |
| POST | `/setlists/concert/selected-preview` | 선택한 공연의 곡 매칭 |
| GET | `/spotify/me` | 연결된 Spotify 계정 정보 |
| GET | `/spotify/search` | Spotify 곡 직접 검색 |
| POST | `/spotify/playlists/preview` | 플레이리스트 미리보기 및 검증 |
| POST | `/spotify/playlists/confirm` | 비공개 플레이리스트 생성 |
| POST | `/spotify/playlists/{playlist_id}/items` | 기존 플레이리스트에 곡 추가 |

API 상세 문서는 서버 실행 후 `/docs`에서 확인할 수 있습니다.

## 데이터 출처 및 제한사항

- 공연 셋리스트: [setlist.fm](https://www.setlist.fm/)
- 곡 검색 및 플레이리스트 생성: [Spotify Web API](https://developer.spotify.com/documentation/web-api)

공연 기록은 setlist.fm에 등록된 데이터에 의존합니다. 기록이 없거나 아티스트·공연장 표기가 다른 경우 공연 또는 곡을 찾지 못할 수 있습니다. Spotify 검색 결과도 곡명, 아티스트 표기, 지역별 카탈로그 차이에 따라 달라질 수 있으므로 최종 곡 목록을 직접 확인하는 것을 권장합니다.

이 앱은 개인용 도구이며, 각 서비스의 최신 API 정책과 이용약관을 따라야 합니다. 특히 setlist.fm 데이터의 이용 조건은 실제 배포나 상업적 이용 전에 별도로 확인하세요.

## 보안 및 현재 제한

- `.env`, API 키, Spotify Client Secret, access token 및 refresh token을 Git에 올리지 마세요.
- 실제 비밀정보는 로컬 `.env` 파일에만 저장하고, 공개 저장소에는 빈 값으로 구성된 `.env.example`만 포함하세요.
- Spotify OAuth 토큰과 세션은 현재 서버 프로세스 메모리에 저장됩니다. 서버를 재시작하면 Spotify에 다시 연결해야 합니다.
- 현재 구조는 개인용 로컬 실행을 전제로 합니다. 공개 서비스로 운영하려면 HTTPS, secure cookie, 안전한 세션 저장소, CSRF 보호 및 사용자별 세션 격리 등을 별도로 구현해야 합니다.
- 플레이리스트 저장 요청 중 통신 오류가 발생하면 Spotify 계정에서 생성·추가 여부를 먼저 확인한 뒤 재시도하세요. 생성 요청을 다시 보내면 중복 플레이리스트가 만들어질 수 있습니다.

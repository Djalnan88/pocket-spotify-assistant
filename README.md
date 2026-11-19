# Pocket Spotify Assistant

자연어 요청을 바탕으로 Spotify 트랙을 검색하고, 사용자가 확인한 뒤 플레이리스트를 만드는 개인용 서비스입니다.

## 현재 구현

- FastAPI 기본 서버
- Spotify OAuth 2.0 Authorization Code 인증
- OAuth state 검증 및 access token 자동 갱신
- 연결 상태 확인 및 Spotify 계정 프로필 확인
- 실제 플레이리스트 변경은 아직 구현 전이며, 사용자 승인 단계를 거쳐 추가할 예정입니다.

## Spotify 앱 설정

1. [Spotify Developer Dashboard](https://developer.spotify.com/dashboard)에 로그인합니다.
2. **Create app**을 눌러 앱을 만듭니다. 앱 이름은 `Pocket Spotify Assistant`로 지정하면 됩니다.
3. API/SDK 선택 화면에서 **Web API**를 선택합니다.
4. 앱 설정의 **Redirect URIs**에 아래 주소를 정확히 등록합니다.

   `http://127.0.0.1:8000/auth/callback`

5. 저장한 뒤 앱의 Client ID와 Client Secret을 확인합니다.

Spotify의 Redirect URI는 앱 설정과 인증 요청에서 정확히 일치해야 합니다. 로컬 개발에는 `localhost` 대신 `127.0.0.1`을 사용합니다.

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
7. 연결 확인:
   - `http://127.0.0.1:8000/auth/status`
   - `http://127.0.0.1:8000/spotify/me`
   - `http://127.0.0.1:8000/docs`

## 요청 권한

초기 버전은 아래 권한만 요청합니다.

- `user-read-private`: 연결된 계정의 기본 프로필 확인
- `playlist-modify-private`: 추후 비공개 플레이리스트 생성 및 수정

## 보안 및 현재 제한

- 실제 `.env`, Client Secret, access token, refresh token은 절대 Git에 올리지 않습니다.
- 토큰은 현재 개발용 단일 프로세스 메모리에만 저장됩니다. 서버 재시작 시 다시 로그인해야 합니다.
- 이 메모리 저장 방식은 공개 배포용이 아닙니다. 배포 전에는 암호화된 영속 저장소, HTTPS, secure cookie, CSRF/세션 정책을 적용해야 합니다.
- Spotify 계정 변경 작업은 별도 미리보기와 사용자 승인 절차가 구현된 뒤에만 수행합니다.

## 다음 단계

1. Spotify 트랙 검색
2. 검색 결과 미리보기 및 선택
3. 사용자 승인 후 비공개 플레이리스트 생성
4. 셋리스트 및 페스티벌 모드

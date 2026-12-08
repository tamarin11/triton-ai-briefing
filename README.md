## WeKnora 로컬 실행

Mac에서 Docker Desktop을 실행한 뒤 저장소 루트에서 다음 명령을 실행합니다. 첫 실행은 WeKnora v0.9.1 이미지를 내려받고 서명·암호화 키를 `weknora/.env`에 생성합니다.

### 요구사항

- Docker Desktop이 설치되어 있고 실행 중이어야 합니다. `docker info`가 성공해야 하며, Compose v2(`docker compose`)를 사용합니다.
- `openssl`과 `curl`이 필요합니다. `openssl`은 최초 실행 시 `JWT_SECRET`, `SYSTEM_AES_KEY`를 만들고, `curl`은 헬스체크에서 UI 응답을 확인합니다.
- 기본 포트 **18080**이 비어 있어야 합니다. 다른 프로그램이 사용 중이면 아래처럼 확인하고, 첫 실행 후 `weknora/.env`의 `FRONTEND_PORT`를 빈 포트로 바꿉니다.
  ```sh
  lsof -nP -iTCP:18080 -sTCP:LISTEN
  ```
- 첫 실행은 이미지 다운로드와 초기 기동 때문에 몇 분 걸릴 수 있습니다.

### 기동·상태 확인·종료

```sh
# 기동: weknora/.env가 없으면 키를 생성하고, 컨테이너가 healthy가 될 때까지 기다린 뒤 헬스체크
./scripts/weknora-up.sh

# 상태 확인: Docker 데몬, frontend 포트 매핑, app/docreader healthy, UI HTTP 응답 확인
./scripts/weknora-health.sh

# 종료: 컨테이너, 전용 네트워크, 문서 파서 임시 볼륨 정리 (weknora/data/는 보존)
./scripts/weknora-down.sh
```

`OK`가 표시되면 브라우저에서 [WeKnora UI](http://127.0.0.1:18080/)를 엽니다. 포트를 바꾸려면 첫 실행 후 `weknora/.env`의 `FRONTEND_PORT`를 수정하고 기동 명령을 다시 실행합니다. 헬스체크는 Docker 데몬, API, 문서 파서와 UI를 확인하며 정상일 때 0, 중단되었거나 준비 중일 때 1을 반환합니다.

### 데이터 위치

- SQLite 데이터베이스: `weknora/data/weknora.db`
- 업로드 문서와 파일: `weknora/data/uploads/`
- 비밀 키(`JWT_SECRET`, `SYSTEM_AES_KEY`)와 포트 설정: `weknora/.env`

`weknora/data/`는 호스트 디렉터리를 그대로 마운트하므로 `weknora-down.sh`로 종료해도 유지됩니다. 백업 시 이 디렉터리와 `weknora/.env`를 함께 보관하세요. 암호화 키가 없으면 기존 데이터를 복호화할 수 없습니다.

### 트러블슈팅

- **`Cannot connect to the Docker daemon`**: Docker Desktop을 실행한 뒤 다시 시도합니다.
- **18080 포트 충돌**: 위 `lsof` 명령으로 사용 프로세스를 확인하거나 `weknora/.env`의 `FRONTEND_PORT`를 바꿉니다.
- **기동 직후 헬스체크 실패**: 첫 실행은 이미지 다운로드와 앱 초기화로 시간이 걸립니다. `./scripts/weknora-health.sh`를 다시 실행하고, 계속 실패하면 `cd weknora && docker compose ps`와 `docker compose logs app docreader`를 확인합니다.
- **`set JWT_SECRET ...` / `set SYSTEM_AES_KEY ...` 오류**: `weknora/.env`에 키가 비어 있는 경우입니다. 백업한 `.env`를 복원하거나, 보존할 데이터가 없을 때만 `.env`를 지우고 `./scripts/weknora-up.sh`를 다시 실행해 새로 생성합니다.
- **데이터를 열 수 없거나 복호화 실패**: `weknora/data/`와 그 데이터를 만들 때 사용한 `weknora/.env`가 짝이 맞아야 합니다. 백업본을 함께 복원합니다.
- **완전 초기화**: `./scripts/weknora-down.sh` 후 `weknora/data/`를 지우고 다시 기동합니다. 이 경우 기존 문서와 설정이 모두 사라집니다.

포트, 볼륨, 환경변수 전체 목록은 [docs/weknora.md](docs/weknora.md)를 참고하세요. 로컬 단일 인스턴스 구성은 공식 Lite 설정을 따릅니다. [WeKnora v0.9.1](https://github.com/Tencent/WeKnora/tree/v0.9.1)

# WeKnora 로컬 구성 참조

이 문서는 `weknora/docker-compose.yml` 기준의 포트, 볼륨, 환경변수를 정리합니다. 실행 방법과 트러블슈팅은 [README의 WeKnora 로컬 실행](../README.md#weknora-로컬-실행)을 먼저 보세요.

## 구성

| 서비스 | 이미지 | 역할 | 호스트 노출 |
|---|---|---|---|
| `frontend` | `wechatopenai/weknora-ui:v0.9.1` | 웹 UI, `app`으로 프록시 | `127.0.0.1:18080` (기본) |
| `app` | `wechatopenai/weknora-app:v0.9.1` | API, SQLite, 파일 저장 | 없음 (내부 8080) |
| `docreader` | `wechatopenai/weknora-docreader:v0.9.1` | 문서 파서 gRPC | 없음 (내부 50051) |

Compose 프로젝트 이름은 `weknora-local`입니다. UI만 루프백 주소에 바인딩되므로 외부 네트워크에서는 접근할 수 없습니다.

## 포트

| 포트 | 바인딩 | 용도 |
|---|---|---|
| `18080` | `127.0.0.1` | UI/API 진입점. `weknora/.env`의 `FRONTEND_PORT`로 변경 |
| `8080` | 컨테이너 내부 | `app` API. 호스트에 게시되지 않음 |
| `50051` | 컨테이너 내부 | `docreader` gRPC. 호스트에 게시되지 않음 |
| `11434` | 호스트 | 선택 사항인 Ollama. `app`이 `host.docker.internal:11434`로 접근 |

포트 충돌 확인:

```sh
lsof -nP -iTCP:18080 -sTCP:LISTEN
```

## 볼륨

| 이름/경로 | 유형 | 마운트 | 내용 | `down --volumes` 시 |
|---|---|---|---|---|
| `weknora/data/` | 호스트 바인드 | `app:/data/files` | SQLite DB(`weknora.db`), 업로드 파일(`uploads/`) | **보존** |
| `docreader-tmp` | 명명된 볼륨 | `docreader:/tmp/docreader`, `app:/tmp/docreader:ro` | 문서 파서 임시 파일 | 삭제 |

`weknora-down.sh`는 `docker compose down --volumes`를 실행하므로 컨테이너, 네트워크와 `docreader-tmp` 볼륨은 지워지지만 `weknora/data/`는 남습니다.

## 환경변수

### `weknora/.env`

`weknora/.env.example`을 기반으로 `weknora-up.sh`가 최초 실행 시 생성합니다. 이 파일은 `.gitignore`에 포함되어 있습니다.

| 변수 | 기본/생성 | 설명 |
|---|---|---|
| `FRONTEND_PORT` | `18080` | UI 호스트 포트. `127.0.0.1:${FRONTEND_PORT}:80`으로 게시 |
| `JWT_SECRET` | `openssl rand -hex 32` | 최초 실행 시 자동 생성. 로그인 토큰 서명 키 |
| `SYSTEM_AES_KEY` | `openssl rand -hex 16` | 최초 실행 시 자동 생성. 저장 데이터 암호화 키 |

`JWT_SECRET`과 `SYSTEM_AES_KEY`가 비어 있으면 Compose가 기동을 거부합니다. `SYSTEM_AES_KEY`를 잃으면 기존 데이터를 복호화할 수 없으므로 `weknora/data/`와 함께 백업하세요.

### Compose에 고정된 `app` 환경변수

| 변수 | 값 | 의미 |
|---|---|---|
| `GIN_MODE` | `release` | Gin 실행 모드 |
| `DB_DRIVER` | `sqlite` | 데이터베이스 드라이버 |
| `DB_PATH` | `/data/files/weknora.db` | 호스트의 `weknora/data/weknora.db` |
| `RETRIEVE_DRIVER` | `sqlite` | 검색 인덱스 저장소 |
| `STORAGE_TYPE` | `local` | 파일 저장 방식 |
| `LOCAL_STORAGE_BASE_DIR` | `/data/files/uploads` | 호스트의 `weknora/data/uploads/` |
| `STREAM_MANAGER_TYPE` | `memory` | 단일 인스턴스용 스트림 관리 |
| `DOCREADER_ADDR` | `docreader:50051` | 문서 파서 gRPC 주소 |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | 호스트 Ollama 주소 (선택) |

## 운영 명령

```sh
# 기동 (키 생성 → compose up --wait → 헬스체크)
./scripts/weknora-up.sh

# 상태 확인 (성공 시 OK와 URL, 실패 시 DOWN 사유를 stderr로 출력하고 exit 1)
./scripts/weknora-health.sh

# 종료 (컨테이너/네트워크/임시 볼륨 정리, weknora/data/ 보존)
./scripts/weknora-down.sh

# 로그
cd weknora && docker compose logs -f app docreader

# 컨테이너 상태
cd weknora && docker compose ps
```

## 백업과 초기화

백업:

```sh
./scripts/weknora-down.sh
tar -czf weknora-backup.tgz weknora/data weknora/.env
```

복원은 같은 위치에 `weknora/data/`와 `weknora/.env`를 되돌린 뒤 `./scripts/weknora-up.sh`를 실행합니다. 완전 초기화는 `./scripts/weknora-down.sh` 후 `weknora/data/`를 삭제하고 다시 기동합니다. 이때 기존 문서와 설정은 복구할 수 없습니다.

## 참고

- [WeKnora v0.9.1](https://github.com/Tencent/WeKnora/tree/v0.9.1)
- [Compose 파일](../weknora/docker-compose.yml)
- [환경변수 예시](../weknora/.env.example)

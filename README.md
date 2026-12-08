# Daily Tech Briefing

매일 기술 소스를 수집해 KST 날짜 기준으로 정규화한 JSON을 만드는 파이프라인입니다.

## Collector

지정한 KST 하루 동안 공개된 기술 소스를 모아 `<out>/<YYYY-MM-DD>.json`으로 저장합니다.
소스 하나가 실패해도 나머지 소스 수집은 계속되며, 실패한 소스는 그때까지 수집된 항목만 남습니다.

### 설치

Python 3가 필요합니다.

```sh
pip install -r requirements.txt
```

### 실행

```sh
python -m briefing.collector --date YYYY-MM-DD --out data/raw/
```

- `--date`: 수집할 KST 날짜. 생략하면 실행 시점 기준 **어제**(KST)입니다.
- `--out`: 출력 디렉터리. 생략하면 `data/raw`입니다. 없으면 자동 생성됩니다.
- 결과 파일은 `<out>/<YYYY-MM-DD>.json`이며, 임시 파일에 쓴 뒤 교체하므로 중간에 깨진 파일이 남지 않습니다.
- 실행 중 소스별 수집 건수와 총 건수를 표준출력에, 총 50건 미만이면 경고를 표준에러에 출력합니다. 소스 일부가 실패해도 종료 코드는 0입니다.

### 지원 소스

| 소스 | 수집 범위 | `source` / `source_detail` |
|---|---|---|
| Hacker News | 해당 KST 하루의 100점 이상 스토리 + 상위 50개 보충 | `hackernews` / `story` |
| arXiv | `cs.AI`, `cs.LG`, `cs.CL` 신규 제출 논문 | `arxiv` / 해당 카테고리 |
| GitHub Trending | 일별 스냅샷 상위 25개 저장소 | `github_trending` / `daily` |
| AI 블로그 RSS | Anthropic, OpenAI, DeepMind, Google Research, Meta AI 피드 중 해당 날짜 게시물 | `rss` / 피드 키 |
| GeekNews | GeekNews RSS 중 해당 날짜 게시물 | `geeknews` / `geeknews` |

RSS 피드 키는 `anthropic_blog`, `openai_blog`, `deepmind_blog`, `google_research`, `meta_ai`입니다.

### 출력 스키마

최상위 객체는 `collected_at`(UTC 수집 시각), `date`(수집 대상 KST 날짜), `items`(레코드 배열)로 구성됩니다.

```json
{
  "collected_at": "2026-12-08T05:59:23Z",
  "date": "2026-12-07",
  "items": [
    {
      "id": "86f81607d4214ce3d5546d4f9b4f77cfac943364",
      "source": "hackernews",
      "source_detail": "story",
      "title": "Materia-UI: A Final Fantasy VII UI component library",
      "url": "https://www.materia-ui.com/",
      "author": "harmoni-pet",
      "published_at": "2026-12-07T14:32:15Z",
      "raw_summary": "",
      "metrics": {"score": 722, "comments": 145},
      "tags": []
    }
  ]
}
```

레코드 필드는 `id`, `source`, `source_detail`, `title`, `url`, `author`, `published_at`, `raw_summary`, `metrics`, `tags`입니다.
`id`는 `sha1(source + url)`로 결정적이며, 같은 ID는 먼저 수집된 레코드만 남습니다.
`published_at`은 항상 UTC(RFC 3339, 초 단위)이고, 소스별 `metrics`/`tags`와 상세 스키마는 [docs/collector.md](docs/collector.md)를 참고하세요.

### Known Issues

- **Anthropic 블로그 수집 불가**: `https://www.anthropic.com/news/rss.xml`이 HTTP 404를 반환해 `rss/anthropic_blog`는 매번 0건입니다.
- **Meta AI 블로그 수집 불가**: `https://ai.meta.com/blog/rss/`가 유효한 RSS/Atom 피드가 아니어서 `rss/meta_ai`는 `Invalid feed`로 실패합니다.
- **AI 블로그 RSS 0건 빈발**: 게시 시각이 대상 KST 하루 안에 있는 항목만 남기므로, 피드가 최신 글만 제공하거나 날짜가 없는 경우 0건이 될 수 있습니다.
- **GitHub Trending은 스냅샷 의존**: 외부 일별 스냅샷(`linmoxi33/github-trending-dataset`)에 해당 날짜 파일이 없거나 `captured_at`이 대상 날짜 밖이면 모듈이 실패해 0건입니다.
- **GeekNews 피드 보관 ~6시간**: 피드가 최근 20건·약 6시간만 제공하므로 다음날 수집 시 전날 항목이 이미 롤오버되어 0건이 되기 쉽습니다.
- **Hacker News는 100점 이상만**: 검색 인덱스 기준이라 100점 미만 스토리는 수집되지 않습니다.
- **재실행 시 결과가 달라질 수 있음**: `collected_at`은 실행 시각이고, 같은 날짜 파일을 덮어씁니다. GitHub Trending과 HN 상위 목록은 실행 시점 상태를 반영합니다.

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

포트, 볼륨, 환경변수 전체 목록은 [docs/weknora.md](docs/weknora.md)를 참고하세요. 로컬 데모용 SQLite 구성은 공식 서버 이미지의 sqlite 드라이버가 FTS5 없이 빌드되어 **키워드 검색이 비활성화**된 상태로 동작합니다(벡터 검색만 수행). 키워드 검색이 필요하면 [WeKnora v0.9.1](https://github.com/Tencent/WeKnora/tree/v0.9.1)의 Lite 바이너리나 postgres/pgvector 기반 구성을 사용하세요.

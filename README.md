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

## Summarizer

Collector가 만든 `<YYYY-MM-DD>.json`을 읽어 중복 기사를 묶고 점수순으로 정렬한 뒤,
상위 기사의 제목과 요약을 한국어로 만들어 `<out>/<YYYY-MM-DD>.json`으로 저장합니다.
번역에는 OpenAI `gpt-4o-mini`를 사용하며, 결과는 `<out>/.translations.sqlite3`에 캐시됩니다.

### 설치와 API 키

Collector와 같은 의존성을 사용합니다.

```sh
pip install -r requirements.txt
```

`OPENAI_API_KEY`가 필요합니다. 저장소 루트에 `.env` 파일을 만들고 아래처럼 설정하세요.
실제 키 값을 README, 코드, 로그, 커밋에 넣지 마세요. 루트 `.env`는 `.gitignore`에 포함되어 있습니다.

```sh
# .env (저장소 루트)
OPENAI_API_KEY=<your-openai-api-key>
```

셸에서 `export OPENAI_API_KEY=...`로 지정해도 됩니다. 키가 없으면 실행이 즉시 실패합니다.

### 실행

```sh
python -m briefing.summarizer --in data/raw/2026-12-07.json --out data/briefing/
```

- `--in`: Collector 출력 JSON 경로 (필수)
- `--out`: 출력 디렉터리. 생략하면 `data/briefing`이고 없으면 생성됩니다.
- `--limit`: 입력 `items`의 앞에서부터 N건만 처리합니다. 생략하면 전체를 처리합니다.

설정은 저장소 루트의 `config.yaml`에서 항상 읽습니다. 출력 파일 이름은 입력의 `date` 필드에서
가져오며, 같은 날짜 파일이 있으면 원자적으로 덮어씁니다.

### 랭킹 공식

```text
base = {
  hackernews:      metrics.score / 10,
  github_trending: metrics.stars / 100,
  arxiv:           5,
  rss:             10,
  geeknews:        5,
}
score = base × max(매칭된 keyword_weights 값, 1.0)
```

제목·`raw_summary`·`tags`에서 키워드를 찾아(대소문자·구두점 무시, 복수형 `s` 허용) 매칭된
가중치 중 **가장 큰 값 하나만** 곱합니다. 매칭이 없으면 `1.0`입니다.

점수 내림차순으로 정렬한 뒤, 정규화한 제목의 유사도가 **0.8보다 큰** 항목을 하나의 클러스터로
묶습니다(중간 항목을 거친 연결 포함). 클러스터의 대표는 점수가 가장 높은 항목이고, 나머지는
`duplicates`로 기록됩니다.

### 설정 (`config.yaml`)

```yaml
TOP_N: 5
keyword_weights:
  agent: 2.0
  MoE: 2.0
  RAG: 2.0
  Claude: 2.0
  GPT: 2.0
```

| 항목 | 설명 |
|---|---|
| `TOP_N` | 상위 몇 개 클러스터를 `important`로 볼지. 기본값 5. 이 항목만 요약을 생성 |
| `keyword_weights` | 키워드별 점수 배수. 여러 개가 매칭되면 가장 큰 값만 적용. 생략하면 실행 실패 |

`TOP_N`은 점수 기준이 아니라 정렬된 클러스터의 순번 기준입니다. `TOP_N`과 `--limit`으로
OpenAI 호출 수를 조절할 수 있습니다.

### 출력 스키마

```json
{
  "date": "2026-12-07",
  "generated_at": "2026-12-08T06:27:23Z",
  "important": [
    {
      "id": "86f81607d4214ce3d5546d4f9b4f77cfac943364",
      "title": "Materia-UI: A Final Fantasy VII UI component library",
      "url": "https://www.materia-ui.com/",
      "source": "hackernews",
      "score": 72.2,
      "title_ko": "메테리아-UI: 파이널 판타지 VII UI 컴포넌트 라이브러리",
      "summary_ko": "메테리아-UI는 ... (3~4문장 요약)",
      "duplicates": []
    }
  ],
  "regular": [
    {
      "id": "327db8a23b2574673ecd3dc7f8c31231ee833f43",
      "title": "I Found an RCE on www.google.com",
      "url": "https://simonkoeck.com/writeups/google-formbox-django-template-rce",
      "source": "hackernews",
      "score": 11.8,
      "title_ko": "www.google.com에서 RCE를 발견했습니다"
    }
  ],
  "stats": {
    "total_items": 6,
    "important": 5,
    "regular": 1,
    "clusters": 6
  }
}
```

- `important`: 상위 `TOP_N` 클러스터의 대표 항목. `title_ko`와 `summary_ko`를 가집니다.
- `regular`: 나머지 클러스터의 대표 항목. `title_ko`만 가집니다.
- `duplicates`: 같은 클러스터의 나머지 항목(`id`, `source`, `url`). `important`에는 항상 있고,
  `regular`에는 중복이 있을 때만 있습니다.
- `stats`: `total_items`(처리한 입력 수), `important`/`regular`(배열 길이),
  `clusters`(클러스터 수, `important + regular`와 같음).
- `score`: 소스별 기본 점수에 키워드 가중치를 곱한 값입니다.

표준출력에는 출력 경로와 함께 `calls`, `tokens`, `fallbacks`, `elapsed`가 한 줄로 출력됩니다.
개별 번역이 실패하면 `title_ko`는 원문 제목, `summary_ko`는 `raw_summary`로 대체되고 `fallbacks`가
증가합니다. 캐시는 항목 `id` 기준이며, 같은 `--out`으로 다시 실행하면 이미 제목(과 필요한 요약)이
캐시에 있는 항목은 호출하지 않습니다. 번역을 새로 받으려면 `<out>/.translations.sqlite3`를 지웁니다.

옵션·캐시·실패 처리·제약의 전체 내용은 [docs/summarizer.md](docs/summarizer.md)를 참고하세요.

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

## Writers

Summarizer가 만든 `<YYYY-MM-DD>.json`을 읽어 Notion 페이지를 만들고, `important` 항목을 WeKnora
knowledge base에 적재합니다. WeKnora가 응답하지 않으면 해당 날짜 브리핑을 `data/pending/`에 쌓아 두고,
다음 실행에서 오래된 날짜부터 순서대로 백필합니다.

### 설치와 환경변수

Collector, Summarizer와 같은 의존성에 `notion-client`가 추가되어 있습니다.

```sh
pip install -r requirements.txt
```

저장소 루트의 `.env`에 아래 값을 설정합니다. 실제 키 값을 README, 코드, 로그, 커밋에 넣지 마세요.
루트 `.env`는 `.gitignore`에 포함되어 있습니다.

```sh
# .env (저장소 루트)
NOTION_TOKEN=<your-notion-integration-token>
NOTION_PARENT_PAGE_ID=<notion-parent-page-id>
WEKNORA_URL=http://127.0.0.1:18080
WEKNORA_API_KEY=<your-weknora-api-key>
WEKNORA_KNOWLEDGE_BASE_ID=<your-knowledge-base-id>
SLACK_WEBHOOK_URL=<your-slack-webhook-url>
```

| 변수 | 필수 여부 | 설명 |
|---|---|---|
| `NOTION_TOKEN` | 실제 실행 시 필수 | Notion integration token. 만든 페이지의 부모 페이지에 integration을 연결해야 합니다. |
| `NOTION_PARENT_PAGE_ID` | 실제 실행 시 필수 | 브리핑 페이지를 만들 부모 페이지 ID. `--dry-run`에서는 없으면 `DRY_RUN_PARENT`를 씁니다. |
| `WEKNORA_URL` | 선택 | WeKnora API 주소. 기본값은 `http://localhost:8080`입니다. 로컬 Compose는 `app`의 8080을 호스트에 게시하지 않고 UI 18080만 열므로 `http://127.0.0.1:18080`을 지정합니다. |
| `WEKNORA_API_KEY` | `important`가 있을 때 필수 | knowledge API 호출에 `X-API-Key` 헤더로 보냅니다. |
| `WEKNORA_KNOWLEDGE_BASE_ID` | `important`가 있을 때 필수 | 브리핑을 적재할 knowledge base ID입니다. |
| `SLACK_WEBHOOK_URL` | Slack 전송 시 필수 | 브리핑과 로컬 백필 지연 알림을 받을 채널의 Incoming Webhook URL입니다. |

이미 셸에 설정된 환경변수는 `.env` 값보다 우선합니다. Notion 키가 없으면 실행이 `KeyError`로
실패하고, WeKnora 키가 없으면 해당 날짜를 `data/pending/`에 남긴 뒤 경고만 출력하고 Notion 게시는
계속합니다.

### 실행

```sh
python -m briefing.writers --in data/briefing/2026-12-07.json
```

- `--in`: Summarizer 출력 JSON 경로 (필수). 이 파일 기준 두 단계 위 디렉터리를 데이터 루트로 사용하므로
  `data/briefing/<YYYY-MM-DD>.json` 형태를 그대로 넘기세요.
- 출력 파일은 만들지 않습니다. Notion 게시와 WeKnora 적재가 끝나면
  `{"notion_page_id": ..., "weknora": {...}}` 한 줄을 표준출력에 남깁니다.
- 실행 순서는 WeKnora 적재 → Notion 게시입니다. WeKnora가 꺼져 있어도 Notion 게시는 계속됩니다.

### `--dry-run`

```sh
python -m briefing.writers --in data/briefing/2026-12-07.json --dry-run
```

Notion 요청 본문만 만들어 표준출력에 JSON으로 출력하고 종료합니다. 네트워크 호출, `data/pending/`
백필, `data/synced.txt` 갱신은 하지 않으므로 토큰 없이 페이지 구성을 확인할 때 쓸 수 있습니다.

### WeKnora 백필 (`data/pending`)

- 실행할 때마다 해당 날짜 브리핑이 아직 동기화되지 않았으면 `data/pending/<YYYY-MM-DD>.json`에
  원자적으로 저장합니다. WeKnora `/health`가 5초 안에 응답하면 바로 처리하고 파일을 지웁니다.
- 헬스체크가 실패하면 아직 동기화되지 않은 날짜의 적재를 건너뛰고 pending 파일을 남깁니다.
  다음 실행에서 헬스체크가 통과하면 날짜 오름차순으로 하나씩 적재합니다.
- 적재에 성공한 날짜는 `data/synced.txt`에 한 줄씩 추가되고 pending 파일은 삭제됩니다. 실패한 날짜는
  경고만 남기고 pending에 보존되어 다음 실행에서 다시 시도합니다.
- `data/synced.txt`는 같은 날짜를 두 번 적재하지 않기 위한 원장입니다. 항목 단위 중복은 knowledge
  제목에 넣은 `[<date>/<id>]` 식별자로 검색해 거릅니다.
- WeKnora가 3일 연속 내려가 있으면 결과 JSON의 `alert`에 `WeKnora 다운, 데이터 N일치 pending`이
  들어갑니다. 로컬 백필 후에도 3일치 이상 남으면 동기화 스크립트가 Slack 경고를 보냅니다.

### Notion 페이지

- 제목은 `<YYYY-MM-DD> AI/Tech 브리핑`이고, 부모 페이지에 같은 제목의 하위 페이지가 이미 있으면
  `(재생성)`을 붙여 새 페이지를 만듭니다.
- `important`는 `하이라이트` 아래에 제목·원문 링크·요약·소스로, `regular`는 `기타 소식` 아래에
  목록으로 들어갑니다. 블록은 100개씩 나눠 전송합니다.
- Notion 게시가 실패하면 예외로 종료됩니다. 이때 WeKnora 적재는 이미 끝났을 수 있으므로 재실행하면
  WeKnora는 중복을 거르고 Notion 페이지만 다시 만듭니다.

세부 동작, 상태 파일, 실패 처리와 제약은 [docs/writers.md](docs/writers.md)를 참고하세요.

## 매일 07:00 KST 브리핑

기본 브랜치의 `.github/workflows/daily.yml`이 UTC 22:00에 전날 KST 날짜의 수집·요약·Notion 게시·Slack 알림을 실행합니다. Slack에는 하이라이트 제목, 기타 소식 건수와 해당 날짜의 Notion 페이지 링크가 표시됩니다. 러너는 raw, briefing, WeKnora 백필용 pending JSON을 `daily-YYYY-MM-DD-시도번호` artifact로 보관합니다. 실행 상세 화면의 **Artifacts**에서 내려받을 수 있습니다.

### GitHub Secrets 등록과 수동 실행

저장소의 **Settings → Secrets and variables → Actions → New repository secret**에서 다음 네 값을 개별 등록하세요.

| 이름 | 값 |
|---|---|
| `OPENAI_API_KEY` | `<OpenAI API 키>` |
| `NOTION_TOKEN` | `<부모 페이지에 연결한 integration의 토큰>` |
| `NOTION_PARENT_PAGE_ID` | `<부모 페이지 ID>` |
| `SLACK_WEBHOOK_URL` | `<알림 채널의 Incoming Webhook URL>` |

**Actions → Daily AI/Tech Briefing → Run workflow**에서 날짜를 비워 두면 어제를 처리합니다. 특정 날짜를 재실행하려면 `YYYY-MM-DD`를 입력하세요. 재실행하면 Notion 페이지와 Slack 메시지가 다시 생성됩니다. GitHub CLI에서도 실행할 수 있습니다.

```sh
gh workflow run daily.yml -f date=2026-12-07
```

로컬에서 Slack 메시지를 먼저 확인하려면 생성된 브리핑과 Notion 페이지 URL로 아래 명령을 실행하세요. 실제 전송하려면 저장소 루트의 `.env`에 `SLACK_WEBHOOK_URL`을 설정하고 `--dry-run`을 제거하세요.

```sh
python -m briefing.notifier --briefing data/briefing/2026-12-07.json \
  --notion-url 'https://www.notion.so/<page-id>' --dry-run
```

### Mac crontab에 등록하는 법

Mac에 저장소를 체크아웃하고 루트에 `.venv`를 만든 뒤 `.venv/bin/pip install -r requirements.txt`를 실행하세요. 위 Writers 섹션의 WeKnora 환경변수와 Slack webhook을 설정하고, GitHub CLI에서 `gh auth login`으로 Actions artifact 읽기 권한이 있는 계정에 로그인하세요. `GH_REPO`를 지정하면 아직 처리하지 않은 날짜의 artifact를 받아 WeKnora에 적재합니다. 생략하면 로컬 `data/pending/`만 처리합니다.

```sh
GH_REPO=OWNER/REPO ./scripts/local-sync.sh
```

`crontab -e`에서 다음 항목을 추가하세요. 경로와 저장소 이름을 실제 값으로 교체하고 Mac 시간대를 서울로 설정하면 매일 09:00 KST에 실행됩니다.

```cron
PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
0 9 * * * cd /path/to/triton && GH_REPO=OWNER/REPO ./scripts/local-sync.sh >> local-sync.log 2>&1
```

백필 후에도 3일치 이상 남으면 Slack 경고를 보냅니다. 실패한 날짜는 다음 실행에서 재시도하므로 `data/pending/`과 `data/synced.txt`를 보존하세요. Mac이 장기간 꺼져 있으면 다운로드 전에 Actions artifact 보존 기간이 만료될 수 있습니다.

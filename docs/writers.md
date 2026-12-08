# Writers 상세 문서

`briefing.writers`는 Summarizer가 만든 하루치 브리핑(`data/briefing/<YYYY-MM-DD>.json`)을 읽어
Notion 페이지로 게시하고, `important` 항목을 WeKnora knowledge base에 적재합니다.
WeKnora가 내려가 있으면 브리핑을 큐에 쌓아 두었다가 다음 실행에서 백필합니다.

이 문서는 실행 방법, 환경변수, WeKnora 백필 상태 파일, Notion 페이지 구성과 실패 처리를 정리합니다.
기본 사용법은 [README의 Writers](../README.md#writers)를 먼저 보세요.

## 실행

```sh
python -m briefing.writers --in data/briefing/2026-12-07.json
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--in` | (필수) | Summarizer 출력 JSON 경로 |
| `--dry-run` | 꺼짐 | Notion 요청 본문만 표준출력에 출력하고 네트워크 호출·상태 변경 없이 종료 |

- 저장소 루트의 `.env`를 `python-dotenv`로 읽습니다. 이미 셸에 설정된 환경변수가 있으면 그 값이
  우선합니다.
- 입력의 `date` 필드를 기준 날짜로 사용합니다. 파일명은 사용하지 않습니다.
- **데이터 루트는 `--in` 경로의 두 단계 위 디렉터리**입니다. 예를 들어
  `data/briefing/2026-12-07.json`을 넘기면 `data/pending/`, `data/synced.txt`를 씁니다.
  다른 위치의 파일을 넘기면 그 위치 기준으로 상태 파일이 생기므로 `data/briefing/` 아래 파일을
  그대로 넘기는 것을 권장합니다.
- 실제 실행 순서는 WeKnora 적재(`archive`) → Notion 게시(`publish`)입니다.

### `--dry-run`

```sh
python -m briefing.writers --in data/briefing/2026-12-07.json --dry-run
```

Notion 페이지 생성 요청과 같은 JSON을 `ensure_ascii=False`, 들여쓰기 2칸으로 출력합니다.
`NOTION_PARENT_PAGE_ID`가 없으면 `DRY_RUN_PARENT`를 부모로 씁니다. WeKnora 적재와 pending/synced
갱신은 하지 않으므로 토큰과 WeKnora 없이 페이지 구성을 점검할 수 있습니다.

## 환경변수

| 변수 | 필수 여부 | 사용처 |
|---|---|---|
| `NOTION_TOKEN` | 실제 실행 시 필수 | Notion client 인증 |
| `NOTION_PARENT_PAGE_ID` | 실제 실행 시 필수 | 새 페이지의 부모 페이지 ID |
| `WEKNORA_URL` | 선택 | WeKnora API 기본 주소. 기본값 `http://localhost:8080`, 끝의 `/`는 제거 |
| `WEKNORA_API_KEY` | `important`가 있을 때 필수 | 모든 WeKnora 요청의 `X-API-Key` 헤더 |
| `WEKNORA_KNOWLEDGE_BASE_ID` | `important`가 있을 때 필수 | 적재 대상 knowledge base ID |
| `SLACK_WEBHOOK_URL` | 예약 | 현재 코드는 읽지 않음. 경고는 결과 JSON의 `alert`로만 남음 |

- 로컬 Compose는 `frontend`의 18080만 호스트에 게시하고 `app`의 8080은 게시하지 않습니다.
  로컬 구성을 쓸 때는 `WEKNORA_URL=http://127.0.0.1:18080`으로 지정해야 합니다.
- Notion integration은 부모 페이지에 연결(초대)되어 있어야 페이지를 만들 수 있습니다.
- `NOTION_TOKEN`이나 `NOTION_PARENT_PAGE_ID`가 없으면 실제 실행 시 `KeyError`로 종료됩니다.
- `important`가 비어 있으면 WeKnora knowledge base ID와 API 키 없이도 실행됩니다.

## Notion 게시

### 페이지 구성

페이지 제목은 `<YYYY-MM-DD> AI/Tech 브리핑`입니다. 본문은 아래 순서로 만듭니다.

1. `heading_2` **하이라이트**
2. `important` 항목마다
   - `heading_3`: `title_ko`
   - `paragraph`: 원문 제목(원문 URL 링크)
   - `paragraph`: `summary_ko`
   - `paragraph`: `source` (코드 서식)
3. `heading_2` **기타 소식**
4. `regular` 항목마다 `bulleted_list_item`: `title_ko — 원문 링크 · source`

rich text는 1000자 단위로 나눠 전송합니다. 본문 블록은 첫 요청에 100개까지 넣고, 나머지는
100개씩 나눠 `blocks.children.append`로 추가합니다.

### 재생성 처리

게시 전에 부모 페이지의 하위 페이지 제목을 조회합니다. 같은 제목(`<date> AI/Tech 브리핑`)이 이미
있으면 새 페이지 제목에 ` (재생성)`을 붙입니다. 기존 페이지를 수정하거나 지우지는 않습니다.

## WeKnora 적재와 백필

### 날짜 단위 큐

실행할 때마다 `data/pending/` 아래 상태를 확인합니다. 브리핑 날짜가 아직 동기화되지 않았고
`data/pending/<date>.json`이 없으면 입력 브리핑을 임시 파일에 쓴 뒤 교체하는 방식으로 저장합니다.

그다음 `WEKNORA_URL/health`를 5초 타임아웃으로 호출합니다.

- **healthy**: `data/pending/.outage-days`를 비우고, 대기 중인 모든 날짜를 적재합니다.
- **unhealthy**: 적재를 모두 건너뜁니다. 해당 날짜가 아직 동기화되지 않았으면
  `data/pending/.outage-days`에 날짜를 기록합니다.

`data/pending/*.json`은 날짜 오름차순으로 처리합니다. 각 파일은 다음 순서로 검증합니다.

1. 파일의 `date`가 파일명(`<date>.json`)과 같은지 확인
2. `important`가 있는데 `WEKNORA_KNOWLEDGE_BASE_ID` 또는 `WEKNORA_API_KEY`가 없으면 오류로 보고
   pending에 보존
3. `important` 항목을 순서대로 적재하고, 성공하면 날짜를 `data/synced.txt`에 추가한 뒤 pending
   파일 삭제

한 날짜라도 오류가 나면 그 날짜만 경고를 남기고 pending에 남습니다. 이미 동기화된 날짜의 pending
파일은 적재 없이 삭제됩니다.

### 항목 적재

`important` 항목마다 knowledge base에 수동 knowledge를 만듭니다.

- 제목: `<title_ko> [<date>/<id>]`. `[date/id]`는 재시도 시 중복을 거르는 식별자입니다.
- 적재 전 `keyword=<date>/<id>`로 knowledge를 검색해 같은 제목이 있으면 건너뜁니다.
- 본문은 YAML이며 `title`(원문), `summary_ko`, `url`, `tech_tags`, `date`를 담습니다.
- `tech_tags`가 있으면 그대로 쓰고, 없으면 `config.yaml`의 `keyword_weights` 키 중 원문 제목에
  포함된 단어를 태그로 넣습니다. 원문 URL이 `github.com`이면 `owner/repo`도 태그에 추가합니다.
- 요청은 `POST /api/v1/knowledge-bases/<id>/knowledge/manual`에 `status: publish`,
  `process_config.graph_enabled: true`로 보냅니다. 응답에 knowledge ID가 없으면 오류로 처리합니다.
- `important`가 비어 있으면 네트워크 적재 없이 그 날짜를 동기화된 것으로 기록합니다.

### 상태 파일

| 경로 | 설명 |
|---|---|
| `data/pending/<YYYY-MM-DD>.json` | 아직 WeKnora에 적재하지 못한 브리핑 |
| `data/pending/.outage-days` | WeKnora가 내려가 있던 날짜 목록. healthy가 되면 비워짐 |
| `data/synced.txt` | 적재를 마친 날짜 원장. 한 줄에 날짜 하나 |

- `data/synced.txt`는 실행 중 `flock`으로 잠급니다. 다른 실행이 끝날 때까지 기다립니다.
- pending 저장과 원장 추가는 임시 파일 교체와 `fsync`를 사용해 중간에 깨진 상태를 남기지 않습니다.
- `data/pending/.gitkeep`만 저장소에 커밋되어 있고, 실제 pending 파일은 생성 산출물입니다.

### 결과와 경고

성공 시 표준출력에 다음 형태의 JSON 한 줄을 출력합니다.

```json
{"notion_page_id": "page-id", "weknora": {"healthy": true, "pending_days": 0, "consecutive_down_days": 0, "alert": null}}
```

| 필드 | 의미 |
|---|---|
| `healthy` | 이번 실행의 `/health` 결과 |
| `pending_days` | 실행 후 남은 pending 날짜 파일 수 |
| `consecutive_down_days` | 이번 브리핑 날짜부터 거슬러 올라가 연속으로 다운 처리된 날짜 수 |
| `alert` | 연속 3일 이상이면 `WeKnora 다운, 데이터 N일치 pending`, 아니면 `null` |

`consecutive_down_days`는 실행 당일이 아니라 입력 브리핑의 `date`를 기준으로 계산합니다.
`alert`는 문자열일 뿐이며 Slack 전송은 아직 구현되어 있지 않습니다.

## 실패 처리

- **WeKnora 다운**: 예외를 삼키고 경고 로그만 남긴 뒤 Notion 게시를 계속합니다. 브리핑은 pending에
  남아 다음 실행에서 백필됩니다.
- **pending 파일 손상·날짜 불일치·필수 키 누락**: 해당 날짜만 경고하고 pending에 보존합니다.
- **WeKnora 항목 적재 실패**: `requests.RequestException`, `ValueError`, `KeyError`를 잡아 경고하고
  해당 날짜 전체를 pending에 보존합니다. 실패 전에 처리한 항목은 이미 적재되었을 수 있지만,
  재시도 시 `[date/id]` 검색으로 중복을 거릅니다.
- **Notion 실패**: 예외를 잡지 않고 종료합니다. 이 시점에 WeKnora 적재는 이미 끝났을 수 있으므로,
  재실행하면 WeKnora는 중복을 거르고 Notion 페이지만 다시 만듭니다.
- **입력 오류**: `--in` 파일이 없거나 JSON이 잘못되면 예외로 종료됩니다.

## 알려진 제약

- 입력은 Summarizer 출력(`date`, `important`, `regular`)을 전제로 합니다. `important` 항목에는
  `title`, `title_ko`, `summary_ko`, `url`, `id`가 있어야 하고, `tech_tags`는 선택입니다.
- WeKnora 적재 대상은 `important`뿐입니다. `regular`는 Notion에만 들어갑니다.
- Notion 중복 검사는 부모 페이지의 직계 하위 페이지 제목만 비교합니다. `(재생성)` 페이지가 이미
  있어도 기준 제목이 같으면 다시 `(재생성)` 제목으로 새 페이지를 만듭니다.
- 실행 중간에 프로세스가 강제 종료되면 WeKnora 적재는 끝났는데 Notion 페이지가 없을 수 있습니다.
  재실행 시 WeKnora는 중복을 거르고 Notion에 새 페이지 또는 `(재생성)` 페이지가 생깁니다.
- `SLACK_WEBHOOK_URL`은 아직 사용되지 않습니다. 3일 이상 다운 경고는 실행 결과 JSON을 소비하는
  쪽에서 처리해야 합니다.
- `alert`와 `consecutive_down_days`는 `/health` 실패만 반영합니다. 헬스체크는 통과했는데 항목 적재가
  실패해 pending이 쌓이는 경우는 경고 대상이 아닙니다.

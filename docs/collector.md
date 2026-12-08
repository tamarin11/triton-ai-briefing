# Collector 상세 문서

`briefing.collector`는 지정한 KST 하루 동안 공개된 기술 소스를 수집해 하나의 JSON 파일로 정규화합니다.
이 문서는 실행 동작, 출력 스키마, 소스별 메타데이터, 알려진 제약을 정리합니다.

## 실행

```sh
python -m briefing.collector --date YYYY-MM-DD --out data/raw/
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--date` | 실행 시점 기준 어제(KST) | 수집 대상 KST 날짜 (`YYYY-MM-DD`) |
| `--out` | `data/raw` | 출력 디렉터리. 없으면 생성 |

출력 파일은 `<out>/<YYYY-MM-DD>.json`입니다. 같은 경로가 있으면 덮어쓰며, 같은 디렉터리의 임시 파일에 먼저 쓴 뒤 교체합니다.

표준출력에는 소스별로 새로 추가된 고유 레코드 수(`<source>: N`)와 `total: N (<path>)`가 출력됩니다.
총 50건 미만이면 `Warning: fewer than 50 items collected`가 표준에러에 출력됩니다.
소스별 실패는 `<이름> failed: <error>`로 출력되고(RSS는 피드 키 이름), 일부 소스가 실패해도 전체 실행은 종료 코드 0으로 끝납니다.
따라서 성공 여부는 종료 코드가 아니라 출력 건수와 경고로 판단해야 합니다.

## 날짜 경계

수집 대상 날짜는 KST 자정 기준 반개구간입니다.

```text
[YYYY-MM-DD 00:00:00 KST, YYYY-MM-DD+1 00:00:00 KST)
= [YYYY-MM-DD-1 15:00:00Z, YYYY-MM-DD 15:00:00Z)
```

소스가 제공하는 게시 시각을 UTC로 변환한 뒤 이 구간에 드는 레코드만 남깁니다.
출력의 `published_at`은 항상 UTC입니다. 예를 들어 KST 2026-12-07 00:00에 게시된 글은 `2026-12-06T15:00:00Z`로 기록됩니다.

## 처리 순서와 중복 제거

`hackernews` → `arxiv` → `github_trending` → `rss` → `geeknews` 순서로 수집합니다.
레코드 ID가 이미 있으면 추가하지 않으므로, 같은 ID가 여러 소스 경로에서 나오면 먼저 수집된 레코드가 남습니다.
소스별 출력 건수는 "해당 모듈이 추가한 새 고유 레코드 수"이며, 중복으로 버려진 레코드는 세지 않습니다.

## 레코드 스키마

`items` 배열의 각 원소는 아래 필드를 가집니다.

| 필드 | 타입 | 설명 |
|---|---|---|
| `id` | string | `sha1(source + url)`의 40자리 소문자 hex. 결정적이며 URL 기준 중복 제거에 사용 |
| `source` | string | 소스 식별자: `hackernews`, `arxiv`, `github_trending`, `rss`, `geeknews` |
| `source_detail` | string | 소스 내 세부 구분. 예: RSS 피드 키, arXiv 카테고리, `story`, `daily` |
| `title` | string | 제목. 연속 공백/개행을 한 칸으로 정규화 |
| `url` | string | 원문 URL. HN은 외부 URL이 없으면 토론 페이지 URL |
| `author` | string \| null | 작성자. 소스에 따라 사용자명, 소유자, 저자 목록, 피드 author |
| `published_at` | string | 게시 시각. UTC RFC 3339, 초 단위, `Z` 접미사 |
| `raw_summary` | string | 요약/본문 발췌. 없으면 빈 문자열. 소스별로 HTML 제거 여부가 다름 |
| `metrics` | object | 소스별 지표. 해당 없으면 `{}` |
| `tags` | array[string] | 소스별 태그/카테고리. 해당 없으면 `[]` |

최상위 객체는 아래 세 필드만 가집니다.

| 필드 | 타입 | 설명 |
|---|---|---|
| `collected_at` | string | 수집 실행 시각. UTC RFC 3339, 초 단위, `Z` 접미사 |
| `date` | string | 수집 대상 KST 날짜 (`YYYY-MM-DD`) |
| `items` | array | 레코드 배열 |

## 소스별 상세

### Hacker News (`hackernews`)

`source_detail`은 항상 `story`입니다.

1. Algolia 검색 인덱스(`search_by_date`)에서 대상 구간의 `points >= 100` 스토리를 100건씩 페이지네이션하며 수집합니다.
2. 이어서 Firebase `topstories` 상위 50개 중 아직 보지 않은 항목을 조회해, 대상 구간에 게시된 스토리를 보충합니다.

| 필드 | 내용 |
|---|---|
| `author` | HN 사용자명 (`author`/`by`) |
| `metrics` | `{"score": number, "comments": number}` |
| `tags` | 항상 `[]` |
| `raw_summary` | 스토리 텍스트(`story_text`/`text`). HTML 제거 없음, 없으면 `""` |
| `url` | 외부 링크가 없으면 `https://news.ycombinator.com/item?id=<id>` |

Algolia 검색이 실패하면 오류만 출력하고 상위 50개 보충 수집은 계속합니다. 개별 스토리 조회 실패는 건너뜁니다.

### arXiv (`arxiv`)

`cs.AI`, `cs.LG`, `cs.CL` 카테고리의 신규 제출 논문을 100건씩 조회하며, 페이지 사이에 3초 대기합니다.
`submittedDate` 범위는 대상 KST 하루를 UTC로 변환해 질의합니다.

| 필드 | 내용 |
|---|---|
| `source_detail` | 논문 카테고리 목록에서 `cs.AI`, `cs.LG`, `cs.CL` 중 처음 일치하는 값 |
| `author` | 저자 이름을 `, `로 연결 |
| `metrics` | 항상 `{}` |
| `tags` | 논문의 모든 카테고리 term (예: `["cs.LG", "stat.ML"]`) |
| `raw_summary` | 초록. 연속 공백/개행을 한 칸으로 정규화, HTML 제거 없음 |
| `url` | arXiv abs URL (`http:` → `https:`) |

대상 카테고리 태그가 없는 항목은 제외합니다. 페이지네이션 도중 실패하면 이미 받은 항목까지는 저장됩니다.

### GitHub Trending (`github_trending`)

GitHub은 현재 순위만 제공하므로, 외부 일별 스냅샷 `linmoxi33/github-trending-dataset`의 `data/<date>.json`을 사용합니다.
스냅샷의 `captured_at`이 대상 KST 하루 안에 있어야 하며, 벗어나면 모듈이 실패합니다.
`lists.daily` 상위 25개만 수집합니다.

| 필드 | 내용 |
|---|---|
| `source_detail` | 항상 `daily` |
| `author` | 저장소 소유자 (`owner`) |
| `metrics` | `{"stars": number}` (`stars_total`) |
| `tags` | 언어가 있으면 `[language]`, 없으면 `[]` |
| `raw_summary` | 저장소 설명, 없으면 `""` |
| `published_at` | 스냅샷의 `captured_at` (개별 저장소 게시 시각이 아님) |

### RSS 블로그 (`rss`)

`source`는 `rss`로 통일하고, 어느 피드인지는 `source_detail`로 구분합니다.

| `source_detail` | 피드 URL | 현재 상태 |
|---|---|---|
| `anthropic_blog` | `https://www.anthropic.com/news/rss.xml` | HTTP 404 |
| `openai_blog` | `https://openai.com/blog/rss.xml` | 수집 시도 |
| `deepmind_blog` | `https://deepmind.google/blog/rss.xml` | 수집 시도 |
| `google_research` | `https://research.google/blog/rss/` | 수집 시도 |
| `meta_ai` | `https://ai.meta.com/blog/rss/` | 유효한 피드 아님 (`Invalid feed`) |

| 필드 | 내용 |
|---|---|
| `author` | 피드 entry의 author. 없으면 `null` |
| `metrics` | 항상 `{}` |
| `tags` | 피드 entry의 카테고리 term |
| `raw_summary` | entry summary에서 HTML 태그를 제거하고 공백을 정리한 텍스트 |
| `published_at` | `published_parsed`, 없으면 `updated_parsed` |

`title`, `link`, 게시 시각 중 하나라도 없는 entry는 건너뜁니다.
피드 하나가 실패해도 다른 피드는 계속 수집합니다.

### GeekNews (`geeknews`)

RSS 파서를 그대로 사용하며 `source`와 `source_detail` 모두 `geeknews`입니다.
피드 주소는 `https://feeds.feedburner.com/geeknews-feed`입니다.
나머지 필드 규칙은 RSS와 같습니다 (`metrics`는 `{}`, `tags`는 피드 카테고리).

## 오류 처리와 재시도

- HTTP 요청은 연결 5초, 응답 20초 타임아웃이고 `User-Agent: DailyTechBriefing/1.0`을 사용합니다.
- 재시도는 일시적 오류에만 적용됩니다: HTTP 408, 429, 5xx, 타임아웃, 연결 오류. 최대 3회, 지수 백오프 1~4초.
- 그 외 HTTP 오류(예: 404)는 재시도 없이 즉시 실패합니다.
- 소스 모듈 단위로 예외를 격리하므로 한 소스가 실패해도 나머지는 수집됩니다. arXiv는 실패 직전까지 받은 항목을 유지하고, GitHub Trending과 GeekNews는 모듈 전체가 실패하면 0건입니다.
- HN은 Algolia 검색 실패와 개별 스토리 실패를 내부에서 처리합니다.
- RSS는 피드 단위로 실패를 격리합니다.

## Known Issues

- **Anthropic 블로그 0건**: `https://www.anthropic.com/news/rss.xml`이 HTTP 404를 반환합니다. 피드 URL을 바꾸려면 코드 수정이 필요합니다.
- **Meta AI 블로그 0건**: `https://ai.meta.com/blog/rss/`가 RSS/Atom 형식이 아니어서 `Invalid feed`로 실패합니다.
- **AI 블로그 RSS 0건 빈발**: 게시 시각이 대상 KST 하루 안에 있는 항목만 남기므로, 최신 글만 노출하거나 날짜가 없는 피드는 0건이 됩니다. 404가 아닌 피드도 하루치 항목이 없으면 정상적으로 0건입니다.
- **GitHub Trending 스냅샷 의존**: 대상 날짜 스냅샷이 없거나 `captured_at`이 KST 하루 밖이면 모듈이 실패합니다. 수집 범위도 일별 상위 25개로 제한됩니다.
- **Hacker News 커버리지 제한**: Algolia 인덱스에서 100점 이상인 스토리만 대상으로 하고, 보충 수집은 실행 시점 상위 50개로 제한됩니다.
- **재실행 결과 비결정성**: `collected_at`은 실행 시각이며, HN 상위 목록과 GitHub 스냅샷은 실행 시점 상태를 반영합니다. 같은 날짜로 다시 실행하면 파일을 덮어쓰고 항목 집합이 달라질 수 있습니다.
- **50건 경고**: 수집 합계가 50건 미만이면 경고만 출력하고 종료 코드는 0입니다. 소스 장애를 자동으로 실패로 만들지 않습니다.

예를 들어 2026-12-07 수집 결과는 201건(hackernews 40, arxiv 149, github_trending 12)이었고, RSS와 GeekNews는 0건이었습니다.

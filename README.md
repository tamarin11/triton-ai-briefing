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
- **Hacker News는 100점 이상만**: 검색 인덱스 기준이라 100점 미만 스토리는 수집되지 않습니다.
- **재실행 시 결과가 달라질 수 있음**: `collected_at`은 실행 시각이고, 같은 날짜 파일을 덮어씁니다. GitHub Trending과 HN 상위 목록은 실행 시점 상태를 반영합니다.

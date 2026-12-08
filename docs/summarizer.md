# Summarizer 상세 문서

`briefing.summarizer`는 Collector가 만든 하루치 JSON(`data/raw/<YYYY-MM-DD>.json`)을 읽어
중복 기사를 묶고, 점수순으로 정렬한 뒤, 상위 기사의 제목과 요약을 한국어로 만들어
`data/briefing/<YYYY-MM-DD>.json`으로 저장합니다.

이 문서는 실행 방법, 랭킹·중복 제거 규칙, 설정, 캐시와 실패 처리, 출력 스키마를 정리합니다.

## 실행

```sh
python -m briefing.summarizer --in data/raw/2026-12-07.json --out data/briefing/
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `--in` | (필수) | Collector 출력 JSON 경로 |
| `--out` | `data/briefing` | 출력 디렉터리. 없으면 생성 |
| `--limit` | 없음 | 입력 `items`의 앞에서부터 N건만 처리. 0 이상이어야 하며, 비용·시간을 줄일 때 사용 |

- 설정은 옵션이 아니라 **저장소 루트의 `config.yaml`**에서 항상 읽습니다. 실행 디렉터리와 무관하게
  `briefing/summarizer/__main__.py` 기준 두 단계 위의 `config.yaml`을 사용합니다.
- 출력 파일 이름은 파일명이 아니라 입력 JSON의 `date` 필드에서 가져옵니다. 예를 들어 `date`가
  `2026-12-07`이면 `--out/2026-12-07.json`이고, 같은 날짜 파일이 있으면 덮어씁니다.
  같은 디렉터리의 임시 파일에 먼저 쓴 뒤 교체하므로 중간에 깨진 파일이 남지 않습니다.
- `--limit`은 랭킹과 중복 제거 전에 적용됩니다. 예를 들어 `--limit 20`은 입력 앞 20건만
  점수화·클러스터링합니다.

## API 키 설정

OpenAI 호출에는 `OPENAI_API_KEY`가 필요합니다. 저장소 루트의 `.env`에 값을 넣습니다.

```sh
# 저장소 루트의 .env (커밋 금지)
OPENAI_API_KEY=<your-openai-api-key>
```

- `python-dotenv`의 `load_dotenv()`가 저장소 루트의 `.env`를 읽습니다. 셸에서
  `export OPENAI_API_KEY=...`로 지정해도 되며, 이미 설정된 환경변수가 있으면 `.env` 값보다 우선합니다.
- 루트 `.env`는 `.gitignore`의 `/.env` 항목으로 제외됩니다. 실제 키를 코드, README, 로그,
  커밋 메시지에 넣지 마세요.
- 키가 비어 있거나 없으면 실행을 시작하자마자 `OPENAI_API_KEY is required`로 실패합니다.
  Collector는 키 없이도 동작하지만 Summarizer는 동작하지 않습니다.

## 처리 순서

1. 입력 JSON을 읽고 `date`와 `items`를 가져옵니다. `--limit`이 있으면 `items`를 자른 뒤 처리합니다.
2. 각 항목에 랭킹 점수(`score`)를 계산합니다.
3. 점수 내림차순으로 정렬한 뒤 제목이 비슷한 항목을 클러스터로 묶습니다.
4. 클러스터를 순서대로 훑어 앞의 `TOP_N`개를 `important`, 나머지를 `regular`로 나눕니다.
5. `important` 항목은 제목 번역과 3~4문장 한국어 요약을, `regular` 항목은 제목 번역만 요청합니다.
   이미 캐시에 있는 항목은 호출을 생략합니다.
6. 결과 JSON을 쓰고, 표준출력에 요약 통계를 한 줄로 출력합니다.

번역 모델은 `gpt-4o-mini`이며, 응답은 `json_object` 형식으로 받습니다. 요청 타임아웃은 20초,
자동 재시도는 2회입니다.

## 랭킹 공식

점수는 소스별 기본 점수에 키워드 가중치를 곱한 값입니다.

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

### 소스별 기본 점수

| `source` | 기본 점수 | 사용하는 지표 |
|---|---|---|
| `hackernews` | `metrics.score / 10` | HN 점수. 없으면 0 |
| `github_trending` | `metrics.stars / 100` | 저장소 별 수. 없으면 0 |
| `arxiv` | `5` | 없음 |
| `rss` | `10` | 없음 |
| `geeknews` | `5` | 없음 |

표에 없는 `source` 값은 지원하지 않으므로 실행이 실패합니다. 입력은 Collector 출력을 전제로 합니다.

### 키워드 가중치

`title`, `raw_summary`, `tags`를 이어 붙인 텍스트에서 `keyword_weights`의 각 키워드를 찾습니다.

- 텍스트와 키워드 모두 NFKC 정규화 후 소문자로 바꾸고, 문자·숫자만 남긴 토큰을 공백으로 잇습니다.
  따라서 대소문자와 구두점 차이는 무시됩니다(예: `GPT-4`는 `gpt 4`로 비교).
- 단어 경계로 매칭하며, 키워드 뒤에 복수형 `s`가 붙은 형태도 인정합니다.
- 여러 키워드가 매칭되면 **가장 큰 가중치 하나만** 적용합니다. 가중치를 더하거나 곱하지 않습니다.
- 매칭된 키워드가 없으면 배수는 `1.0`입니다. 즉 `keyword_weights`는 점수를 깎지 않고 올리기만 합니다.

예를 들어 HN 점수가 120이고 `RAG: 2.0`, `GPT: 2.0`이 설정되어 있으면
`base = 12`, `score = 12 × 2 = 24`입니다.

### 정렬과 동점 처리

점수 내림차순으로 정렬합니다. 점수가 같으면 Python의 안정 정렬에 따라 입력 `items`에서
먼저 나온 항목이 앞에 옵니다.

## 중복 클러스터링

제목을 위와 같은 방식으로 정규화한 뒤 `difflib.SequenceMatcher` 유사도를 비교합니다.

- 두 제목의 유사도가 **0.8보다 큰**(strictly greater) 경우 같은 클러스터로 연결합니다.
  유사도가 정확히 0.80이면 연결하지 않습니다.
- 직접 비교로 연결된 항목뿐 아니라, 중간 항목을 거쳐 연결되는 항목도 같은 클러스터가 됩니다
  (연결 요소, connected components).
- 클러스터의 대표는 정렬 결과에서 가장 앞선, 즉 **점수가 가장 높은 항목**입니다.
- 나머지 항목은 대표의 `duplicates` 배열에 `id`, `source`, `url`만 담깁니다.
- 클러스터 순서는 대표 항목의 점수 순서를 따릅니다.

## 설정 (`config.yaml`)

```yaml
TOP_N: 5
keyword_weights:
  agent: 2.0
  MoE: 2.0
  RAG: 2.0
  Claude: 2.0
  GPT: 2.0
```

| 항목 | 타입 | 설명 |
|---|---|---|
| `TOP_N` | 정수 | 상위 몇 개 클러스터를 `important`로 볼지. 생략하면 5 |
| `keyword_weights` | 매핑(string → 숫자) | 키워드별 점수 배수. 키가 없으면 실행 실패 |

- `TOP_N`은 점수 기준이 아니라 **정렬된 클러스터의 순번** 기준입니다. 예를 들어 `TOP_N: 5`면
  클러스터 1~5가 `important`, 6번째부터는 `regular`입니다.
- `TOP_N`을 0으로 두면 모든 항목이 `regular`가 되어 요약 호출이 발생하지 않습니다.
- `keyword_weights`의 키는 정규화되어 비교되므로 `MoE`와 `moe`는 같은 키워드로 취급됩니다.
  값을 크게 잡을수록 해당 키워드가 포함된 항목의 순위가 올라갑니다.
- `TOP_N`만큼 요약 호출이 발생하므로 `TOP_N`이 비용 상한 역할을 합니다. `--limit`은 입력 자체를
  줄여 랭킹 대상과 호출 수를 함께 줄입니다.

## 출력 스키마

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

### 최상위 필드

| 필드 | 타입 | 설명 |
|---|---|---|
| `date` | string | 입력 JSON의 `date` (`YYYY-MM-DD`) |
| `generated_at` | string | 생성 시각. UTC RFC 3339, 초 단위, `Z` 접미사 |
| `important` | array | 상위 `TOP_N` 클러스터의 대표 항목 |
| `regular` | array | 나머지 클러스터의 대표 항목 |
| `stats` | object | 실행 통계 |

### 항목 필드

| 필드 | 타입 | 설명 |
|---|---|---|
| `id` | string | Collector 레코드 ID |
| `title` | string | 원문 제목 |
| `url` | string | 원문 URL |
| `source` | string | 소스 식별자 |
| `score` | number | 랭킹 점수 (`base × 가중치`) |
| `title_ko` | string | 한국어 제목. 번역 실패 시 원문 제목 |
| `summary_ko` | string | 한국어 요약. `important` 항목에만 존재. 번역 실패 시 `raw_summary` |
| `duplicates` | array | 같은 클러스터의 나머지 항목(`id`, `source`, `url`). 아래 규칙 참고 |

`duplicates`는 `important` 항목에는 항상 존재하며 비어 있을 수 있습니다. `regular` 항목에는
중복이 있을 때만 존재하고, 중복이 없으면 키 자체가 없습니다.

### 통계

| 필드 | 설명 |
|---|---|
| `total_items` | `--limit` 적용 후 처리한 입력 항목 수 |
| `important` | `important` 배열 길이 |
| `regular` | `regular` 배열 길이 |
| `clusters` | 중복을 묶은 클러스터 수 (`important + regular`와 같음) |

`total_items`는 클러스터링 전 항목 수이므로 `clusters`보다 크거나 같습니다.

## 캐시

번역 결과는 출력 디렉터리의 `.translations.sqlite3`에 저장됩니다.

- 키는 항목 `id`이고, 값은 `title_ko`와 `summary_ko`입니다. 같은 ID를 다시 처리하면 OpenAI를
  호출하지 않습니다.
- `important`인데 캐시에 요약이 없으면 제목만 있는 캐시라도 다시 호출해 요약을 채웁니다.
- `--out`을 바꾸면 캐시도 새 디렉터리에서 시작합니다.
- 캐시는 원문 제목이나 `raw_summary`가 바뀌어도 재사용됩니다. 번역을 새로 받고 싶으면
  `.translations.sqlite3`를 지우고 다시 실행합니다.
- 캐시 파일은 생성 산출물이므로 저장소에 커밋할 필요가 없습니다.

## 실패 처리와 로그

- **API 키 없음**: 실행 즉시 `ValueError: OPENAI_API_KEY is required`로 종료됩니다.
- **개별 번역 실패**: 타임아웃, API 오류, 응답 JSON에 필요한 필드가 없는 경우 등은 해당 항목만
  fallback으로 처리하고 실행은 계속됩니다. 제목은 원문 그대로, 요약은 `raw_summary`(없으면 빈 문자열)가
  들어가며 `fallbacks` 카운터가 증가합니다.
- **잘못된 입력**: `--in` 파일이 없거나 JSON/`date`/`items`가 올바르지 않으면 예외로 종료됩니다.
- **`--limit` 음수**: argparse 오류로 사용법을 출력하고 종료 코드 2로 끝납니다.

성공 시 표준출력에 다음 한 줄이 출력됩니다.

```text
data/briefing/2026-12-07.json {'total_items': 6, 'important': 5, 'regular': 1, 'clusters': 6} calls=5 tokens=1234 fallbacks=0 elapsed=3.21s
```

| 필드 | 의미 |
|---|---|
| `calls` | 실제로 보낸 OpenAI HTTP 요청 수 |
| `tokens` | 응답 usage의 총 토큰 합 |
| `fallbacks` | 실패해서 원문으로 대체한 항목 수 |
| `elapsed` | 실행 경과 시간(초) |

## 비용 관리

- 요약은 `important`(상위 `TOP_N`)에만 요청하고, `regular`는 제목 번역만 요청합니다.
- 캐시 덕분에 같은 출력 디렉터리로 다시 실행할 때 기존 항목은 호출하지 않습니다.
- `TOP_N`을 낮추거나 `--limit`으로 입력을 줄이면 호출 수가 줄어듭니다.
- `fallbacks`가 많으면 API 오류·타임아웃·응답 형식 문제를 의심하고, `calls`와 `tokens`로 실제
  사용량을 확인합니다.

## 알려진 제약

- 입력은 Collector 스키마(`date`, `items`)를 전제로 합니다. 다른 형식의 JSON은 지원하지 않습니다.
- 클러스터링은 제목 문자열만 비교하므로, 제목이 많이 다른 같은 사건은 묶이지 않을 수 있습니다.
- 중복 클러스터의 대표만 번역·요약되고, `duplicates`는 원문 제목만 남습니다.
- 번역 캐시는 원문 변경을 감지하지 않습니다. 원문이 수정되면 캐시를 지워야 반영됩니다.
- `gpt-4o-mini` 응답 품질에 따라 요약에 원문에 없는 내용이 섞일 수 있습니다. 프롬프트는 제공된
  제목·`raw_summary`만 근거로 쓰도록 지시하지만 보장하지는 않습니다.

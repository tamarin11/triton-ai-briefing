import json
from types import SimpleNamespace

import pytest

from briefing.summarizer import openai_client
from briefing.summarizer.openai_client import Translator


def make_item(item_id, title="원제목", summary="원 요약"):
    return dict(id=item_id, title=title, url=f"https://example.org/{item_id}",
                source="rss", metrics={}, raw_summary=summary, tags=[])


_MISSING = object()


def chat_response(title_ko="번역 제목", summary_ko="번역 요약", tokens=42, content=_MISSING):
    if content is _MISSING:
        payload = {"title_ko": title_ko}
        if summary_ko is not None:
            payload["summary_ko"] = summary_ko
        content = json.dumps(payload, ensure_ascii=False)
    return SimpleNamespace(usage=SimpleNamespace(total_tokens=tokens),
                           choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


class FakeClient:
    """실제 OpenAI 호출을 대체하는 클라이언트. 요청 내용을 기록한다."""

    def __init__(self, respond):
        self.respond = respond
        self.requests = []
        self.closed = False
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return self.respond(**kwargs)

    def close(self):
        self.closed = True


def make_translator(monkeypatch, tmp_path, respond, name="translations.sqlite3"):
    fake = FakeClient(respond)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_client, "OpenAI", lambda **kwargs: fake)
    return Translator(tmp_path / name), fake


def count_rows(translator):
    return translator.cache.execute("SELECT COUNT(*) FROM translations").fetchone()[0]


# --- success + cache ------------------------------------------------------

def test_translate_success_caches_and_calls_once(monkeypatch, tmp_path):
    translator, fake = make_translator(
        monkeypatch, tmp_path, lambda **kwargs: chat_response(tokens=42))
    item = make_item("id-1")

    assert translator.translate(item, True) == ("번역 제목", "번역 요약")
    assert len(fake.requests) == 1
    assert translator.tokens == 42

    # 같은 id 를 다시 처리하면 캐시에서 반환하고 호출하지 않는다.
    assert translator.translate(item, True) == ("번역 제목", "번역 요약")
    assert len(fake.requests) == 1
    assert translator.tokens == 42
    assert translator.failures == 0
    assert count_rows(translator) == 1
    translator.close()
    assert fake.closed


def test_cache_persists_across_translator_instances(monkeypatch, tmp_path):
    translator, fake = make_translator(
        monkeypatch, tmp_path, lambda **kwargs: chat_response())
    item = make_item("id-2")
    translator.translate(item, True)
    translator.close()
    assert len(fake.requests) == 1

    def unexpected(**kwargs):
        raise AssertionError("cache hit 이어야 하는데 API 를 호출했다")

    second, second_fake = make_translator(monkeypatch, tmp_path, unexpected)
    assert second.translate(item, True) == ("번역 제목", "번역 요약")
    assert second_fake.requests == []


def test_regular_translation_caches_title_and_refetches_when_important(monkeypatch, tmp_path):
    translator, fake = make_translator(
        monkeypatch, tmp_path,
        lambda **kwargs: chat_response(title_ko="제목", summary_ko="요약"))
    item = make_item("id-3")

    assert translator.translate(item, False) == ("제목", None)
    assert len(fake.requests) == 1
    assert "raw_summary" not in fake.requests[0]["messages"][1]["content"]

    # 일반 번역(요약 없음)은 그대로 캐시한다.
    assert translator.translate(item, False) == ("제목", None)
    assert len(fake.requests) == 1

    # 중요 항목은 요약이 필요하므로 summary 가 없는 캐시는 다시 조회한다.
    assert translator.translate(item, True) == ("제목", "요약")
    assert len(fake.requests) == 2
    assert "raw_summary" in fake.requests[1]["messages"][1]["content"]

    assert translator.translate(item, True) == ("제목", "요약")
    assert len(fake.requests) == 2


def test_different_ids_each_call_once_and_tokens_accumulate(monkeypatch, tmp_path):
    translator, fake = make_translator(
        monkeypatch, tmp_path, lambda **kwargs: chat_response(tokens=7))

    translator.translate(make_item("id-a"), True)
    translator.translate(make_item("id-b"), True)
    translator.translate(make_item("id-a"), True)

    assert len(fake.requests) == 2
    assert translator.tokens == 14


# --- fallback -------------------------------------------------------------

@pytest.mark.parametrize("error", [
    openai_client.OpenAIError("boom"),
    ValueError("boom"),
    TypeError("boom"),
    KeyError("title_ko"),
    IndexError("choices"),
])
def test_fallback_uses_original_title_and_raw_summary(monkeypatch, tmp_path, error):
    def broken(**kwargs):
        raise error

    translator, fake = make_translator(monkeypatch, tmp_path, broken)
    item = make_item("id-fail", title="원제목", summary="원 요약")

    assert translator.translate(item, True) == ("원제목", "원 요약")
    assert translator.failures == 1
    assert len(fake.requests) == 1
    # 실패 결과는 캐시하지 않으므로 다음에 다시 시도한다.
    assert count_rows(translator) == 0
    assert translator.translate(item, True) == ("원제목", "원 요약")
    assert translator.failures == 2
    assert len(fake.requests) == 2


def test_fallback_uses_empty_string_when_raw_summary_missing(monkeypatch, tmp_path):
    def broken(**kwargs):
        raise openai_client.OpenAIError("boom")

    translator, _ = make_translator(monkeypatch, tmp_path, broken)
    item = make_item("id-empty")
    item["raw_summary"] = None

    assert translator.translate(item, True) == ("원제목", "")


@pytest.mark.parametrize("content", [
    "",                                   # 빈 응답 -> JSONDecodeError
    "{}",                                 # title_ko 누락 -> KeyError
    '{"title_ko": ""}',                   # 빈 제목 -> ValueError
    '{"title_ko": "제목"}',               # 중요 항목인데 summary 누락 -> ValueError
    '{"title_ko": "제목", "summary_ko": ""}',
    "not json",
    None,
])
def test_fallback_on_malformed_response(monkeypatch, tmp_path, content):
    translator, fake = make_translator(
        monkeypatch, tmp_path, lambda **kwargs: chat_response(content=content))
    item = make_item("id-bad", title="원제목", summary="원 요약")

    assert translator.translate(item, True) == ("원제목", "원 요약")
    assert translator.failures == 1
    assert len(fake.requests) == 1
    assert count_rows(translator) == 0


def test_translator_requires_api_key(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        Translator(tmp_path / "cache.sqlite3")


# --- summarizer main writes fallback values -------------------------------

def test_main_writes_fallback_fields_when_openai_fails(monkeypatch, tmp_path, capsys):
    from briefing.summarizer.__main__ import main

    def broken(**kwargs):
        raise openai_client.OpenAIError("boom")

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_client, "OpenAI", lambda **kwargs: FakeClient(broken))

    monkeypatch.setattr("briefing.summarizer.__main__.fetch_body", lambda url: "")
    raw = {
        "date": "2026-12-07",
        "items": [dict(id="a", title="RSS 제목", url="https://example.org/a",
                       source="rss", metrics={}, raw_summary="원문 요약", tags=[])],
    }
    input_path = tmp_path / "raw.json"
    input_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    out_dir = tmp_path / "briefing"
    monkeypatch.setattr("sys.argv", ["summarizer", "--in", str(input_path),
                                     "--out", str(out_dir)])

    main()

    output = json.loads((out_dir / "2026-12-07.json").read_text(encoding="utf-8"))
    entry = output["important"][0]
    assert entry["title_ko"] == "RSS 제목"
    assert entry["summary_ko"] == "원문 요약"
    assert output["stats"]["important"] == 1
    assert "fallbacks=1" in capsys.readouterr().out


def test_body_translation_caches_separately_and_counts_usage(monkeypatch, tmp_path):
    response = chat_response(content="한글 본문", tokens=21)
    response.choices[0].finish_reason = "stop"
    translator, fake = make_translator(monkeypatch, tmp_path, lambda **kwargs: response)
    assert translator.translate_body("article", item_id="id") == "한글 본문"
    assert translator.translate_body("", item_id="id") == "한글 본문"
    assert translator.body_tokens == translator.tokens == 21
    assert len(fake.requests) == 1
    assert fake.requests[0]["max_tokens"] == 2000
    assert fake.requests[0]["temperature"] == 0.3
    assert count_rows(translator) == 0


def test_truncated_body_can_be_retried(monkeypatch, tmp_path):
    response = chat_response(content="일부 번역")
    response.choices[0].finish_reason = "length"
    translator, fake = make_translator(monkeypatch, tmp_path, lambda **kwargs: response)
    assert translator.translate_body("article", item_id="id") == ""
    response.choices[0].finish_reason = "stop"
    assert translator.translate_body("article", item_id="id") == "일부 번역"
    assert len(fake.requests) == 2


def test_no_body_skips_fetch_and_counts_categories(monkeypatch, tmp_path):
    from briefing.summarizer.__main__ import main

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(openai_client, "OpenAI",
                        lambda **kwargs: FakeClient(lambda **opts: chat_response()))
    monkeypatch.setattr("briefing.summarizer.__main__.fetch_body",
                        lambda url: pytest.fail("--no-body fetched an article"))
    path = tmp_path / "input.json"
    path.write_text(json.dumps({"date": "2026-12-07", "items": [make_item("1", "MCP agents")]}))
    monkeypatch.setattr("sys.argv", ["summarizer", "--in", str(path), "--out", str(tmp_path),
                                     "--no-body", "--limit", "1"])
    main()
    data = json.loads((tmp_path / "2026-12-07.json").read_text())
    assert data["important"][0]["body_ko"] == ""
    assert data["important"][0]["category"] == "agent"
    assert data["stats"]["categories"] == {"agent": 1}

from unittest.mock import Mock

import pytest
import requests

from briefing.summarizer.fetcher import fetch_body


@pytest.mark.parametrize("mime,expected", [("text/html", "기사 내용"), ("application/pdf", "")])
def test_fetch_body(monkeypatch, mime, expected):
    response = Mock(headers={"Content-Type": mime}, content="<article><p>기사 내용</p></article>".encode())
    monkeypatch.setattr(requests, "get", lambda url, timeout: response)
    assert fetch_body("https://example.test") == expected


def test_fetch_failure(monkeypatch, caplog):
    monkeypatch.setattr(requests, "get", Mock(side_effect=requests.Timeout))
    assert fetch_body("https://example.test") == ""
    assert caplog.records


def test_fetch_preserves_inline_text_and_caps_body(monkeypatch):
    markup = "<article><p>한글 <em>강조</em> 문장.</p><p>" + "가"*8100 + "</p></article>"
    response = Mock(headers={"Content-Type": "text/html; charset=utf-8"},
                    encoding="utf-8", content=markup.encode())
    monkeypatch.setattr(requests, "get", lambda url, timeout: response)
    body = fetch_body("https://example.test")
    assert body.startswith("한글 강조 문장.\n\n")
    assert len(body) == 8000

from unittest.mock import Mock

import pytest
import requests

from briefing.summarizer.fetcher import fetch_body


@pytest.mark.parametrize("mime,expected", [("text/html", "기사 내용"), ("application/pdf", "")])
def test_fetch_body(monkeypatch, mime, expected):
    response = Mock(headers={"Content-Type": mime}, text="<article><p>기사 내용</p></article>")
    monkeypatch.setattr(requests, "get", lambda url, timeout: response)
    assert fetch_body("https://example.test") == expected


def test_fetch_failure(monkeypatch, caplog):
    monkeypatch.setattr(requests, "get", Mock(side_effect=requests.Timeout))
    assert fetch_body("https://example.test") == ""
    assert caplog.records

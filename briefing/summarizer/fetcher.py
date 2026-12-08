import logging

import requests
from bs4 import BeautifulSoup
from readability import Document
from readability.readability import Unparseable


def fetch_body(url, timeout=15) -> str:
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        mime = response.headers.get("Content-Type", "").lower().split(";")[0]
        if mime and mime not in ("text/html", "application/xhtml+xml"):
            raise ValueError("unsupported content type")
        html = Document(response.text).summary()
        text = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
        if not text:
            raise ValueError("empty article")
        return text[:8000]
    except (requests.RequestException, ValueError, Unparseable) as error:
        logging.getLogger(__name__).warning("Article fetch failed (%s)", type(error).__name__)
        return ""

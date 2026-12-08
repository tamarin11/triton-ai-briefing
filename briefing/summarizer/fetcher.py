import logging

import requests
from bs4 import BeautifulSoup, UnicodeDammit
from readability import Document
from readability.readability import Unparseable


def fetch_body(url, timeout=15) -> str:
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        mime = response.headers.get("Content-Type", "").lower().split(";")[0]
        if mime and mime not in ("text/html", "application/xhtml+xml"):
            raise ValueError("unsupported content type")
        encodings = [response.encoding] if "charset=" in response.headers.get("Content-Type", "").lower() else []
        decoded = UnicodeDammit(response.content, known_definite_encodings=encodings, is_html=True)
        html = Document(decoded.unicode_markup or "").summary()
        article = BeautifulSoup(html, "html.parser")
        for br in article.find_all("br"):
            br.replace_with("\n")
        for paragraph in article.find_all(["p", "pre", "li", "h1", "h2", "h3", "h4"]):
            paragraph.append("\n\n")
        text = article.get_text().strip()
        if not text:
            raise ValueError("empty article")
        return text[:8000]
    except (requests.RequestException, ValueError, Unparseable) as error:
        logging.getLogger(__name__).warning("Article fetch failed (%s)", type(error).__name__)
        return ""

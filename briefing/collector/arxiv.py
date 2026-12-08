import time
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET

from .common import bounds, get, item

ATOM = {"a": "http://www.w3.org/2005/Atom", "os": "http://a9.com/-/spec/opensearch/1.1/"}


def collect(day):
    start, end = bounds(day)
    last = end - timedelta(minutes=1)
    query = (f"(cat:cs.AI OR cat:cs.LG OR cat:cs.CL) AND "
             f"submittedDate:[{start:%Y%m%d%H%M} TO {last:%Y%m%d%H%M}]")
    offset = 0
    while True:
        response = get("https://export.arxiv.org/api/query", search_query=query,
                       start=offset, max_results=100, sortBy="submittedDate", sortOrder="ascending")
        root = ET.fromstring(response.content)
        entries = root.findall("a:entry", ATOM)
        for entry in entries:
            def field(name):
                return entry.findtext("a:" + name, "", ATOM)
            if field("title") == "Error":
                raise ValueError(field("summary"))
            published = datetime.fromisoformat(field("published").replace("Z", "+00:00"))
            tags = [c.attrib["term"] for c in entry.findall("a:category", ATOM)]
            detail = next((t for t in tags if t in ("cs.AI", "cs.LG", "cs.CL")), None)
            if detail and start <= published < end:
                yield item("arxiv", detail, field("title"), field("id").replace("http:", "https:", 1),
                           published, author=", ".join(n.text for n in entry.findall("a:author/a:name", ATOM)),
                           summary=" ".join(field("summary").split()), tags=tags)
        offset += len(entries)
        if not entries or offset >= int(root.findtext("os:totalResults", namespaces=ATOM)):
            break
        time.sleep(3)

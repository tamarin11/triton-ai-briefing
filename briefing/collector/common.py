import hashlib
from datetime import datetime, time, timedelta, timezone

import requests
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

UTC = timezone.utc
KST = timezone(timedelta(hours=9))


def bounds(day):
    start = datetime.combine(day, time.min, KST).astimezone(UTC)
    return start, start + timedelta(days=1)


def transient(error):
    if isinstance(error, requests.HTTPError):
        return error.response.status_code in (408, 429) or error.response.status_code >= 500
    return isinstance(error, (requests.Timeout, requests.ConnectionError))


@retry(retry=retry_if_exception(transient), stop=stop_after_attempt(3),
       wait=wait_exponential(min=1, max=4), reraise=True)
def get(url, **params):
    response = requests.get(url, params=params, timeout=(5, 20),
                            headers={"User-Agent": "DailyTechBriefing/1.0"})
    response.raise_for_status()
    return response


def stamp(dt):
    return dt.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def item(source, detail, title, url, published, *, author=None, summary="", metrics=None, tags=()):
    return dict(id=hashlib.sha1((source + url).encode()).hexdigest(),
                source=source, source_detail=detail, title=" ".join(title.split()),
                url=url, author=author, published_at=stamp(published),
                raw_summary=summary or "", metrics=metrics or {}, tags=list(tags))

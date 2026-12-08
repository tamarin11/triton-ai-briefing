from .common import get
from .rss import parse


def collect(day):
    return parse(get("https://feeds.feedburner.com/geeknews-feed").content,
                 day, "geeknews", "geeknews")

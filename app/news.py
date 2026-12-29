"""News headlines (Google News RSS) scored with VADER plus finance vocabulary."""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import requests
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

# Weights are on VADER's -4..4 scale.
FINANCE_LEXICON = {
    "beat": 2.0, "beats": 2.0, "miss": -2.0, "misses": -2.0, "surge": 2.5, "surges": 2.5,
    "soar": 2.8, "soars": 2.8, "jump": 2.0, "jumps": 2.0, "rally": 2.0, "rallies": 2.0,
    "gain": 1.5, "gains": 1.5, "climb": 1.5, "climbs": 1.5, "upgrade": 2.2, "upgrades": 2.2,
    "upgraded": 2.2, "outperform": 2.0, "bullish": 2.5, "record": 1.2, "buyback": 1.5,
    "partnership": 1.2, "plunge": -3.0, "plunges": -3.0, "tumble": -2.7, "tumbles": -2.7,
    "slump": -2.5, "slumps": -2.5, "sink": -2.2, "sinks": -2.2, "slide": -1.8,
    "slides": -1.8, "drop": -1.8, "drops": -1.8, "fall": -1.6, "falls": -1.6,
    "downgrade": -2.2, "downgrades": -2.2, "downgraded": -2.2, "underperform": -2.0,
    "bearish": -2.5, "lawsuit": -1.8, "probe": -1.6, "investigation": -1.6, "recall": -1.8,
    "layoffs": -1.8, "selloff": -2.5, "shortfall": -2.0, "antitrust": -1.5,
    # Common headline words that VADER otherwise reads wrongly in a finance context.
    "share": 0.0, "shares": 0.0,
}
ALIASES = {"GOOGL": ["Google"], "GOOG": ["Google"], "META": ["Meta", "Facebook"],
           "AMZN": ["Amazon"], "TSM": ["TSMC"]}
SUFFIXES = re.compile(
    r"[,.]?\s+(inc|corp|corporation|company|co|ltd|limited|plc|holdings?|group|platforms|"
    r"technologies|n\.v|s\.a|ag|se|class [a-c]|common stock)\b\.?.*$", re.I)
GENERIC_FIRST_WORDS = {"the", "american", "general", "united", "first", "national", "new"}

_analyzer = SentimentIntensityAnalyzer()
_analyzer.lexicon.update(FINANCE_LEXICON)


def score(text: str) -> float:
    """Sentiment from -1 (very negative) to 1 (very positive)."""
    return round(_analyzer.polarity_scores(text)["compound"], 3)


def label(value: float) -> str:
    return "positive" if value >= 0.2 else "negative" if value <= -0.2 else "neutral"


def core_name(name: str) -> str:
    cleaned = SUFFIXES.sub("", name.strip())
    cleaned = re.sub(r"\.com\b", "", cleaned, flags=re.I)
    return cleaned.strip(" ,.&") or name


def is_relevant(title: str, name: str, symbol: str | None) -> bool:
    core = core_name(name)
    first = core.split()[0]
    terms = [core if first.lower() in GENERIC_FIRST_WORDS else first]
    terms += ALIASES.get(symbol or "", [])
    if symbol and len(symbol) >= 3:
        terms.append(symbol.split(".")[0])
    return any(re.search(rf"(?<!\w){re.escape(t)}(?!\w)", title, re.I) for t in terms)


def parse_feed(xml: bytes) -> list[dict]:
    items = []
    for item in ElementTree.fromstring(xml).iter("item"):
        title = (item.findtext("title") or "").strip()
        source = (item.findtext("source") or "").strip()
        link = item.findtext("link") or ""
        published = item.findtext("pubDate")
        if not title or not published or not link.startswith("https://"):
            continue
        if source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        when = parsedate_to_datetime(published).astimezone(timezone.utc)
        items.append({"title": title, "source": source, "link": link,
                      "published": when.isoformat()})
    return items


def _fetch(query: str) -> list[dict]:
    for attempt in range(4):
        try:
            response = requests.get(
                "https://news.google.com/rss/search",
                params={"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"},
                headers={"User-Agent": "Mozilla/5.0 (stock-watcher)"},
                timeout=20,
            )
            response.raise_for_status()
            return parse_feed(response.content)
        except (requests.RequestException, ElementTree.ParseError) as error:
            if attempt == 3:
                # The status only: the address contains the company name, and logs are public.
                status = getattr(getattr(error, "response", None), "status_code", None)
                print(f"news request failed ({status or type(error).__name__})", flush=True)
                raise
            time.sleep(3 * 2 ** attempt)


def windows(today: date, since: date | None = None) -> list[tuple[date, date]]:
    """Month-sized search windows back to `since`, or for a whole year."""
    end = today + timedelta(days=1)
    oldest = max(since, today - timedelta(days=372)) if since else today - timedelta(days=371)
    result = []
    while end > oldest:
        start = max(end - timedelta(days=31), oldest)
        result.append((start, end))
        end = start
    return result


def company_news(name: str, symbol: str | None, since: date | None = None) -> list[dict]:
    """Relevant, scored headlines published since a date (default: the past year)."""
    term = f'"{core_name(name)}"' + (" stock" if symbol else "")

    def fetch_window(window):
        start, end = window
        try:
            return _fetch(f"{term} after:{start} before:{end}")
        except (requests.RequestException, ElementTree.ParseError):
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        batches = list(pool.map(fetch_window, windows(datetime.now(timezone.utc).date(), since)))
    if any(b is None for b in batches):
        # A gap would never be fetched again, so fail and retry the whole range next run.
        raise RuntimeError("News source is unreachable")
    items = []
    for item in (i for batch in batches for i in batch):
        if is_relevant(item["title"], name, symbol):
            value = score(item["title"])
            items.append({**item, "score": value, "label": label(value)})
    return items

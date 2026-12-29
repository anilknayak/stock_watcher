"""Past prices and headlines are kept in Firestore, so each run only downloads what is new."""
import json
import re
from datetime import date, datetime, timedelta, timezone

from . import db, market, news

KEEP_DAYS = 1300       # about five years of daily candles
VIEW_DAYS = 253        # what the screens show: one year
NEWS_BYTES = 800_000   # a Firestore document holds at most 1 MiB


def merge_prices(stored: list[dict], recent: list[dict]) -> list[dict] | None:
    """Add recent candles to stored ones. None means the whole history must be downloaded again.

    Prices are adjusted for splits and dividends, so those events change past values. The
    last stored day is ignored in the check, because it may have been saved mid-session.
    """
    old = {r["time"]: r for r in stored}
    overlap = [r for r in recent if r["time"] in old and r["time"] < stored[-1]["time"]]
    if not overlap or any(abs(r["close"] / old[r["time"]]["close"] - 1) > 0.002 for r in overlap):
        return None
    old.update({r["time"]: r for r in recent})
    return [old[day] for day in sorted(old)][-KEEP_DAYS:]


def price_histories(symbols: list[str]) -> dict[str, list[dict]]:
    """A year of candles for each symbol, from storage plus the last month from Yahoo."""
    symbols = sorted(set(symbols))
    stored = {}
    for symbol in symbols:
        saved = db.read("history", symbol)
        if saved:
            stored[symbol] = json.loads(saved["json"])

    def download(wanted, period):
        try:
            return market.histories(wanted, period) if wanted else {}
        except Exception as error:  # fall back to what is stored
            print(f"prices unavailable ({type(error).__name__})", flush=True)
            return {}

    # Fetch from the last run to today: a month is enough unless the pause was longer.
    cutoff = (datetime.now(timezone.utc).date() - timedelta(days=25)).isoformat()
    short = [s for s, rows in stored.items() if rows[-1]["time"] >= cutoff]
    recent = {**download(short, "1mo"),
              **download([s for s in stored if s not in short], "1y")}
    result, full = dict(stored), [s for s in symbols if s not in stored]
    for symbol, rows in recent.items():
        merged = merge_prices(stored[symbol], rows)
        if merged is None:
            full.append(symbol)
        else:
            result[symbol] = merged
    result.update(download(full, "1y"))

    for symbol, rows in result.items():
        if rows != stored.get(symbol):
            db.publish("history", symbol, rows)
    return {symbol: rows[-VIEW_DAYS:] for symbol, rows in result.items()}


def _fingerprint(title: str) -> str:
    return re.sub(r"\W+", "", title.lower())


def merge_news(stored: list[dict], new: list[dict]) -> list[dict]:
    """Newest first, without repeats, dropping the oldest once the document would be too big."""
    seen, items, size = set(), [], 0
    for item in sorted(new + stored, key=lambda i: i["published"], reverse=True):
        mark = _fingerprint(item["title"])
        if mark in seen:
            continue
        size += len(json.dumps(item))
        if size > NEWS_BYTES:
            break
        seen.add(mark)
        items.append(item)
    return items


def company_headlines(company_id: str, name: str, symbol: str | None) -> tuple[list[dict], str]:
    """All stored headlines plus anything new, and the date to fetch from next time."""
    saved = db.read("news", company_id)
    archive = json.loads(saved["json"]) if saved else {}
    stored, since = archive.get("items", []), archive.get("fetched")
    try:
        new = news.company_news(name, symbol, date.fromisoformat(since) if since else None)
    except Exception as error:  # keep what we have and try the same dates next time
        print(f"news unavailable for one company ({type(error).__name__})", flush=True)
        return stored, since
    today = datetime.now(timezone.utc).date() - timedelta(days=1)  # overlap a day
    return merge_news(stored, new), today.isoformat()

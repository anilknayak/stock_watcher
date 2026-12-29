"""Fetch prices and news for your list and save the results to Firestore.

Run by GitHub Actions on a schedule: `python -m app.job`.
The logs of a public repository are public, so never log company names or tickers.
"""
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone

from . import analysis, archive, db, market, seeds

SYMBOL = re.compile(r"^[A-Z0-9^][A-Z0-9.\-=]{0,19}$")
SLOW_REFRESH = timedelta(hours=20)  # sector rankings and the ticker list change slowly


def note(message: str) -> None:
    print(message, flush=True)


def resolve(company: dict) -> dict:
    """Fill in name and sector for a ticker the page added without knowing them."""
    symbol = company.get("symbol") or ""
    pending = company.get("sector") == "Pending"
    if not pending and (not symbol or company.get("currency")):
        return company
    info = market.profile(symbol) if SYMBOL.match(symbol) else None
    if not info and not pending:
        return company
    values = info or {"sector": "Not found"}
    values.pop("symbol", None)
    db.update("companies", company["id"], values)
    return {**company, **values}


def company_analysis(company: dict, rows: list[dict]) -> dict:
    return {
        "candles": rows,
        "sma20": analysis.sma(rows, 20),
        "sma50": analysis.sma(rows, 50),
        "rsi": analysis.rsi(rows),
        "patterns": analysis.patterns(rows),
        "changes": {p: market.change(rows, days) for p, days in market.PERIODS.items()},
        "day_change": market.change(rows, 1),
        "projection": analysis.projection(rows),
    }


def company_news(rows: list[dict], items: list[dict], fetched: str | None) -> dict:
    counts = {k: sum(i["label"] == k for i in items) for k in ("positive", "neutral", "negative")}
    return {"counts": counts, "events": analysis.news_events(rows, items), "items": items,
            "fetched": fetched}


def dependency_view(company: dict, symbols: list[str], suggested: list[dict], prices: dict,
                    items: list[dict]) -> dict:
    """Numbers for every monitored and suggested company, so ticking one shows it at once."""
    parent = prices.get(company.get("symbol"), [])
    stocks = {}
    for symbol in symbols:
        rows = prices.get(symbol, [])
        entry = {"price": rows[-1]["close"] if rows else None,
                 "correlation": analysis.correlation(parent, rows) if parent else None,
                 **analysis.news_reaction(rows, items),
                 "series": [{"time": r["time"], "close": r["close"]} for r in rows]}
        for period, days in market.PERIODS.items():
            entry[f"change_{period}"] = market.change(rows, days)
        stocks[symbol] = entry
    return {"suggested": suggested, "stocks": stocks,
            "parent": [{"time": r["time"], "close": r["close"]} for r in parent]}


def refresh_companies() -> int:
    """Returns the number of companies that failed."""
    companies = db.read_all("companies")
    links = db.read_all("dependencies")

    # Names for links added in the page, which only knows the ticker.
    for link in links:
        if not link.get("name") and SYMBOL.match(link["symbol"]):
            info = market.profile(link["symbol"])
            link["name"] = info["name"] if info else link["symbol"]
            db.update("dependencies", link["id"], {"name": link["name"]})

    failed = 0
    for company in companies:
        try:
            company = resolve(company)
            symbol = company.get("symbol")
            own = [l for l in links
                   if l["parent_key"] == company["key"] and SYMBOL.match(l["symbol"])]
            suggested = seeds.suggestions(company["key"], company.get("sector", ""),
                                          company.get("industry", ""))
            related = sorted({l["symbol"] for l in own} | {s["symbol"] for s in suggested})
            wanted = related + ([symbol] if symbol and SYMBOL.match(symbol) else [])
            prices = archive.price_histories(wanted)
            rows = prices.get(symbol, [])
            db.publish("analysis", company["id"], company_analysis(company, rows))
            items, fetched = archive.company_headlines(company["id"], company["name"], symbol)
            db.publish("news", company["id"], company_news(rows, items, fetched))
            db.publish("deps", company["id"],
                       dependency_view(company, related, suggested, prices, items))
        except Exception as error:
            failed += 1
            note(f"one company failed ({type(error).__name__})")

    keep = {c["id"] for c in companies}
    for collection in ("analysis", "news", "deps"):
        db.prune(collection, keep)
    note(f"refreshed {len(companies) - failed} of {len(companies)} companies")
    return failed


def refresh_sectors(now: datetime) -> None:
    """Sector rankings, and the ticker list the page searches."""
    last = (db.read("meta", "sectors") or {}).get("updated")
    if last and now - last < SLOW_REFRESH:
        return
    saved = db.read("meta", "directory")
    directory = {c["symbol"]: c for c in json.loads(saved["json"])} if saved else {}
    done = 0
    for sector in market.SECTORS:
        try:
            ranked = {p: market.sector_leaders(sector, p) for p in market.PERIODS}
            if not any(ranked.values()):
                raise RuntimeError("no prices")
            for company in market.sector_universe(sector):
                directory[company["symbol"]] = {"symbol": company["symbol"],
                                                "name": company["name"], "sector": sector}
            db.publish("sectors", sector, ranked)
            done += 1
        except Exception as error:
            note(f"sector {sector} failed ({type(error).__name__})")
    if directory:
        db.publish("meta", "directory", list(directory.values()))
    if done == len(market.SECTORS):
        db.client().collection("meta").document("sectors").set({"updated": now})
    note(f"ranked {done} of {len(market.SECTORS)} sectors")


def main() -> int:
    logging.getLogger("yfinance").setLevel(logging.CRITICAL + 1)  # it prints tickers
    now = datetime.now(timezone.utc)
    db.init()
    if os.environ.get("FIRESTORE_EMULATOR_HOST"):  # local runs: let the test account in
        db.client().collection("allowed").document("dev@example.com").set({})
    failed = refresh_companies()
    refresh_sectors(now)
    db.client().collection("meta").document("status").set({"updated": now, "failed": failed})
    total = len(db.read_all("companies"))
    return 1 if total and failed == total else 0


if __name__ == "__main__":
    sys.exit(main())

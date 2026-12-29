"""Market data from Yahoo Finance through the unofficial yfinance library."""
import math

import yfinance as yf

from . import db

SECTORS = [
    "Technology", "Communication Services", "Consumer Cyclical", "Consumer Defensive",
    "Energy", "Utilities", "Financial Services", "Healthcare", "Industrials",
    "Basic Materials", "Real Estate",
]
# Trading days per period.
PERIODS = {"1m": 21, "3m": 63, "6m": 126, "1y": 252}


def search(query: str) -> list[dict]:
    def load():
        quotes = yf.Search(query, max_results=10, news_count=0).quotes
        return [
            {
                "symbol": q["symbol"],
                "name": q.get("longname") or q.get("shortname") or q["symbol"],
                "exchange": q.get("exchDisp") or q.get("exchange", ""),
                "sector": q.get("sectorDisp") or q.get("sector") or "",
                "type": q.get("quoteType", ""),
            }
            for q in quotes
            if q.get("symbol") and q.get("quoteType") in ("EQUITY", "ETF")
        ]

    return db.cached(f"search:{query.lower()}", 86400, load)


def profile(symbol: str) -> dict | None:
    def load():
        info = yf.Ticker(symbol).info
        name = info.get("longName") or info.get("shortName")
        if not name:
            return None
        is_fund = info.get("quoteType") == "ETF"
        return {
            "symbol": symbol,
            "name": name,
            "sector": "ETF" if is_fund else info.get("sector") or "Unknown",
            "industry": info.get("industry") or info.get("category") or "",
            "exchange": info.get("fullExchangeName") or info.get("exchange", ""),
            "currency": info.get("currency", ""),
        }

    return db.cached(f"profile:{symbol}", 86400, load)


def _rows(frame) -> list[dict]:
    rows = []
    for day, r in frame.iterrows():
        values = [r.get(k) for k in ("Open", "High", "Low", "Close")]
        if any(v is None or math.isnan(v) for v in values):
            continue
        volume = r.get("Volume")
        rows.append({
            "time": day.strftime("%Y-%m-%d"),
            "open": round(float(values[0]), 4),
            "high": round(float(values[1]), 4),
            "low": round(float(values[2]), 4),
            "close": round(float(values[3]), 4),
            "volume": 0 if volume is None or math.isnan(volume) else int(volume),
        })
    return rows


def history(symbol: str) -> list[dict]:
    """Daily candles for the last year, adjusted for splits and dividends."""
    return db.cached(
        f"history:{symbol}", 900,
        lambda: _rows(yf.Ticker(symbol).history(period="1y", interval="1d", auto_adjust=True)),
    )


def histories(symbols: list[str]) -> dict[str, list[dict]]:
    """One batched download for many symbols."""
    symbols = sorted(set(symbols))
    if not symbols:
        return {}

    def load():
        frame = yf.download(
            symbols, period="1y", interval="1d", auto_adjust=True,
            group_by="ticker", progress=False, threads=True,
        )
        if frame.empty:
            return {}
        available = set(frame.columns.get_level_values(0))
        result = {s: _rows(frame[s]) for s in symbols if s in available}
        return {s: rows for s, rows in result.items() if rows}

    return db.cached("batch:" + ",".join(symbols), 900, load)


def change(rows: list[dict], days: int) -> float | None:
    """Percent change over the last `days` trading days (or all data if slightly shorter)."""
    if len(rows) < 2 or len(rows) < days * 0.9:
        return None
    start = rows[max(0, len(rows) - days - 1)]["close"]
    return round((rows[-1]["close"] / start - 1) * 100, 2) if start else None


def sector_leaders(sector: str, period: str, limit: int = 25) -> list[dict]:
    """Best performers among the 150 largest US-listed companies of a sector."""

    def load_universe():
        query = yf.EquityQuery("and", [
            yf.EquityQuery("eq", ["region", "us"]),
            yf.EquityQuery("eq", ["sector", sector]),
            yf.EquityQuery("is-in", ["exchange", "NMS", "NYQ"]),
        ])
        result = yf.screen(query, sortField="intradaymarketcap", sortAsc=False, size=150)
        return [
            {
                "symbol": q["symbol"],
                "name": q.get("longName") or q.get("shortName") or q["symbol"],
                "market_cap": q.get("marketCap"),
            }
            for q in result.get("quotes", [])
        ]

    universe = db.cached(f"universe:{sector}", 86400, load_universe)
    prices = histories([c["symbol"] for c in universe])
    ranked = []
    for company in universe:
        rows = prices.get(company["symbol"], [])
        performance = change(rows, PERIODS[period])
        if performance is not None:
            ranked.append({**company, "price": rows[-1]["close"], "change": performance})
    ranked.sort(key=lambda c: c["change"], reverse=True)
    return ranked[:limit]

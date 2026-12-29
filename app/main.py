import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import analysis, auth, db, market, news

log = logging.getLogger("stock_watcher")
STATIC = Path(__file__).parent / "static"
SYMBOL = re.compile(r"^[A-Z0-9^][A-Z0-9.\-=]{0,19}$")


@asynccontextmanager
async def lifespan(_):
    db.init()
    yield


app = FastAPI(title="Stock Watcher", lifespan=lifespan, docs_url=None, redoc_url=None,
              openapi_url=None)
# Everything on this router needs a signed-in, allowed user when sign-in is on.
api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_user)])


@app.exception_handler(Exception)
async def upstream_error(_, exc):
    log.exception("request failed", exc_info=exc)
    return JSONResponse(
        {"detail": "Could not load data. Yahoo Finance or Google News may be busy, try again."},
        status_code=502,
    )


class NewCompany(BaseModel):
    symbol: str | None = None
    name: str | None = Field(default=None, max_length=120)


class NewDependency(BaseModel):
    symbol: str = Field(max_length=20)
    category: str = Field(min_length=1, max_length=40)
    relationship: str = Field(default="", max_length=200)


def clean_symbol(value: str) -> str:
    symbol = value.strip().upper()
    if not SYMBOL.match(symbol):
        raise HTTPException(422, f"'{value}' is not a valid ticker")
    return symbol


def company_row(company_id: str) -> dict:
    row = db.get_company(company_id) if company_id.isalnum() else None
    if not row:
        raise HTTPException(404, "Company not found")
    return row


@api.get("/search")
def search(q: str = Query(min_length=1, max_length=80)):
    return market.search(q.strip())


@api.get("/sectors")
def sectors():
    return market.SECTORS


@api.get("/sectors/leaders")
def leaders(sector: str, period: str = "1y"):
    if sector not in market.SECTORS or period not in market.PERIODS:
        raise HTTPException(422, "Unknown sector or period")
    owned = {r["symbol"] for r in db.list_companies()}
    return [{**c, "in_list": c["symbol"] in owned}
            for c in market.sector_leaders(sector, period)]


@api.get("/companies")
def companies():
    rows = db.list_companies()
    try:
        prices = market.histories([r["symbol"] for r in rows if r["symbol"]])
    except Exception:
        log.exception("prices unavailable")
        prices = {}
    for row in rows:
        history = prices.get(row["symbol"], [])
        row["price"] = history[-1]["close"] if history else None
        row["day_change"] = market.change(history, 1)
        row["month_change"] = market.change(history, market.PERIODS["1m"])
        row["year_change"] = market.change(history, market.PERIODS["1y"])
    return rows


@api.post("/companies", status_code=201)
def add_company(body: NewCompany):
    if body.symbol:
        symbol = clean_symbol(body.symbol)
        info = market.profile(symbol)
        if not info:
            raise HTTPException(404, f"No company found for ticker {symbol}")
        record = {"key": symbol, "is_private": 0, **info}
    else:
        name = " ".join((body.name or "").split())
        if not name:
            raise HTTPException(422, "Enter a ticker or a company name")
        record = {"key": name.upper(), "symbol": None, "name": name, "sector": "Private",
                  "industry": "", "exchange": "", "currency": "", "is_private": 1}
    keys = ["key", "symbol", "name", "sector", "industry", "exchange", "currency", "is_private"]
    added = db.add_company({k: record[k] for k in keys})
    if not added:
        raise HTTPException(409, f"{record['name']} is already in your list")
    return added


@api.delete("/companies/{company_id}", status_code=204)
def remove_company(company_id: str):
    company_row(company_id)
    db.remove_company(company_id)


@api.get("/companies/{company_id}/analysis")
def analyse(company_id: str):
    company = company_row(company_id)
    rows = market.history(company["symbol"]) if company["symbol"] else []
    return {
        "company": company,
        "candles": rows,
        "sma20": analysis.sma(rows, 20),
        "sma50": analysis.sma(rows, 50),
        "rsi": analysis.rsi(rows),
        "patterns": analysis.patterns(rows),
        "changes": {p: market.change(rows, days) for p, days in market.PERIODS.items()},
        "projection": analysis.projection(rows),
    }


@api.get("/companies/{company_id}/news")
def company_news(company_id: str):
    company = company_row(company_id)
    items = news.company_news(company["name"], company["symbol"])
    rows = market.history(company["symbol"]) if company["symbol"] else []
    counts = {k: sum(i["label"] == k for i in items) for k in ("positive", "neutral", "negative")}
    return {"counts": counts, "events": analysis.news_events(rows, items), "items": items[:60]}


@api.get("/companies/{company_id}/dependencies")
def dependencies(company_id: str):
    company = company_row(company_id)
    links = db.list_links(company["key"])
    if not links:
        return {"links": [], "parent": []}
    symbols = [link["symbol"] for link in links]
    if company["symbol"]:
        symbols.append(company["symbol"])
    prices = market.histories(symbols)
    parent = prices.get(company["symbol"], [])
    try:
        items = news.company_news(company["name"], company["symbol"])
    except Exception:
        log.exception("news unavailable")
        items = []
    for link in links:
        rows = prices.get(link["symbol"], [])
        link["price"] = rows[-1]["close"] if rows else None
        for period, days in market.PERIODS.items():
            link[f"change_{period}"] = market.change(rows, days)
        link["correlation"] = analysis.correlation(parent, rows) if parent else None
        link.update(analysis.news_reaction(rows, items))
        link["series"] = [{"time": r["time"], "close": r["close"]} for r in rows]
    return {"links": links,
            "parent": [{"time": r["time"], "close": r["close"]} for r in parent]}


@api.post("/companies/{company_id}/dependencies", status_code=201)
def add_dependency(company_id: str, body: NewDependency):
    company = company_row(company_id)
    symbol = clean_symbol(body.symbol)
    if symbol == company["symbol"]:
        raise HTTPException(422, "A company cannot depend on itself")
    info = market.profile(symbol)
    if not info:
        raise HTTPException(404, f"No company found for ticker {symbol}")
    db.save_link(company["key"], symbol, info["name"], body.category.strip(),
                 body.relationship.strip())


@api.delete("/dependencies/{dependency_id}", status_code=204)
def remove_dependency(dependency_id: str):
    if not dependency_id.isalnum():
        raise HTTPException(404, "Link not found")
    db.remove_link(dependency_id)


@app.get("/api/config")
def config():
    """Public: what the page needs before anyone has signed in."""
    return {"version": os.environ.get("APP_VERSION") or "dev", "auth": auth.required()}


app.include_router(api)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")

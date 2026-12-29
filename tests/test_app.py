"""Market data and news are faked. Storage runs against the Firestore emulator."""
import os
from datetime import date, timedelta

import pytest
import requests
from fastapi.testclient import TestClient

from app import analysis, auth, db, market, news
from app.main import app


def candles(closes, start=date(2026, 1, 5)):
    rows, day, previous = [], start, closes[0]
    for close in closes:
        while day.weekday() >= 5:
            day += timedelta(days=1)
        rows.append({"time": day.isoformat(), "open": previous, "close": close,
                     "high": max(previous, close) + 1, "low": min(previous, close) - 1,
                     "volume": 100})
        previous, day = close, day + timedelta(days=1)
    return rows


@pytest.fixture
def client(monkeypatch):
    emulator = os.environ.get("FIRESTORE_EMULATOR_HOST")
    assert emulator, "Run the tests against the Firestore emulator, never real data"
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "demo-tests")
    monkeypatch.delenv("ALLOWED_EMAILS", raising=False)
    db.client.cache_clear()
    requests.delete(f"http://{emulator}/emulator/v1/projects/demo-tests/databases/(default)/documents",
                    timeout=10).raise_for_status()
    rows = candles([100 + i % 7 + i * 0.1 for i in range(260)])
    monkeypatch.setattr(market, "history", lambda s: rows)
    monkeypatch.setattr(market, "histories", lambda symbols: {s: rows for s in symbols})
    monkeypatch.setattr(market, "profile", lambda s: None if s == "NOPE" else {
        "symbol": s, "name": f"{s} Inc.", "sector": "Technology", "industry": "Chips",
        "exchange": "NasdaqGS", "currency": "USD"})
    monkeypatch.setattr(news, "company_news", lambda name, symbol: [])
    with TestClient(app) as test_client:
        yield test_client
    db.client.cache_clear()


def test_add_list_remove(client):
    added = client.post("/api/companies", json={"symbol": " nvda "})
    assert added.status_code == 201
    assert added.json()["symbol"] == "NVDA"
    assert client.post("/api/companies", json={"symbol": "NVDA"}).status_code == 409
    assert client.post("/api/companies", json={"symbol": "NOPE"}).status_code == 404
    assert client.post("/api/companies", json={"symbol": "a b"}).status_code == 422
    listed = client.get("/api/companies").json()
    assert listed[0]["sector"] == "Technology" and listed[0]["year_change"] is not None
    assert client.delete(f"/api/companies/{listed[0]['id']}").status_code == 204
    assert client.get("/api/companies").json() == []


def test_private_company_has_starter_dependencies(client):
    company = client.post("/api/companies", json={"name": "Anthropic"}).json()
    assert company["is_private"] == 1 and company["sector"] == "Private"
    assert client.get(f"/api/companies/{company['id']}/analysis").json()["candles"] == []
    links = client.get(f"/api/companies/{company['id']}/dependencies").json()["links"]
    assert "NVDA" in {link["symbol"] for link in links}
    # A removed starter link stays removed after a restart.
    client.delete(f"/api/dependencies/{links[0]['id']}")
    db.init()
    again = client.get(f"/api/companies/{company['id']}/dependencies").json()["links"]
    assert len(again) == len(links) - 1


def test_add_dependency(client):
    company = client.post("/api/companies", json={"symbol": "MSFT"}).json()
    url = f"/api/companies/{company['id']}/dependencies"
    assert client.post(url, json={"symbol": "CEG", "category": "Energy"}).status_code == 201
    assert client.post(url, json={"symbol": "MSFT", "category": "x"}).status_code == 422
    assert client.get(url).json()["links"][0]["correlation"] == 1.0


def test_sentiment():
    assert news.label(news.score("Nvidia shares surge after earnings beat")) == "positive"
    assert news.label(news.score("Stock plunges as regulators open probe")) == "negative"
    assert news.label(news.score("Company to present at conference on Tuesday")) == "neutral"


def test_relevance_and_names():
    assert news.core_name("NVIDIA Corporation") == "NVIDIA"
    assert news.core_name("Amazon.com, Inc.") == "Amazon"
    assert news.is_relevant("Google unveils new chip", "Alphabet Inc.", "GOOGL")
    assert not news.is_relevant("Oil prices rise", "NVIDIA Corporation", "NVDA")


def test_feed_parsing():
    xml = (b"<rss><channel><item><title>Big news - Wire</title><source>Wire</source>"
           b"<link>https://example.com/a</link><pubDate>Mon, 05 Jan 2026 15:00:00 GMT</pubDate>"
           b"</item><item><title>Bad link</title><link>javascript:alert(1)</link>"
           b"<pubDate>Mon, 05 Jan 2026 15:00:00 GMT</pubDate></item></channel></rss>")
    items = news.parse_feed(xml)
    assert [i["title"] for i in items] == ["Big news"]


def test_trading_day_alignment():
    days = ["2026-01-08", "2026-01-09", "2026-01-12"]  # Thu, Fri, Mon
    assert analysis.trading_day("2026-01-08T15:00:00+00:00", days) == "2026-01-08"
    assert analysis.trading_day("2026-01-09T22:00:00+00:00", days) == "2026-01-12"
    assert analysis.trading_day("2025-12-01T15:00:00+00:00", days) is None
    assert analysis.trading_day("2026-02-01T15:00:00+00:00", days) is None


def test_patterns_and_events():
    rows = candles([100, 99, 98, 97, 96, 95, 94, 99])
    assert analysis.patterns(rows)[-1]["name"] == "Bullish engulfing"
    flat = candles([100, 101, 100, 101, 100, 101, 100, 120])
    item = {"published": f"{flat[-1]['time']}T14:00:00+00:00", "score": 0.6,
            "label": "positive", "title": "Up"}
    event = analysis.news_events(flat, [item])[0]
    assert event["move"] == 20.0 and event["agrees"]


def test_indicators():
    rising = candles(list(range(100, 200)))
    assert analysis.rsi(rising) == 100.0
    assert analysis.sma(rising, 20)[-1]["value"] == 189.5
    band = analysis.projection(rising)
    assert len(band) == 30 and band[-1]["low"] <= band[-1]["mid"] <= band[-1]["high"]
    assert analysis.projection(rising[:10]) == []


def test_sign_in_is_enforced(client, monkeypatch):
    monkeypatch.setenv("ALLOWED_EMAILS", "me@example.com")
    accounts = {"mine": "me@example.com", "other": "you@example.com"}
    monkeypatch.setattr(auth, "verify",
                        lambda token: {"email": accounts[token], "email_verified": True})
    bearer = lambda token: {"Authorization": f"Bearer {token}"}
    assert client.get("/api/companies").status_code == 401
    assert client.get("/api/companies", headers=bearer("junk")).status_code == 401
    assert client.get("/api/companies", headers=bearer("other")).status_code == 403
    assert client.get("/api/companies", headers=bearer("mine")).status_code == 200
    assert client.get("/api/config").json()["auth"] is True


def test_cloud_run_without_allowed_list_is_closed(client, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "stock-watcher")
    monkeypatch.setattr(auth, "verify",
                        lambda token: {"email": "me@example.com", "email_verified": True})
    assert client.get("/api/companies", headers={"Authorization": "Bearer t"}).status_code == 403

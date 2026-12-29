"""Market data and news are faked. Storage and rules run against the Firebase emulators."""
import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest
import requests

from app import analysis, archive, db, job, market, news, seeds

PROJECT = "demo-stock-watcher"  # the project whose rules the emulator loaded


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


def emulator():
    host = os.environ.get("FIRESTORE_EMULATOR_HOST")
    assert host, "Run the tests against the emulator, never real data"
    return host


def documents(project):
    return f"http://{emulator()}/v1/projects/{project}/databases/(default)/documents"


def wipe(project):
    requests.delete(f"http://{emulator()}/emulator/v1/projects/{project}/databases/(default)/documents",
                    timeout=10).raise_for_status()


@pytest.fixture
def store(monkeypatch):
    project = "demo-tests"  # separate from the local app's data
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", project)
    db.client.cache_clear()
    wipe(project)
    rows = candles([100 + i % 7 + i * 0.1 for i in range(260)])
    monkeypatch.setattr(market, "histories", lambda symbols, period="1y": {s: rows for s in symbols})
    monkeypatch.setattr(market, "profile", lambda s: None if s == "NOPE" else {
        "symbol": s, "name": f"{s} Inc.", "sector": "Technology", "industry": "Chips",
        "exchange": "NasdaqGS", "currency": "USD"})
    monkeypatch.setattr(market, "sector_universe",
                        lambda sector: [{"symbol": sector[:3].upper(), "name": sector}])
    monkeypatch.setattr(market, "sector_leaders",
                        lambda sector, period: [{"symbol": sector[:3].upper(), "change": 1.0}])
    monkeypatch.setattr(news, "company_news", lambda name, symbol, since=None: [])
    yield db.client()
    db.client.cache_clear()


def add(store, key, symbol, sector):
    store.collection("companies").document(key).set(
        {"key": key, "symbol": symbol, "name": key, "sector": sector})


def result(collection, document):
    return json.loads(db.read(collection, document)["json"])


def test_job_publishes_results(store, capsys):
    add(store, "NVDA", "NVDA", "Pending")
    add(store, "ANTHROPIC", None, "Private")
    add(store, "NOPE", "NOPE", "Pending")
    store.collection("analysis").document("removed").set({"json": "{}"})
    assert job.main() == 0
    assert db.read("companies", "NVDA")["sector"] == "Technology"
    assert db.read("companies", "NOPE")["sector"] == "Not found"
    assert len(result("analysis", "NVDA")["candles"]) == archive.VIEW_DAYS
    assert result("analysis", "ANTHROPIC")["candles"] == []
    deps = result("deps", "ANTHROPIC")
    assert "NVDA" in {s["symbol"] for s in deps["suggested"]} and deps["stocks"]["NVDA"]["series"]
    assert db.read("analysis", "removed") is None
    assert {c["symbol"] for c in result("meta", "directory")} >= {"TEC", "ENE"}
    # Public logs must not reveal the list.
    output = capsys.readouterr().out
    assert "NVDA" not in output and "ANTHROPIC" not in output.upper()


def test_removed_starter_link_stays_removed(store):
    db.init()
    before = db.read_all("dependencies")
    store.collection("dependencies").document(before[0]["id"]).delete()
    db.init()
    assert len(db.read_all("dependencies")) == len(before) - 1


def test_database_rules():
    """Only addresses in "allowed" can use the app, and results are read only."""
    auth_host = emulator().split(":")[0] + ":9099"

    def sign_in(email):
        claims = json.dumps({"sub": email, "email": email, "email_verified": True})
        response = requests.post(
            f"http://{auth_host}/identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?key=x",
            json={"postBody": f"id_token={claims}&providerId=google.com",
                  "requestUri": "http://localhost", "returnSecureToken": True}, timeout=10)
        return {"Authorization": f"Bearer {response.json()['idToken']}"}

    admin = {"Authorization": "Bearer owner"}
    body = {"fields": {"name": {"stringValue": "x"}}}
    # Only touch documents made for this test: the local app's list lives in the same project.
    requests.patch(f"{documents(PROJECT)}/allowed/rules-me@example.com", json={"fields": {}},
                   headers=admin, timeout=10).raise_for_status()
    mine, other = sign_in("rules-me@example.com"), sign_in("rules-you@example.com")

    def status(method, path, headers):
        return requests.request(method, f"{documents(PROJECT)}/{path}", headers=headers,
                                json=body if method == "PATCH" else None, timeout=10).status_code

    assert status("PATCH", "companies/rules-test", mine) == 200
    assert status("GET", "companies/rules-test", mine) == 200
    assert status("GET", "companies/rules-test", other) == 403
    assert status("GET", "companies/rules-test", {}) == 403
    assert status("PATCH", "companies/rules-test", other) == 403
    assert status("PATCH", "analysis/a", mine) == 403
    assert status("PATCH", "allowed/rules-you@example.com", mine) == 403
    for path in ("companies/rules-test", "allowed/rules-me@example.com"):
        requests.delete(f"{documents(PROJECT)}/{path}", headers=admin, timeout=10).raise_for_status()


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
    assert [i["title"] for i in news.parse_feed(xml)] == ["Big news"]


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


def headline(title, day):
    return {"title": title, "published": f"{day}T12:00:00+00:00", "score": 0.5,
            "label": "positive", "source": "Wire", "link": "https://example.com"}


def test_only_new_data_is_downloaded(store, monkeypatch):
    rows = candles([100 + i for i in range(300)],
                   start=datetime.now(timezone.utc).date() - timedelta(days=400))
    calls = []

    def download(symbols, period="1y"):
        calls.append(period)
        return {s: rows[:280] if period == "1y" else rows[-30:] for s in symbols}

    monkeypatch.setattr(market, "histories", download)
    assert len(archive.price_histories(["ABC"])["ABC"]) == archive.VIEW_DAYS
    updated = archive.price_histories(["ABC"])["ABC"]
    assert calls == ["1y", "1mo"] and updated[-1] == rows[-1]
    assert len(result("history", "ABC")) == 300  # older days are kept

    asked = []
    monkeypatch.setattr(news, "company_news", lambda name, symbol, since=None:
                        asked.append(since) or [headline(f"News {len(asked)}", "2026-12-01")])
    items, fetched = archive.company_headlines("c1", "Abc", "ABC")
    db.publish("news", "c1", {"items": items, "fetched": fetched})
    items, _ = archive.company_headlines("c1", "Abc", "ABC")
    assert asked[0] is None and asked[1].isoformat() == fetched
    assert sorted(i["title"] for i in items) == ["News 1", "News 2"]


def test_adjusted_prices_trigger_a_full_download():
    stored = candles([100, 101, 102, 103])
    split = [{**r, "close": r["close"] / 10} for r in stored]
    assert archive.merge_prices(stored, split) is None
    assert archive.merge_prices(stored, stored[-2:]) == stored


def test_news_windows():
    today = date(2026, 12, 29)
    assert news.windows(today, date(2026, 12, 28)) == [(date(2026, 12, 28), date(2026, 12, 30))]
    year = news.windows(today)
    assert len(year) == 12 and year[0][1] == date(2026, 12, 30)


def test_suggestions():
    symbols = lambda *a: [s["symbol"] for s in seeds.suggestions(*a)]
    assert "NVDA" in symbols("ANTHROPIC", "Private")
    assert "TSM" in symbols("ABC", "Technology", "Semiconductors")
    assert symbols("ABC", "Technology", "Software—Infrastructure")[0] == "AMZN"
    assert "SLB" in symbols("XOM", "Energy", "Oil & Gas Integrated")
    assert "NVDA" not in symbols("NVDA") and symbols("ACME", "Private") == []

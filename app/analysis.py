"""Candlestick patterns, indicators, news/price alignment and a simple range projection."""
import math
from bisect import bisect_left
from datetime import datetime, timedelta
from statistics import mean, stdev
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")


def sma(rows: list[dict], window: int) -> list[dict]:
    closes = [r["close"] for r in rows]
    return [
        {"time": rows[i]["time"], "value": round(mean(closes[i - window + 1:i + 1]), 4)}
        for i in range(window - 1, len(rows))
    ]


def rsi(rows: list[dict], window: int = 14) -> float | None:
    """Wilder's relative strength index of the latest close."""
    if len(rows) <= window:
        return None
    changes = [b["close"] - a["close"] for a, b in zip(rows, rows[1:])]
    gain = mean(max(c, 0) for c in changes[:window])
    loss = mean(max(-c, 0) for c in changes[:window])
    for c in changes[window:]:
        gain = (gain * (window - 1) + max(c, 0)) / window
        loss = (loss * (window - 1) + max(-c, 0)) / window
    if loss == 0:
        return 100.0 if gain else 50.0
    return round(100 - 100 / (1 + gain / loss), 1)


def _shape(c: dict) -> tuple[float, float, float, float]:
    body = abs(c["close"] - c["open"])
    span = c["high"] - c["low"]
    upper = c["high"] - max(c["open"], c["close"])
    lower = min(c["open"], c["close"]) - c["low"]
    return body, span, upper, lower


def patterns(rows: list[dict]) -> list[dict]:
    """Classic one, two and three candle patterns."""
    found = []
    for i in range(5, len(rows)):
        a, b, c = rows[i - 2], rows[i - 1], rows[i]
        body, span, upper, lower = _shape(c)
        if span <= 0:
            continue
        falling = b["close"] < rows[i - 5]["close"]
        rising = b["close"] > rows[i - 5]["close"]
        b_body, b_span, _, _ = _shape(b)
        a_body, a_span, _, _ = _shape(a)
        name = bias = None
        if (falling and a["close"] < a["open"] and a_body > 0.5 * a_span
                and b_body < 0.35 * b_span and c["close"] > c["open"]
                and c["close"] > (a["open"] + a["close"]) / 2):
            name, bias = "Morning star", "bullish"
        elif (rising and a["close"] > a["open"] and a_body > 0.5 * a_span
                and b_body < 0.35 * b_span and c["close"] < c["open"]
                and c["close"] < (a["open"] + a["close"]) / 2):
            name, bias = "Evening star", "bearish"
        elif (b["close"] < b["open"] and c["close"] > c["open"]
                and c["open"] <= b["close"] and c["close"] >= b["open"] and body > b_body):
            name, bias = "Bullish engulfing", "bullish"
        elif (b["close"] > b["open"] and c["close"] < c["open"]
                and c["open"] >= b["close"] and c["close"] <= b["open"] and body > b_body):
            name, bias = "Bearish engulfing", "bearish"
        elif body <= 0.1 * span:
            name, bias = "Doji", "neutral"
        elif falling and lower >= 2 * body and upper <= 0.15 * span:
            name, bias = "Hammer", "bullish"
        elif rising and upper >= 2 * body and lower <= 0.15 * span:
            name, bias = "Shooting star", "bearish"
        if name:
            found.append({"time": c["time"], "name": name, "bias": bias})
    return found


def trading_day(published: str, days: list[str]) -> str | None:
    """The first session that could react to a headline: after 4pm New York counts as next day."""
    when = datetime.fromisoformat(published).astimezone(NEW_YORK)
    effective = when.date() + timedelta(days=1 if when.hour >= 16 else 0)
    i = bisect_left(days, effective.isoformat())
    if i >= len(days) or not days or effective.isoformat() < days[0]:
        return None
    return days[i]


def daily_returns(rows: list[dict]) -> dict[str, float]:
    return {
        b["time"]: b["close"] / a["close"] - 1
        for a, b in zip(rows, rows[1:]) if a["close"]
    }


def news_events(rows: list[dict], news: list[dict], limit: int = 30) -> list[dict]:
    """Days where the news mood and the price move are both notable, biggest moves first."""
    days = [r["time"] for r in rows]
    by_day: dict[str, list[dict]] = {}
    for item in news:
        day = trading_day(item["published"], days)
        if day:
            by_day.setdefault(day, []).append(item)
    returns = daily_returns(rows)
    if len(returns) < 2:
        return []
    typical = stdev(returns.values())
    events = []
    for day, items in by_day.items():
        move = returns.get(day)
        opinionated = [i for i in items if i["label"] != "neutral"]
        if move is None or not opinionated or abs(move) < typical:
            continue
        mood = mean(i["score"] for i in opinionated)
        if abs(mood) < 0.1:
            continue
        # Show headlines that point the same way as the price first.
        headlines = sorted(opinionated, key=lambda i: i["score"] * (1 if move > 0 else -1),
                           reverse=True)[:5]
        events.append({
            "time": day,
            "move": round(move * 100, 2),
            "sentiment": round(mood, 3),
            "agrees": (mood > 0) == (move > 0),
            "count": len(items),
            "headlines": headlines,
        })
    events.sort(key=lambda e: abs(e["move"]), reverse=True)
    return sorted(events[:limit], key=lambda e: e["time"])


def projection(rows: list[dict], horizon: int = 30) -> list[dict]:
    """Random-walk-with-drift range from the past year's daily log returns.

    Returns the median and an 80% band. It describes how widely the price has been moving,
    it does not know anything about the future.
    """
    if len(rows) < 60:
        return []
    logs = [math.log(b["close"] / a["close"]) for a, b in zip(rows, rows[1:])]
    drift, volatility = mean(logs), stdev(logs)
    last = rows[-1]["close"]
    day = datetime.fromisoformat(rows[-1]["time"]).date()
    result = []
    for step in range(1, horizon + 1):
        day += timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        center = drift * step
        width = 1.2816 * volatility * math.sqrt(step)
        result.append({
            "time": day.isoformat(),
            "mid": round(last * math.exp(center), 2),
            "low": round(last * math.exp(center - width), 2),
            "high": round(last * math.exp(center + width), 2),
        })
    return result


def correlation(a: list[dict], b: list[dict]) -> float | None:
    """Correlation of daily returns on the days both traded."""
    ra, rb = daily_returns(a), daily_returns(b)
    days = sorted(set(ra) & set(rb))
    if len(days) < 30:
        return None
    xs, ys = [ra[d] for d in days], [rb[d] for d in days]
    mx, my = mean(xs), mean(ys)
    spread = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    if not spread:
        return None
    return round(sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / spread, 2)


def news_reaction(rows: list[dict], news: list[dict], minimum: int = 8) -> dict:
    """Average same-session move of a stock on the parent's good-news and bad-news days."""
    days = [r["time"] for r in rows]
    scores: dict[str, list[float]] = {}
    for item in news:
        day = trading_day(item["published"], days)
        if day and item["label"] != "neutral":
            scores.setdefault(day, []).append(item["score"])
    returns = daily_returns(rows)
    result = {}
    for key, sign in (("on_good_news", 1), ("on_bad_news", -1)):
        moves = [returns[d] for d, s in scores.items() if d in returns and mean(s) * sign >= 0.15]
        result[key] = round(mean(moves) * 100, 2) if len(moves) >= minimum else None
        result[key + "_days"] = len(moves)
    return result

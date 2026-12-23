import os
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from io import StringIO

import pandas as pd
import requests
from dotenv import load_dotenv

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import DataFeed, Adjustment

load_dotenv()

CACHE = Path(".cache")
CACHE.mkdir(exist_ok=True)

FEED = (
    DataFeed.SIP
    if os.getenv("ALPACA_FEED", "iex").lower() == "sip"
    else DataFeed.IEX
)

HEADERS = {
    "User-Agent": "CANSLIMResearch/1.0 (educational research)"
}


def get_symbols(index_name):
    cache_name = (
        "nasdaq100.json"
        if index_name == "NASDAQ-100"
        else "sp500.json"
    )
    path = CACHE / cache_name

    if path.exists():
        if time.time() - path.stat().st_mtime < 86400:
            return json.loads(path.read_text())

    if index_name == "NASDAQ-100":
        url = "https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies"
        possible_columns = ("Ticker", "Symbol")
    else:
        url = (
            "https://en.wikipedia.org/wiki/"
            "List_of_S%26P_500_companies"
        )
        possible_columns = ("Symbol",)

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()

    tables = pd.read_html(StringIO(response.text))
    symbols = []

    for table in tables:
        if isinstance(table.columns, pd.MultiIndex):
            table.columns = [
                str(col[-1]) for col in table.columns
            ]

        for column in possible_columns:
            if column in table.columns:
                candidate = [
                    str(x).strip().replace(".", "-")
                    for x in table[column].dropna()
                ]

                candidate = [
                    x for x in candidate
                    if x and x.lower() != "nan"
                ]

                if len(candidate) >= 90:
                    symbols = candidate
                    break

        if symbols:
            break

    if not symbols:
        raise RuntimeError(
            f"Could not retrieve {index_name} constituents."
        )

    symbols = list(dict.fromkeys(symbols))
    path.write_text(json.dumps(symbols))

    return symbols


def universe(selection="S&P 500"):
    if selection == "NASDAQ-100":
        return get_symbols("NASDAQ-100")

    if selection == "Both":
        sp = get_symbols("S&P 500")
        ndx = get_symbols("NASDAQ-100")
        return list(dict.fromkeys(sp + ndx))

    return get_symbols("S&P 500")


def market_data(symbols, days=420, progress=None):
    client = StockHistoricalDataClient(
        os.environ["ALPACA_API_KEY"],
        os.environ["ALPACA_SECRET_KEY"]
    )

    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)

    out = {}
    errors = []

    for index, symbol in enumerate(symbols):
        for attempt in range(3):
            try:
                request = StockBarsRequest(
                    symbol_or_symbols=symbol,
                    timeframe=TimeFrame.Day,
                    start=start,
                    end=end,
                    adjustment=Adjustment.SPLIT,
                    feed=FEED
                )

                bars = client.get_stock_bars(request)
                values = bars.data.get(symbol, [])

                if values:
                    out[symbol] = pd.DataFrame([
                        {
                            "date": b.timestamp,
                            "close": b.close,
                            "high": b.high,
                            "low": b.low,
                            "volume": b.volume
                        }
                        for b in values
                    ]).sort_values("date")

                break

            except Exception as exc:
                status = getattr(exc, "status_code", None)

                if status is None:
                    status = getattr(
                        getattr(exc, "response", None),
                        "status_code",
                        None
                    )

                if status == 429 and attempt < 2:
                    time.sleep(2 * (attempt + 1))
                    continue

                errors.append(
                    f"{symbol}: {type(exc).__name__}, "
                    f"HTTP {status if status else 'unknown'}"
                )
                break

        if progress:
            progress(index + 1, len(symbols))

    return out, errors


def fundamentals(symbol):
    # Free SEC EDGAR company facts, using reported diluted EPS.
    import re

    agent = os.getenv("SEC_USER_AGENT", "").strip()
    if not agent or "@" not in agent:
        raise RuntimeError("SEC_USER_AGENT is missing or invalid")

    headers = {
        "User-Agent": agent,
        "Accept-Encoding": "gzip, deflate",
    }

    def sec_get(url):
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        return response.json()

    def get_cik():
        path = CACHE / "sec_tickers.json"
        if path.exists() and time.time() - path.stat().st_mtime < 86400:
            companies = json.loads(path.read_text())
        else:
            companies = sec_get(
                "https://www.sec.gov/files/company_tickers.json"
            )
            path.write_text(json.dumps(companies))

        normalized = symbol.upper().replace(".", "-")
        for company in companies.values():
            ticker = str(company["ticker"]).upper().replace(".", "-")
            if ticker == normalized:
                return str(company["cik_str"]).zfill(10)
        raise ValueError(f"SEC CIK not found for {symbol}")

    cik = get_cik()
    path = CACHE / f"sec_fund_{cik}.json"

    if path.exists() and time.time() - path.stat().st_mtime < 86400:
        return json.loads(path.read_text())

    facts = sec_get(
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    )

    us_gaap = facts.get("facts", {}).get("us-gaap", {})
    eps = us_gaap.get("EarningsPerShareDiluted", {})
    observations = eps.get("units", {}).get("USD/shares", [])

    # Select reported fiscal-period EPS, not trailing or YTD
    # amounts mistakenly treated as quarterly EPS.
    quarterly = {}
    annual = {}

    for item in observations:
        start = item.get("start")
        end = item.get("end")
        filed = item.get("filed")
        form = item.get("form")
        value = item.get("val")

        if not all([start, end, filed]) or value is None:
            continue
        if form not in ("10-Q", "10-K"):
            continue

        try:
            duration = (
                datetime.fromisoformat(end)
                - datetime.fromisoformat(start)
            ).days
            val = float(value)
        except (ValueError, TypeError):
            continue

        if not (-1000000 < val < 1000000):
            continue

        if 70 <= duration <= 105 and form == "10-Q":
            bucket = quarterly
        elif 330 <= duration <= 380 and form == "10-K":
            bucket = annual
        else:
            continue

        # Keep the most recently filed version of each period.
        if end not in bucket or filed > bucket[end]["filingDate"]:
            bucket[end] = {
                "date": end,
                "filingDate": filed,
                "epsDiluted": val,
            }

    result = {
        "quarter": sorted(
            quarterly.values(), key=lambda x: x["date"], reverse=True
        )[:12],
        "annual": sorted(
            annual.values(), key=lambda x: x["date"], reverse=True
        )[:6],
    }

    path.write_text(json.dumps(result))
    return result

def growth(new, old):
    if new is None or old is None or old <= 0:
        return None
    return (new / old - 1) * 100


def eps_growth(rows, lag):
    if not rows:
        return None

    latest = rows[0]
    latest_date = latest.get("date")

    if not latest_date:
        return None

    try:
        target = pd.Timestamp(latest_date) - pd.DateOffset(years=1)
    except (ValueError, TypeError):
        return None

    matches = []

    for row in rows[1:]:
        date = row.get("date")
        if not date:
            continue

        try:
            difference = abs(
                (pd.Timestamp(date) - target).days
            )
        except (ValueError, TypeError):
            continue

        if difference <= 15:
            matches.append((difference, row))

    if not matches:
        return None

    previous = min(matches, key=lambda item: item[0])[1]

    return growth(
        latest.get("epsDiluted"),
        previous.get("epsDiluted")
    )

def evaluate(symbol, df, spy, fin=None):
    if len(df) < 200 or len(spy) < 200:
        return None

    p = df.iloc[-1]
    close = float(p["close"])
    previous = df.iloc[:-1]

    pivot = float(previous.tail(50)["high"].max())
    ma50 = float(df["close"].tail(50).mean())
    ma200 = float(df["close"].tail(200).mean())

    volratio = float(
        p["volume"] /
        max(1, previous.tail(50)["volume"].mean())
    )

    stock_return = close / float(
        df.iloc[-126]["close"]
    ) - 1

    spy_return = (
        float(spy.iloc[-1]["close"]) /
        float(spy.iloc[-126]["close"]) - 1
    )

    rs = 100 * (stock_return - spy_return)

    q = eps_growth(
        fin.get("quarter", []), 4
    ) if fin else None

    a = eps_growth(
        fin.get("annual", []), 1
    ) if fin else None

    latest_filing = None

    if fin and fin.get("quarter"):
        latest_filing = fin["quarter"][0].get(
            "filingDate"
        )

    freshness = (
        datetime.now(timezone.utc) -
        pd.to_datetime(
            p["date"], utc=True
        ).to_pydatetime()
    ).total_seconds() / 3600

    fresh = freshness <= 36
    trend = close > ma50 > ma200
    near = pivot * 0.95 <= close <= pivot * 1.05
    breakout = close > pivot and volratio >= 1.4

    filing_current = (
        latest_filing is not None
        and (
            datetime.now(timezone.utc).date()
            - datetime.fromisoformat(latest_filing).date()
        ).days <= 180
    )

    c = filing_current and q is not None and q >= 25
    aa = a is not None and a >= 25

    score = (
        20 * int(c)
        + 15 * int(aa)
        + 15 * int(trend)
        + 15 * int(rs > 0)
        + 15 * int(near)
        + 10 * int(volratio >= 1.4)
        + 10 * int(close > pivot)
    )

    eligible = (
        c and aa and trend and rs > 0
        and near and breakout and fresh
    )

    if eligible:
        status = "BREAKOUT CANDIDATE"
    elif c and aa and trend and near:
        status = "WATCH"
    else:
        status = "NOT QUALIFIED"

    return {
        "symbol": symbol,
        "score": score,
        "status": status,
        "close": round(close, 2),
        "pivot": round(pivot, 2),
        "stop_7_5pct": round(close * 0.925, 2),
        "eps_q_yoy_pct": (
            round(q, 1) if q is not None else None
        ),
        "eps_a_yoy_pct": (
            round(a, 1) if a is not None else None
        ),
        "relative_strength_vs_spy_6m_pctpt": round(rs, 1),
        "volume_vs_50d": round(volratio, 2),
        "ma50": round(ma50, 2),
        "ma200": round(ma200, 2),
        "bar_time_utc": str(p["date"]),
        "bar_age_hours": round(freshness, 1),
        "filing_date": latest_filing,
        "filing_age_days": (
            (
                datetime.now(timezone.utc).date()
                - datetime.fromisoformat(latest_filing).date()
            ).days
            if latest_filing else None
        ),
        "earnings_freshness": (
            "CURRENT"
            if latest_filing and (
                datetime.now(timezone.utc).date()
                - datetime.fromisoformat(latest_filing).date()
            ).days <= 180
            else "STALE OR MISSING"
        ),
        "unverified": (
            "N catalyst; I institutional sponsorship"
        ),
        "market_gate": "pending"
    }
def scan(selection="S&P 500", progress=None):
    syms = universe(selection)

    # Conservative initial test limit.
    limit = max(
        1, int(os.getenv("MAX_SCAN_SYMBOLS", "20"))
    )

    selected = syms[:limit]

    # SPY is always included for the market benchmark.
    requested = list(
        dict.fromkeys(["SPY"] + selected)
    )

    bars, errors = market_data(requested)

    spy = bars.get("SPY")

    if spy is None or len(spy) < 200:
        raise RuntimeError(
            "SPY market data unavailable. "
            "Cannot evaluate the market gate."
        )

    spy50 = spy["close"].tail(50).mean()
    spy200 = spy["close"].tail(200).mean()

    market_ok = bool(
        spy.iloc[-1]["close"] > spy50 > spy200
    )

    preliminary = []

    for sym in selected:
        df = bars.get(sym)

        if df is None or len(df) < 200:
            continue

        p = df.iloc[-1]
        pivot = df.iloc[:-1].tail(50)["high"].max()

        if (
            p["close"] > df["close"].tail(50).mean()
            > df["close"].tail(200).mean()
            and p["close"] >= pivot * 0.95
        ):
            preliminary.append(sym)

    max_fmp = max(
        0, int(os.getenv("MAX_FMP_SYMBOLS", "15"))
    )

    rows = []
    checked = 0

    for index, sym in enumerate(
        preliminary[:max_fmp]
    ):
        try:
            fin = fundamentals(sym)
            checked += 1

            row = evaluate(
                sym, bars[sym], spy, fin
            )

            if row:
                row["market_gate"] = (
                    "UPTREND"
                    if market_ok else "DEFENSIVE"
                )

                if (
                    not market_ok
                    and row["status"] == "BREAKOUT CANDIDATE"
                ):
                    row["status"] = "WATCH (MARKET GATE)"

                rows.append(row)

        except Exception as exc:
            status = getattr(exc, "status_code", None)

            if status is None:
                status = getattr(
                    getattr(exc, "response", None),
                    "status_code",
                    None
                )

            errors.append(
                f"{sym}: Fundamentals unavailable "
                f"({type(exc).__name__}, HTTP "
                f"{status if status else 'unknown'})"
            )

            # Keep the technical candidate even without FMP data.
            row = evaluate(sym, bars[sym], spy, None)

            if row:
                row["status"] = "TECHNICAL ONLY"
                row["market_gate"] = (
                    "UPTREND" if market_ok else "DEFENSIVE"
                )
                row["unverified"] = (
                    "Quarterly EPS; annual EPS; "
                    "N catalyst; I institutional sponsorship"
                )
                rows.append(row)

        if progress:
            progress(
                index + 1,
                min(len(preliminary), max_fmp)
            )

    status_priority = {
        "BREAKOUT CANDIDATE": 4,
        "WATCH": 3,
        "WATCH (MARKET GATE)": 2,
        "NOT QUALIFIED": 1,
        "TECHNICAL ONLY": 0,
    }

    rows.sort(
        key=lambda r: (
            status_priority.get(r["status"], 0),
            r["score"],
            r["relative_strength_vs_spy_6m_pctpt"]
        ),
        reverse=True
    )

    return {
        "scanned_at_utc": datetime.now(
            timezone.utc
        ).isoformat(),
        "selection": selection,
        "universe_size": len(syms),
        "requested_symbols": len(selected),
        "price_data_received": sum(
            1 for sym in selected if sym in bars
        ),
        "technical_preselected": len(preliminary),
        "fundamental_checked": checked,
        "market_uptrend": market_ok,
        "feed": os.getenv("ALPACA_FEED", "iex"),
        "rows": rows,
        "errors": errors,
        "limitations": (
            "Partial scan when limited. "
            "Daily bars, not intraday signals. "
            "N and I unverified. No trading."
        )
    }

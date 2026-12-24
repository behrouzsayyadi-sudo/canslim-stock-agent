import re
import pandas as pd

from agent import market_data, fundamentals, evaluate
from patterns import detect_patterns

def analyze_stock(symbol):
    symbol = symbol.strip().upper().replace(".", "-")

    if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,9}", symbol):
        raise ValueError("Enter a valid US stock ticker.")

    bars, errors = market_data(
        list(dict.fromkeys([symbol, "SPY"]))
    )

    df = bars.get(symbol)
    spy = bars.get("SPY")

    if df is None or len(df) < 200:
        raise RuntimeError(
            "Insufficient price history for " + symbol
            + ". " + "; ".join(errors)
        )

    if spy is None or len(spy) < 200:
        raise RuntimeError(
            "SPY benchmark data unavailable. "
            + "; ".join(errors)
        )

    financials = None
    warning = None

    try:
        financials = fundamentals(symbol)
    except Exception as exc:
        warning = (
            "SEC earnings data unavailable: "
            + type(exc).__name__
        )

    result = evaluate(symbol, df, spy, financials)

    if result is None:
        raise RuntimeError("Could not evaluate this stock.")

    pattern_result = detect_patterns(df)

    close = df["close"].astype(float)
    volume = df["volume"].astype(float)

    chart = pd.DataFrame({
        "Close": close,
        "MA50": close.rolling(50).mean(),
        "MA200": close.rolling(200).mean(),
        "Volume": volume
    }, index=pd.to_datetime(df["date"], utc=True))

    # Use aligned values rather than pandas Series indices.
    chart = pd.DataFrame({
        "Date": pd.to_datetime(df["date"], utc=True).to_numpy(),
        "Close": close.to_numpy(),
        "MA50": close.rolling(50).mean().to_numpy(),
        "MA200": close.rolling(200).mean().to_numpy(),
        "Volume": volume.to_numpy()
    }).set_index("Date")

    high52 = float(df["high"].tail(252).max())
    low52 = float(df["low"].tail(252).min())

    spy50 = spy["close"].tail(50).mean()
    spy200 = spy["close"].tail(200).mean()
    market_ok = bool(
        spy.iloc[-1]["close"] > spy50 > spy200
    )

    result["market_gate"] = (
        "UPTREND" if market_ok else "DEFENSIVE"
    )

    if not market_ok and result["status"] == "BREAKOUT CANDIDATE":
        result["status"] = "WATCH (MARKET GATE)"

    if financials is None:
        result["status"] = "TECHNICAL ONLY"

    factors = [
        {
            "Factor": "C - Current earnings",
            "Assessment": (
                "Pass" if (
                    result["eps_q_yoy_pct"] is not None
                    and result["eps_q_yoy_pct"] >= 25
                    and result["earnings_freshness"] == "CURRENT"
                ) else (
                    "Unknown" if result["eps_q_yoy_pct"] is None
                    else "Does not meet threshold"
                )
            ),
            "Evidence": str(result["eps_q_yoy_pct"]) + "% YoY"
        },
        {
            "Factor": "A - Annual earnings",
            "Assessment": (
                "Pass" if (
                    result["eps_a_yoy_pct"] is not None
                    and result["eps_a_yoy_pct"] >= 25
                ) else (
                    "Unknown" if result["eps_a_yoy_pct"] is None
                    else "Does not meet threshold"
                )
            ),
            "Evidence": str(result["eps_a_yoy_pct"]) + "% YoY"
        },
        {
            "Factor": "N - New catalyst",
            "Assessment": "Unverified",
            "Evidence": "News, products and catalysts not checked"
        },
        {
            "Factor": "S - Supply and demand",
            "Assessment": (
                "Strong volume" if result["volume_vs_50d"] >= 1.4
                else "Volume below breakout threshold"
            ),
            "Evidence": str(result["volume_vs_50d"]) + "x volume"
        },
        {
            "Factor": "L - Leader or laggard",
            "Assessment": (
                "Outperforming SPY"
                if result["relative_strength_vs_spy_6m_pctpt"] > 0
                else "Not outperforming SPY"
            ),
            "Evidence": (
                str(result["relative_strength_vs_spy_6m_pctpt"])
                + " percentage points"
            )
        },
        {
            "Factor": "I - Institutional sponsorship",
            "Assessment": "Unverified",
            "Evidence": "Institutional ownership not checked"
        },
        {
            "Factor": "M - Market direction",
            "Assessment": result["market_gate"],
            "Evidence": "SPY 50-day versus 200-day trend proxy"
        }
    ]

    return {
        "symbol": symbol,
        "result": result,
        "pattern_result": pattern_result,
        "chart": chart,
        "factors": pd.DataFrame(factors),
        "high52": high52,
        "low52": low52,
        "warning": warning,
        "errors": errors
    }

import re
import pandas as pd

from agent import market_data


def analyze_etf(symbol):
    """Analyze ETF price trends, momentum, and relative strength."""

    symbol = symbol.strip().upper().replace(".", "-")

    if not re.fullmatch(r"[A-Z][A-Z0-9-]{0,9}", symbol):
        raise ValueError("Enter a valid ETF ticker.")

    bars, errors = market_data(
        list(dict.fromkeys([symbol, "SPY"]))
    )

    df = bars.get(symbol)
    spy = bars.get("SPY")

    if df is None or len(df) < 200:
        raise RuntimeError(
            "Insufficient ETF price history for " + symbol
            + ". " + "; ".join(errors)
        )

    if spy is None or len(spy) < 200:
        raise RuntimeError(
            "SPY benchmark data unavailable. "
            + "; ".join(errors)
        )

    df = df.sort_values("date").copy()
    spy = spy.sort_values("date").copy()

    close = df["close"].astype(float)
    volume = df["volume"].astype(float)
    spy_close = spy["close"].astype(float)

    latest = float(close.iloc[-1])
    ma50 = float(close.tail(50).mean())
    ma200 = float(close.tail(200).mean())

    high52 = float(df["high"].tail(252).max())
    low52 = float(df["low"].tail(252).min())

    # Approximately six months of trading sessions.
    lookback = 126

    if len(close) <= lookback or len(spy_close) <= lookback:
        raise RuntimeError("Insufficient history for momentum.")

    etf_return = (
        latest / float(close.iloc[-lookback - 1]) - 1
    ) * 100

    spy_return = (
        float(spy_close.iloc[-1])
        / float(spy_close.iloc[-lookback - 1]) - 1
    ) * 100

    relative_strength = etf_return - spy_return

    avg_volume50 = float(volume.tail(50).mean())
    latest_volume = float(volume.iloc[-1])

    volume_ratio = (
        latest_volume / avg_volume50
        if avg_volume50 > 0 else 0.0
    )

    # An ETF-specific research score, not a CAN SLIM stock score.
    score = (
        20 * int(latest > ma50)
        + 20 * int(ma50 > ma200)
        + 20 * int(latest > ma200)
        + 20 * int(relative_strength > 0)
        + 10 * int(latest >= high52 * 0.95)
        + 10 * int(volume_ratio >= 1.2)
    )

    if score >= 80:
        status = "STRONG ETF WATCH"
    elif score >= 60:
        status = "ETF WATCH"
    else:
        status = "NOT QUALIFIED"

    chart = pd.DataFrame({
        "Date": pd.to_datetime(
            df["date"], utc=True
        ).to_numpy(),
        "Close": close.to_numpy(),
        "MA50": close.rolling(50).mean().to_numpy(),
        "MA200": close.rolling(200).mean().to_numpy(),
        "Volume": volume.to_numpy()
    }).set_index("Date")

    return {
        "result": {
            "symbol": symbol,
            "close": round(latest, 2),
            "ma50": round(ma50, 2),
            "ma200": round(ma200, 2),
            "high52": round(high52, 2),
            "low52": round(low52, 2),
            "return_6m_pct": round(etf_return, 2),
            "spy_return_6m_pct": round(spy_return, 2),
            "relative_strength_vs_spy_6m_pctpt": round(
                relative_strength, 2
            ),
            "volume_ratio": round(volume_ratio, 2),
            "score": score,
            "status": status
        },
        "chart": chart,
        "errors": errors
    }

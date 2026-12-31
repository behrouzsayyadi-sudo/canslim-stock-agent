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

    # ETF technical research score (0-100).
    # Partial credit makes the rating more informative.

    def scaled_score(value, low, high, points):
        if high <= low:
            return 0
        fraction = (value - low) / (high - low)
        fraction = max(0.0, min(1.0, fraction))
        return round(points * fraction)

    price_vs_ma50 = (latest / ma50 - 1) * 100
    price_vs_ma200 = (latest / ma200 - 1) * 100
    ma50_vs_ma200 = (ma50 / ma200 - 1) * 100
    distance_from_high = (latest / high52 - 1) * 100

    score = (
        scaled_score(price_vs_ma50, -10, 5, 20)
        + scaled_score(ma50_vs_ma200, -10, 5, 20)
        + scaled_score(price_vs_ma200, -15, 5, 20)
        + scaled_score(relative_strength, -10, 5, 20)
        + scaled_score(distance_from_high, -20, 0, 10)
        + scaled_score(volume_ratio, 0.5, 1.5, 10)
    )

    if latest > ma50 > ma200:
        trend = "BULLISH"
    elif latest > ma50 and ma50 <= ma200:
        trend = "IMPROVING"
    elif latest < ma50 and ma50 > ma200:
        trend = "WEAKENING"
    else:
        trend = "BEARISH"

    # Recent resistance using the previous 20 trading sessions.
    # Exclude the latest session to avoid look-ahead bias.
    recent_high20 = float(df["high"].iloc[-21:-1].max())

    # Preliminary breakout watch level, not a verified pivot.
    watch_level = recent_high20

    distance_to_watch_pct = (
        (watch_level / latest) - 1
    ) * 100

    breakout_confirmed = (
        latest > watch_level
        and volume_ratio >= 1.4
    )

    if breakout_confirmed and trend == "BULLISH":
        breakout_signal = "CONFIRMED TECHNICAL BREAKOUT"
    elif 0 <= distance_to_watch_pct <= 3:
        breakout_signal = "NEAR WATCH LEVEL"
    elif latest > watch_level:
        breakout_signal = "ABOVE WATCH LEVEL - UNCONFIRMED"
    else:
        breakout_signal = "WAIT"

    if score >= 80 and trend == "BULLISH":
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
            "status": status,
            "trend": trend,
            "watch_level": round(watch_level, 2),
            "distance_to_watch_pct": round(
                distance_to_watch_pct, 2
            ),
            "breakout_signal": breakout_signal,
            "breakout_confirmed": breakout_confirmed,
            "price_vs_ma50_pct": round(price_vs_ma50, 2),
            "price_vs_ma200_pct": round(price_vs_ma200, 2),
            "distance_from_high_pct": round(
                distance_from_high, 2
            )
        },
        "chart": chart,
        "errors": errors
    }

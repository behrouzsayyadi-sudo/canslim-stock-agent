import pandas as pd


def detect_patterns(df):
    """
    Preliminary daily-bar pattern screening.
    Uses completed historical bars only.
    Not a substitute for visual chart validation.
    """
    result = {
        "pattern": "No qualifying pattern",
        "pivot": None,
        "confidence": "Unverified",
        "details": "No preliminary base detected."
    }

    if df is None or len(df) < 100:
        result["details"] = "Insufficient price history."
        return result

    prices = df.sort_values("date").reset_index(drop=True)
    close = prices["close"].astype(float)
    high = prices["high"].astype(float)
    low = prices["low"].astype(float)

    # Flat-base proxy: roughly 5 weeks, no more than 15% deep.
    base = prices.tail(26)
    base_high = float(base["high"].max())
    base_low = float(base["low"].min())
    depth = (base_high - base_low) / base_high

    prior = close.iloc[-76:-26]
    prior_advance = (
        float(prior.iloc[-1] / prior.iloc[0] - 1)
        if len(prior) >= 40 else 0
    )

    if depth <= 0.15 and prior_advance >= 0.20:
        pivot = float(base.iloc[:-1]["high"].max())
        return {
            "pattern": "Potential flat base",
            "pivot": round(pivot, 2),
            "confidence": "Preliminary",
            "details": (
                "Approximately 5-week consolidation, "
                "depth {:.1f}%, prior advance {:.1f}%. "
                "Requires chart validation."
            ).format(depth * 100, prior_advance * 100)
        }

    # Cup-with-handle proxy: 7- to 26-week structure.
    for length in (65, 90, 120, 150):
        if len(prices) < length + 20:
            continue

        window = prices.tail(length)
        c = window["close"].astype(float).reset_index(drop=True)

        handle_length = 10
        cup = c.iloc[:-handle_length]
        handle = c.iloc[-handle_length:]

        midpoint = len(cup) // 2

        left_high = float(cup.iloc[:midpoint].max())
        right_high = float(cup.iloc[midpoint:].max())
        bottom = float(cup.min())

        if left_high <= 0:
            continue

        cup_depth = (left_high - bottom) / left_high
        rim_difference = abs(right_high - left_high) / left_high
        handle_depth = (
            float(handle.max() - handle.min())
            / max(float(handle.max()), 0.01)
        )

        bottom_index = int(cup.idxmin())

        rounded_shape = (
            bottom_index >= len(cup) * 0.25
            and bottom_index <= len(cup) * 0.75
        )

        if (
            0.12 <= cup_depth <= 0.35
            and rim_difference <= 0.08
            and handle_depth <= 0.12
            and rounded_shape
            and float(handle.mean()) > bottom
        ):
            pivot = float(
                window["high"].iloc[-handle_length:].max()
            )

            return {
                "pattern": "Potential cup with handle",
                "pivot": round(pivot, 2),
                "confidence": "Preliminary",
                "details": (
                    "Cup depth {:.1f}%, "
                    "handle depth {:.1f}%, "
                    "approximately {} sessions. "
                    "Requires visual validation."
                ).format(
                    cup_depth * 100,
                    handle_depth * 100,
                    length
                )
            }

    return result

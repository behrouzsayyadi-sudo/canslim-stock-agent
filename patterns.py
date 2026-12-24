import pandas as pd


def detect_patterns(df):
    """
    Preliminary flat-base and cup-with-handle diagnostics.
    Uses daily OHLC data. Not a verified CAN SLIM pattern.
    """

    result = {
        "pattern": "No qualifying pattern",
        "pivot": None,
        "confidence": "Unverified",
        "details": "",
        "metrics": {},
        "checks": []
    }

    if df is None or len(df) < 100:
        result["details"] = "At least 100 daily bars required."
        return result

    prices = (
        df.sort_values("date")
        .dropna(subset=["close", "high", "low"])
        .reset_index(drop=True)
    )

    if len(prices) < 100:
        result["details"] = "Insufficient valid daily bars."
        return result

    close = prices["close"].astype(float)

    # Flat-base proxy: 26 trading sessions.
    base = prices.tail(26)
    high = float(base["high"].max())
    low = float(base["low"].min())
    depth = (high - low) / high if high > 0 else 0

    prior = close.iloc[-76:-26]
    prior_gain = (
        float(prior.iloc[-1] / prior.iloc[0] - 1)
        if len(prior) >= 40 and prior.iloc[0] > 0
        else None
    )

    flat_depth_ok = depth <= 0.15
    flat_prior_ok = (
        prior_gain is not None and prior_gain >= 0.20
    )

    checks = [
        {
            "Pattern": "Flat base",
            "Check": "Base depth at most 15%",
            "Pass": flat_depth_ok,
            "Observed": "{:.1f}%".format(depth * 100)
        },
        {
            "Pattern": "Flat base",
            "Check": "Prior advance at least 20%",
            "Pass": flat_prior_ok,
            "Observed": (
                "{:.1f}%".format(prior_gain * 100)
                if prior_gain is not None else "Unavailable"
            )
        }
    ]

    result["metrics"]["Flat base duration"] = "26 sessions"
    result["metrics"]["Flat base depth"] = (
        "{:.1f}%".format(depth * 100)
    )
    result["metrics"]["Prior advance"] = (
        "{:.1f}%".format(prior_gain * 100)
        if prior_gain is not None else "Unavailable"
    )

    if flat_depth_ok and flat_prior_ok:
        result.update({
            "pattern": "Potential flat base",
            "pivot": round(
                float(base.iloc[:-1]["high"].max()), 2
            ),
            "confidence": "Preliminary",
            "details": (
                "Flat-base proxy passed its numerical "
                "checks. Verify the prior uptrend, "
                "base structure and breakout manually."
            ),
            "checks": checks
        })
        return result

    # Cup-with-handle proxy: evaluate several durations.
    best = None

    for length in (65, 90, 120, 150):
        if len(prices) < length + 20:
            continue

        window = prices.tail(length)
        c = window["close"].astype(float).reset_index(drop=True)

        handle_len = 10
        cup = c.iloc[:-handle_len]
        handle = c.iloc[-handle_len:]

        midpoint = len(cup) // 2
        left_high = float(cup.iloc[:midpoint].max())
        right_high = float(cup.iloc[midpoint:].max())
        bottom = float(cup.min())

        if left_high <= 0:
            continue

        cup_depth = (left_high - bottom) / left_high
        rim_diff = abs(right_high - left_high) / left_high

        handle_high = float(handle.max())
        handle_low = float(handle.min())
        handle_depth = (
            (handle_high - handle_low) / handle_high
            if handle_high > 0 else 0
        )

        bottom_index = int(cup.idxmin())
        rounded = (
            len(cup) * 0.25 <= bottom_index
            <= len(cup) * 0.75
        )

        tests = [
            ("Cup depth 12% to 35%",
             0.12 <= cup_depth <= 0.35,
             "{:.1f}%".format(cup_depth * 100)),
            ("Rim difference at most 8%",
             rim_diff <= 0.08,
             "{:.1f}%".format(rim_diff * 100)),
            ("Handle depth at most 12%",
             handle_depth <= 0.12,
             "{:.1f}%".format(handle_depth * 100)),
            ("Bottom in middle half",
             rounded,
             "Position {}".format(bottom_index + 1)),
            ("Handle above cup bottom",
             float(handle.mean()) > bottom,
             "Checked")
        ]

        passed = sum(int(test[1]) for test in tests)

        candidate = {
            "length": length,
            "passed": passed,
            "tests": tests,
            "pivot": float(
                window["high"].iloc[-handle_len:].max()
            ),
            "cup_depth": cup_depth,
            "handle_depth": handle_depth
        }

        if best is None or passed > best.get("passed", 0):
            best = candidate

    if best is not None:
        for name, passed, observed in best.get("tests", []):
            checks.append({
                "Pattern": "Cup with handle",
                "Check": name,
                "Pass": passed,
                "Observed": observed
            })

        result["metrics"]["Cup duration"] = (
            "{} sessions".format(best["length"])
        )
        result["metrics"]["Cup depth"] = (
            "{:.1f}%".format(best["cup_depth"] * 100)
        )
        result["metrics"]["Handle depth"] = (
            "{:.1f}%".format(best["handle_depth"] * 100)
        )

        if best["passed"] == len(best["tests"]):
            result.update({
                "pattern": "Potential cup with handle",
                "pivot": round(best["pivot"], 2),
                "confidence": "Preliminary",
                "details": (
                    "All numerical cup-with-handle proxy "
                    "checks passed. Visual validation "
                    "is still required."
                )
            })
        else:
            failed = [
                name for name, passed, _ in best["tests"]
                if not passed
            ]
            result["details"] = (
                "Closest cup-with-handle candidate "
                "failed: " + "; ".join(failed)
            )
    else:
        result["details"] = (
            "No cup-with-handle candidate could "
            "be evaluated."
        )

    result["checks"] = checks
    return result

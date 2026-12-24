import os
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="CAN SLIM Stock Discovery",
    layout="wide"
)

try:
    for name in (
        "ALPACA_API_KEY",
        "ALPACA_SECRET_KEY",
        "SEC_USER_AGENT",
        "ALPACA_FEED","FMP_API_KEY",
        "MAX_FMP_SYMBOLS",
        "MAX_SCAN_SYMBOLS"
    ):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:
    pass

from agent import scan
from individual import analyze_stock
st.title("CAN SLIM | Stock Discovery")

st.caption(
    "Research only. No broker order placement. "
    "Daily price bars with 15-minute dashboard refresh."
)

st.warning(
    "Preliminary CAN SLIM proxy: "
    "N (new catalyst) and I (institutional sponsorship) "
    "are not verified. Scores are not probabilities of success."
)

required = (
    "ALPACA_API_KEY",
    "ALPACA_SECRET_KEY",
    "FMP_API_KEY"
)

missing = [
    name for name in required
    if not os.getenv(name)
    or os.getenv(name) == "replace_me"
]

if missing:
    st.error(
        "Missing credentials: " + ", ".join(missing)
        + ". Configure Streamlit Secrets."
    )
    st.stop()

selection = st.selectbox(
    "Choose stocks to scan",
    ["S&P 500", "NASDAQ-100", "Both"],
    index=0
)

st.caption(
    "Both combines the two constituent lists "
    "and removes duplicate symbols."
)

@st.fragment(run_every="15min")
def live_panel(selection):
    if st.button("Scan now", key="scan_now"):
        st.session_state.pop("last_result", None)

    with st.spinner(
        "Scanning selected stocks. Please wait..."
    ):
        try:
            data = scan(selection=selection)
        except Exception as exc:
            st.error(f"Scan failed: {type(exc).__name__}")

            if isinstance(exc, RuntimeError):
                st.write("Diagnostic:", str(exc))

            status = getattr(exc, "status_code", None)

            if status is None:
                status = getattr(
                    getattr(exc, "response", None),
                    "status_code",
                    None
                )

            st.write(
                "HTTP status:",
                status if status else "Unavailable"
            )
            return

    st.caption(
        f"Last scan: {data['scanned_at_utc']} | "
        f"Feed: {data['feed'].upper()}"
    )

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Index universe",
        data["universe_size"]
    )
    c2.metric(
        "Stocks requested",
        data["requested_symbols"]
    )
    c3.metric(
        "Price data received",
        data["price_data_received"]
    )

    c4, c5, c6 = st.columns(3)

    c4.metric(
        "Technical shortlist",
        data["technical_preselected"]
    )
    c5.metric(
        "Fundamentals checked",
        data["fundamental_checked"]
    )
    c6.metric(
        "Market gate",
        "UPTREND"
        if data["market_uptrend"]
        else "DEFENSIVE"
    )

    if (
        data["requested_symbols"]
        < data["universe_size"]
    ):
        st.info(
            "Partial scan: the application is currently "
            "limited to a subset of the selected index. "
            "Unscanned stocks are not ranked."
        )

    df = pd.DataFrame(data["rows"])

    if df.empty:
        st.info(
            "No qualifying candidates were returned "
            "from the checked subset."
        )
    else:
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        st.download_button(
            "Download signals CSV",
            df.to_csv(index=False),
            "canslim_signals.csv",
            "text/csv"
        )

    if data.get("errors"):
        with st.expander("Provider errors"):
            st.write(data.get("errors"))
    st.caption(
        "Technical and fundamental screening are "
        "preliminary. N and I are unverified. "
        "No automated trading."
    )

live_panel(selection)
st.divider()
st.header("Individual Stock Analyzer")

st.caption(
    "Look up any supported US stock and evaluate "
    "its preliminary CAN SLIM characteristics."
)

ticker = st.text_input(
    "Enter stock ticker",
    value="NVDA",
    max_chars=10
).strip().upper()

if st.button("Analyze Stock", type="primary"):
    try:
        with st.spinner(f"Analyzing {ticker}..."):
            st.session_state["individual_result"] = (
                analyze_stock(ticker)
            )
    except Exception as exc:
        st.session_state.pop("individual_result", None)
        st.error(
            f"Analysis failed: {type(exc).__name__}: {exc}"
        )

data = st.session_state.get("individual_result")

if data:
    r = data["result"]

    st.subheader(f"Stock Analysis: {data['symbol']}")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Last daily close", "${:.2f}".format(r["close"]))
    c2.metric("Proxy score", "{}/100".format(r["score"]))
    c3.metric("52-week high", "${:.2f}".format(data["high52"]))
    c4.metric("52-week low", "${:.2f}".format(data["low52"]))

    st.info(f"Screening status: {r['status']}")

    st.caption(
        f"Latest bar: {r['bar_time_utc']} | "
        f"Market: {r['market_gate']} | "
        "Daily bars, not live quotes."
    )

    if data.get("warning"):
        st.warning(data["warning"])

    st.subheader("Price and Moving Averages")

    st.line_chart(
        data["chart"][["Close", "MA50", "MA200"]]
    )

    st.subheader("Trading Volume")
    st.bar_chart(data["chart"][["Volume"]])

    st.subheader("CAN SLIM Factor Assessment")
    st.dataframe(
        data["factors"],
        use_container_width=True,
        hide_index=True
    )
        st.subheader("Automatic Chart Pattern Detection")

    pattern = data.get("pattern_result", {})

    st.write(
        "**Detected pattern:**",
        pattern.get("pattern", "Unavailable")
    )

    if pattern.get("pivot") is not None:
        st.metric(
            "Preliminary pattern pivot",
            "${:.2f}".format(pattern["pivot"])
        )

    st.write(
        "**Assessment:**",
        pattern.get("confidence", "Unverified")
    )

    st.caption(
        pattern.get("details", "No pattern information.")
    )
    st.subheader("CAN SLIM Buy Zone Indicator")

    pivot = float(r["pivot"])
    price = float(r["close"])
    upper = pivot * 1.05
    volume_ratio = float(r["volume_vs_50d"])

    ma50 = float(r["ma50"])
    ma200 = float(r["ma200"])

    market_ok = r["market_gate"] == "UPTREND"
    trend_ok = price > ma50 > ma200
    volume_ok = volume_ratio >= 1.4
    in_zone = pivot < price <= upper

    earnings_ok = (
        r["eps_q_yoy_pct"] is not None
        and r["eps_q_yoy_pct"] >= 25
        and r["eps_a_yoy_pct"] is not None
        and r["eps_a_yoy_pct"] >= 25
        and r["earnings_freshness"] == "CURRENT"
    )

    fresh = r["bar_age_hours"] <= 96

    if (
        in_zone and volume_ok and trend_ok
        and earnings_ok and market_ok and fresh
    ):
        signal = "POTENTIAL BUY"
        explanation = (
            "The preliminary technical and earnings "
            "conditions are satisfied. Confirm the chart "
            "base and institutional sponsorship first."
        )
    elif price < pivot:
        signal = "WATCH"
        explanation = (
            "Price remains below the calculated breakout "
            "level. Monitor for a breakout with volume."
        )
    else:
        signal = "WAIT"
        explanation = (
            "One or more breakout conditions are missing, "
            "or price is beyond the illustrative buy zone."
        )

    c1, c2, c3 = st.columns(3)

    c1.metric("Breakout pivot", "${:.2f}".format(pivot))
    c2.metric("Buy zone ceiling", "${:.2f}".format(upper))
    c3.metric("Volume vs average", "{:.2f}x".format(volume_ratio))

    if signal == "POTENTIAL BUY":
        st.success("Signal: " + signal)
    elif signal == "WATCH":
        st.info("Signal: " + signal)
    else:
        st.warning("Signal: " + signal)

    st.write(explanation)

    st.write("**Conditions:**")
    st.write("Price in zone:", in_zone)
    st.write("Volume at least 1.4x average:", volume_ok)
    st.write("Trend favorable:", trend_ok)
    st.write("Earnings favorable:", earnings_ok)
    st.write("Market favorable:", market_ok)
    st.write("Daily bar recent:", fresh)

    st.caption(
        "The pivot is the prior 50-session high, "
        "not a verified CAN SLIM base pivot. "
        "The buy zone is illustrative only. "
        "Daily bars are not real-time quotes. "
        "No automated trading."
    )
    st.subheader("Technical and Earnings Details")

    details = {
        "50-day moving average": r["ma50"],
        "200-day moving average": r["ma200"],
        "Breakout pivot": r["pivot"],
        "Volume / 50-day average": r["volume_vs_50d"],
        "6-month performance vs SPY (pp)":
            r["relative_strength_vs_spy_6m_pctpt"],
        "Quarterly EPS growth (%)": r["eps_q_yoy_pct"],
        "Annual EPS growth (%)": r["eps_a_yoy_pct"],
        "Earnings filing date": r["filing_date"],
        "Earnings freshness": r["earnings_freshness"],
        "Illustrative 7.5% risk level":
            r["stop_7_5pct"]
    }

    st.dataframe(
        pd.DataFrame(
            list(details.items()),
            columns=["Metric", "Value"]
        ),
        use_container_width=True,
        hide_index=True
    )

    st.warning(
        "This is a preliminary technical and earnings "
        "proxy score, not a verified seven-factor CAN SLIM "
        "rating. New catalysts and institutional sponsorship "
        "remain unverified. Relative strength is measured "
        "against SPY, not an IBD RS Rating. "
        "No automated trading or investment recommendation."
    )


import os
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="CAN SLIM Stock Discovery",
    layout="wide"
)

# Load Streamlit secrets into environment variables.
try:
    for name in (
        "ALPACA_API_KEY",
        "ALPACA_SECRET_KEY",
        "FMP_API_KEY",
        "SEC_USER_AGENT",
        "ALPACA_FEED",
        "MAX_FMP_SYMBOLS",
        "MAX_SCAN_SYMBOLS"
    ):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:
    pass

from agent import scan
from individual import analyze_stock
from etf import analyze_etf


def explain_etf(metric, value):
    if metric == "Research Score":
        return (
            "Strong technical rating" if value >= 80
            else "Watch-level technical rating" if value >= 60
            else "Below the ETF watch threshold"
        )

    if metric == "Status":
        return "Overall classification from the ETF scoring model."

    if metric == "Trend Classification":
        return {
            "BULLISH": "Price and moving averages support an uptrend.",
            "IMPROVING": "Price has recovered above its 50-day average.",
            "WEAKENING": "Price is below its 50-day average.",
            "BEARISH": "Trend conditions are unfavorable."
        }.get(value, "Trend classification.")

    if metric == "ETF Watch Level ($)":
        return "Highest price reached in the previous 20 trading sessions."

    if metric == "Distance to Watch Level (%)":
        return (
            "Price is below the watch level" if value > 0
            else "Price is at or above the watch level"
        )

    if metric == "Breakout Signal":
        return {
            "WAIT": "No qualifying breakout setup detected.",
            "NEAR WATCH LEVEL": "Price is within 3% below resistance.",
            "ABOVE WATCH LEVEL - UNCONFIRMED":
                "Price crossed resistance without full confirmation.",
            "CONFIRMED TECHNICAL BREAKOUT":
                "Price, volume, and trend conditions are satisfied."
        }.get(value, "Breakout assessment.")
    if metric == "Breakout Confirmed":
        return (
            "Price and volume conditions met."
            if value else "Breakout conditions not met."
        )

    if metric == "Volume Ratio":
        return (
            "Above-average trading volume" if value >= 1.2
            else "Below the model's volume threshold"
        )

    if metric == "Relative Strength vs SPY (pp)":
        return (
            "Outperforming SPY over six months" if value > 0
            else "Underperforming or matching SPY"
        )

    if metric.startswith("Price vs"):
        return (
            "Price is above this moving average" if value > 0
            else "Price is below or at this moving average"
        )

    if metric == "Distance from 52-Week High (%)":
        return "Percentage difference from the 52-week high."

    if metric in ("50-Day Moving Average", "200-Day Moving Average"):
        return "Average closing price over the stated period."

    if metric == "52-Week High":
        return "Highest price during the available 52-week window."

    if metric == "52-Week Low":
        return "Lowest price during the available 52-week window."

    if metric in ("ETF 6-Month Return (%)", "SPY 6-Month Return (%)"):
        return "Price return over approximately six months."

    if metric == "20-Day Support ($)":
        return "Lowest price in the previous 20 trading sessions."

    if metric == "Support-Based Risk Level ($)":
        return "Reference level 1% below recent support, not an automatic stop."

    if metric == "Downside to Risk Level (%)":
        return (
            "Potential percentage decline to the support-based reference."
            if value is not None
            else "Not applicable: risk level is at or above current price."
        )

    if metric == "Upside to 52-Week High (%)":
        return (
            "Potential percentage rise to the previous 52-week high."
            if value is not None
            else "No positive upside to the current 52-week high."
        )

    if metric == "Reward/Risk Ratio":
        return (
            "Illustrative upside divided by downside; higher is more favorable."
            if value is not None
            else "Not available because valid upside or downside is missing."
        )

    if metric == "Risk Warning":
        return "Summary of current technical risk conditions."
    return "Technical research indicator."
def explain_stock(metric, value):
    if metric == "50-day moving average":
        return "Average closing price over the last 50 trading sessions."

    if metric == "200-day moving average":
        return "Long-term trend reference over 200 trading sessions."

    if metric == "Breakout pivot":
        return "Potential breakout price level to monitor."

    if metric == "Volume / 50-day average":
        if value is None:
            return "Volume data unavailable."
        return (
            "Strong volume confirmation" if value >= 1.4
            else "Volume below breakout confirmation threshold"
        )

    if metric == "6-month performance vs SPY (pp)":
        if value is None:
            return "Relative strength data unavailable."
        return (
            "Outperforming SPY over six months" if value > 0
            else "Underperforming or matching SPY"
        )

    if metric == "Quarterly EPS growth (%)":
        if value is None:
            return "Quarterly earnings growth unavailable."
        return (
            "Meets the 25% growth screening threshold"
            if value >= 25
            else "Below the 25% growth screening threshold"
        )

    if metric == "Annual EPS growth (%)":
        if value is None:
            return "Annual earnings growth unavailable."
        return (
            "Meets the 25% annual growth screening threshold"
            if value >= 25
            else "Below the 25% annual growth screening threshold"
        )

    if metric == "Earnings filing date":
        return "Date of the latest available earnings filing."

    if metric == "Earnings freshness":
        return (
            "Recent earnings information" if value == "CURRENT"
            else "Earnings data may be stale or unavailable"
        )

    if metric == "Illustrative 7.5% risk level":
        return (
            "Illustrative price level 7.5% below the model's "
            "reference entry, not an automatic stop order."
        )

    return "Stock research indicator."    
st.title("CAN SLIM | Stock Discovery")

st.caption(
    "Investment research only. Daily price bars, "
    "not live quotes. No automated trading."
)

st.warning(
    "Preliminary CAN SLIM research model. "
    "New catalysts and institutional sponsorship "
    "are not independently verified. "
    "Scores are not probabilities of success."
)

# Select which feature to run.
mode = st.radio(
    "What would you like to do?",
    [
        "Find top CAN SLIM stocks",
        "Analyze an individual stock",
        "Analyze an ETF"
    ],
    index=1,
    horizontal=True
)

# Check only the credentials needed for the selected mode.
required = ["ALPACA_API_KEY", "ALPACA_SECRET_KEY"]

if mode == "Analyze an individual stock":
    required.append("SEC_USER_AGENT")

missing = [
    name for name in required
    if not os.getenv(name)
    or os.getenv(name) == "replace_me"
]

if missing:
    st.error(
        "Missing configuration: " + ", ".join(missing)
        + ". Check Streamlit Secrets."
    )
    st.stop()


# ==========================================
# MODE 1: TOP STOCK DISCOVERY
# ==========================================

if mode == "Find top CAN SLIM stocks":

    st.header("Top Stock Discovery")

    selection = st.selectbox(
        "Choose stocks to scan",
        ["S&P 500", "NASDAQ-100", "Both"],
        index=0
    )

    st.caption(
        "Both combines the two index lists "
        "and removes duplicate symbols. "
        "The scanner may use a limited subset."
    )

    @st.fragment(run_every="15min")
    def live_panel(selection):

        if st.button("Scan now", key="scan_now"):
            st.session_state.pop("last_result", None)

        with st.spinner("Scanning selected stocks..."):
            try:
                data = scan(selection=selection)
            except Exception as exc:
                st.error(
                    "Scan failed: "
                    + type(exc).__name__
                    + ": " + str(exc)
                )
                return

        st.caption(
            "Last scan: {} | Feed: {}".format(
                data["scanned_at_utc"],
                data["feed"].upper()
            )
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
                "Partial scan: only a subset of "
                "the selected index was checked. "
                "Unscanned stocks are not ranked."
            )

        df = pd.DataFrame(data["rows"])
        def explain_ranked_stock(row):
                status = str(row.get("status", ""))
                score = row.get("score", 0)
                close = row.get("close")
                pivot = row.get("pivot")
                volume = row.get("volume_vs_50d", 0)

                reasons = []

                if status == "BREAKOUT CANDIDATE":
                    reasons.append("Potential breakout candidate")
                elif status == "WATCH":
                    reasons.append("Watchlist candidate")
                elif status == "WATCH (MARKET GATE)":
                    reasons.append("Market conditions are defensive")
                else:
                    reasons.append("Does not meet full screening criteria")

                if score >= 80:
                    reasons.append("High technical/fundamental score")
                elif score >= 60:
                    reasons.append("Moderate screening score")
                else:
                    reasons.append("Low screening score")

                if close is not None and pivot is not None:
                    if close > pivot:
                        reasons.append("Price above breakout pivot")
                    else:
                        reasons.append("Price below breakout pivot")

                if volume is not None:
                    if volume >= 1.4:
                        reasons.append("Volume confirmation present")
                    else:
                        reasons.append("Volume below confirmation threshold")

                return "; ".join(reasons)

        if not df.empty:
                df["Interpretation"] = df.apply(
                    explain_ranked_stock,
                    axis=1
                )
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
                st.write(data["errors"])

        st.caption(
            "Preliminary technical and fundamental "
            "screening. N and I remain unverified. "
            "No automated trading."
        )

    live_panel(selection)


# ==========================================
# MODE 2: INDIVIDUAL STOCK ANALYZER
# ==========================================

elif mode == "Analyze an individual stock":

    st.header("Individual Stock Analyzer")

    ticker = st.text_input(
        "Enter stock ticker",
        value="MSFT",
        max_chars=10
    ).strip().upper()

    if st.button("Analyze Stock", type="primary"):

        # Clear the previous result before analyzing.
        st.session_state.pop("individual_result", None)

        try:
            with st.spinner("Analyzing " + ticker + "..."):
                st.session_state["individual_result"] = (
                    analyze_stock(ticker)
                )
        except Exception as exc:
            st.error(
                "Analysis failed: "
                + type(exc).__name__
                + ": " + str(exc)
            )

    data = st.session_state.get("individual_result")

    if data:

        r = data["result"]

        st.subheader(
            "Stock Analysis: " + data["symbol"]
        )

        c1, c2, c3, c4 = st.columns(4)

        c1.metric(
            "Last daily close",
            "${:.2f}".format(r["close"])
        )
        c2.metric(
            "Proxy score",
            "{}/100".format(r["score"])
        )
        c3.metric(
            "52-week high",
            "${:.2f}".format(data["high52"])
        )
        c4.metric(
            "52-week low",
            "${:.2f}".format(data["low52"])
        )

        st.info(
            "Screening status: " + r["status"]
        )

        st.caption(
            "Latest bar: {} | Market: {} | "
            "Daily bars, not live quotes.".format(
                r["bar_time_utc"],
                r["market_gate"]
            )
        )

        if data.get("warning"):
            st.warning(data["warning"])

        # Price and volume charts.
        st.subheader("Price and Moving Averages")

        st.line_chart(
            data["chart"][["Close", "MA50", "MA200"]]
        )

        st.subheader("Trading Volume")

        st.bar_chart(
            data["chart"][["Volume"]]
        )

        # CAN SLIM assessment.
        st.subheader("CAN SLIM Factor Assessment")

        st.dataframe(
            data["factors"],
            use_container_width=True,
            hide_index=True
        )

        # Automatic chart pattern detection.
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
            pattern.get(
                "details",
                "No pattern information."
            )
        )

        # Buy zone indicator.
        st.subheader("Pattern Detection Details")

        metrics = pattern.get("metrics", {})

        if metrics:
            st.dataframe(
                pd.DataFrame(
                    list(metrics.items()),
                    columns=["Metric", "Observed"]
                ),
                use_container_width=True,
                hide_index=True
            )

        checks = pattern.get("checks", [])

        if checks:
            st.dataframe(
                pd.DataFrame(checks),
                use_container_width=True,
                hide_index=True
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
            in_zone
            and volume_ok
            and trend_ok
            and earnings_ok
            and market_ok
            and fresh
        ):
            signal = "POTENTIAL BUY"
            explanation = (
                "Preliminary technical and earnings "
                "conditions are satisfied. Confirm the "
                "chart pattern and institutional "
                "sponsorship before considering an entry."
            )
        elif price < pivot:
            signal = "WATCH"
            explanation = (
                "Price is below the calculated breakout "
                "level. Monitor for a breakout with volume."
            )
        else:
            signal = "WAIT"
            explanation = (
                "One or more breakout conditions are "
                "missing, or price is beyond the "
                "illustrative buy zone."
            )

        b1, b2, b3 = st.columns(3)

        b1.metric(
            "Breakout pivot",
            "${:.2f}".format(pivot)
        )
        b2.metric(
            "Buy zone ceiling",
            "${:.2f}".format(upper)
        )
        b3.metric(
            "Volume vs average",
            "{:.2f}x".format(volume_ratio)
        )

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
            "The buy zone uses the previous 50-session "
            "high, not the newly detected pattern pivot. "
            "Pattern detection is preliminary. "
            "Daily bars are not real-time quotes."
        )

        # Technical and earnings details.
        


        details = {
            "50-day moving average": r["ma50"],
            "200-day moving average": r["ma200"],
            "Breakout pivot": r["pivot"],
            "Volume / 50-day average": r["volume_vs_50d"],
            "6-month performance vs SPY (pp)":
                r["relative_strength_vs_spy_6m_pctpt"],
            "Quarterly EPS growth (%)":
                r["eps_q_yoy_pct"],
            "Annual EPS growth (%)":
                r["eps_a_yoy_pct"],
            "Earnings filing date":
                r["filing_date"],
            "Earnings freshness":
                r["earnings_freshness"],
            "Illustrative 7.5% risk level":
                r["stop_7_5pct"]
        }
        st.subheader("CAN SLIM Analysis Summary")

        summary = []

        if earnings_ok:
            summary.append(
                "Earnings: Quarterly and annual EPS growth "
                "meet the screening thresholds."
            )
        else:
            summary.append(
                "Earnings: Growth or filing freshness "
                "does not meet all screening requirements."
            )

        if trend_ok:
            summary.append(
                "Price trend: The stock is above its "
                "50-day and 200-day moving averages."
            )
        else:
            summary.append(
                "Price trend: The stock does not meet "
                "the required moving-average alignment."
            )

        if volume_ok:
            summary.append(
                "Volume: Trading volume meets the "
                "1.4x average threshold."
            )
        else:
            summary.append(
                "Volume: Trading volume is below "
                "the breakout confirmation threshold."
            )

        if market_ok:
            summary.append(
                "Market: The SPY moving-average proxy "
                "indicates a favorable market trend."
            )
        else:
            summary.append(
                "Market: The SPY moving-average proxy "
                "indicates defensive conditions."
            )

        if pattern.get("pivot") is not None:
            summary.append(
                "Chart pattern: A preliminary "
                + pattern.get("pattern", "pattern")
                + " was detected. Visual confirmation "
                "is still required."
            )
        else:
            summary.append(
                "Chart pattern: No qualifying base "
                "was detected by the current algorithm."
            )

        if price < pivot:
            summary.append(
                "Price: The stock is below its "
                "calculated breakout pivot of "
                "${:.2f}.".format(pivot)
            )
        elif in_zone:
            summary.append(
                "Price: The stock is inside the "
                "illustrative buy zone."
            )
        else:
            summary.append(
                "Price: The stock is above the "
                "illustrative 5% buy zone."
            )

        for item in summary:
            st.write("- " + item)

        st.info(
            "Overall screening signal: " + signal
            + ". This is a research assessment, "
            "not an investment recommendation."
        )
        st.subheader("Technical and Earnings Details")


        interpretation_rows = [
            {
                "Metric": metric,
                "Value": value,
                "Interpretation": explain_stock(metric, value)
            }
            for metric, value in details.items()
        ]

        st.dataframe(
            pd.DataFrame(interpretation_rows),
            use_container_width=True,
            hide_index=True
        )

        st.warning(
            "This is a preliminary technical and "
            "earnings proxy, not a verified seven-factor "
            "CAN SLIM rating. N and I remain unverified. "
            "Relative strength is measured against SPY, "
            "not an IBD RS Rating. "
            "No automated trading or investment recommendation."
        )

# ==========================================
# MODE 3: ETF ANALYZER
# ==========================================

elif mode == "Analyze an ETF":

    st.header("ETF Analyzer")

    ticker = st.text_input(
        "Enter ETF ticker",
        value="QQQ",
        max_chars=10,
        key="etf_ticker"
    ).strip().upper()

    if st.button("Analyze ETF", type="primary"):

        st.session_state.pop("etf_result", None)

        try:
            with st.spinner("Analyzing ETF " + ticker + "..."):
                st.session_state["etf_result"] = (
                    analyze_etf(ticker)
                )

        except Exception as exc:
            st.error(
                "ETF analysis failed: "
                + type(exc).__name__
                + ": " + str(exc)
            )

    data = st.session_state.get("etf_result")

    if data:

        r = data["result"]

        st.subheader(
            r["symbol"] + " | " + r["status"]
        )

        c1, c2, c3 = st.columns(3)

        c1.metric(
            "Last Daily Close",
            "${:.2f}".format(r.get("close", 0))
        )

        c2.metric(
            "ETF Research Score",
            f"{r['score']}/100"
        )

        c3.metric(
            "6-Month Relative Strength vs SPY",
            "{:.2f} pp".format(r["relative_strength_vs_spy_6m_pctpt"]) 
        )

        st.subheader("ETF Price Trend")

        chart = data["chart"]

        st.line_chart(
            chart[["Close", "MA50", "MA200"]]
        )

        st.subheader("ETF Trading Volume")

        st.bar_chart(chart["Volume"])

        st.subheader("ETF Analysis Details")

        details = {
            "50-Day Moving Average": r["ma50"],
            "200-Day Moving Average": r["ma200"],
            "52-Week High": r["high52"],
            "52-Week Low": r["low52"],
            "ETF 6-Month Return (%)": r["return_6m_pct"],
            "SPY 6-Month Return (%)": r["spy_return_6m_pct"],
            "Relative Strength vs SPY (pp)":
                r["relative_strength_vs_spy_6m_pctpt"],
            "Volume Ratio": r["volume_ratio"],
            "Research Score": r["score"],
            "Status": r["status"],
            "Trend Classification": r["trend"],
            "ETF Watch Level ($)": r["watch_level"],
            "Distance to Watch Level (%)": r["distance_to_watch_pct"],
            "Breakout Signal": r["breakout_signal"],
            "Breakout Confirmed": r["breakout_confirmed"],
                        "20-Day Support ($)": r["support20"],
            "Support-Based Risk Level ($)": r["risk_level"],
            "Downside to Risk Level (%)": r["downside_pct"],
            "Upside to 52-Week High (%)": r["upside_pct"],
            "Reward/Risk Ratio": r["reward_risk_ratio"],
            "Risk Warning": r["risk_warning"],
            "Price vs 50-Day MA (%)": r["price_vs_ma50_pct"],
            "Price vs 200-Day MA (%)": r["price_vs_ma200_pct"],
            "Distance from 52-Week High (%)":
                r["distance_from_high_pct"]
        }

        interpretation_rows = [
            {
                "Metric": metric,
                "Value": value,
                "Interpretation": explain_etf(metric, value)
            }
            for metric, value in details.items()
        ]
        display_df = pd.DataFrame(interpretation_rows)
        display_df["Value"] = display_df["Value"].astype(str)
        st.dataframe(
            display_df,
            column_config={
                "Metric": st.column_config.TextColumn(
                    "Metric", width="medium"
                ),
                "Value": st.column_config.TextColumn(
                    "Value", width="small"
                ),
                "Interpretation": st.column_config.TextColumn(
                    "Interpretation", width="large"
                ),
            },
            use_container_width=True,
            hide_index=True
        )
        st.warning(
            "ETF scores measure technical momentum, "
            "relative strength, trend, and volume. "
            "They are not traditional CAN SLIM ratings "
            "or investment recommendations. "
            "Expense ratios, holdings, and fund risks "
            "are not yet included."
        )


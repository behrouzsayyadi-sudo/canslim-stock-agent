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
        "FMP_API_KEY",
        "ALPACA_FEED",
        "MAX_FMP_SYMBOLS",
        "MAX_SCAN_SYMBOLS"
    ):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:
    pass

from agent import scan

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
            st.error(
                f"Scan failed: {type(exc).__name__}"
            )
    if isinstance(exc, RuntimeError):
        st.write("Diagnostic:", str(exc))
            status = getattr(
                exc, "status_code", None
            )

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

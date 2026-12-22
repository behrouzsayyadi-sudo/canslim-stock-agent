try:
    st.session_state.last_result = scan()
except Exception as e:
    st.error(f"Scan failed: {type(e).__name__}")
    st.exception(e)
    return
import pandas as pd
# Root-level Streamlit secrets are exposed as environment variables on Community Cloud.
# Explicit assignment also supports local secrets configurations.
try:
    for name in ('ALPACA_API_KEY','ALPACA_SECRET_KEY','FMP_API_KEY','ALPACA_FEED','MAX_FMP_SYMBOLS'):
        if name in st.secrets:
            os.environ[name] = str(st.secrets[name])
except FileNotFoundError:
    pass
from agent import scan
st.set_page_config(page_title='CAN SLIM Discovery',layout='wide')
st.title('CAN SLIM | S&P 500 Discovery')
st.caption('Research only. No broker order placement. 15-minute refresh while dashboard session remains active.')
st.warning('Preliminary CAN SLIM proxy: N (new catalyst) and I (institutional sponsorship) are not verified. Scores are not probabilities of success.')
missing=[name for name in ('ALPACA_API_KEY','ALPACA_SECRET_KEY','FMP_API_KEY') if not os.getenv(name) or os.getenv(name)=='replace_me']
if missing:
    st.error('API credentials missing: '+', '.join(missing)+'. Configure them in Streamlit app settings > Secrets.')
    st.stop()
@st.fragment(run_every='15min')
def live_panel():
    if st.button('Scan now',key='scan_now'):st.session_state.pop('last_result',None)
    if 'last_result' not in st.session_state:
        with st.spinner('Fetching market bars and financial statements; initial scan may take several minutes...'):
            try:st.session_state.last_result=scan()
            except Exception as e:st.error(f'Scan failed ({type(e).__name__}). Check provider permissions, API quotas, and Streamlit logs.');return
    data=st.session_state.last_result
    st.caption(f"Last scan: {data['scanned_at_utc']} | Feed: {data['feed'].upper()} | Daily price bars")
    c1,c2,c3,c4=st.columns(4)
    c1.metric('Universe',data['universe_size']);c2.metric('Technical shortlist',data['technical_preselected'])
    c3.metric('Fundamentals checked',data['fundamental_checked']);c4.metric('Market gate','UPTREND' if data['market_uptrend'] else 'DEFENSIVE')
    df=pd.DataFrame(data['rows'])
    if df.empty:st.info('No qualifying candidates in the checked subset.')
    else:
        st.dataframe(df,use_container_width=True,hide_index=True)
        st.download_button('Download signals CSV',df.to_csv(index=False),'canslim_signals.csv','text/csv')
    if data['errors']:
        with st.expander(f"Provider errors ({len(data['errors'])})"):st.write(data['errors'])
    st.info(f"Coverage: {data['fundamental_checked']} of {data['technical_preselected']} technical candidates received fundamental checks. Increase MAX_FMP_SYMBOLS within your API limits. Unchecked names are not ranked.")
    # Discard the previous result at the end of the fragment so the next scheduled rerun fetches anew.
    st.session_state.pop('last_result',None)
live_panel()

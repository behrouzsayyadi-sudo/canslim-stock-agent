import os, json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pandas as pd
import requests
from dotenv import load_dotenv
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import DataFeed, Adjustment

load_dotenv()
CACHE = Path('.cache'); CACHE.mkdir(exist_ok=True)
FEED = DataFeed.SIP if os.getenv('ALPACA_FEED','iex').lower() == 'sip' else DataFeed.IEX

def universe():
    # Wikipedia constituent table is a convenience source, not a licensed index feed.
    path=CACHE/'sp500.json'
    if path.exists() and time.time()-path.stat().st_mtime < 86400:
        return json.loads(path.read_text())
    response=requests.get('https://en.wikipedia.org/wiki/List_of_S%26P_500_companies',headers={'User-Agent':'CANSLIMResearch/1.0 (educational app)'},timeout=30)
    response.raise_for_status()
    from io import StringIO
    df=pd.read_html(StringIO(response.text))[0]
    symbols=[str(x).replace('.','-') for x in df['Symbol'].dropna().tolist()]
    path.write_text(json.dumps(symbols))
    return symbols

def market_data(symbols, days=420):
    client = StockHistoricalDataClient(
        os.environ['ALPACA_API_KEY'],
        os.environ['ALPACA_SECRET_KEY']
    )
    end = datetime.now(timezone.utc)
    out = {}

    for i in range(0, min(len(symbols), 5), 1):
        batch = symbols[i:i+1]

        req = StockBarsRequest(
            symbol_or_symbols=batch,
            timeframe=TimeFrame.Day,
            start=end-timedelta(days=days),
            end=end,
            adjustment=Adjustment.SPLIT,
            feed=FEED
        )

        bars = client.get_stock_bars(req)

        for sym in batch:
            values = bars.data.get(sym, [])
            if values:
                out[sym] = pd.DataFrame([
                    {
                        'date': b.timestamp,
                        'close': b.close,
                        'high': b.high,
                        'low': b.low,
                        'volume': b.volume
                    }
                    for b in values
                ]).sort_values('date')

    return out
def fundamentals(symbol):
    path=CACHE/f'fund_{symbol}.json'
    if path.exists() and time.time()-path.stat().st_mtime < 86400:
        return json.loads(path.read_text())
    key=os.environ['FMP_API_KEY']; url='https://financialmodelingprep.com/stable/income-statement'
    result={}
    for period in ('quarter','annual'):
        r=requests.get(url,params={'symbol':symbol,'period':period,'limit':8,'apikey':key},timeout=20)
        r.raise_for_status(); data=r.json()
        if not isinstance(data,list): raise ValueError(f'FMP response for {symbol}: {str(data)[:120]}')
        result[period]=sorted(data,key=lambda x:x.get('date',''),reverse=True)
    path.write_text(json.dumps(result))
    return result

def growth(new,old):
    if new is None or old is None or old <= 0: return None
    return (new/old-1)*100

def eps_growth(rows,lag):
    if len(rows)<=lag:return None
    return growth(rows[0].get('epsDiluted'),rows[lag].get('epsDiluted'))

def evaluate(symbol,df,spy,fin=None):
    if len(df)<200 or len(spy)<200: return None
    p=df.iloc[-1]; close=float(p['close']); previous=df.iloc[:-1]
    pivot=float(previous.tail(50)['high'].max())
    ma50=float(df['close'].tail(50).mean()); ma200=float(df['close'].tail(200).mean())
    volratio=float(p['volume']/max(1,previous.tail(50)['volume'].mean()))
    stock_return=close/float(df.iloc[-126]['close'])-1
    spy_return=float(spy.iloc[-1]['close']/spy.iloc[-126]['close'])-1
    rs=100*(stock_return-spy_return)
    q=eps_growth(fin.get('quarter',[]),4) if fin else None
    a=eps_growth(fin.get('annual',[]),1) if fin else None
    latest_filing=(fin or {}).get('quarter', [{}])[0].get('filingDate') if fin and fin.get('quarter') else None
    freshness=(datetime.now(timezone.utc)-pd.to_datetime(p['date'],utc=True).to_pydatetime()).total_seconds()/3600
    # Last completed daily bar can be old on weekends; avoid claiming a live breakout.
    fresh=freshness<=36
    trend=close>ma50>ma200
    near=pivot*0.95<=close<=pivot*1.05
    breakout=close>pivot and volratio>=1.4
    c=q is not None and q>=25
    aa=a is not None and a>=25
    score=20*int(c)+15*int(aa)+15*int(trend)+15*int(rs>0)+15*int(near)+10*int(volratio>=1.4)+10*int(close>pivot)
    # N catalyst and I institutional sponsorship are not verified in this MVP.
    eligible=c and aa and trend and rs>0 and near and breakout and fresh
    status='BREAKOUT CANDIDATE' if eligible else ('WATCH' if c and aa and trend and near else 'NOT QUALIFIED')
    stop=close*0.925
    return {'symbol':symbol,'score':score,'status':status,'close':round(close,2),'pivot':round(pivot,2),'stop_7_5pct':round(stop,2),'eps_q_yoy_pct':round(q,1) if q is not None else None,'eps_a_yoy_pct':round(a,1) if a is not None else None,'relative_strength_vs_spy_6m_pctpt':round(rs,1),'volume_vs_50d':round(volratio,2),'ma50':round(ma50,2),'ma200':round(ma200,2),'bar_time_utc':str(p['date']),'bar_age_hours':round(freshness,1),'filing_date':latest_filing,'unverified':'N catalyst; I institutional sponsorship','market_gate':'pending'}

def scan(progress=None):
    syms=universe(); allsyms=list(dict.fromkeys(['SPY']+syms))
    bars=market_data(allsyms)
    spy=bars.get('SPY')
    if spy is None or len(spy)<200: raise RuntimeError('SPY market data unavailable: market gate cannot be evaluated')
    spy50=spy['close'].tail(50).mean(); spy200=spy['close'].tail(200).mean()
    market_ok=bool(spy.iloc[-1]['close']>spy50>spy200)
    rows=[]; errors=[]
    # First-stage technical filter saves FMP requests; other stocks remain unranked.
    preliminary=[]
    for sym in syms:
        df=bars.get(sym)
        if df is None or len(df)<200:continue
        p=df.iloc[-1]; pivot=df.iloc[:-1].tail(50)['high'].max()
        if p['close']>df['close'].tail(50).mean()>df['close'].tail(200).mean() and p['close']>=pivot*.95:
            preliminary.append(sym)
    max_fmp=int(os.getenv('MAX_FMP_SYMBOLS','50'))
    for index,sym in enumerate(preliminary[:max_fmp]):
        try:
            row=evaluate(sym,bars[sym],spy,fundamentals(sym))
            if row:
                row['market_gate']='UPTREND' if market_ok else 'DEFENSIVE'
                if not market_ok and row['status']=='BREAKOUT CANDIDATE':row['status']='WATCH (MARKET GATE)'
                rows.append(row)
        except Exception as exc:
            errors.append(f'{sym}: {type(exc).__name__}: {str(exc)[:200]}')
            if progress:progress(index+1,min(len(preliminary),max_fmp))
    rows.sort(key=lambda r:(r['status']=='BREAKOUT CANDIDATE',r['score'],r['relative_strength_vs_spy_6m_pctpt']),reverse=True)
    return {'scanned_at_utc':datetime.now(timezone.utc).isoformat(),'universe_size':len(syms),'technical_preselected':len(preliminary),'fundamental_checked':min(len(preliminary),max_fmp),'market_uptrend':market_ok,'feed':os.getenv('ALPACA_FEED','iex'),'rows':rows,'errors':errors,'limitations':'Daily bars, not 15-minute candles. Scan repeats every 15 minutes while dashboard session active. N and I unverified; incomplete CAN SLIM. No trading.'}

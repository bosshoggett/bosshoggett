# -- IMPORTS
import requests
import pandas as pd
import streamlit as st
import numpy as np
import plotly.graph_objs as go
from datetime import datetime, timedelta, timezone
import sqlite3


# -- FETCH LIVE ETH & GOLD PRICES FROM COINGECKO

# -- AUTO-REFRESH ALL COINS DAILY

def update_all_coin_tables():
    url = "https://api.coingecko.com/api/v3/coins/{id}/market_chart/range"
    conn = sqlite3.connect("price_data.db")
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cur.fetchall() if row[0].endswith("_prices")]

    coin_ids = [t.replace("_prices", "") for t in tables]
    for coin_id in coin_ids:
        try:
            # Find the last date for this coin in the DB
            cur.execute(f"SELECT MAX(date) FROM {coin_id}_prices")
            last_date_str = cur.fetchone()[0]
            if last_date_str is None:
                continue

            last_date = datetime.strptime(last_date_str, "%Y-%m-%d")
            from_timestamp = int((last_date + timedelta(days=1)).replace(tzinfo=timezone.utc).timestamp())
            to_timestamp = int(datetime.now(timezone.utc).timestamp())

            if from_timestamp >= to_timestamp:
                continue  # No new data to fetch

            # Fetch only the missing date range
            params = {
                "vs_currency": "aud",
                "from": from_timestamp,
                "to": to_timestamp,
                "x_cg_demo_api_key": "CG-Cy2DByog3qDcJJao66UVcv7m"
            }
            coin_resp = requests.get(url.format(id=coin_id), params=params).json()
            eth_resp = requests.get(url.format(id="ethereum"), params=params).json()
            gold_resp = requests.get(url.format(id="pax-gold"), params=params).json()

            if "prices" not in coin_resp or "prices" not in eth_resp or "prices" not in gold_resp:
                continue

            coin_prices = coin_resp["prices"]
            eth_prices = eth_resp["prices"]
            gold_prices = gold_resp["prices"]

            data = []
            for (ts1, coin_price), (_, eth_price), (_, gold_price) in zip(coin_prices, eth_prices, gold_prices):
                date = datetime.fromtimestamp(ts1 // 1000).date().isoformat()
                eth_in_gold = coin_price / gold_price if gold_price else None
                data.append((date, coin_price, eth_price, gold_price, eth_in_gold))

            cur.executemany(f"""
                INSERT OR IGNORE INTO {coin_id}_prices
                (date, aud_price, eth_aud, gold_aud, eth_in_gold)
                VALUES (?, ?, ?, ?, ?)
            """, data)

        except Exception as e:
            continue

    conn.commit()
    conn.close()


update_all_coin_tables()


def fetch_360_day_history_and_cache():
    url = "https://api.coingecko.com/api/v3/coins/{id}/market_chart"
    params = {
        "vs_currency": "aud",
        "days": "360",
        "interval": "daily",
        "x_cg_demo_api_key": "CG-Cy2DByog3qDcJJao66UVcv7m"
    }
    try:
        eth_resp = requests.get(url.format(id="ethereum"), params=params).json()
        pax_resp = requests.get(url.format(id="pax-gold"), params=params).json()

        eth_prices = eth_resp["prices"]
        pax_prices = pax_resp["prices"]

        data = []
        for (eth_ts, eth_price), (pax_ts, pax_price) in zip(eth_prices, pax_prices):
            date = datetime.fromtimestamp(eth_ts // 1000, tz=timezone.utc).date()
            eth_in_gold = eth_price / pax_price if pax_price else None
            data.append({
                "Date": date,
                "ETH_AUD": eth_price,
                "Gold_AUD": pax_price,
                "ETH_in_Gold": eth_in_gold
            })
        conn = sqlite3.connect("price_data.db")
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS eth_prices (
                date TEXT PRIMARY KEY,
                eth_aud REAL,
                gold_aud REAL,
                eth_in_gold REAL
            )
        """)
        for row in data:
            cur.execute("""
                INSERT OR IGNORE INTO eth_prices (date, eth_aud, gold_aud, eth_in_gold)
                VALUES (?, ?, ?, ?)
            """, (row["Date"].isoformat(), row["ETH_AUD"], row["Gold_AUD"], row["ETH_in_Gold"]))
        conn.commit()
        conn.close()

        return pd.DataFrame(data)
    except Exception as e:
        st.error(f"\u274c Failed to fetch 360-day history: {e}")
        return pd.DataFrame()


def fetch_live_prices():
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {
        "ids": "ethereum,pax-gold",
        "vs_currencies": "aud",
        "x_cg_demo_api_key": "CG-Cy2DByog3qDcJJao66UVcv7m"
    }
    try:
        response = requests.get(url, params=params)
        data = response.json()
        eth_aud = data["ethereum"]["aud"]
        gold_aud = data["pax-gold"]["aud"]
        eth_in_gold = eth_aud / gold_aud if gold_aud != 0 else None
        return eth_aud, gold_aud, eth_in_gold
    except Exception as e:
        st.error(f"Failed to fetch live data: {e}")
        return None, None, None


# -- CONFIG
WINDOW_OPTIONS = [3, 7, 14, 30, 60, 90, 180, 360]
st.set_page_config(layout="wide", initial_sidebar_state="expanded")
st.markdown("""
    <style>
        header { visibility: hidden; }
        .block-container { padding-top: 1rem; }
    </style>
""", unsafe_allow_html=True)
st.sidebar.markdown('<h4>&#128202; Market Slider<br><small>By Sean Trewartha</small></h4>', unsafe_allow_html=True)

# -- LOAD DATA FROM SQLITE DATABASE
conn = sqlite3.connect("price_data.db")
cur = conn.cursor()
cur.execute("""
    CREATE TABLE IF NOT EXISTS eth_prices (
        date TEXT PRIMARY KEY,
        eth_aud REAL,
        gold_aud REAL,
        eth_in_gold REAL
    )
""")
conn.commit()
fetch_360_day_history_and_cache()
conn.close()

# Load all available coin tables
db_conn = sqlite3.connect("price_data.db")
db_cur = db_conn.cursor()
db_cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
tables = [t[0].replace("_prices", "") for t in db_cur.fetchall() if t[0].endswith("_prices")]
alphas = sorted([t for t in tables if not t[0].isdigit()], key=lambda x: x.lower())
numerics = sorted([t for t in tables if t[0].isdigit()])
coin_list = alphas + numerics
db_conn.close()

# Select coin and load data first
selected_coin = st.sidebar.selectbox("Choose coin to view", coin_list)

# -- LOAD COIN DATA BASED ON SELECTION
conn = sqlite3.connect("price_data.db")
table_name = f"{selected_coin}_prices"
df = pd.read_sql_query(f"SELECT * FROM {table_name} WHERE date IS NOT NULL ORDER BY date", conn)
df = df.drop_duplicates(subset='date', keep='last')
conn.close()

# -- CLEANUP
if df.empty:
    st.error("No data available. Please check the database.")
    st.stop()

# -- DISPLAY LIVE PRICING FROM DB (right after coin selection)
# THIS IS THE CHANGED SECTION
if 'aud_price' in df.columns and 'gold_aud' in df.columns:
    coin_in_gold = df['aud_price'].iloc[-1] / df['gold_aud'].iloc[-1] if df['gold_aud'].iloc[-1] else None
    st.sidebar.markdown(f"📱 **Live {selected_coin.upper()} in Gold:** {coin_in_gold:.4f} oz")
    st.sidebar.markdown(f"💰 **{selected_coin.upper()}:** ${df['aud_price'].iloc[-1]:.2f} AUD")
    st.sidebar.markdown(f"🪙 **Gold:** ${df['gold_aud'].iloc[-1]:.2f} AUD")

# -- SIDEBAR CONTROLS
st.sidebar.header("🛠 Controls")

eth_aud, gold_aud, eth_in_gold = fetch_live_prices()

new_coin = st.sidebar.text_input("Add new coin (e.g. bitcoin, solana, 1inch)")
if st.sidebar.button("Get new coin") and new_coin:
    try:
        url = "https://api.coingecko.com/api/v3/coins/{id}/market_chart"
        params = {
            "vs_currency": "aud",
            "days": "360",
            "interval": "daily",
            "x_cg_demo_api_key": "CG-Cy2DByog3qDcJJao66UVcv7m"
        }
        coin_resp = requests.get(url.format(id=new_coin), params=params).json()
        eth_resp = requests.get(url.format(id="ethereum"), params=params).json()
        gold_resp = requests.get(url.format(id="pax-gold"), params=params).json()

        if "prices" not in coin_resp or "prices" not in eth_resp or "prices" not in gold_resp:
            st.sidebar.error("\u274c Coin or base price fetch failed.")
        else:
            coin_prices = coin_resp["prices"]
            eth_prices = eth_resp["prices"]
            gold_prices = gold_resp["prices"]
            data = []
            for (ts1, coin_price), (_, eth_price), (_, gold_price) in zip(coin_prices, eth_prices, gold_prices):
                date = datetime.fromtimestamp(ts1 // 1000).date().isoformat()
                eth_in_gold = coin_price / gold_price if gold_price else None
                data.append((date, coin_price, eth_price, gold_price, eth_in_gold))
            conn = sqlite3.connect("price_data.db")
            cur = conn.cursor()
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS {new_coin}_prices (
                    date TEXT PRIMARY KEY,
                    aud_price REAL,
                    eth_aud REAL,
                    gold_aud REAL,
                    eth_in_gold REAL
                )
            """)
            cur.executemany(f"""
                INSERT OR IGNORE INTO {new_coin}_prices
                (date, aud_price, eth_aud, gold_aud, eth_in_gold)
                VALUES (?, ?, ?, ?, ?)
            """, data)
            conn.commit()
            conn.close()
            st.sidebar.success(f"\u2705 {new_coin} added and normalized by gold.")
            st.rerun()
    except Exception as e:
        st.sidebar.error(f"\u274c Error: {e}")

window_size = st.sidebar.selectbox("Select Time Window (days)", WINDOW_OPTIONS, index=4)

# -- FORMAT DATES AND INDICATORS
df['Date'] = pd.to_datetime(df['date'], format='%Y-%m-%d', errors='coerce')
df['ETH_AUD'] = df['eth_aud'] if 'eth_aud' in df.columns else np.nan
df['Gold_AUD'] = df['gold_aud'] if 'gold_aud' in df.columns else np.nan
df['ETH_in_Gold'] = df['eth_in_gold']

rsi_period = 14
delta = df['ETH_in_Gold'].diff()
gain = delta.where(delta > 0, 0.0)
loss = -delta.where(delta < 0, 0.0)
avg_gain = gain.rolling(window=rsi_period).mean()
avg_loss = loss.rolling(window=rsi_period).mean()
rs = avg_gain / avg_loss
df['RSI'] = 100 - (100 / (1 + rs))
df['RSI_SMA'] = df['RSI'].rolling(window=14).mean()
df['SMA_30'] = df['ETH_in_Gold'].rolling(window=30).mean()
df['BB_upper'] = df['SMA_30'] + 2 * df['ETH_in_Gold'].rolling(window=30).std()
df['BB_lower'] = df['SMA_30'] - 2 * df['ETH_in_Gold'].rolling(window=30).std()
ema_fast = df['ETH_in_Gold'].ewm(span=12, adjust=False).mean()
ema_slow = df['ETH_in_Gold'].ewm(span=26, adjust=False).mean()
df['MACD'] = ema_fast - ema_slow
df['Signal'] = df['MACD'].ewm(span=9, adjust=False).mean()
df['Hist'] = df['MACD'] - df['Signal']
df[['MACD', 'Signal', 'Hist']] = df[['MACD', 'Signal', 'Hist']].bfill()
df[['SMA_30', 'BB_upper', 'BB_lower']] = df[['SMA_30', 'BB_upper', 'BB_lower']].bfill()

# -- BOLLINGER BAND SQUEEZE CALCULATION
# Calculate band width as percentage of price
df['BB_width'] = ((df['BB_upper'] - df['BB_lower']) / df['SMA_30']) * 100

# Calculate rolling statistics for historical context
bb_width_window = 60  # Look at 60-day historical context
df['BB_width_MA'] = df['BB_width'].rolling(window=bb_width_window).mean()
df['BB_width_std'] = df['BB_width'].rolling(window=bb_width_window).std()

# Historical envelope - rolling max/min over longer period
envelope_window = 180  # 6-month envelope
df['BB_width_max_envelope'] = df['BB_width'].rolling(window=envelope_window).max()
df['BB_width_min_envelope'] = df['BB_width'].rolling(window=envelope_window).min()

# Squeeze conditions
# Tight squeeze: band width is in bottom 20% of historical range
# Normal squeeze: band width is below average
squeeze_threshold_tight = 0.2  # Bottom 20%
squeeze_threshold_normal = 1.0  # Below average

df['BB_width_percentile'] = df['BB_width'].rolling(window=envelope_window).rank(pct=True)
df['Squeeze_Tight'] = df['BB_width_percentile'] <= squeeze_threshold_tight
df['Squeeze_Normal'] = df['BB_width'] < df['BB_width_MA']

# Expansion detection - when bands start widening after squeeze
df['BB_width_change'] = df['BB_width'].diff()
df['Expansion'] = (df['BB_width_change'] > 0) & (df['Squeeze_Normal'].shift(1) == True)

# Fill NaN values
df[['BB_width', 'BB_width_MA', 'BB_width_std', 'BB_width_max_envelope', 'BB_width_min_envelope']] = \
    df[['BB_width', 'BB_width_MA', 'BB_width_std', 'BB_width_max_envelope', 'BB_width_min_envelope']].bfill()

# -- DYNAMIC WINDOW
end_date = df['Date'].max()
start_date = end_date - timedelta(days=window_size - 1)

# -- SCROLL SLIDER BACKWARD
min_date = df['Date'].min().date()
latest_start = (df['Date'].max() - timedelta(days=window_size - 1)).date()
start_date_slider = st.sidebar.slider(
    "Scroll window start date",
    min_value=min_date,
    max_value=latest_start,
    value=latest_start,
    format="YYYY-MM-DD"
)
end_date_slider = start_date_slider + timedelta(days=window_size - 1)
subset = df[(df['Date'] >= pd.to_datetime(start_date_slider)) & (df['Date'] <= pd.to_datetime(end_date_slider))].copy()

# -- SQUEEZE ALERT SECTION
st.sidebar.markdown("---")
st.sidebar.header("🎯 Bollinger Band Squeeze Alert")

# Current squeeze status
current_bb_width = subset['BB_width'].iloc[-1] if not subset.empty else 0
current_percentile = subset['BB_width_percentile'].iloc[-1] if not subset.empty else 0
is_tight_squeeze = subset['Squeeze_Tight'].iloc[-1] if not subset.empty else False
is_normal_squeeze = subset['Squeeze_Normal'].iloc[-1] if not subset.empty else False
is_expansion = subset['Expansion'].iloc[-1] if not subset.empty else False

if is_tight_squeeze:
    st.sidebar.markdown("🔥 **TIGHT SQUEEZE DETECTED!**")
    st.sidebar.markdown(f"Band width in bottom {current_percentile:.1%} of historical range")
elif is_normal_squeeze:
    st.sidebar.markdown("⚠️ **Normal Squeeze Active**")
    st.sidebar.markdown("Band width below historical average")
elif is_expansion:
    st.sidebar.markdown("📈 **EXPANSION STARTING!**")
    st.sidebar.markdown("Bands beginning to widen after squeeze")
else:
    st.sidebar.markdown("✅ **Normal Volatility**")

st.sidebar.markdown(f"Current BB Width: {current_bb_width:.2f}%")

# Historical context
if not subset.empty:
    avg_width = subset['BB_width_MA'].iloc[-1]
    max_width = subset['BB_width_max_envelope'].iloc[-1]
    min_width = subset['BB_width_min_envelope'].iloc[-1]
    st.sidebar.markdown(f"Average: {avg_width:.2f}%")
    st.sidebar.markdown(f"Range: {min_width:.2f}% - {max_width:.2f}%")

# -- PLOTTING (ALWAYS ACTIVE)
fig1 = go.Figure()

# Main price line
fig1.add_trace(go.Scatter(
    x=subset['Date'], 
    y=subset['ETH_in_Gold'], 
    name=f'{selected_coin.upper()} in Gold', 
    line=dict(color='black', width=2)
))

# Bollinger Bands
fig1.add_trace(go.Scatter(
    x=subset['Date'], 
    y=subset['BB_upper'], 
    name='BB Upper',
    line=dict(color='blue', width=1, dash='dash'),
    showlegend=False
))

fig1.add_trace(go.Scatter(
    x=subset['Date'], 
    y=subset['BB_lower'], 
    name='BB Lower',
    line=dict(color='blue', width=1, dash='dash'),
    fill='tonexty',
    fillcolor='rgba(0,100,255,0.1)',
    showlegend=True
))

fig1.add_trace(go.Scatter(
    x=subset['Date'], 
    y=subset['SMA_30'], 
    name='30-day SMA', 
    line=dict(color='gold', width=1)
))

# Squeeze indicators
squeeze_dates = subset[subset['Squeeze_Tight'] == True]['Date']
squeeze_prices = subset[subset['Squeeze_Tight'] == True]['ETH_in_Gold']
if not squeeze_dates.empty:
    fig1.add_trace(go.Scatter(
        x=squeeze_dates,
        y=squeeze_prices,
        mode='markers',
        name='Tight Squeeze',
        marker=dict(color='red', size=8, symbol='diamond')
    ))

expansion_dates = subset[subset['Expansion'] == True]['Date']
expansion_prices = subset[subset['Expansion'] == True]['ETH_in_Gold']
if not expansion_dates.empty:
    fig1.add_trace(go.Scatter(
        x=expansion_dates,
        y=expansion_prices,
        mode='markers',
        name='Expansion Start',
        marker=dict(color='green', size=8, symbol='triangle-up')
    ))

fig1.update_layout(
    title=f'{selected_coin.upper()} in Gold - Bollinger Band Squeeze Analysis',
    xaxis_title='Date',
    yaxis_title='Price in Gold (oz)',
    height=500,
    showlegend=True
)

# -- BOLLINGER BAND WIDTH CHART
fig2 = go.Figure()

# Current band width
fig2.add_trace(go.Scatter(
    x=subset['Date'],
    y=subset['BB_width'],
    name='BB Width',
    line=dict(color='black', width=2)
))

# Historical average
fig2.add_trace(go.Scatter(
    x=subset['Date'],
    y=subset['BB_width_MA'],
    name='60-day Average',
    line=dict(color='blue', width=1)
))

# Historical envelope
fig2.add_trace(go.Scatter(
    x=subset['Date'],
    y=subset['BB_width_max_envelope'],
    name='Historical Max',
    line=dict(color='red', width=1, dash='dot'),
    showlegend=False
))

fig2.add_trace(go.Scatter(
    x=subset['Date'],
    y=subset['BB_width_min_envelope'],
    name='Historical Range',
    line=dict(color='red', width=1, dash='dot'),
    fill='tonexty',
    fillcolor='rgba(255,0,0,0.1)'
))

# Squeeze threshold line
squeeze_line_dates = subset['Date']
squeeze_line_values = subset['BB_width_MA'] * 0.8  # 20% below average as squeeze threshold
fig2.add_trace(go.Scatter(
    x=squeeze_line_dates,
    y=squeeze_line_values,
    name='Squeeze Threshold',
    line=dict(color='orange', width=1, dash='dash')
))

fig2.update_layout(
    title='Bollinger Band Width - Squeeze Detection',
    xaxis_title='Date',
    yaxis_title='Band Width (%)',
    height=300,
    showlegend=True
)

# -- DISPLAY CHARTS
st.plotly_chart(fig1, use_container_width=True)
st.plotly_chart(fig2, use_container_width=True)

# -- ADDITIONAL INDICATORS (RSI, MACD)
col1, col2 = st.columns(2)

with col1:
    fig3 = go.Figure()
    fig3.add_trace(go.Scatter(x=subset['Date'], y=subset['RSI'], name='RSI', line=dict(color='purple')))
    fig3.add_hline(y=70, line_dash="dash", line_color="red", annotation_text="Overbought")
    fig3.add_hline(y=30, line_dash="dash", line_color="green", annotation_text="Oversold")
    fig3.update_layout(title='RSI', height=300, yaxis_range=[0, 100])
    st.plotly_chart(fig3, use_container_width=True)

with col2:
    fig4 = go.Figure()
    fig4.add_trace(go.Scatter(x=subset['Date'], y=subset['MACD'], name='MACD', line=dict(color='blue')))
    fig4.add_trace(go.Scatter(x=subset['Date'], y=subset['Signal'], name='Signal', line=dict(color='red')))
    fig4.add_trace(go.Bar(x=subset['Date'], y=subset['Hist'], name='Histogram', marker_color='gray'))
    fig4.update_layout(title='MACD', height=300)
    st.plotly_chart(fig4, use_container_width=True)
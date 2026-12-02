import re
import datetime as dt
from urllib.parse import urlencode, quote

import requests
import streamlit as st

API = "https://api.upstox.com"
SENSEX = "BSE_INDEX|SENSEX"
VIX = "NSE_INDEX|India VIX"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
LABEL = {1: "Bullish", 0: "Neutral", -1: "Bearish"}

st.set_page_config(page_title="Sensex mood board", page_icon="📈", layout="centered")


def secret(name, default=""):
    try:
        return str(st.secrets[name])
    except Exception:
        return default


KEY = secret("UPSTOX_API_KEY")
SECRET = secret("UPSTOX_API_SECRET")
REDIRECT = secret("REDIRECT_URI", "https://127.0.0.1")


# ---------- login ----------
def login_url():
    q = {"client_id": KEY, "redirect_uri": REDIRECT, "response_type": "code"}
    return f"{API}/v2/login/authorization/dialog?{urlencode(q)}"


def exchange(code):
    r = requests.post(
        f"{API}/v2/login/authorization/token",
        headers={"accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        data={"code": code, "client_id": KEY, "client_secret": SECRET,
              "redirect_uri": REDIRECT, "grant_type": "authorization_code"},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["access_token"]


st.title("Sensex mood board")

if "token" not in st.session_state:
    st.session_state.token = None

code = st.query_params.get("code")
if code and not st.session_state.token:
    try:
        st.session_state.token = exchange(code)
    except Exception as e:
        st.error(f"Login failed: {e}")
    st.query_params.clear()

if not st.session_state.token:
    if not KEY or not SECRET:
        st.error("Add UPSTOX_API_KEY and UPSTOX_API_SECRET in this app's Secrets settings.")
        st.stop()
    st.write("Log in with Upstox to load live data. You need to do this once each day.")
    st.link_button("Log in to Upstox", login_url())
    pasted = st.text_input("If you end up on an error page after logging in, paste its full web address here")
    if pasted:
        m = re.search(r"code=([^&\s]+)", pasted)
        if not m:
            st.error("That address has no login code in it. Copy the whole address from the top of the page.")
        else:
            try:
                st.session_state.token = exchange(m.group(1))
                st.rerun()
            except Exception as e:
                st.error(f"Login failed: {e}. Each code works once, so log in again to get a new one.")
    st.stop()

TOKEN = st.session_state.token


# ---------- data ----------
@st.cache_data(ttl=20, show_spinner=False)
def api_get(path, token, params=None):
    r = requests.get(
        API + path,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
        params=params, timeout=15,
    )
    r.raise_for_status()
    return r.json().get("data")


def candles(key, interval):
    data = api_get(f"/v3/historical-candle/intraday/{quote(key, safe='')}/minutes/{interval}", TOKEN)
    return (data or {}).get("candles", [])[::-1]  # oldest first


def ema(vals, n):
    k = 2 / (n + 1)
    e = vals[0]
    for v in vals[1:]:
        e = v * k + e * (1 - k)
    return e


def rsi(closes, n=14):
    if len(closes) < n + 1:
        return None
    gains, losses = [], []
    for a, b in zip(closes, closes[1:]):
        d = b - a
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for g, l in zip(gains[n:], losses[n:]):
        ag, al = (ag * (n - 1) + g) / n, (al * (n - 1) + l) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def expiries():
    data = api_get("/v2/option/contract", TOKEN, {"instrument_key": SENSEX}) or []
    out = set()
    for c in data:
        e = c.get("expiry")
        if isinstance(e, (int, float)):
            e = dt.datetime.fromtimestamp(e / 1000, IST).strftime("%Y-%m-%d")
        if e:
            out.add(str(e)[:10])
    today = dt.datetime.now(IST).date().isoformat()
    return sorted(x for x in out if x >= today)


def oi_of(row, side):
    return ((row.get(side) or {}).get("market_data") or {}).get("oi") or 0


# ---------- sidebar ----------
with st.sidebar:
    interval = st.selectbox("Candle size (minutes)", [1, 3, 5, 15], index=1)
    try:
        exp_list = expiries()
    except Exception:
        exp_list = []
    expiry = st.selectbox("Expiry", exp_list) if exp_list else st.text_input("Expiry (YYYY-MM-DD)")
    if st.button("Refresh now"):
        st.cache_data.clear()
        st.rerun()
    if st.button("Log out"):
        st.session_state.token = None
        st.rerun()

# ---------- auto signals ----------
auto = {}  # id -> (label, value or None, text)

try:
    cs = candles(SENSEX, interval)
    closes = [c[4] for c in cs]
    if len(closes) >= 50:
        e20, e50 = ema(closes, 20), ema(closes, 50)
        v = 1 if e20 > e50 * 1.0002 else -1 if e20 < e50 * 0.9998 else 0
        auto["ema"] = ("EMA 20 vs EMA 50", v, f"EMA20 {e20:,.0f}, EMA50 {e50:,.0f}")
    else:
        auto["ema"] = ("EMA 20 vs EMA 50", None, f"Needs 50 candles, have {len(closes)}")
    r = rsi(closes)
    if r is None:
        auto["rsi"] = ("RSI (14)", None, "Not enough candles yet")
    else:
        auto["rsi"] = ("RSI (14)", 1 if r > 55 else -1 if r < 45 else 0, f"RSI {r:.1f}")
except Exception as e:
    auto["ema"] = ("EMA 20 vs EMA 50", None, f"Could not load: {e}")
    auto["rsi"] = ("RSI (14)", None, "Could not load")

try:
    vc = candles(VIX, interval)
    first, last = vc[0][1], vc[-1][4]
    ch = (last - first) / first * 100
    auto["vix"] = ("India VIX", -1 if ch > 1 else 1 if ch < -1 else 0, f"VIX {last:.2f}, {ch:+.1f}% since open")
except Exception as e:
    auto["vix"] = ("India VIX", None, f"Could not load: {e}")

spot = None
try:
    chain = api_get("/v2/option/chain", TOKEN, {"instrument_key": SENSEX, "expiry_date": expiry}) or []
    spot = chain[0]["underlying_spot_price"]
    tot_c = sum(oi_of(x, "call_options") for x in chain)
    tot_p = sum(oi_of(x, "put_options") for x in chain)
    pcr = tot_p / tot_c if tot_c else 0
    auto["pcr"] = ("Put-call ratio", 1 if pcr > 1.2 else -1 if pcr < 0.8 else 0, f"PCR {pcr:.2f}")
    below = [x for x in chain if x["strike_price"] <= spot] or chain
    above = [x for x in chain if x["strike_price"] >= spot] or chain
    pw = max(below, key=lambda x: oi_of(x, "put_options"))["strike_price"]
    cw = max(above, key=lambda x: oi_of(x, "call_options"))["strike_price"]
    dp, dc = max(spot - pw, 1), max(cw - spot, 1)
    v = -1 if dc < dp * 0.5 else 1 if dp < dc * 0.5 else 0
    auto["oi"] = ("Option chain open interest", v,
                  f"Spot {spot:,.0f}. Biggest put OI (support) {pw:,.0f}, biggest call OI (resistance) {cw:,.0f}")
except Exception as e:
    auto["pcr"] = ("Put-call ratio", None, f"Could not load: {e}")
    auto["oi"] = ("Option chain open interest", None, "Could not load")

# ---------- display ----------
meter = st.container()

st.subheader("Live signals")
total, count = 0, 0
for k in ["vix", "ema", "rsi", "pcr", "oi"]:
    label, v, text = auto[k]
    if v is None:
        st.markdown(f"**{label}**: not available. {text}")
    else:
        total += v
        count += 1
        st.markdown(f"**{label}**: {LABEL[v]}. {text}")

st.subheader("Your reading")
st.caption("Upstox does not give these, so set them yourself.")
manual = [
    ("vwap", "Price vs VWAP (index has no volume, so check futures or your chart)"),
    ("fii", "FII cash flow"),
    ("gift", "GIFT Nifty"),
    ("glob", "US and Asian markets"),
    ("macro", "Crude oil and USD/INR"),
    ("news", "News tone"),
]
for k, label in manual:
    pick = st.radio(label, ["Bearish", "Neutral", "Bullish"], index=1, horizontal=True, key=k)
    total += {"Bearish": -1, "Neutral": 0, "Bullish": 1}[pick]
    count += 1

if total >= 6:
    verdict, msg = "Strongly bullish", "Most signals agree on the upside. Wait for your entry level and set a stop first."
elif total >= 3:
    verdict, msg = "Leaning bullish", "More signals point up than down, but it is not unanimous. Size down."
elif total <= -6:
    verdict, msg = "Strongly bearish", "Most signals agree on the downside. Wait for your entry level and set a stop first."
elif total <= -3:
    verdict, msg = "Leaning bearish", "More signals point down than up, but it is not unanimous. Size down."
else:
    verdict, msg = "No clear edge", "Signals are mixed. Staying out, or trading very small, is a valid choice."

with meter:
    st.header(verdict)
    st.progress(min(max((total + 11) / 22, 0.0), 1.0))
    st.write(f"Score {total:+d} from {count} signals. {msg}")
    st.caption(f"Updated {dt.datetime.now(IST):%H:%M:%S} IST")

st.subheader("Position size")
c1, c2 = st.columns(2)
cap = c1.number_input("Capital (₹)", min_value=0.0, step=10000.0)
risk = c2.number_input("Risk per trade (%)", min_value=0.0, value=1.0, step=0.5)
entry = c1.number_input("Entry premium (₹)", min_value=0.0, step=1.0)
stop = c2.number_input("Stop-loss premium (₹)", min_value=0.0, step=1.0)
lot = c1.number_input("Lot size (check with your broker)", min_value=1, value=20, step=1)
if cap > 0 and risk > 0 and entry > 0:
    if stop >= entry:
        st.warning("For a bought option, the stop-loss premium must be below your entry premium.")
    else:
        budget, per_lot = cap * risk / 100, (entry - stop) * lot
        lots = int(budget // per_lot)
        if lots >= 1:
            st.success(f"Loss budget ₹{budget:,.0f}. Loss per lot at your stop ₹{per_lot:,.0f}. You can take {lots} lot(s).")
        else:
            st.error("Even one lot risks more than your budget. Tighten the stop or skip this trade.")

st.caption("This is a checklist for organising your own reading of the market, not a prediction or trading advice. "
           "Options are leveraged and most traders lose money. Practise on paper first.")

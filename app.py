import gzip, html, json, os, re, time
import datetime as dt
import xml.etree.ElementTree as ET
from urllib.parse import urlencode, quote

import altair as alt
import pandas as pd
import requests
import streamlit as st

API = "https://api.upstox.com"
SENSEX = "BSE_INDEX|SENSEX"
VIX = "NSE_INDEX|India VIX"
INSTR = "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
LABEL = {1: "Bullish", 0: "Neutral", -1: "Bearish"}

st.set_page_config(page_title="Sensex mood board", page_icon="📈", layout="centered")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700;800&family=Inter:wght@500;700;800&display=swap');
:root{--bg:#0D1117;--panel:#151B24;--line:#252E3B;--text:#E8EDF3;--mut:#8A96A6;--up:#7ED6A8;--dn:#F29B9B;--mid:#EBCB7A;--acc:#8FB8FF}
.stApp,[data-testid="stHeader"],[data-testid="stSidebar"]{background:var(--bg)!important}
.stApp,.stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp label,.stApp li,[data-testid="stMarkdownContainer"],[data-testid="stWidgetLabel"] *,[data-testid="stRadio"] label *,[data-testid="stExpander"] summary *{color:var(--text)!important}
.stApp{font-family:Inter,system-ui,sans-serif}
[data-testid="stIconMaterial"],.material-icons,.material-symbols-rounded{font-family:"Material Symbols Rounded","Material Icons"!important}
[data-testid="stCaptionContainer"] *{color:var(--mut)!important}
.block-container{padding-top:1rem;padding-bottom:3rem;max-width:640px}
footer{visibility:hidden}
.brand{font-weight:800;font-size:1.25rem;letter-spacing:.06em;margin:0 0 .6rem}.brand span{color:var(--acc)}
.stApp h3{font-size:.78rem!important;font-weight:800!important;letter-spacing:.14em;text-transform:uppercase;color:var(--mut)!important;border-bottom:1px solid var(--line);padding-bottom:6px!important;margin-top:1rem!important}
input,[data-baseweb="select"]>div{background:var(--panel)!important;color:var(--text)!important;border-color:var(--line)!important}
[data-testid="stNumberInput"] button,.stButton button,[data-testid="stLinkButton"] a{background:var(--panel)!important;color:var(--text)!important;border:1px solid var(--line)!important;font-weight:700}
[data-testid="stExpander"]{border:1px solid var(--line)!important;border-radius:12px;background:var(--panel)}
.hero{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px;margin-bottom:12px}
.tick{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;font-family:'JetBrains Mono',ui-monospace,monospace;font-weight:700}
.tick .sym{font-size:.8rem;letter-spacing:.14em;color:var(--mut)}.tick .px{font-size:1.35rem;font-weight:800}.tick .clk{margin-left:auto;font-size:.72rem;color:var(--mut)}
.vrow{display:flex;justify-content:space-between;align-items:flex-end;margin-top:14px}
.k{font-size:.68rem;font-weight:800;letter-spacing:.14em;color:var(--mut)}
.v{font-size:1.7rem;font-weight:800;text-transform:uppercase;line-height:1.1;letter-spacing:.02em}
.sc{font-family:'JetBrains Mono',monospace;font-size:2.6rem;font-weight:800;line-height:1}.sc small{font-size:.9rem;color:var(--mut);font-weight:700}
.track{position:relative;height:10px;border-radius:5px;margin:18px 0 6px;background:linear-gradient(90deg,#F29B9B,#2B3544 50%,#7ED6A8)}
.pin{position:absolute;top:-7px;width:6px;height:24px;border-radius:3px;background:#fff;transform:translateX(-50%);box-shadow:0 0 10px rgba(255,255,255,.5);transition:left .4s}
.ends{display:flex;justify-content:space-between;font-size:.68rem;font-weight:800;letter-spacing:.12em;color:var(--mut)}
.sub{font-size:.78rem;color:var(--mut);line-height:1.35}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:6px}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:10px 8px;text-align:center}
.tile .n{font-family:'JetBrains Mono',monospace;font-weight:800;font-size:.98rem;margin-top:3px}
@media(max-width:420px){.tiles{grid-template-columns:repeat(2,1fr)}}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:11px 12px;margin-bottom:6px;background:var(--panel);border:1px solid var(--line);border-radius:12px}
.nm{font-weight:700;font-size:.92rem}
.pill{font-size:.68rem;font-weight:800;letter-spacing:.1em;border:1px solid;border-radius:999px;padding:4px 10px;white-space:nowrap}
.row.lv .pr{font-family:'JetBrains Mono',monospace;font-weight:800;font-size:1rem}
.row.spot{border-color:var(--acc);background:rgba(143,184,255,.1)}.row.spot .pr{font-family:'JetBrains Mono',monospace;font-weight:800;font-size:1.05rem;color:var(--acc)}
</style>""", unsafe_allow_html=True)


def secret(name, default=""):
    try:
        return str(st.secrets[name])
    except Exception:
        return os.environ.get(name, default)


KEY, SECRET = secret("UPSTOX_API_KEY"), secret("UPSTOX_API_SECRET")
REDIRECT = secret("REDIRECT_URI", "https://127.0.0.1")
CLAUDE_KEY = secret("ANTHROPIC_API_KEY")


# ---------- login ----------
@st.cache_resource
def token_store():
    return {}


def day_key():
    # Upstox tokens expire around 3:30 am IST, so a "day" starts then
    return (dt.datetime.now(IST) - dt.timedelta(hours=3, minutes=30)).date().isoformat()


def exchange(code):
    r = requests.post(
        f"{API}/v2/login/authorization/token",
        headers={"accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
        data={"code": code, "client_id": KEY, "client_secret": SECRET,
              "redirect_uri": REDIRECT, "grant_type": "authorization_code"}, timeout=15)
    r.raise_for_status()
    tok = r.json()["access_token"]
    token_store().clear()
    token_store()[day_key()] = tok
    return tok


st.markdown('<div class="brand">SENSEX <span>MOOD BOARD</span></div>', unsafe_allow_html=True)
if not st.session_state.get("token"):
    st.session_state.token = token_store().get(day_key())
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
    q = urlencode({"client_id": KEY, "redirect_uri": REDIRECT, "response_type": "code"})
    st.link_button("Log in to Upstox", f"{API}/v2/login/authorization/dialog?{q}")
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
                st.error(f"Login failed: {e}. Each code works once, so log in again.")
    st.stop()
TOKEN = st.session_state.token


# ---------- data ----------
@st.cache_data(ttl=20, show_spinner=False)
def api_get(path, token, params=None):
    r = requests.get(API + path, headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
                     params=params, timeout=15)
    r.raise_for_status()
    return r.json().get("data")


def candles(key, interval):
    d = api_get(f"/v3/historical-candle/intraday/{quote(key, safe='')}/minutes/{interval}", TOKEN)
    return (d or {}).get("candles", [])[::-1]


def ema(v, n):
    k, e = 2 / (n + 1), v[0]
    for x in v[1:]:
        e = x * k + e * (1 - k)
    return e


def rsi(c, n=14):
    if len(c) < n + 1:
        return None
    g = [max(b - a, 0) for a, b in zip(c, c[1:])]
    l = [max(a - b, 0) for a, b in zip(c, c[1:])]
    ag, al = sum(g[:n]) / n, sum(l[:n]) / n
    for x, y in zip(g[n:], l[n:]):
        ag, al = (ag * (n - 1) + x) / n, (al * (n - 1) + y) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def oi_of(row, side, f="oi"):
    return ((row.get(side) or {}).get("market_data") or {}).get(f) or 0


def contracts():
    return api_get("/v2/option/contract", TOKEN, {"instrument_key": SENSEX}) or []


@st.cache_data(ttl=21600, show_spinner=False)
def sensex_future():
    rows = json.loads(gzip.decompress(requests.get(INSTR, timeout=60).content))
    now = time.time() * 1000 - 86400000
    f = [r for r in rows if r.get("instrument_type") == "FUT"
         and (r.get("underlying_symbol") or r.get("name")) == "SENSEX" and (r.get("expiry") or 0) >= now]
    f.sort(key=lambda r: r["expiry"])
    return f[0]["instrument_key"] if f else None


@st.cache_data(ttl=300, show_spinner=False)
def moves(tickers):
    import yfinance as yf
    out = {}
    for t in tickers:
        h = yf.Ticker(t).history(period="5d")["Close"].dropna()
        if len(h) >= 2:
            out[t] = (h.iloc[-1] - h.iloc[-2]) / h.iloc[-2] * 100
    return out


@st.cache_data(ttl=900, show_spinner=False)
def headlines():
    r = requests.get("https://news.google.com/rss/search", timeout=15,
                     params={"q": "Sensex OR Nifty when:1d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    return tuple(i.findtext("title") for i in ET.fromstring(r.content).iter("item"))[:15]


@st.cache_data(ttl=900, show_spinner=False)
def news_tone(heads, key):
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=30,
                      headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": "claude-haiku-5-5", "max_tokens": 10, "messages": [{"role": "user", "content":
                            "Headlines about the Indian stock market today:\n" + "\n".join(heads) +
                            "\n\nOverall tone for Sensex direction. Reply with exactly one word: Bullish, Neutral or Bearish."}]})
    r.raise_for_status()
    t = r.json()["content"][0]["text"].lower()
    return 1 if "bull" in t else -1 if "bear" in t else 0


def hist(key, unit, interval, days):
    to = dt.datetime.now(IST).date()
    d = api_get(f"/v3/historical-candle/{quote(key, safe='')}/{unit}/{interval}/{to}/{to - dt.timedelta(days=days)}", TOKEN)
    return (d or {}).get("candles", [])[::-1]


def merged(a, b):
    m = {c[0]: c for c in a}
    m.update({c[0]: c for c in b})
    return [m[k] for k in sorted(m)]


def swings(cs, w=4):
    out = []
    for i in range(w, len(cs) - w):
        win = cs[i - w:i + w + 1]
        if cs[i][2] == max(c[2] for c in win):
            out.append(cs[i][2])
        if cs[i][3] == min(c[3] for c in win):
            out.append(cs[i][3])
    return out


def cluster(levels, tol):
    groups = []
    for x in sorted(levels):
        if groups and x - groups[-1][-1] <= tol:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [(sum(g) / len(g), len(g)) for g in groups]


def order_blocks(cs):
    if len(cs) < 20:
        return []
    tr = [max(c[2] - c[3], abs(c[2] - p[4]), abs(c[3] - p[4])) for p, c in zip(cs, cs[1:])]
    atr = sum(tr[-14:]) / 14 * 1.2
    out = []
    for i in range(len(cs) - 3):
        c, nx, later = cs[i], cs[i + 1:i + 3], cs[i + 3:]
        if c[4] < c[1] and max(x[2] for x in nx) - c[2] >= atr and not any(x[4] < c[3] for x in later):
            out.append(("Bullish order block", c[3], c[2]))
        if c[4] > c[1] and c[3] - min(x[3] for x in nx) >= atr and not any(x[4] > c[2] for x in later):
            out.append(("Bearish order block", c[3], c[2]))
    return out[-12:]


def profile(cs, bins=40):
    lo, hi = min(c[3] for c in cs), max(c[2] for c in cs)
    step = max((hi - lo) / bins, 1)
    vol = {}
    for c in cs:
        a, b = int((c[3] - lo) // step), int((c[2] - lo) // step)
        for k in range(a, b + 1):
            vol[k] = vol.get(k, 0) + c[5] / (b - a + 1)
    poc = max(vol, key=vol.get)
    total, acc, l, r = sum(vol.values()), vol[poc], poc, poc
    while acc < 0.7 * total:
        up, dn = vol.get(r + 1, 0), vol.get(l - 1, 0)
        if up == 0 and dn == 0:
            break
        if up >= dn:
            r += 1
            acc += up
        else:
            l -= 1
            acc += dn
    bars = [(lo + (k + 0.5) * step, vol[k]) for k in sorted(vol, reverse=True)]
    return {"poc": lo + (poc + 0.5) * step, "vah": lo + (r + 1) * step, "val": lo + l * step}, bars


@st.cache_data(ttl=300, show_spinner=False)
def structure(token, fk):
    o = {"errs": []}
    try:
        cs = merged(hist(SENSEX, "minutes", 15, 10), candles(SENSEX, 15))
        o["swings"] = [(p, n) for p, n in cluster(swings(cs), cs[-1][4] * 0.0015) if n >= 2]
        o["obs"] = order_blocks(cs)
    except Exception as e:
        o["errs"].append(f"Swing levels and order blocks could not load: {e}")
    try:
        today = dt.datetime.now(IST).date().isoformat()
        c = [x for x in hist(SENSEX, "days", 1, 15) if x[0][:10] < today][-1]
        h, l, cc = c[2], c[3], c[4]
        pv = (h + l + cc) / 3
        o["pivots"] = [("Previous day high", h), ("Previous day low", l), ("Previous day close", cc), ("Pivot", pv),
                       ("Pivot R1", 2 * pv - l), ("Pivot S1", 2 * pv - h), ("Pivot R2", pv + h - l), ("Pivot S2", pv - (h - l))]
    except Exception as e:
        o["errs"].append(f"Previous day levels could not load: {e}")
    if fk:
        try:
            o["vp"], o["bars"] = profile(merged(hist(fk, "minutes", 15, 10), candles(fk, 15)))
        except Exception as e:
            o["errs"].append(f"Volume profile could not load: {e}")
    return o


# ---------- sidebar ----------
try:
    cons = contracts()
    today = dt.datetime.now(IST).date().isoformat()
    exps = set()
    for c in cons:
        e = c.get("expiry")
        if isinstance(e, (int, float)):
            e = dt.datetime.fromtimestamp(e / 1000, IST).strftime("%Y-%m-%d")
        if e and str(e)[:10] >= today:
            exps.add(str(e)[:10])
    exp_list = sorted(exps)
    lot_default = int(next((c["lot_size"] for c in cons if c.get("lot_size")), 20))
except Exception:
    exp_list, lot_default = [], 20
with st.sidebar:
    interval = st.selectbox("Candle size (minutes)", [1, 3, 5, 15], index=1)
    expiry = st.selectbox("Expiry", exp_list) if exp_list else st.text_input("Expiry (YYYY-MM-DD)")
    if st.button("Refresh now"):
        st.cache_data.clear()
        st.rerun()
    if st.button("Log out"):
        token_store().clear()
        st.session_state.token = None
        st.rerun()
    st.caption("The board refreshes itself every 30 seconds.")

MANUAL = {"vwap": "Price vs VWAP", "fii": "FII cash flow", "gift": "GIFT Nifty",
          "glob": "US and Asian markets", "macro": "Crude oil and USD/INR", "news": "News tone"}
ORDER = ["vix", "vwap", "ema", "rsi", "pcr", "oi", "oib", "vp", "fii", "gift", "glob", "macro", "news"]


@st.fragment(run_every=30)
def dash():
    auto = {}
    lv = {}

    def put(k, label, v, text):
        auto[k] = (label, v, text)

    # index candles: EMA, RSI
    cl = []
    try:
        cl = [c[4] for c in candles(SENSEX, interval)]
        if len(cl) >= 50:
            a, b = ema(cl, 20), ema(cl, 50)
            put("ema", "EMA 20 vs EMA 50", 1 if a > b * 1.0002 else -1 if a < b * 0.9998 else 0, f"EMA20 {a:,.0f}, EMA50 {b:,.0f}")
        else:
            put("ema", "EMA 20 vs EMA 50", None, f"Needs 50 candles, have {len(cl)}")
        r = rsi(cl)
        put("rsi", "RSI (14)", None if r is None else 1 if r > 55 else -1 if r < 45 else 0, "Not enough candles yet" if r is None else f"RSI {r:.1f}")
    except Exception as e:
        put("ema", "EMA 20 vs EMA 50", None, f"Could not load: {e}")
        put("rsi", "RSI (14)", None, "Could not load")
    # VIX
    try:
        vc = candles(VIX, interval)
        ch = (vc[-1][4] - vc[0][1]) / vc[0][1] * 100
        put("vix", "India VIX", -1 if ch > 1 else 1 if ch < -1 else 0, f"VIX {vc[-1][4]:.2f}, {ch:+.1f}% since open")
    except Exception as e:
        put("vix", "India VIX", None, f"Could not load: {e}")
    # VWAP from futures
    try:
        fc = candles(sensex_future(), interval)
        vol = sum(c[5] for c in fc)
        vw = sum((c[2] + c[3] + c[4]) / 3 * c[5] for c in fc) / vol
        d = (fc[-1][4] - vw) / vw * 100
        put("vwap", "Price vs VWAP (futures)", 1 if d > 0.1 else -1 if d < -0.1 else 0, f"Futures {fc[-1][4]:,.0f}, VWAP {vw:,.0f}")
    except Exception as e:
        put("vwap", "Price vs VWAP", None, f"Could not load: {e}")
    # option chain: PCR, walls, OI build-up, max pain
    try:
        ch_ = api_get("/v2/option/chain", TOKEN, {"instrument_key": SENSEX, "expiry_date": expiry}) or []
        spot = ch_[0]["underlying_spot_price"]
        tc, tp = (sum(oi_of(x, s) for x in ch_) for s in ("call_options", "put_options"))
        pcr = tp / tc if tc else 0
        put("pcr", "Put-call ratio", 1 if pcr > 1.2 else -1 if pcr < 0.8 else 0, f"PCR {pcr:.2f}")
        lo = [x for x in ch_ if x["strike_price"] <= spot] or ch_
        hi = [x for x in ch_ if x["strike_price"] >= spot] or ch_
        pw = max(lo, key=lambda x: oi_of(x, "put_options"))["strike_price"]
        cw = max(hi, key=lambda x: oi_of(x, "call_options"))["strike_price"]
        dp, dc = max(spot - pw, 1), max(cw - spot, 1)
        mp = min((x["strike_price"] for x in ch_), key=lambda k: sum(
            oi_of(x, "call_options") * max(k - x["strike_price"], 0) + oi_of(x, "put_options") * max(x["strike_price"] - k, 0) for x in ch_))
        lv.update(spot=spot, pw=pw, cw=cw, mp=mp)
        lv["oiwalls"] = ([("Call OI wall", x["strike_price"]) for x in sorted(hi, key=lambda x: oi_of(x, "call_options"), reverse=True)[:2]]
                         + [("Put OI wall", x["strike_price"]) for x in sorted(lo, key=lambda x: oi_of(x, "put_options"), reverse=True)[:2]])
        put("oi", "Open interest walls", -1 if dc < dp * 0.5 else 1 if dp < dc * 0.5 else 0,
            f"Spot {spot:,.0f}. Support {pw:,.0f}, resistance {cw:,.0f}, max pain {mp:,.0f}")
        if any(oi_of(x, s, "prev_oi") for x in ch_ for s in ("call_options", "put_options")):
            cc = sum(oi_of(x, "call_options") - oi_of(x, "call_options", "prev_oi") for x in ch_)
            pc = sum(oi_of(x, "put_options") - oi_of(x, "put_options", "prev_oi") for x in ch_)
            v = 1 if pc > 0 and pc > cc * 1.2 else -1 if cc > 0 and cc > pc * 1.2 else 0
            put("oib", "Fresh OI build-up today", v, f"Put OI {pc:+,.0f}, call OI {cc:+,.0f} (put writing is bullish, call writing is bearish)")
        else:
            put("oib", "Fresh OI build-up today", None, "Previous OI not provided")
    except Exception as e:
        for k, l in (("pcr", "Put-call ratio"), ("oi", "Open interest walls"), ("oib", "Fresh OI build-up today")):
            put(k, l, None, f"Could not load: {e}")
    # global, macro
    try:
        m = moves(("ES=F", "^N225", "^HSI"))
        a = sum(m.values()) / len(m)
        put("glob", "US and Asian markets", 1 if a > 0.3 else -1 if a < -0.3 else 0, ", ".join(f"{k} {v:+.1f}%" for k, v in m.items()))
        m = moves(("BZ=F", "INR=X"))
        s = (-1 if m["BZ=F"] > 1 else 1 if m["BZ=F"] < -1 else 0) + (-1 if m["INR=X"] > 0.3 else 1 if m["INR=X"] < -0.3 else 0)
        put("macro", "Crude oil and USD/INR", 1 if s > 0 else -1 if s < 0 else 0, f"Brent {m['BZ=F']:+.1f}%, USD/INR {m['INR=X']:+.1f}% (rupee weaker if up)")
    except Exception as e:
        put("glob", "US and Asian markets", None, f"Could not load: {e}")
        put("macro", "Crude oil and USD/INR", None, "Could not load")
    # news
    if CLAUDE_KEY:
        try:
            put("news", "News tone", news_tone(headlines(), CLAUDE_KEY), "Scored by Claude from today's headlines")
        except Exception as e:
            put("news", "News tone", None, f"Could not load: {e}")
    else:
        put("news", "News tone", None, "Add ANTHROPIC_API_KEY in Secrets to score headlines automatically")

    try:
        S = structure(TOKEN, sensex_future())
    except Exception as e:
        S = {"errs": [f"Levels could not load: {e}"]}
    px = lv.get("spot") or (cl[-1] if cl else None)
    vp = S.get("vp")
    if vp and px:
        v = 1 if px > vp["vah"] else -1 if px < vp["val"] else 0
        where = "above" if v == 1 else "below" if v == -1 else "inside"
        put("vp", "Volume profile", v, f"POC {vp['poc']:,.0f}, value area {vp['val']:,.0f} to {vp['vah']:,.0f}. Price is {where} it")
    else:
        put("vp", "Volume profile", None, "Not loaded")
    meter = st.container()
    tiles = [("SPOT", "spot", "#E8EDF3"), ("SUPPORT", "pw", "#7ED6A8"), ("RESISTANCE", "cw", "#F29B9B"), ("MAX PAIN", "mp", "#EBCB7A")]
    st.markdown('<div class="tiles">' + "".join(
        f'<div class="tile"><div class="k">{n}</div><div class="n" style="color:{c}">{lv[k]:,.0f}</div></div>' if k in lv
        else f'<div class="tile"><div class="k">{n}</div><div class="n">n/a</div></div>' for n, k, c in tiles) + '</div>', unsafe_allow_html=True)

    st.subheader("Key levels")
    if px:
        items = [(p, p, lab) for lab, p in S.get("pivots", [])]
        items += [(p, p, f"Swing level, {n} touches") for p, n in S.get("swings", [])]
        items += [(a, b, lab) for lab, a, b in S.get("obs", [])]
        if vp:
            items += [(vp["poc"], vp["poc"], "Volume POC"), (vp["vah"], vp["vah"], "Value area high"), (vp["val"], vp["val"], "Value area low")]
        items += [(p, p, lab) for lab, p in lv.get("oiwalls", [])]
        md = lambda it: (it[0] + it[1]) / 2
        up = sorted([i for i in items if md(i) > px], key=md)[:6]
        dn = sorted([i for i in items if md(i) <= px], key=md, reverse=True)[:6]

        def lrow(it, color):
            a, b, lab = it
            rng = f"{a:,.0f}" if a == b else f"{a:,.0f} to {b:,.0f}"
            return (f'<div class="row lv" style="border-left:3px solid {color}"><div class="nm">{html.escape(lab)}</div>'
                    f'<div style="text-align:right"><div class="pr" style="color:{color}">{rng}</div><div class="sub">{(md(it) - px) / px * 100:+.2f}%</div></div></div>')
        h_ = "".join(lrow(i, "#F29B9B") for i in reversed(up))
        h_ += f'<div class="row spot"><div class="nm">SPOT</div><div class="pr">{px:,.0f}</div></div>'
        h_ += "".join(lrow(i, "#7ED6A8") for i in dn)
        st.markdown(h_, unsafe_allow_html=True)
    else:
        st.caption("Key levels need the spot price, which has not loaded yet.")
    for e in S.get("errs", []):
        st.caption(e)
    if S.get("bars"):
        with st.expander("Volume profile, last 10 days of Sensex futures"):
            df = pd.DataFrame({"price": [f"{p:,.0f}" for p, _ in S["bars"]], "volume": [v for _, v in S["bars"]]})
            st.altair_chart(alt.Chart(df).mark_bar(color="#8FB8FF").encode(
                x=alt.X("volume:Q", title=None, axis=None), y=alt.Y("price:O", sort=None, title=None, axis=alt.Axis(labelColor="#8A96A6", domain=False, ticks=False))).properties(height=380, background="transparent"),
                use_container_width=True)
            st.caption(f"Point of control {vp['poc']:,.0f}. About 70% of volume traded between {vp['val']:,.0f} and {vp['vah']:,.0f}.")

    def row(label, text, v=None):
        c = {1: "#7ED6A8", 0: "#EBCB7A", -1: "#F29B9B"}.get(v, "#8A96A6")
        tag = LABEL[v].upper() if v is not None else "NO DATA"
        st.markdown(f'<div class="row"><div><div class="nm">{html.escape(label)}</div><div class="sub">{html.escape(text)}</div></div>'
                    f'<span class="pill" style="color:{c};border-color:{c}66;background:{c}1F">{tag}</span></div>', unsafe_allow_html=True)

    total = count = 0
    pending = []
    st.subheader("Live readings")
    for k in ORDER:
        label, v, text = auto.get(k, (MANUAL.get(k, k), None, ""))
        if v is not None:
            row(label, text, v)
            total += v
            count += 1
        elif k in MANUAL:
            pending.append(k)
        else:
            row(label, text)
    if pending:
        st.subheader("Set these yourself")
        for k in pending:
            tip = auto[k][2] if k in auto and auto[k][2] else "No reliable free feed for this one."
            pick = st.radio(MANUAL[k], ["Bearish", "Neutral", "Bullish"], index=1, horizontal=True, key=k, help=tip)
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
    UP, DN, MID = "#7ED6A8", "#F29B9B", "#EBCB7A"
    col = UP if total >= 3 else DN if total <= -3 else MID
    pos = (total + count) / (2 * count) * 100 if count else 50
    pc = next((p for lab, p in S.get("pivots", []) if lab == "Previous day close"), None)
    chg = ""
    if px and pc:
        d_ = px - pc
        chg = f'<span style="color:{UP if d_ >= 0 else DN}">{"▲" if d_ >= 0 else "▼"} {abs(d_):,.0f} ({d_ / pc * 100:+.2f}%)</span>'
    pxs = f"{px:,.0f}" if px else "n/a"
    with meter:
        st.markdown(
            f'<div class="hero"><div class="tick"><span class="sym">SENSEX</span><span class="px">{pxs}</span>{chg}'
            f'<span class="clk">{dt.datetime.now(IST):%H:%M:%S} IST</span></div>'
            f'<div class="vrow"><div><div class="k">MARKET MOOD</div><div class="v" style="color:{col}">{verdict}</div></div>'
            f'<div class="sc" style="color:{col}">{total:+d}<small>/{count}</small></div></div>'
            f'<div class="track"><div class="pin" style="left:{pos}%"></div></div>'
            f'<div class="ends"><span>BEARISH</span><span>NEUTRAL</span><span>BULLISH</span></div>'
            f'<div class="sub" style="margin-top:12px">{msg}</div></div>', unsafe_allow_html=True)

    with st.expander("Position size"):
        c1, c2 = st.columns(2)
        cap = c1.number_input("Capital (₹)", min_value=0.0, step=10000.0)
        risk = c2.number_input("Risk per trade (%)", min_value=0.0, value=1.0, step=0.5)
        entry = c1.number_input("Entry premium (₹)", min_value=0.0, step=1.0)
        stop = c2.number_input("Stop-loss premium (₹)", min_value=0.0, step=1.0)
        lot = c1.number_input("Lot size (from Upstox)", min_value=1, value=lot_default, step=1)
        if cap > 0 and risk > 0 and entry > 0:
            if stop >= entry:
                st.warning("For a bought option, the stop-loss premium must be below your entry premium.")
            else:
                budget, per = cap * risk / 100, (entry - stop) * lot
                n = int(budget // per)
                if n >= 1:
                    st.success(f"Loss budget ₹{budget:,.0f}. Loss per lot at your stop ₹{per:,.0f}. You can take {n} lot(s).")
                else:
                    st.error("Even one lot risks more than your budget. Tighten the stop or skip this trade.")


dash()
st.caption("This is a checklist for organising your own reading of the market, not a prediction or trading advice. "
           "Options are leveraged and most traders lose money. Practise on paper first.")

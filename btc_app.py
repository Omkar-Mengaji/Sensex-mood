import html, os, time
import datetime as dt
import xml.etree.ElementTree as ET

import altair as alt
import pandas as pd
import requests
import streamlit as st

CB = "https://api.exchange.coinbase.com"
DER = "https://www.deribit.com/api/v2"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
UTC = dt.timezone.utc
LABEL = {1: "Bullish", 0: "Neutral", -1: "Bearish"}

st.set_page_config(page_title="BTC mood board", page_icon="₿", layout="centered")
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

st.markdown('<div class="brand">BTC <span>MOOD BOARD</span></div>', unsafe_allow_html=True)


def secret(name, default=""):
    try:
        return str(st.secrets[name])
    except Exception:
        return os.environ.get(name, default)


CLAUDE_KEY = secret("ANTHROPIC_API_KEY")


# ---------- data (no login needed) ----------
@st.cache_data(ttl=20, show_spinner=False)
def jget(url, params=None):
    r = requests.get(url, params=params, timeout=15, headers={"User-Agent": "btc-mood-board"})
    r.raise_for_status()
    return r.json()


def cb_candles(gran):
    rows = jget(f"{CB}/products/BTC-USD/candles", {"granularity": gran})
    out = [[dt.datetime.fromtimestamp(t, UTC).isoformat(), o, h, l, c, v] for t, l, h, o, c, v in rows]
    return sorted(out, key=lambda x: x[0])


@st.cache_data(ttl=60, show_spinner=False)
def options():
    d = jget(f"{DER}/public/get_book_summary_by_currency", {"currency": "BTC", "kind": "option"})["result"]
    out = []
    for x in d:
        n = x["instrument_name"].split("-")
        if len(n) == 4:
            out.append((n[1], float(n[2]), n[3], x.get("open_interest") or 0))
    return out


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
                     params={"q": "Bitcoin OR BTC when:1d", "hl": "en-IN", "gl": "IN", "ceid": "IN:en"})
    return tuple(i.findtext("title") for i in ET.fromstring(r.content).iter("item"))[:15]


@st.cache_data(ttl=900, show_spinner=False)
def news_tone(heads, key):
    r = requests.post("https://api.anthropic.com/v1/messages", timeout=30,
                      headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                      json={"model": "claude-haiku-5-5", "max_tokens": 10, "messages": [{"role": "user", "content":
                            "Headlines about Bitcoin and crypto markets today:\n" + "\n".join(heads) +
                            "\n\nOverall tone for Bitcoin price direction. Reply with exactly one word: Bullish, Neutral or Bearish."}]})
    r.raise_for_status()
    t = r.json()["content"][0]["text"].lower()
    return 1 if "bull" in t else -1 if "bear" in t else 0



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



def structure_btc():
    o = {"errs": []}
    try:
        cs = cb_candles(3600)
        o["swings"] = [(p, n) for p, n in cluster(swings(cs), cs[-1][4] * 0.0015) if n >= 2]
        o["obs"] = order_blocks(cs)
        o["vp"], o["bars"] = profile(cs)
    except Exception as e:
        o["errs"].append(f"Swing levels, order blocks and volume profile could not load: {e}")
    try:
        today = dt.datetime.now(UTC).date().isoformat()
        c = [x for x in cb_candles(86400) if x[0][:10] < today][-1]
        h, l, cc = c[2], c[3], c[4]
        pv = (h + l + cc) / 3
        o["pivots"] = [("Previous day high", h), ("Previous day low", l), ("Previous day close", cc), ("Pivot", pv),
                       ("Pivot R1", 2 * pv - l), ("Pivot S1", 2 * pv - h), ("Pivot R2", pv + h - l), ("Pivot S2", pv - (h - l))]
    except Exception as e:
        o["errs"].append(f"Previous day levels could not load: {e}")
    return o


# ---------- sidebar ----------
try:
    _d = lambda e: dt.datetime.strptime(e, "%d%b%y").date()
    ex = sorted({r[0] for r in options()}, key=_d)
    ex = [e for e in ex if _d(e) >= dt.datetime.now(UTC).date()]
except Exception:
    ex = []
with st.sidebar:
    expiry = st.selectbox("Options expiry", ex, index=min(2, len(ex) - 1)) if ex else st.text_input("Options expiry (like 27DEC26)")
    if st.button("Refresh now"):
        st.cache_data.clear()
        st.rerun()
    st.caption("The board refreshes itself every 30 seconds. BTC trades 24 hours, so the readings never close.")

MANUAL = {"etf": "Spot BTC ETF flows", "glob": "US markets and dollar", "news": "News tone"}
ORDER = ["dvol", "vwap", "ema", "htf", "rsi", "pcr", "oi", "fund", "fng", "vp", "etf", "glob", "news"]


@st.fragment(run_every=30)
def dash():
    auto, lv, cl = {}, {}, []

    def put(k, label, v, text):
        auto[k] = (label, v, text)

    def fail(items, e):
        for k, l in items:
            if k not in auto:
                put(k, l, None, f"Could not load: {e}")

    try:
        lv["spot"] = float(jget(f"{CB}/products/BTC-USD/ticker")["price"])
    except Exception:
        pass
    try:
        c15 = cb_candles(900)
        cl = [c[4] for c in c15]
        a, b = ema(cl, 20), ema(cl, 50)
        put("ema", "EMA 20 vs EMA 50 (15 min)", 1 if a > b * 1.0003 else -1 if a < b * 0.9997 else 0, f"EMA20 {a:,.0f}, EMA50 {b:,.0f}")
        r = rsi(cl)
        put("rsi", "RSI 14 (15 min)", 1 if r > 55 else -1 if r < 45 else 0, f"RSI {r:.1f}")
        day = [c for c in c15 if c[0][:10] == dt.datetime.now(UTC).date().isoformat()]
        vw = sum((c[2] + c[3] + c[4]) / 3 * c[5] for c in day) / sum(c[5] for c in day)
        d = (cl[-1] - vw) / vw * 100
        put("vwap", "Price vs VWAP (since 00:00 UTC)", 1 if d > 0.15 else -1 if d < -0.15 else 0, f"Price {cl[-1]:,.0f}, VWAP {vw:,.0f}")
    except Exception as e:
        fail([("ema", "EMA 20 vs EMA 50 (15 min)"), ("rsi", "RSI 14 (15 min)"), ("vwap", "Price vs VWAP")], e)
    try:
        h1 = [c[4] for c in cb_candles(3600)]
        a, b = ema(h1, 20), ema(h1, 50)
        put("htf", "Trend (1 hour EMA 20 vs 50)", 1 if a > b * 1.0005 else -1 if a < b * 0.9995 else 0, f"EMA20 {a:,.0f}, EMA50 {b:,.0f}")
    except Exception as e:
        fail([("htf", "Trend (1 hour EMA 20 vs 50)")], e)
    try:
        now = int(time.time() * 1000)
        rows = jget(f"{DER}/public/get_volatility_index_data", {"currency": "BTC", "start_timestamp": now - 36 * 3600000,
                                                              "end_timestamp": now, "resolution": "3600"})["result"]["data"]
        ch = (rows[-1][4] - rows[0][4]) / rows[0][4] * 100
        put("dvol", "DVOL (BTC volatility index)", -1 if ch > 3 else 1 if ch < -3 else 0, f"DVOL {rows[-1][4]:.1f}, {ch:+.1f}% over 24 hours")
    except Exception as e:
        fail([("dvol", "DVOL (BTC volatility index)")], e)
    try:
        t = jget(f"{DER}/public/ticker", {"instrument_name": "BTC-PERPETUAL"})["result"]
        f8 = t["funding_8h"]
        put("fund", "Perpetual funding rate", -1 if f8 > 0.0003 else 1 if f8 < -0.0001 else 0,
            f"{f8 * 100:+.4f}% per 8h. Crowded longs are a risk, negative funding can fuel a squeeze")
    except Exception as e:
        fail([("fund", "Perpetual funding rate")], e)
    try:
        x = jget("https://api.alternative.me/fng/", {"limit": 1})["data"][0]
        n = int(x["value"])
        put("fng", "Fear and Greed index", 1 if n < 25 else -1 if n > 75 else 0, f"{n}, {x['value_classification']}. Extreme fear is treated as bullish, extreme greed as a warning")
    except Exception as e:
        fail([("fng", "Fear and Greed index")], e)
    try:
        rows = options()
        calls, puts = (sum(r[3] for r in rows if r[2] == s) for s in ("C", "P"))
        pcr = puts / calls
        put("pcr", "Options put-call ratio (all expiries)", 1 if pcr > 0.9 else -1 if pcr < 0.55 else 0, f"PCR {pcr:.2f}")
        spot = lv.get("spot") or cl[-1]
        co, po = {}, {}
        for e_, k, t_, oi in rows:
            if e_ == expiry:
                (co if t_ == "C" else po)[k] = oi
        ks = sorted(set(co) | set(po))
        pw = max([k for k in ks if k <= spot] or ks, key=lambda k: po.get(k, 0))
        cw = max([k for k in ks if k >= spot] or ks, key=lambda k: co.get(k, 0))
        dp, dc = max(spot - pw, 1), max(cw - spot, 1)
        mp = min(ks, key=lambda k: sum(co.get(s, 0) * max(k - s, 0) + po.get(s, 0) * max(s - k, 0) for s in ks))
        lv.update(pw=pw, cw=cw, mp=mp)
        lv["oiwalls"] = [("Call OI wall", cw), ("Put OI wall", pw)]
        put("oi", f"Options OI walls ({expiry})", -1 if dc < dp * 0.5 else 1 if dp < dc * 0.5 else 0,
            f"Support {pw:,.0f}, resistance {cw:,.0f}, max pain {mp:,.0f}")
    except Exception as e:
        fail([("pcr", "Options put-call ratio"), ("oi", "Options OI walls")], e)
    try:
        m = moves(("ES=F", "NQ=F", "DX-Y.NYB"))
        eq = (m["ES=F"] + m["NQ=F"]) / 2
        s = (1 if eq > 0.3 else -1 if eq < -0.3 else 0) + (-1 if m["DX-Y.NYB"] > 0.3 else 1 if m["DX-Y.NYB"] < -0.3 else 0)
        put("glob", "US markets and dollar", 1 if s > 0 else -1 if s < 0 else 0, f"S&P and Nasdaq futures {eq:+.1f}%, dollar index {m['DX-Y.NYB']:+.1f}%")
    except Exception as e:
        fail([("glob", "US markets and dollar")], e)
    if CLAUDE_KEY:
        try:
            put("news", "News tone", news_tone(headlines(), CLAUDE_KEY), "Scored by Claude from today's headlines")
        except Exception as e:
            put("news", "News tone", None, f"Could not load: {e}")
    else:
        put("news", "News tone", None, "Add ANTHROPIC_API_KEY in Secrets to score headlines automatically")

    S = structure_btc()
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
        with st.expander("Volume profile, last 12 days of BTC-USD spot"):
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
            f'<div class="hero"><div class="tick"><span class="sym">BTC-USD</span><span class="px">{pxs}</span>{chg}'
            f'<span class="clk">{dt.datetime.now(IST):%H:%M:%S} IST</span></div>'
            f'<div class="vrow"><div><div class="k">MARKET MOOD</div><div class="v" style="color:{col}">{verdict}</div></div>'
            f'<div class="sc" style="color:{col}">{total:+d}<small>/{count}</small></div></div>'
            f'<div class="track"><div class="pin" style="left:{pos}%"></div></div>'
            f'<div class="ends"><span>BEARISH</span><span>NEUTRAL</span><span>BULLISH</span></div>'
            f'<div class="sub" style="margin-top:12px">{msg}</div></div>', unsafe_allow_html=True)

    with st.expander("Position size"):
        c1, c2 = st.columns(2)
        cap = c1.number_input("Capital ($)", min_value=0.0, step=100.0, key="cap")
        risk = c2.number_input("Risk per trade (%)", min_value=0.0, value=1.0, step=0.5, key="risk")
        entry = c1.number_input("Entry price ($)", min_value=0.0, step=10.0, key="entry")
        stop = c2.number_input("Stop-loss price ($)", min_value=0.0, step=10.0, key="stop")
        lev = c1.number_input("Leverage (x)", min_value=1.0, value=3.0, step=1.0, key="lev")
        if cap > 0 and risk > 0 and entry > 0 and stop > 0 and stop != entry:
            budget = cap * risk / 100
            units = budget / abs(entry - stop)
            notional = units * entry
            st.success(f"{'Long' if stop < entry else 'Short'} size {units:.4f} BTC (${notional:,.0f}). "
                       f"Max loss at your stop ${budget:,.0f}. Margin at {lev:.0f}x about ${notional / lev:,.0f}.")
            if notional / lev > cap:
                st.error("The margin needed is more than your capital. Lower the size or the risk.")
            elif abs(entry - stop) / entry * lev > 0.8:
                st.warning("At this leverage a move to your stop is close to liquidation. Use lower leverage or a closer stop.")


dash()
st.caption("This is a checklist for organising your own reading of the market, not a prediction or trading advice. "
           "Crypto is extremely volatile and leverage can wipe out your account quickly. Practise on paper first.")

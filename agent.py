import hashlib
import html
import json
import math
import os
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pandas as pd
import requests

# ================= 1. الإعدادات الآمنة (من GitHub Secrets) =================
TWELVE_API_KEY = os.environ["TWELVE_DATA_API_KEY"].strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()
FORCE_REPORT = (os.environ.get("FORCE_REPORT", "false").strip().lower() == "true")
RESET_CHAOS_LOCK = (os.environ.get("RESET_CHAOS_LOCK", "false").strip().lower() == "true")

# روابط مبنية برمجياً لمنع تحولها لصيغة Markdown أثناء النسخ واللصق
NEWS_URL = "https://" + "nfs.faireconomy.media/ff_calendar_thisweek.json"
TELEGRAM_BASE = "https://" + "api.telegram.org"
GEMINI_BASE = "https://" + "generativelanguage.googleapis.com/v1beta/models"
TWELVE_URL = "https://" + "api.twelvedata.com/time_series"
YAHOO_CHART_BASE = "https://" + "query1.finance.yahoo.com/v8/finance/chart"

GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]
ACTIVE_MODEL = None

RISK_USD = 100.0
MIN_AI_SCORE_CHAOS = 78
MIN_AI_SCORE_ICT = 78
MIN_CHAOS_RR = 3.0
BLOCK_FIRST_DAY_HOUR = True
BLOCK_NY_LUNCH = True
BLOCK_RED_NEWS = True
ONLY_KILLZONES = False
STATE_FILE = "last_signal.json"

# ================= 2. دستور ICT Master AI 2026 (معزول عن التراكمية) =================
ICT_MASTER_2026_PLAYBOOK = """
أنت المحلل والمنفذ المؤسساتي المعتمد لـ (محمد) على الذهب (XAUUSD) وفق منظومة (ICT Master AI 2026 — عبدالله الحربي TYS + TTrades + Faiz SMC) فقط.

=== البوابة المؤسساتية الإلزامية (Step 0) ===
1. الأخبار الاقتصادية: CPI/PCE/PPI/NFP/ADP/GDP/PMI/FOMC أقوى من المتوقع = دولار قوي = ضغط بيعي على الذهب؛ أضعف = صعود الذهب (البطالة عكسية). ممنوع الدخول قبل الخبر الأحمر بـ 10-15 دقيقة أو أثناء صدوره.
2. SMT الفضة (تأكيد إضافي اختياري وليس شرطاً مانعاً):
  - Bullish SMT (تأكيد إضافي للشراء): الذهب يكسر قاعه والفضة تتماسك (قاع أعلى).
  - Bearish SMT (تأكيد إضافي للبيع): الذهب يكسر قمته والفضة تفشل في كسر قمتها.
  - قاعدة مهمة: SMT الفضة هو (تأكيد إضافي) يرفع جودة وتقييم الصفقة عند التوافق، لكنه ليس شرطاً إلزامياً ولا يرفض أو يبطل الصفقة إذا لم يكن متوفراً أو لم يظهر.
3. فلتر ADR%: أقل من 60% توسع ممتاز؛ 60-85% انتقائي؛ فوق 85% استنزاف (ممنوع ملاحقة الاختراقات).

=== التدرج (Daily -> 1H -> 15m -> 5m) ===
- Daily Bias (5-second rule + PDH/PDL closure) + 1H Dealing Range (0.5 EQ / Premium vs Discount / POI) + 15m Refinement + 5m Triggers (Displacement + MSS + FVG/OB/Breaker، iFVG، CISD، Unicorn، T-Spot C2/C3، 0.5 Wick CE، HRL/LRL).
- وحّد قاعدة الستوب ونقل الـ BE داخل الصفقة الواحدة، والتزم 100% بالأرقام الفعلية من البيانات المرفقة.
"""


def load_chaos_rules() -> tuple[str, str]:
    for fname in sorted(os.listdir(".")):
        if fname.startswith("Cumulative_Chaos") and os.path.isfile(fname):
            try:
                with open(fname, "r", encoding="utf-8") as f:
                    txt = f.read().strip()
                if len(txt) > 200:
                    return txt, fname
            except Exception:
                pass
    if os.path.exists("chaos_rules.txt"):
        try:
            with open("chaos_rules.txt", "r", encoding="utf-8") as f:
                txt = f.read().strip()
            if len(txt) > 200:
                return txt, "chaos_rules.txt"
        except Exception:
            pass
    return "", "غير موجود"


def load_ict_extra() -> str:
    if os.path.exists("ict_rules.txt"):
        try:
            with open("ict_rules.txt", "r", encoding="utf-8") as f:
                txt = f.read().strip()
            if len(txt) > 50:
                return "\n=== قواعد ICT إضافية ===\n" + txt
        except Exception:
            pass
    return ""


# ================= 3. التوقيت والوحدات الزمنية الثابتة =================
def is_market_open() -> bool:
    now = datetime.now(timezone.utc)
    wd = now.weekday()
    if wd == 5:
        return False
    if wd == 4 and now.hour >= 22:
        return False
    if wd == 6 and now.hour < 22:
        return False
    return True


def get_ny_now() -> datetime:
    try:
        return datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        return datetime.now(timezone(timedelta(hours=-5)))


def is_first_hour_of_trading_day() -> bool:
    return get_ny_now().hour == 17


def to_trading_time(df_utc: pd.DataFrame) -> pd.DataFrame:
    ny_tz = ZoneInfo("America/New_York")
    out = df_utc.copy()
    out.index = out.index.tz_convert(ny_tz).tz_localize(None) + pd.Timedelta(hours=7)
    return out


def get_ny_session_info():
    ny = get_ny_now()
    hm = ny.hour + (ny.minute / 60.0)
    ny_str = ny.strftime("%I:%M %p NY (%A)")

    if 3.0 <= hm < 4.0:
        return ny_str, "London Silver Bullet + Killzone (3:00-4:00 AM NY)", True, False
    if 2.0 <= hm < 5.0:
        return ny_str, "London Open Killzone (2:00-5:00 AM NY)", True, False
    if 7.0 <= hm < 9.5:
        return ny_str, "NY Open / 8:30 Macro Killzone (7:00-9:30 AM NY)", True, False
    if 9.5 <= hm < 10.0:
        return ny_str, "NY 9:30 Judas Swing Window (9:30-10:00 AM NY)", True, False
    if 10.0 <= hm < 11.0:
        return ny_str, "NY AM Silver Bullet + 10:00 PO3 (10:00-11:00 AM NY)", True, False
    if 11.0 <= hm < 11.5:
        return ny_str, "NY Extended Window (قبل 11:30 AM)", True, False
    if 12.0 <= hm < 13.0:
        return ny_str, "NY Lunch Hour (ممنوع فتح صفقات جديدة)", False, True
    if 14.0 <= hm < 15.0:
        return ny_str, "NY PM Silver Bullet (2:00-3:00 PM NY)", True, False
    if 13.5 <= hm <= 16.0:
        return ny_str, "NY PM Session & MOC (1:30-4:00 PM NY)", True, False
    if 19.0 <= hm < 22.0:
        return ny_str, "Asia Session Range", False, False
    return ny_str, "خارج نوافذ الـ Killzone الرئيسية", False, False


def fetch_usd_news_today() -> dict:
    ny_now = get_ny_now()
    today_str = ny_now.strftime("%Y-%m-%d")
    result = {
        "status": "لا توجد أخبار USD حمراء/برتقالية اليوم ⚪",
        "red_news_blackout": False,
        "blackout_reason": "",
        "events_today": [],
    }
    try:
        r = requests.get(NEWS_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if r.status_code != 200:
            result["status"] = "تعذر سحب تقويم الأخبار مؤقتاً"
            return result

        today_events = []
        for ev in r.json():
            if ev.get("country") != "USD" or ev.get("impact", "") not in ("High", "Medium"):
                continue
            raw_date = ev.get("date", "")
            if not raw_date:
                continue
            try:
                ev_dt = datetime.fromisoformat(raw_date).astimezone(ZoneInfo("America/New_York"))
            except Exception:
                continue
            if ev_dt.strftime("%Y-%m-%d") != today_str:
                continue

            diff_min = (ev_dt - ny_now).total_seconds() / 60.0
            baghdad_dt = ev_dt.astimezone(timezone(timedelta(hours=3)))
            impact = ev.get("impact", "")
            ev_summary = {
                "title": ev.get("title", ""),
                "impact": "أحمر (High)" if impact == "High" else "برتقالي (Medium)",
                "time_ny": ev_dt.strftime("%I:%M %p NY"),
                "time_baghdad": baghdad_dt.strftime("%I:%M %p بغداد"),
                "forecast": ev.get("forecast", "-"),
                "previous": ev.get("previous", "-"),
                "minutes_from_now": round(diff_min, 1),
            }
            today_events.append(ev_summary)
            if impact == "High" and -15.0 <= diff_min <= 15.0:
                result["red_news_blackout"] = True
                result["blackout_reason"] = f"خبر أحمر نشط/وشيك: {ev.get('title')} ({ev_summary['time_baghdad']})"

        result["events_today"] = today_events
        if today_events:
            red_count = sum(1 for e in today_events if "أحمر" in e["impact"])
            result["status"] = f"يوجد {red_count} خبر أحمر و {len(today_events) - red_count} خبر برتقالي على USD اليوم"
    except Exception as e:
        print(f"[WARN] News fetch skipped: {e}")
        result["status"] = "تعذر سحب تقويم الأخبار مؤقتاً"
    return result


# ================= 4. تليجرام و Gemini =================
def esc(text) -> str:
    return html.escape(str(text))


def split_telegram_text(text: str, max_len: int = 3850) -> list[str]:
    if len(text) <= max_len:
        return [text]
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > max_len:
            if cur:
                chunks.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        chunks.append(cur)
    return chunks


def send_telegram(message: str) -> bool:
    url = f"{TELEGRAM_BASE}/bot{BOT_TOKEN}/sendMessage"
    all_ok = True
    for part in split_telegram_text(message):
        payload = {
            "chat_id": CHAT_ID,
            "text": part,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        sent = False
        for attempt in range(1, 4):
            try:
                r = requests.post(url, json=payload, timeout=25)
                if r.status_code == 200:
                    print("[OK] Telegram part sent.")
                    sent = True
                    break
                print(f"[ERROR] Telegram ({r.status_code}): {r.text}")
                break
            except Exception as e:
                print(f"[WARN] Telegram retry {attempt}/3: {e}")
                time.sleep(2)
        if not sent:
            all_ok = False
        time.sleep(0.4)
    return all_ok


def find_available_model():
    blocked = ("tts", "audio", "native-audio", "image", "live", "embedding")
    try:
        r = requests.get(GEMINI_BASE, params={"key": GEMINI_API_KEY}, timeout=15)
        if r.status_code == 200:
            for m in r.json().get("models", []):
                name = m.get("name", "").replace("models/", "")
                low = name.lower()
                if (
                    "generateContent" in m.get("supportedGenerationMethods", [])
                    and "flash" in low
                    and not any(b in low for b in blocked)
                ):
                    return name
    except Exception as e:
        print(f"[WARN] Auto model discovery failed: {e}")
    return None


def call_gemini_json(system_prompt: str, user_prompt: str):
    global ACTIVE_MODEL
    models_to_try = [ACTIVE_MODEL] if ACTIVE_MODEL else list(GEMINI_MODELS)
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    last_err = "Unknown error"

    def try_model(model_name: str):
        nonlocal last_err
        url = f"{GEMINI_BASE}/{model_name}:generateContent"
        try:
            r = requests.post(url, params={"key": GEMINI_API_KEY}, json=payload, timeout=55)
            if r.status_code != 200:
                last_err = f"{model_name}: HTTP {r.status_code} - {r.text[:160]}"
                print(f"[WARN] {last_err}")
                return None
            raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            if raw.startswith("```"):
                raw = raw.strip("`").replace("json", "", 1).strip()
            return json.loads(raw)
        except Exception as e:
            last_err = f"{model_name}: {e}"
            print(f"[WARN] {last_err}")
            return None

    for m in models_to_try:
        res = try_model(m)
        if res is not None:
            ACTIVE_MODEL = m
            return res, None

    discovered = find_available_model()
    if discovered and discovered not in models_to_try:
        res = try_model(discovered)
        if res is not None:
            ACTIVE_MODEL = discovered
            return res, None

    return None, last_err


# ================= 5. سحب بيانات الذهب والفضة (مع احتياطي مجاني SI=F) =================
def fetch_m5_candles(symbol: str, outputsize: int = 2000) -> pd.DataFrame:
    params = {
        "symbol": symbol,
        "interval": "5min",
        "outputsize": outputsize,
        "apikey": TWELVE_API_KEY,
        "timezone": "UTC",
    }
    r = requests.get(TWELVE_URL, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()
    if "values" not in data:
        raise RuntimeError(f"TwelveData error ({symbol}): {data}")

    df = pd.DataFrame(data["values"])
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True).dt.floor("5min")
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float)
    df = df.sort_values("datetime").drop_duplicates(subset=["datetime"], keep="last")
    return df.set_index("datetime")


def fetch_yahoo_silver_m5(symbol: str = "SI=F") -> pd.DataFrame:
    url = f"{YAHOO_CHART_BASE}/{symbol}"
    params = {"interval": "5m", "range": "5d"}
    headers = {"User-Agent": "Mozilla/5.0"}
    r = requests.get(url, params=params, headers=headers, timeout=20)
    r.raise_for_status()
    data = r.json()
    results = data.get("chart", {}).get("result") or []
    if not results:
        raise RuntimeError(f"Yahoo empty result for {symbol}: {data.get('chart', {}).get('error')}")
    res0 = results[0]
    timestamps = res0.get("timestamp") or []
    quotes = (res0.get("indicators", {}).get("quote") or [{}])[0]
    if not timestamps or not quotes.get("high"):
        raise RuntimeError(f"Yahoo missing OHLC arrays for {symbol}")
    df = pd.DataFrame({
        "datetime": pd.to_datetime(timestamps, unit="s", utc=True).floor("5min"),
        "open": quotes.get("open"),
        "high": quotes.get("high"),
        "low": quotes.get("low"),
        "close": quotes.get("close"),
    }).dropna()
    if df.empty:
        raise RuntimeError(f"Yahoo returned empty valid candles for {symbol}")
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float)
    df = df.sort_values("datetime").drop_duplicates(subset=["datetime"], keep="last")
    return df.set_index("datetime")


def fetch_silver_m5(outputsize: int = 300) -> tuple[pd.DataFrame | None, str, str]:
    td_err = ""
    try:
        time.sleep(1.5)
        df = fetch_m5_candles("XAG/USD", outputsize)
        if df is not None and len(df) >= 25:
            print(f"[OK] Silver loaded from TwelveData XAG/USD ({len(df)} bars)")
            return df, "TwelveData XAG/USD", ""
        td_err = f"عدد شموع غير كافٍ ({len(df) if df is not None else 0})"
    except Exception as e:
        td_err = str(e)
        print(f"[WARN] Silver XAG/USD fetch skipped: {td_err}")

    try:
        df_yf = fetch_yahoo_silver_m5("SI=F")
        print(f"[OK] Silver fallback loaded from Yahoo SI=F ({len(df_yf)} bars)")
        return df_yf, "Yahoo SI=F (احتياطي)", ""
    except Exception as e:
        yf_err = str(e)
        print(f"[WARN] Silver Yahoo SI=F fallback failed: {yf_err}")
        return None, "غير متوفر", f"TD: {td_err[:90]} | YF: {yf_err[:90]}"


def resample_tf(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    return df.resample(rule).agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
    }).dropna()


# ================= 6. حسابات محرك الفوضى التراكمية v1.1 (معزول — ظلال فقط) =================
def compute_chaos_levels(u_low: float, u_high: float) -> dict:
    rng = u_high - u_low
    if rng <= 0:
        return {}
    internal = [0.0, 23.6, 38.2, 50.0, 61.8, 76.4, 100.0]
    ext = [111.8, 123.6, 138.2, 150.0, 161.8, 176.4, 185.4, 200.0, 223.6]
    return {
        "range": round(rng, 2),
        "tolerance_2pct": round(rng * 0.02, 2),
        "internal": {f"{r:g}": round(u_low + rng * (r / 100.0), 2) for r in internal},
        "upper_ext": {f"{r:g}": round(u_low + rng * (r / 100.0), 2) for r in ext},
        "lower_ext": {f"{r:g}": round(u_high - rng * (r / 100.0), 2) for r in ext},
    }


def nearest_zero_numbers(u_low: float, u_high: float) -> list[float]:
    rng = max(u_high - u_low, 1.0)
    step = 10 if rng <= 70 else 50
    start = int(math.floor((u_low - step) / step) * step)
    end = int(math.ceil((u_high + step) / step) * step)
    return [float(x) for x in range(start, end + step, step)][:12]


def analyze_fixed_time_unit(df_trading: pd.DataFrame, unit_rule: str, unit_label: str, raw_tf_df: pd.DataFrame, min_range: float = 0.05) -> dict:
    bars = resample_tf(df_trading, unit_rule)
    bars = bars[(bars["high"] - bars["low"]) >= min_range]
    if len(bars) < 3:
        return {"unit_label": unit_label, "status": "وحدات غير كافية"}

    open_u, fin_u, prev_u = bars.iloc[-1], bars.iloc[-2], bars.iloc[-3]
    u1_low, u1_high = float(fin_u["low"]), float(fin_u["high"])
    u2_low, u2_high = float(prev_u["low"]), float(prev_u["high"])
    op_low, op_high = float(open_u["low"]), float(open_u["high"])
    rng1, rng2 = u1_high - u1_low, u2_high - u2_low
    tol = rng1 * 0.02

    levels = compute_chaos_levels(u1_low, u1_high)
    u2_ext_up_123 = u2_low + rng2 * 1.236
    u2_ext_dn_123 = u2_high - rng2 * 1.236

    prev_relation = []
    if rng2 > 0:
        pct_of_prev = round((rng1 / rng2) * 100.0, 1)
        if u1_high <= u2_high and u1_low >= u2_low:
            prev_relation.append(f"تداخل كامل داخل الوحدة السابقة (نسبة الطول {pct_of_prev}%)")
            if pct_of_prev < 50.0:
                prev_relation.append("مرشح قطع ناقص (تداخل وطول < 50%)")
        elif u1_high > u2_high and u1_low < u2_low:
            if u1_high < u2_ext_up_123 and u1_low > u2_ext_dn_123:
                prev_relation.append("تجاذب مثالي (كسر 0 و100 دون 123.6)")
            else:
                prev_relation.append("تجاذب هارب (تجاوز 123.6)")
        else:
            if u1_high > u2_high and u1_high < u2_ext_up_123:
                prev_relation.append(f"اختراق قمة سابقة 100 دون لمس 123.6 ({pct_of_prev}%)")
                if pct_of_prev < 50.0:
                    prev_relation.append("مرشح تمحور (< 50%)")
            elif u1_low < u2_low and u1_low > u2_ext_dn_123:
                prev_relation.append(f"كسر قاع سابق 0 دون لمس 123.6 ({pct_of_prev}%)")
                if pct_of_prev < 50.0:
                    prev_relation.append("مرشح تمحور (< 50%)")
            elif u1_high >= u2_ext_up_123 or u1_low <= u2_ext_dn_123:
                prev_relation.append(f"تجاوز مستوى 123.6 للوحدة السابقة (طول {pct_of_prev}%)")
    else:
        pct_of_prev = 100.0

    u1_ext_up_123 = levels["upper_ext"]["123.6"]
    u1_ext_dn_123 = levels["lower_ext"]["123.6"]
    touches_and_scratches = []
    for k, lv in levels["internal"].items():
        if abs(op_low - lv) <= tol:
            touches_and_scratches.append(f"ذيل سفلي لامس/خدش {k} ({lv}) بفارق {round(op_low - lv, 2)}")
        if abs(op_high - lv) <= tol:
            touches_and_scratches.append(f"ذيل علوي لامس/خدش {k} ({lv}) بفارق {round(op_high - lv, 2)}")

    open_events = []
    if op_high > u1_high:
        open_events.append(
            f"اخترق 100 ({u1_high}) دون لمس 123.6 العلوي ({u1_ext_up_123})"
            if op_high < u1_ext_up_123 else f"وصل/تجاوز 123.6 العلوي ({u1_ext_up_123})"
        )
    if op_low < u1_low:
        open_events.append(
            f"كسر 0 ({u1_low}) دون لمس 123.6 السفلي ({u1_ext_dn_123})"
            if op_low > u1_ext_dn_123 else f"وصل/كسر 123.6 السفلي ({u1_ext_dn_123})"
        )

    recent_hl = [
        {"time": (ts - pd.Timedelta(hours=7)).strftime("%Y-%m-%d %H:%M NY"), "H": round(float(row["high"]), 2), "L": round(float(row["low"]), 2)}
        for ts, row in raw_tf_df.tail(10).iterrows()
    ]
    history_units = []
    for idx in range(-5, -1):
        if abs(idx) <= len(bars):
            b = bars.iloc[idx]
            history_units.append({
                "start": (bars.index[idx] - pd.Timedelta(hours=7)).strftime("%m-%d %H:%M NY"),
                "H_100": round(float(b["high"]), 2),
                "L_0": round(float(b["low"]), 2),
                "range": round(float(b["high"] - b["low"]), 2),
            })

    return {
        "unit_label": unit_label,
        "finished_unit_measurement": {
            "start": (bars.index[-2] - pd.Timedelta(hours=7)).strftime("%Y-%m-%d %H:%M NY"),
            "H_100": round(u1_high, 2),
            "L_0": round(u1_low, 2),
            "range_pct_of_prev": pct_of_prev,
            "relation_to_prev_unit": prev_relation or ["حركة طبيعية"],
        },
        "open_unit_formation": {
            "start": (bars.index[-1] - pd.Timedelta(hours=7)).strftime("%Y-%m-%d %H:%M NY"),
            "current_H": round(op_high, 2),
            "current_L": round(op_low, 2),
            "events_vs_100_0_123": open_events or ["داخل نطاق 0 - 100"],
            "touches_and_scratches_2pct": touches_and_scratches,
        },
        "levels_from_finished_unit": levels,
        "nearest_zero_numbers": nearest_zero_numbers(u1_low, u1_high),
        "last_4_closed_units_hl": history_units,
        "recent_10_candles_hl_only": recent_hl,
    }


def compute_deterministic_chaos_targets(res: dict, chaos_snapshot: dict) -> dict:
    out = dict(res)
    tf_key = {"H1": "H1_chart__Daily_unit", "M15": "M15_chart__6H_unit", "M5": "M5_chart__3H_unit"}.get(
        str(out.get("timeframe", "")).upper(), "M15_chart__6H_unit"
    )
    unit_info = chaos_snapshot.get("units_fixed_time", {}).get(tf_key, {})
    lv = unit_info.get("levels_from_finished_unit", {})
    unit_rng = float(lv.get("range") or 0.0)

    entry = float(out.get("entry") or 0.0)
    sl = float(out.get("sl") or 0.0)
    direction = str(out.get("direction") or "")

    if not bool(out.get("has_signal")) or str(out.get("decision", "")).upper() != "APPROVE":
        out["entry"] = 0.0
        out["sl"] = 0.0
        out["tp1_50"] = 0.0
        out["tp2_123_6"] = 0.0
        out["tp3_176_4"] = 0.0
        return out

    if entry <= 0 or sl <= 0 or abs(entry - sl) < 0.05:
        out["has_signal"] = False
        out["decision"] = "REJECT"
        return out

    risk_dist = abs(entry - sl)
    span = max(unit_rng, risk_dist * 3.2)

    if "شراء" in direction:
        if not (sl < entry):
            out["has_signal"] = False
            out["decision"] = "REJECT"
            return
        tp1 = round(entry + span * 0.50, 2)
        tp2 = round(entry + span * 1.236, 2)
        tp3 = round(entry + span * 1.764, 2)
    elif "بيع" in direction:
        if not (sl > entry):
            out["has_signal"] = False
            out["decision"] = "REJECT"
            return
        tp1 = round(entry - span * 0.50, 2)
        tp2 = round(entry - span * 1.236, 2)
        tp3 = round(entry - span * 1.764, 2)
    else:
        out["has_signal"] = False
        out["decision"] = "REJECT"
        return

    out["tp1_50"] = tp1
    out["tp2_123_6"] = tp2
    out["tp3_176_4"] = tp3
    return out


# ================= 7. حسابات محرك ICT Master AI 2026 (SMT تأكيد إضافي فقط) =================
def build_daily_and_adr(df_trading: pd.DataFrame) -> dict:
    daily = resample_tf(df_trading, "1D")
    daily = daily[(daily["high"] - daily["low"]) > 0.5]
    if len(daily) < 2:
        return {"adr_pct": 0.0, "adr_status": "بيانات يومية غير كافية"}

    today_bar, prev_bar = daily.iloc[-1], daily.iloc[-2]
    completed = daily.iloc[:-1].tail(5)
    adr_5 = float((completed["high"] - completed["low"]).mean())
    today_range = float(today_bar["high"] - today_bar["low"])
    adr_pct = round((today_range / adr_5) * 100.0, 1) if adr_5 > 0 else 0.0

    if adr_pct < 60.0:
        adr_status = f"{adr_pct}% — توسّع ممتاز (مجال كامل لـ 2R-3R) ✅"
    elif adr_pct <= 85.0:
        adr_status = f"{adr_pct}% — انتقائي (اشترط POI عالية الجودة) ⚠️"
    else:
        adr_status = f"{adr_pct}% — استنزاف ADR! ممنوع ملاحقة الاختراقات 🚨"

    closure = "غير محدد"
    if len(daily) >= 3:
        c1, c2 = daily.iloc[-3], prev_bar
        if c2["close"] > c1["high"]:
            closure = "Continuation صاعد"
        elif c2["close"] < c1["low"]:
            closure = "Continuation هابط"
        elif c2["high"] > c1["high"] and c2["close"] <= c1["high"]:
            closure = "Bearish Reversal"
        elif c2["low"] < c1["low"] and c2["close"] >= c1["low"]:
            closure = "Bullish Reversal"
        else:
            closure = "Inside Bar"

    return {
        "adr_5_dollars": round(adr_5, 2),
        "today_range_dollars": round(today_range, 2),
        "adr_pct": adr_pct,
        "adr_status": adr_status,
        "today_open": round(float(today_bar["open"]), 2),
        "PDH": round(float(prev_bar["high"]), 2),
        "PDL": round(float(prev_bar["low"]), 2),
        "daily_closure_type": closure,
    }


def extract_ny_key_levels(df_m15_utc: pd.DataFrame, df_h1_utc: pd.DataFrame) -> dict:
    ny_tz = ZoneInfo("America/New_York")
    m15_ny, h1_ny = df_m15_utc.tz_convert(ny_tz), df_h1_utc.tz_convert(ny_tz)
    midnight_open, open_830, candle_8am = None, None, None
    for ts, row in m15_ny.tail(96).iterrows():
        if ts.hour == 0 and ts.minute == 0:
            midnight_open = round(float(row["open"]), 2)
        if ts.hour == 8 and ts.minute == 30:
            open_830 = round(float(row["open"]), 2)
    for ts, row in h1_ny.tail(36).iterrows():
        if ts.hour == 8:
            candle_8am = {
                "high": round(float(row["high"]), 2),
                "low": round(float(row["low"]), 2),
                "eq_50": round((float(row["high"]) + float(row["low"])) / 2, 2),
            }
    last_24h = m15_ny.tail(96)
    asia = last_24h[(last_24h.index.hour >= 20) | (last_24h.index.hour < 2)]
    london = last_24h[(last_24h.index.hour >= 2) & (last_24h.index.hour < 5)]
    return {
        "ny_midnight_open": midnight_open,
        "ny_830_open": open_830,
        "ny_8am_1h_candle": candle_8am,
        "asia_high": round(float(asia["high"].max()), 2) if len(asia) else None,
        "asia_low": round(float(asia["low"].min()), 2) if len(asia) else None,
        "london_high": round(float(london["high"].max()), 2) if len(london) else None,
        "london_low": round(float(london["low"].min()), 2) if len(london) else None,
    }


def detect_ict_features(df: pd.DataFrame, lookback: int = 25) -> dict:
    closed = df.iloc[:-1].tail(lookback).reset_index()
    fvgs, sh, sl = [], [], []
    for i in range(1, len(closed) - 1):
        if closed.loc[i, "high"] > closed.loc[i - 1, "high"] and closed.loc[i, "high"] > closed.loc[i + 1, "high"]:
            sh.append(round(float(closed.loc[i, "high"]), 2))
        if closed.loc[i, "low"] < closed.loc[i - 1, "low"] and closed.loc[i, "low"] < closed.loc[i + 1, "low"]:
            sl.append(round(float(closed.loc[i, "low"]), 2))
    for i in range(2, len(closed)):
        c1_h, c1_l = float(closed.loc[i - 2, "high"]), float(closed.loc[i - 2, "low"])
        c3_h, c3_l = float(closed.loc[i, "high"]), float(closed.loc[i, "low"])
        if c3_l > c1_h:
            fvgs.append({"type": "Bullish FVG", "low": round(c1_h, 2), "high": round(c3_l, 2)})
        elif c3_h < c1_l:
            fvgs.append({"type": "Bearish FVG", "low": round(c3_h, 2), "high": round(c1_l, 2)})
    hi, lo = float(closed["high"].max()), float(closed["low"].min())
    return {
        "dealing_range_high_BSL": round(hi, 2),
        "dealing_range_low_SSL": round(lo, 2),
        "eq_50": round((hi + lo) / 2, 2),
        "last_swing_highs": sh[-3:],
        "last_swing_lows": sl[-3:],
        "latest_fvgs": fvgs[-4:],
    }


def detect_silver_smt(xau_df: pd.DataFrame, xag_df: pd.DataFrame | None, window: int = 20, silver_src: str = "", silver_err: str = "") -> str:
    """SMT الفضة كـ (تأكيد إضافي) — لا يرفض أو يعطل الصفقة عند غيابه."""
    if xag_df is None or xag_df.empty:
        return f"تأكيد إضافي غير متاح حالياً ({silver_err}) — لا يعيق الصفقة" if silver_err else "تأكيد إضافي غير متاح حالياً — لا يعيق الصفقة"
    common = xau_df.index.intersection(xag_df.index)
    if len(common) < window:
        return f"تأكيد إضافي: تداخل زمني محدود ({len(common)} شمعة) [{silver_src}] — لا يعيق الصفقة"
    g = xau_df.loc[common].tail(window)
    s = xag_df.loc[common].tail(window)
    half = window // 2
    g_nh = g.iloc[half:]["high"].max() > g.iloc[:half]["high"].max()
    s_nh = s.iloc[half:]["high"].max() > s.iloc[:half]["high"].max()
    g_nl = g.iloc[half:]["low"].min() < g.iloc[:half]["low"].min()
    s_nl = s.iloc[half:]["low"].min() < s.iloc[:half]["low"].min()
    notes = []
    if g_nh and not s_nh:
        notes.append("تأكيد إضافي Bearish SMT: الذهب كسر قمته والفضة فشلت")
    elif not g_nh and s_nh:
        notes.append("تأكيد إضافي Bearish SMT: الفضة كسرت قمتها والذهب فشل")
    if g_nl and not s_nl:
        notes.append("تأكيد إضافي Bullish SMT: الذهب كسر قاعه والفضة تماسكت")
    elif not g_nl and s_nl:
        notes.append("تأكيد إضافي Bullish SMT: الفضة كسرت قاعها والذهب تماسك")
    status = " | ".join(notes) if notes else "لا يوجد SMT إضافي الآن (لا يعيق الصفقة)"
    return f"{status} [{silver_src}]"


def calc_xau_lot(entry: float, sl: float, risk_usd: float = RISK_USD) -> str:
    sl_dist = abs(entry - sl)
    if sl_dist <= 0.1:
        return "0.01"
    lot = math.floor((risk_usd / (sl_dist * 100.0)) * 100.0) / 100.0
    if lot < 0.01:
        return f"الستوب واسع ({sl_dist:.2f}$) على مخاطرة ${int(risk_usd)}"
    return f"{lot:.2f} لوت (ستوب {sl_dist:.2f}$)"


def calc_rr(entry: float, sl: float, target: float) -> float:
    risk = abs(entry - sl)
    if risk <= 0.05:
        return 0.0
    return round(abs(target - entry) / risk, 2)


# ================= 7.5 إدارة الحالة وقفل صفقات التراكمية (TP1 / SL) =================
def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict) and "hash" not in loaded:
                return loaded
        except Exception:
            pass
    return {}


def save_state(state: dict) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def is_duplicate(engine_tag: str, res: dict) -> bool:
    key = f"{engine_tag}|{res.get('timeframe')}|{res.get('direction')}|{round(float(res.get('entry', 0)), 0)}"
    h = hashlib.md5(key.encode()).hexdigest()
    now_ts = time.time()
    state = load_state()
    prev = state.get(engine_tag, {})
    if prev.get("hash") == h and (now_ts - prev.get("ts", 0)) < 2700:
        return True
    state[engine_tag] = {"hash": h, "ts": now_ts}
    save_state(state)
    return False


def get_active_chaos_trade() -> dict | None:
    trade = load_state().get("chaos_active_trade")
    if isinstance(trade, dict) and float(trade.get("entry") or 0) > 0:
        return trade
    return None


def save_active_chaos_trade(res: dict, last_candle_utc: pd.Timestamp) -> dict:
    direction = str(res.get("direction") or "")
    is_buy = "شراء" in direction
    trade = {
        "direction": direction,
        "is_buy": is_buy,
        "timeframe": str(res.get("timeframe") or "-"),
        "entry": round(float(res.get("entry") or 0.0), 2),
        "sl": round(float(res.get("sl") or 0.0), 2),
        "tp1": round(float(res.get("tp1_50") or 0.0), 2),
        "tp2": round(float(res.get("tp2_123_6") or 0.0), 2),
        "tp3": round(float(res.get("tp3_176_4") or 0.0), 2),
        "opened_at_utc": datetime.now(timezone.utc).isoformat(),
        "opened_candle_utc": pd.Timestamp(last_candle_utc).isoformat(),
    }
    state = load_state()
    state["chaos_active_trade"] = trade
    save_state(state)
    return trade


def clear_active_chaos_trade() -> None:
    state = load_state()
    if "chaos_active_trade" in state:
        del state["chaos_active_trade"]
        save_state(state)


def check_active_chaos_trade(trade: dict, xau_m5_utc: pd.DataFrame, current_price: float) -> tuple[str | None, float]:
    """يفحص إذا صفقة التراكمية المفتوحة وصلت للهدف الأول (TP1) أو الستوب (SL)."""
    is_buy = bool(trade.get("is_buy"))
    sl = float(trade.get("sl") or 0.0)
    tp1 = float(trade.get("tp1") or 0.0)
    if sl <= 0 or tp1 <= 0:
        return "INVALID", current_price

    candles_after = pd.DataFrame()
    opened_candle_str = trade.get("opened_candle_utc")
    if opened_candle_str and xau_m5_utc is not None and not xau_m5_utc.empty:
        try:
            opened_ts = pd.to_datetime(opened_candle_str, utc=True)
            candles_after = xau_m5_utc[xau_m5_utc.index > opened_ts]
        except Exception:
            candles_after = pd.DataFrame()

    # فحص شموع 5 دقائق بالترتيب الزمني بعد شمعة الدخول (حتى لا نفوت أي لمس بين دورات الفحص)
    for _, row in candles_after.iterrows():
        hi = float(row["high"])
        lo = float(row["low"])
        if is_buy:
            hit_sl = lo <= sl
            hit_tp1 = hi >= tp1
        else:
            hit_sl = hi >= sl
            hit_tp1 = lo <= tp1

        if hit_sl and hit_tp1:
            return "SL", sl
        if hit_sl:
            return "SL", sl
        if hit_tp1:
            return "TP1", tp1

    # فحص السعر اللحظي الحالي (إذا لم تُغلق شمعة جديدة بعد)
    if is_buy:
        if current_price <= sl:
            return "SL", current_price
        if current_price >= tp1:
            return "TP1", current_price
    else:
        if current_price >= sl:
            return "SL", current_price
        if current_price <= tp1:
            return "TP1", current_price

    return None, current_price


def format_chaos_closure_message(trade: dict, hit_status: str, hit_price: float, current_price: float, iraq_time: str) -> str:
    if hit_status == "TP1":
        title = "✅ <b>تحقق الهدف الأول (TP1) — صفقة الفوضى التراكمية</b>"
        action = "أمّن الصفقة على الدخول وتابع باقي الأهداف، وتم فك القفل للبحث عن الصفقة القادمة."
    else:
        title = "🛑 <b>ضرب الستوب لوس (SL) — صفقة الفوضى التراكمية</b>"
        action = "أُغلقت الصفقة وتم فك القفل للبحث عن الصفقة القادمة."

    return (
        f"{title}\n"
        f"━━━━━━━━━━━━━━\n"
        f"📊 <b>الاتجاه:</b> {esc(trade.get('direction'))} | ⏱ <b>{esc(trade.get('timeframe'))}</b>\n"
        f"📍 <b>الدخول:</b> <code>{float(trade['entry']):.2f}</code> | 🔴 <b>SL:</b> <code>{float(trade['sl']):.2f}</code> | 🎯 <b>TP1:</b> <code>{float(trade['tp1']):.2f}</code>\n"
        f"💵 <b>سعر التفعيل:</b> <code>{hit_price:.2f}</code> (الحالي: <code>{current_price:.2f}</code>)\n"
        f"🔓 {action}\n"
        f"🕒 <i>توقيت العراق: {iraq_time}</i>"
    )


def format_chaos_lock_banner(trade: dict, current_price: float) -> str:
    return (
        f"🔒 <b>قفل التراكمية نشط (لا تُرسل صفقات جديدة حتى TP1 أو SL):</b>\n"
        f"• الصفقة المفتوحة: <b>{esc(trade.get('direction'))}</b> ({esc(trade.get('timeframe'))}) | "
        f"دخول <code>{float(trade['entry']):.2f}</code> | SL <code>{float(trade['sl']):.2f}</code> | "
        f"TP1 <code>{float(trade['tp1']):.2f}</code> | الحالي <code>{current_price:.2f}</code>"
    )


# ================= 8. تعليمات JSON وتنسيق الرسائل =================
CHAOS_JSON_INSTRUCTIONS = (
    "\n\nأنت الآن تعمل داخل بيئة العزل الصارمة (STRICT ISOLATION PROTOCOL) لملف الفوضى التراكمية v1.1.\n"
    "- ممنوع تماماً ذكر أو استخدام أي مصطلح خارج الملف (ممنوع ICT أو SMC أو FVG أو OB أو سيولة أو أخبار أو SMT أو ADR أو مؤشرات).\n"
    "- اعتمد على الظلال (High/Low) فقط وتجاهل لون جسم الشمعة، واستخدم الأرقام الظاهرة في البيانات حصراً.\n"
    "- اجعل has_signal=true و decision=APPROVE فقط عند تحقق معطى صالح غير مستبعد بنقاط ضعف، بعائد لا يقل عن 1:3.\n"
    "أعد JSON فقط بهذه المفاتيح:\n"
    "{\n"
    '  "has_signal": true أو false,\n'
    '  "decision": "APPROVE" أو "REJECT",\n'
    '  "score": رقم صحيح من 0 إلى 100,\n'
    '  "timeframe": "H1" أو "M15" أو "M5",\n'
    '  "direction": "شراء" أو "بيع" أو "حياد-انتظار",\n'
    '  "confidence": "عالية" أو "متوسطة" أو "ضعيفة",\n'
    '  "visual_card": "بطاقة الفحص البصري وتلاقي الأطر",\n'
    '  "environment": "حركة طبيعية / اهتزاز قياسي / موجة شرسة",\n'
    '  "signal_basis": "المعطى المعتمد وسببه",\n'
    '  "move_2_rule": "تطبيق قانون الحركة رقم 2 أو لا يوجد تعدد",\n'
    '  "strengths": "نقاط القوة والتوافق",\n'
    '  "weaknesses": "نقاط الضعف أو الموانع أو لا يوجد",\n'
    '  "action_text": "دخول شراء / دخول بيع / انتظار مع شرط التفعيل",\n'
    '  "entry": 0.0,\n'
    '  "sl": 0.0,\n'
    '  "reversal_trigger": "متى يُفعل العكس والوقف الجديد",\n'
    '  "reversal_targets": "150 ثم 223.6 مع الرقم أو قاعدة قمته ترند وقاعه ترند"\n'
    "}"
)

ICT_JSON_INSTRUCTIONS = (
    "\n\nافحص البيانات الرقمية الحية المرفقة لـ XAUUSD وفق منظومة ICT Master AI 2026 حصراً.\n"
    "- لا تخترع أي فرصة ولا تفترض أرقاماً غير موجودة بالبيانات.\n"
    "- اجعل has_signal=true و decision=APPROVE فقط إذا اكتملت شروط الدخول الآن قرب السعر الحالي وبنسبة عائد لا تقل عن 1:2.\n"
    "- ملاحظة حاسمة: SMT الفضة هو (تأكيد إضافي) فقط؛ إذا كان متوافقاً مع الاتجاه اذكر أنه يدعم/يعزز الصفقة، وإذا لم يظهر أو كان مختلفاً فلا ترفض الصفقة بسببه.\n"
    "أعد JSON فقط بهذه المفاتيح:\n"
    "{\n"
    '  "has_signal": true أو false,\n'
    '  "decision": "APPROVE" أو "REJECT",\n'
    '  "score": رقم صحيح من 0 إلى 100,\n'
    '  "setup_model": "مثال: CISD + FVG أو Unicorn أو iFVG",\n'
    '  "timeframe": "H1" أو "M15" أو "M5",\n'
    '  "direction": "شراء (BUY) 🟢" أو "بيع (SELL) 🔴",\n'
    '  "grade": "A+ (Gold Standard)" أو "A (Valid)" أو "Reject",\n'
    '  "entry": 0.0,\n'
    '  "sl": 0.0,\n'
    '  "tp1": 0.0,\n'
    '  "tp2": 0.0,\n'
    '  "tp3": 0.0,\n'
    '  "be_rule": "قاعدة نقل الستوب للدخول الموحدة لهذه الصفقة",\n'
    '  "flip_level": 0.0,\n'
    '  "flip_plan": "متى يبطل السيناريو وتُفعل خطة الانعكاس",\n'
    '  "macro_alignment": "متوافق ✅ أو محايد ⚪ أو تحذير أخبار ⚠️",\n'
    '  "smt_bonus_note": "تأكيد إضافي متوافق ✅ أو تأكيد إضافي غير متوفر حالياً (لا يعيق الصفقة)",\n'
    '  "top_down_summary": "ملخص Daily -> H1 -> M15 -> M5 في سطرين",\n'
    '  "reason": "سبب الدخول الفني والمؤسساتي في سطرين",\n'
    '  "warning": "تحذير ADR أو أخبار أو لا يوجد"\n'
    "}"
)


def format_chaos_message(res: dict, current_price: float, iraq_time: str, is_signal: bool, confluence_banner: str = "") -> str:
    header = "🎯 <b>تعال حصلنا صيدة — الفوضى التراكمية v1.1 (XAUUSD)</b>" if is_signal else "📐 <b>تحليل الفوضى التراكمية v1.1 (معزول) — XAUUSD</b>"
    entry = float(res.get("entry") or 0.0)
    sl = float(res.get("sl") or 0.0)
    tp1 = float(res.get("tp1_50") or 0.0)
    tp2 = float(res.get("tp2_123_6") or 0.0)
    tp3 = float(res.get("tp3_176_4") or 0.0)
    has_prices = (is_signal and entry > 0 and sl > 0 and tp2 > 0 and tp3 > 0)
    rr_str = f"1:{calc_rr(entry, sl, tp2):.1f} / 1:{calc_rr(entry, sl, tp3):.1f}" if has_prices else "-"
    top = (confluence_banner + "\n") if confluence_banner else ""

    if not has_prices:
        targets_block = (
            f"• القرار: <b>{esc(res.get('action_text'))}</b> (لا يوجد دخول مُعتمد حالياً)\n"
            f"• خطة العكس: {esc(res.get('reversal_trigger'))} | أهداف العكس: {esc(res.get('reversal_targets'))}\n"
        )
    else:
        targets_block = (
            f"• القرار: <b>{esc(res.get('action_text'))}</b>\n"
            f"• الدخول: <code>{entry:.2f}</code> | الوقف (+السبريد/الخدش): <code>{sl:.2f}</code> | العائد: <code>{rr_str}</code>\n"
            f"• خطة العكس: {esc(res.get('reversal_trigger'))} | أهداف العكس: {esc(res.get('reversal_targets'))}\n"
            f"• الهدف 1 (التأمين — 50): <code>{tp1:.2f}</code>\n"
            f"• الهدف 2 (التقليدي — 123.6): <code>{tp2:.2f}</code>\n"
            f"• الهدف 3 (الممتد — 176.4): <code>{tp3:.2f}</code>\n"
        )

    return (
        f"{top}{header}\n"
        f"━━━━━━━━━━━━━━\n"
        f"<b>1. بطاقة الفحص البصري والأطر:</b>\n"
        f"• السعر الحالي: <code>{current_price:.2f}</code> | الفريم: <b>{esc(res.get('timeframe'))}</b>\n"
        f"• {esc(res.get('visual_card'))}\n"
        f"<b>2. التشخيص القياسي (البيئة السعرية):</b>\n"
        f"• نوع البيئة: {esc(res.get('environment'))}\n"
        f"• المعطى المعتمد: {esc(res.get('signal_basis'))}\n"
        f"• قانون الحركة رقم 2: {esc(res.get('move_2_rule'))}\n"
        f"<b>3. التطبيع وقائمة التحقق (Checklist):</b>\n"
        f"• نقاط القوة: {esc(res.get('strengths'))}\n"
        f"• نقاط الضعف/الموانع: {esc(res.get('weaknesses'))}\n"
        f"• شهية المخاطرة: <b>{esc(res.get('direction'))}</b> — ثقة: <b>{esc(res.get('confidence'))}</b> ({int(res.get('score', 0))}/100)\n"
        f"<b>4. قرار التداول وخطة التنفيذ (الحوكمة):</b>\n"
        f"{targets_block}"
        f"<b>5. إدارة المخاطر:</b>\n"
        f"• مخاطرة قصوى 2%–3% (لتحمل 30 صفقة متتالية)، والتوقف عن الوحدة عند ضرب الوقفين.\n"
        f"🕒 <i>توقيت العراق: {iraq_time}</i>"
    )


def format_ict_message(
    res: dict,
    current_price: float,
    session_name: str,
    news_info: dict,
    daily_adr: dict,
    raw_smt_m15: str,
    raw_smt_m5: str,
    iraq_time: str,
    is_signal: bool,
    confluence_banner: str = "",
) -> str:
    header = "🎯 <b>تعال حصلنا صيدة — ICT Master 2026 (XAUUSD)</b>" if is_signal else "🏛 <b>تحديث ICT Master 2026 — XAUUSD</b>"
    entry = float(res.get("entry") or 0.0)
    sl = float(res.get("sl") or 0.0)
    tp1 = float(res.get("tp1") or 0.0)
    tp2 = float(res.get("tp2") or 0.0)
    tp3 = float(res.get("tp3") or 0.0)
    lot = calc_xau_lot(entry, sl, RISK_USD) if (entry and sl and entry != sl) else "-"
    top = (confluence_banner + "\n") if confluence_banner else ""
    smt_note = res.get("smt_bonus_note") or "تأكيد إضافي اختياري — لا يعيق الصفقة"
    base = (
        f"{top}{header}\n"
        f"━━━━━━━━━━━━━━\n"
        f"🏛 <b>Step 0:</b> {esc(res.get('macro_alignment'))} | <b>ADR:</b> {esc(daily_adr.get('adr_status', '-'))}\n"
        f"📰 <b>الأخبار:</b> {esc(news_info['status'])}\n"
        f"✨ <b>تأكيد SMT إضافي:</b> {esc(smt_note)}\n"
        f"🪙 <b>SMT الفضة (M15):</b> {esc(raw_smt_m15)}\n"
        f"🪙 <b>SMT الفضة (M5):</b> {esc(raw_smt_m5)}\n"
        f"💵 <b>السعر:</b> <code>{current_price:.2f}</code> | 🪟 {esc(session_name)}\n"
        f"🧭 <b>محاذاة الفريمات:</b> {esc(res.get('top_down_summary'))}\n"
    )
    if not is_signal:
        return base + f"⏳ <i>الحالة: لا توجد صفقة ICT مكتملة الشروط حالياً.</i>\n🕒 <i>{iraq_time}</i>"
    return (
        base
        + f"━━━━━━━━━━━━━━\n"
        f"🧩 <b>النموذج:</b> {esc(res.get('setup_model'))} | ⏱ <b>{esc(res.get('timeframe'))}</b>\n"
        f"📊 <b>الاتجاه:</b> {esc(res.get('direction'))} | 🏅 <b>{esc(res.get('grade'))}</b> ({int(res.get('score', 0))}/100)\n"
        f"🟢 <b>الدخول:</b> <code>{entry:.2f}</code> | 🔴 <b>SL:</b> <code>{sl:.2f}</code>\n"
        f"⚖️ <b>اللوت (${int(RISK_USD)}):</b> <code>{esc(lot)}</code>\n"
        f"🎯 <b>TP1:</b> <code>{tp1:.2f}</code> | <b>TP2:</b> <code>{tp2:.2f}</code> | <b>TP3:</b> <code>{tp3:.2f}</code>\n"
        f"🛡 <b>التأمين (BE):</b> {esc(res.get('be_rule'))}\n"
        f"🧠 <b>السبب:</b> {esc(res.get('reason'))}\n"
        f"🔄 <b>خطة الانعكاس (إبطال عند {esc(res.get('flip_level', '-'))}):</b> {esc(res.get('flip_plan'))}\n"
        f"⚠️ <b>تحذير:</b> {esc(res.get('warning', 'لا يوجد'))}\n"
        f"🕒 <i>{iraq_time}</i>"
    )


# ================= 9. التنفيذ الرئيسي =================
def main():
    if RESET_CHAOS_LOCK:
        clear_active_chaos_trade()
        print("[INFO] Chaos active trade lock manually reset.")

    market_open = is_market_open()
    if not market_open and not FORCE_REPORT:
        print("[INFO] Market closed. Skipping scheduled run.")
        return

    first_day_hour = is_first_hour_of_trading_day()
    if not FORCE_REPORT and BLOCK_FIRST_DAY_HOUR and first_day_hour:
        print("[INFO] First hour of trading day blocked (high spread).")
        return

    ny_str, session_name, in_killzone, is_lunch = get_ny_session_info()
    iraq_time = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")

    xau_m5_utc = fetch_m5_candles("XAU/USD", 2000)
    xag_m5_utc, silver_src, silver_err = fetch_silver_m5(300)
    xag_m15_utc = resample_tf(xag_m5_utc, "15min") if xag_m5_utc is not None else None

    xau_m15_utc = resample_tf(xau_m5_utc, "15min")
    xau_h1_utc = resample_tf(xau_m5_utc, "1h")
    df_trading = to_trading_time(xau_m5_utc)
    m15_trading = resample_tf(df_trading, "15min")
    h1_trading = resample_tf(df_trading, "1h")
    current_price = round(float(xau_m5_utc.iloc[-1]["close"]), 2)

    raw_smt_m15 = detect_silver_smt(xau_m15_utc, xag_m15_utc, 20, silver_src, silver_err)
    raw_smt_m5 = detect_silver_smt(xau_m5_utc, xag_m5_utc, 24, silver_src, silver_err)

    # ---------- فحص قفل صفقة التراكمية المفتوحة (لا صفقة جديدة إلا بعد TP1 أو SL) ----------
    active_chaos_trade = get_active_chaos_trade()
    chaos_locked = False
    if active_chaos_trade:
        hit_status, hit_price = check_active_chaos_trade(active_chaos_trade, xau_m5_utc, current_price)
        if hit_status in ("TP1", "SL"):
            clear_active_chaos_trade()
            send_telegram(format_chaos_closure_message(active_chaos_trade, hit_status, hit_price, current_price, iraq_time))
            print(f"[CHAOS UNLOCKED] Active trade hit {hit_status} @ {hit_price}. Next scan will look for a new trade.")
            active_chaos_trade = None
            chaos_locked = True  # ننتظر الدورة القادمة بعد إشعار الإغلاق حتى لا تصل رسالتان بنفس اللحظة
        elif hit_status == "INVALID":
            clear_active_chaos_trade()
            active_chaos_trade = None
        else:
            chaos_locked = True
            print(
                f"[CHAOS LOCKED] Waiting for TP1 ({active_chaos_trade['tp1']}) or SL ({active_chaos_trade['sl']}) | "
                f"Entry={active_chaos_trade['entry']} | Current={current_price}"
            )

    # ---------- المحرك 1: الفوضى التراكمية v1.1 (معزول 100%) ----------
    chaos_rules_txt, chaos_source = load_chaos_rules()
    chaos_snapshot = {
        "symbol": "XAUUSD",
        "current_price": current_price,
        "is_first_hour_of_day": first_day_hour,
        "units_fixed_time": {
            "H1_chart__Daily_unit": analyze_fixed_time_unit(df_trading, "1D", "فريم ساعة = وحدة يوم (Daily)", h1_trading, min_range=0.5),
            "M15_chart__6H_unit": analyze_fixed_time_unit(df_trading, "6h", "فريم 15 دقيقة = وحدة 6 ساعات (6H)", m15_trading, min_range=0.2),
            "M5_chart__3H_unit": analyze_fixed_time_unit(df_trading, "3h", "فريم 5 دقائق = وحدة 3 ساعات (3H)", df_trading, min_range=0.1),
        },
        "weekly_gear_reference": analyze_fixed_time_unit(df_trading, "W-FRI", "ترس أكبر مرجعي (أسبوعي)", h1_trading, min_range=1.0),
    }

    chaos_res, chaos_err = None, None
    run_chaos = (not chaos_locked) or FORCE_REPORT
    if run_chaos:
        if chaos_rules_txt:
            chaos_res, chaos_err = call_gemini_json(
                chaos_rules_txt + CHAOS_JSON_INSTRUCTIONS,
                f"حلّل بيانات الشارت التالية لـ XAUUSD (الظلال High/Low فقط بدون ألوان شموع):\n{json.dumps(chaos_snapshot, ensure_ascii=False)}",
            )
            print(f"[CHAOS SOURCE] {chaos_source} | [MODEL] {ACTIVE_MODEL}")
            print("[CHAOS RESULT]", json.dumps(chaos_res, ensure_ascii=False) if chaos_res else f"ERROR: {chaos_err}")
        else:
            chaos_err = "لم يتم العثور على ملف التراكمية في المستودع"

    # ---------- المحرك 2: ICT Master AI 2026 (منفصل تماماً) ----------
    news_info = fetch_usd_news_today()
    run_ict = FORCE_REPORT or (
        not (BLOCK_NY_LUNCH and is_lunch)
        and not (BLOCK_RED_NEWS and news_info["red_news_blackout"])
        and (not ONLY_KILLZONES or in_killzone)
    )

    daily_adr = build_daily_and_adr(df_trading)
    ny_levels = extract_ny_key_levels(xau_m15_utc, xau_h1_utc)
    ict_res, ict_err = None, None
    if run_ict:
        time.sleep(2.0)
        ict_snapshot = {
            "symbol": "XAUUSD",
            "current_price": current_price,
            "iraq_time": iraq_time,
            "ny_time": ny_str,
            "session_name": session_name,
            "in_killzone": in_killzone,
            "step0_news": news_info,
            "step0_daily_and_adr": daily_adr,
            "ny_key_levels": ny_levels,
            "H1": {"last_8_candles": xau_h1_utc.tail(8).round(2).reset_index().astype(str).to_dict("records"), "ict": detect_ict_features(xau_h1_utc, 24)},
            "M15": {"last_10_candles": xau_m15_utc.tail(10).round(2).reset_index().astype(str).to_dict("records"), "ict": detect_ict_features(xau_m15_utc, 30), "silver_smt_optional_bonus": raw_smt_m15},
            "M5": {"last_12_candles": xau_m5_utc.tail(12).round(2).reset_index().astype(str).to_dict("records"), "ict": detect_ict_features(xau_m5_utc, 36), "silver_smt_optional_bonus": raw_smt_m5},
        }
        ict_res, ict_err = call_gemini_json(
            ICT_MASTER_2026_PLAYBOOK + load_ict_extra() + ICT_JSON_INSTRUCTIONS,
            f"حلّل البيانات الحية التالية لـ XAUUSD لمحمد:\n{json.dumps(ict_snapshot, ensure_ascii=False)}",
        )
        print("[ICT RESULT]", json.dumps(ict_res, ensure_ascii=False) if ict_res else f"ERROR: {ict_err}")

    # ---------- حساب الأهداف بدقة وتقييم الصلاحية ----------
    chaos_approved = False
    if chaos_res:
        chaos_res = compute_deterministic_chaos_targets(chaos_res, chaos_snapshot)
        c_entry = float(chaos_res.get("entry") or 0)
        c_sl = float(chaos_res.get("sl") or 0)
        c_tp3 = float(chaos_res.get("tp3_176_4") or 0)
        c_rr = calc_rr(c_entry, c_sl, c_tp3) if (c_entry and c_sl and c_tp3) else 0.0
        chaos_approved = (
            bool(chaos_res.get("has_signal"))
            and str(chaos_res.get("decision", "")).upper() == "APPROVE"
            and int(chaos_res.get("score", 0)) >= MIN_AI_SCORE_CHAOS
            and c_rr >= MIN_CHAOS_RR
            and not first_day_hour
        )

    ict_approved = False
    if ict_res:
        ict_approved = (
            bool(ict_res.get("has_signal"))
            and str(ict_res.get("decision", "")).upper() == "APPROVE"
            and int(ict_res.get("score", 0)) >= MIN_AI_SCORE_ICT
        )

    confluence_banner = ""
    if chaos_approved and ict_approved:
        c_buy = "شراء" in str(chaos_res.get("direction", ""))
        i_buy = "شراء" in str(ict_res.get("direction", "")) or "BUY" in str(ict_res.get("direction", ""))
        if c_buy == i_buy:
            confluence_banner = "🔥 <b>توافق الاتجاه بين المدرستين (التراكمية v1.1 + ICT Master 2026)</b>"

    # ---------- الإرسال عبر تليجرام ----------
    if FORCE_REPORT:
        status_note = "مفتوح ✅" if market_open else "مغلق (عطلة نهاية الأسبوع) ⏸"
        intro = (
            f"📡 <b>تقرير الوكيل المزدوج (معزول) — XAUUSD</b>\n"
            f"السوق: {status_note} | التراكمية: <code>{esc(chaos_source)}</code>\n"
            f"الفضة (تأكيد إضافي): <code>{esc(silver_src)}</code> | العقل: <code>{esc(ACTIVE_MODEL or '-')}</code>"
        )
        if active_chaos_trade:
            intro += "\n" + format_chaos_lock_banner(active_chaos_trade, current_price)
        send_telegram(intro)
        if chaos_res:
            send_telegram(format_chaos_message(chaos_res, current_price, iraq_time, chaos_approved and not chaos_locked, confluence_banner))
        else:
            send_telegram(f"⚠️ <b>تعذر تشغيل محرك التراكمية:</b>\n<code>{esc(chaos_err)}</code>")
        if ict_res:
            send_telegram(format_ict_message(ict_res, current_price, session_name, news_info, daily_adr, raw_smt_m15, raw_smt_m5, iraq_time, ict_approved, confluence_banner))
        elif ict_err:
            send_telegram(f"⚠️ <b>تعذر تشغيل محرك ICT:</b>\n<code>{esc(ict_err)}</code>")
        return

    if (not chaos_locked) and chaos_approved and not is_duplicate("chaos", chaos_res):
        if send_telegram(format_chaos_message(chaos_res, current_price, iraq_time, True, confluence_banner)):
            save_active_chaos_trade(chaos_res, xau_m5_utc.index[-1])
            print(
                f"[CHAOS LOCKED NEW] Entry={chaos_res['entry']} | SL={chaos_res['sl']} | "
                f"TP1={chaos_res['tp1_50']} | Next signal blocked until TP1 or SL."
            )

    if ict_approved and not is_duplicate("ict", ict_res):
        send_telegram(format_ict_message(ict_res, current_price, session_name, news_info, daily_adr, raw_smt_m15, raw_smt_m5, iraq_time, True, confluence_banner))


if __name__ == "__main__":
    main()

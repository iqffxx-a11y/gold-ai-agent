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

# ================= 1. الإعدادات الآمنة (تُسحب تلقائياً من GitHub Secrets) =================
TWELVE_API_KEY = os.environ["TWELVE_DATA_API_KEY"].strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"].strip()
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"].strip()
GITHUB_EVENT = os.environ.get("GITHUB_EVENT_NAME", "")

GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]
ACTIVE_MODEL = None

RISK_USD = 100.0           # قيمة المخاطرة الافتراضية لحساب اللوت (يمكنك تعديلها)
MIN_AI_SCORE = 78          # أقل تقييم مقبول من الذكاء الاصطناعي لإرسال الصفقة (من 100)
BLOCK_NY_LUNCH = True      # منع إشارات جديدة وقت غداء نيويورك (12:00 - 1:00 PM NY)
BLOCK_RED_NEWS = True      # حظر الدخول قبل وبعد الخبر الأحمر بـ 15 دقيقة
ONLY_KILLZONES = False     # اجعلها True إذا أردت الإشعارات حصراً داخل Killzones
STATE_FILE = "last_signal.json"

# ================= 2. دستور ICT Master AI 2026 + الفوضى التراكمية =================
ICT_MASTER_2026_PLAYBOOK = """
أنت المحلل والمنفذ المؤسساتي المعتمد لـ (محمد) على الذهب (XAUUSD)، وتجمع بمرونة بين منظومة (ICT Master AI 2026 — عبدالله الحربي TYS + TTrades + Faiz SMC) وقياسات (الفوضى التراكمية).

=== أولاً: البوابة المؤسساتية الإلزامية (Step 0) ===
1. الأخبار الاقتصادية (Macro & News Gate):
   - التضخم (CPI/PCE/PPI) والعمل (NFP/ADP) والنمو (GDP/PMI) والفائدة (FOMC): أقوى من المتوقع = دولار قوي = ضغط بيعي على الذهب؛ أضعف = صعود الذهب (البطالة عكسية).
   - ممنوع الدخول قبل الخبر الأحمر بـ 10-15 دقيقة أو أثناء صدوره؛ انتظر إغلاق أول شمعة 5m-15m بعد الخبر لتجنب Seek & Destroy.
   - توافق الخبر مع الاتجاه الفني = A+ Setup؛ تعارض مع ذيل عند HTF POI وارتداد = Liquidity Purge؛ كسر هيكلي بجسم كامل عكس الاتجاه = Structure Flip.
2. الترابط والـ SMT مع الفضة (XAGUSD):
   - Bullish SMT: الذهب يسجل قاعاً أدنى والفضة تتماسك (قاع أعلى) -> إشارة انعكاس صعودي قوية.
   - Bearish SMT: الذهب يسجل قمة أعلى والفضة تفشل في كسر قمتها -> إشارة انعكاس هبوطي قوية.
3. فلتر استهلاك المدى اليومي (ADR Exhaustion Filter):
   - أقل من 60% ADR: مجال توسع ممتاز للأهداف الكاملة (2R إلى 3R).
   - بين 60% و 85% ADR: انتقائي؛ اشترط POI عالية الجودة وتأكيد CISD/iFVG نظيف.
   - أعلى من 85%-100% ADR (استنزاف): ممنوع ملاحقة الاختراقات مع الاتجاه؛ قلّص الهدف أو ابحث عن ارتداد عكسي (Mean Reversion) بعد سحب سيولة رئيسية.

=== ثانياً: التدرج الإلزامي (Daily -> 1H -> 15m -> 5m) ودمج المدارس الثلاث ===
- Daily Bias: قاعدة الـ 5 ثوانٍ + إغلاق الشمعة الأخيرة (Continuation خارج PDH/PDL، Reversal سحب وإغلاق بالداخل، أو Inside Bar) + Dealing-Range iFVG + Daily FVG.
- 1H Dealing Range: تحديد النطاق ومنتصفه (0.5 EQ للتمييز بين Premium و Discount)، السيولة (LRL/HRL/BSL/SSL)، 1H POI (FVG/OB/Breaker)، وشمعة 8:00 AM NY.
- 15m Refinement: تنقية مناطق الدخول، سيولة الجلسات (Asia/London/NY)، افتتاح 00:00 (Midnight Open) و 8:30 AM Open، وشمعة 4H PO3 (10:00 AM).
- 5m Execution & Triggers (وحدة قاعدة الستوب والـ BE داخل الصفقة الواحدة):
  1) عبدالله الحربي (TYS): سحب سيولة + Displacement قوي + MSS + (FVG/OB/Breaker)، أو iFVG عند بعد الـ MSS (إغلاق الشمعة الأولى)، نوافذ Silver Bullet (03-04، 10-11، 02-03 NY) و Judas Swing (09:30-10:00 NY).
  2) TTrades: إغلاقات C2 Reversal / C3 Closure داخل T-Spot، قاعدة 0.5 Wick CE (إغلاق جسم خلف نصف الذيل يبطل الانعكاس)، قاعدة 3 شموع توسع، البروفايلات اليومية الأربعة (تجنب الاختراقات في Seek & Destroy)، HRL (ستوب محمي) مقابل LRL (هدف)، سلم TTRS (Purge/SMT -> iFVG -> CISD/OB -> FVG -> Breaker/Unicorn)، و Propulsion Block.
  3) Faiz SMC: الأوردر بلوك على الأجسام فقط؛ البريكر يشمل ذيل القمة/القاع + تداخل FVG = Unicorn Model؛ نموذج شمعة 8:00 AM (سحب الطرفين + إغلاق داخل النطاق)؛ نموذج 10:00 AM PO3 + SMT إلزامي.
- القاعدة الصارمة: ممنوع الثقة بكسر فريم صغير يعاكس HTF PD Array، وممنوع الشراء في Premium أو البيع في Discount بدون نموذج انعكاس/سحب سيولة صريح.

=== ثالثاً: قياسات الفوضى التراكمية (Cumulative Chaos) ===
- تحديد مربع الوحدة (Box High / Box Low) على H1 و M15 و M5.
- مراقبة احترام الإغلاقات حول مستويات القياس (0% - 23.6% - 38.2% - 50% - 61.8% - 78.6% - 100%) مع الامتدادات (127.2% - 138.2% - 161.8%).
- يُمنع الدخول العشوائي في منتصف النطاق بدون ملامسة مستوى قياس رئيسي مع شمعة انعكاس/زخم واضحة.
- الستوب خلف مستوى القياس المكسور أو طرف الوحدة، والأهداف على مستويات القياس التالية بنسبة عائد لا تقل عن 1:2.
"""


def load_rules() -> str:
    extra = []
    for fname, title in [("ict_rules.txt", "قواعد ICT إضافية"), ("chaos_rules.txt", "قواعد الفوضى التراكمية الإضافية")]:
        if os.path.exists(fname):
            try:
                with open(fname, "r", encoding="utf-8") as f:
                    txt = f.read().strip()
                if len(txt) > 50:
                    extra.append(f"\n=== {title} ===\n{txt}")
            except Exception:
                pass
    return ICT_MASTER_2026_PLAYBOOK + "\n".join(extra)


# ================= 3. التوقيت، الجلسات، ورادار الأخبار (Step 0) =================
def is_market_open() -> bool:
    now = datetime.now(timezone.utc)
    wd = now.weekday()  # 0=Mon ... 4=Fri, 5=Sat, 6=Sun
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
    """جلب أخبار الدولار الحمراء والبرتقالية لليوم من تقويم ForexFactory العام مجاناً."""
    ny_now = get_ny_now()
    today_str = ny_now.strftime("%Y-%m-%d")
    result = {
        "status": "لا توجد أخبار USD حمراء/برتقالية اليوم ⚪",
        "red_news_blackout": False,
        "blackout_reason": "",
        "events_today": [],
    }
    try:
        r = requests.get(
            "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        if r.status_code != 200:
            result["status"] = "تعذر سحب تقويم الأخبار مؤقتاً (تحقق من ForexFactory)"
            return result

        events = r.json()
        today_events = []
        for ev in events:
            if ev.get("country") != "USD":
                continue
            impact = ev.get("impact", "")
            if impact not in ("High", "Medium"):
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
        result["status"] = "تعذر سحب تقويم الأخبار مؤقتاً (تحقق من ForexFactory)"
    return result


# ================= 4. تليجرام و Gemini =================
def esc(text) -> str:
    return html.escape(str(text))


def send_telegram(message: str) -> bool:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    for attempt in range(1, 4):
        try:
            r = requests.post(url, json=payload, timeout=25)
            if r.status_code == 200:
                print("[OK] Telegram sent.")
                return True
            print(f"[ERROR] Telegram ({r.status_code}): {r.text}")
            return False
        except Exception as e:
            print(f"[WARN] Telegram retry {attempt}/3: {e}")
            time.sleep(2)
    return False


def find_available_model():
    try:
        r = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": GEMINI_API_KEY},
            timeout=15,
        )
        if r.status_code == 200:
            for m in r.json().get("models", []):
                name = m.get("name", "").replace("models/", "")
                methods = m.get("supportedGenerationMethods", [])
                if "generateContent" in methods and "flash" in name.lower():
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
        "generationConfig": {"temperature": 0.12, "responseMimeType": "application/json"},
    }
    last_err = "Unknown error"

    def try_model(model_name: str):
        nonlocal last_err
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        try:
            r = requests.post(url, params={"key": GEMINI_API_KEY}, json=payload, timeout=45)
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


# ================= 5. سحب بيانات Twelve Data وبناء جميع الفريمات و ADR و SMT =================
def fetch_m5_candles(symbol: str, outputsize: int = 2000) -> pd.DataFrame:
    url = "[https://api.twelvedata.com/time_series](https://api.twelvedata.com/time_series)"
    params = {
        "symbol": symbol,
        "interval": "5min",
        "outputsize": outputsize,
        "apikey": TWELVE_API_KEY,
        "timezone": "UTC",
    }
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    data = r.json()
    if "values" not in data:
        raise RuntimeError(f"TwelveData error ({symbol}): {data}")

    df = pd.DataFrame(data["values"])
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    for col in ["open", "high", "low", "close"]:
        df[col] = df[col].astype(float)
    return df.sort_values("datetime").set_index("datetime")


def resample_tf(df_m5: pd.DataFrame, rule: str) -> pd.DataFrame:
    return df_m5.resample(rule).agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
    }).dropna()


def build_daily_and_adr(df_m5: pd.DataFrame) -> dict:
    """بناء الشموع اليومية (بتوقيت NY) وحساب PDH/PDL ونسبة استهلاك الـ ADR% بدقة."""
    ny_tz = ZoneInfo("America/New_York")
    df_ny = df_m5.tz_convert(ny_tz)
    daily = resample_tf(df_ny, "1D")
    # استبعاد أيام عطلة نهاية الأسبوع التي تحتوي على عدد قليل جداً من الشموع
    daily = daily[(daily["high"] - daily["low"]) > 0.5]

    if len(daily) < 2:
        return {"adr_pct": 0.0, "adr_status": "بيانات يومية غير كافية"}

    today_bar = daily.iloc[-1]
    prev_bar = daily.iloc[-2]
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

    # قراءة نوع إغلاق الشمعة اليومية السابقة (C2 vs C1)
    daily_closure = "غير محدد"
    if len(daily) >= 3:
        c1 = daily.iloc[-3]
        c2 = prev_bar
        if c2["close"] > c1["high"]:
            daily_closure = "Continuation صاعد (إغلاق فوق قمة اليوم السابق)"
        elif c2["close"] < c1["low"]:
            daily_closure = "Continuation هابط (إغلاق تحت قاع اليوم السابق)"
        elif c2["high"] > c1["high"] and c2["close"] <= c1["high"]:
            daily_closure = "Bearish Reversal (سحب قمة اليوم السابق وإغلاق بالداخل)"
        elif c2["low"] < c1["low"] and c2["close"] >= c1["low"]:
            daily_closure = "Bullish Reversal (سحب قاع اليوم السابق وإغلاق بالداخل)"
        else:
            daily_closure = "Inside Bar (شمعة داخلية)"

    return {
        "adr_5_dollars": round(adr_5, 2),
        "today_range_dollars": round(today_range, 2),
        "adr_pct": adr_pct,
        "adr_status": adr_status,
        "today_open": round(float(today_bar["open"]), 2),
        "today_high": round(float(today_bar["high"]), 2),
        "today_low": round(float(today_bar["low"]), 2),
        "PDH": round(float(prev_bar["high"]), 2),
        "PDL": round(float(prev_bar["low"]), 2),
        "prev_day_close": round(float(prev_bar["close"]), 2),
        "daily_closure_type": daily_closure,
        "last_5_days": daily.tail(5).round(2).reset_index().astype(str).to_dict("records"),
    }


def extract_ny_key_levels(df_m15: pd.DataFrame, df_h1: pd.DataFrame) -> dict:
    """استخراج NY Midnight Open و 8:30 AM Open وشمعة 8:00 AM NY ورينج آسيا ولندن."""
    ny_tz = ZoneInfo("America/New_York")
    m15_ny = df_m15.tz_convert(ny_tz)
    h1_ny = df_h1.tz_convert(ny_tz)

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

    # رينج آسيا (20:00-00:00 أو 22:00-02:00 NY) ولندن (02:00-05:00 NY) لآخر 24 ساعة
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


def compute_chaos_box(df: pd.DataFrame, lookback: int = 30) -> dict:
    recent = df.tail(lookback)
    high = float(recent["high"].max())
    low = float(recent["low"].min())
    rng = high - low
    if rng <= 0:
        return {}
    ratios = [0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0, 1.272, 1.382, 1.618]
    return {
        "box_high": round(high, 2),
        "box_low": round(low, 2),
        "range": round(rng, 2),
        "bull_levels": {str(round(r * 100, 1)): round(low + rng * r, 2) for r in ratios},
        "bear_levels": {str(round(r * 100, 1)): round(high - rng * r, 2) for r in ratios},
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


def detect_silver_smt(xau_df: pd.DataFrame, xag_df: pd.DataFrame, window: int = 20) -> str:
    g, s = xau_df.tail(window), xag_df.tail(window)
    half = window // 2
    if len(g) < window or len(s) < window:
        return "بيانات غير كافية"

    g_nh = g.iloc[half:]["high"].max() > g.iloc[:half]["high"].max()
    s_nh = s.iloc[half:]["high"].max() > s.iloc[:half]["high"].max()
    g_nl = g.iloc[half:]["low"].min() < g.iloc[:half]["low"].min()
    s_nl = s.iloc[half:]["low"].min() < s.iloc[:half]["low"].min()

    notes = []
    if g_nh and not s_nh:
        notes.append("Bearish SMT: الذهب كسر قمته والفضة فشلت")
    elif not g_nh and s_nh:
        notes.append("Bearish SMT: الفضة كسرت قمتها والذهب فشل")
    if g_nl and not s_nl:
        notes.append("Bullish SMT: الذهب كسر قاعه والفضة تماسكت")
    elif not g_nl and s_nl:
        notes.append("Bullish SMT: الفضة كسرت قاعها والذهب تماسك")
    return " | ".join(notes) if notes else "لا يوجد SMT واضح حالياً"


def calc_xau_lot(entry: float, sl: float, risk_usd: float = RISK_USD) -> str:
    """حاسبة اللوت الذكية للذهب ($1 حركة = $100 لكل 1.00 لوت) مع التقريب للأسفل دائماً."""
    sl_dist = abs(entry - sl)
    if sl_dist <= 0.1:
        return "0.01"
    raw_lot = risk_usd / (sl_dist * 100.0)
    lot = math.floor(raw_lot * 100.0) / 100.0
    if lot < 0.01:
        return f"الستوب واسع ({sl_dist:.2f}$) على مخاطرة ${int(risk_usd)}"
    return f"{lot:.2f} لوت (ستوب {sl_dist:.2f}$)"


def is_duplicate(res: dict) -> bool:
    key = f"{res.get('strategy')}|{res.get('timeframe')}|{res.get('direction')}|{round(float(res.get('entry', 0)), 0)}"
    h = hashlib.md5(key.encode()).hexdigest()
    now_ts = time.time()
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                old = json.load(f)
            if old.get("hash") == h and (now_ts - old.get("ts", 0)) < 2700:
                return True
        except Exception:
            pass
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"hash": h, "ts": now_ts}, f)
    return False


# ================= 6. التنفيذ الرئيسي للوكيل السحابي =================
def main():
    is_manual_test = (GITHUB_EVENT == "workflow_dispatch")
    market_open = is_market_open()

    if not market_open and not is_manual_test:
        print("[INFO] Market closed. Skipping scheduled run.")
        return

    ny_str, session_name, in_killzone, is_lunch = get_ny_session_info()
    news_info = fetch_usd_news_today()

    if not is_manual_test:
        if BLOCK_NY_LUNCH and is_lunch:
            print("[INFO] NY Lunch Hour blocked.")
            return
        if BLOCK_RED_NEWS and news_info["red_news_blackout"]:
            print(f"[INFO] Red news blackout active: {news_info['blackout_reason']}")
            return
        if ONLY_KILLZONES and not in_killzone:
            print("[INFO] Outside Killzones.")
            return

    # 1. سحب البيانات (طلبان فقط في كل دورة: XAU/USD + XAG/USD)
    xau_m5 = fetch_m5_candles("XAU/USD", 2000)
    xag_m5 = fetch_m5_candles("XAG/USD", 300)

    xau_m15 = resample_tf(xau_m5, "15min")
    xau_h1 = resample_tf(xau_m5, "1h")
    xag_m15 = resample_tf(xag_m5, "15min")

    current_price = round(float(xau_m5.iloc[-1]["close"]), 2)
    daily_adr = build_daily_and_adr(xau_m5)
    ny_levels = extract_ny_key_levels(xau_m15, xau_h1)
    iraq_time = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")

    snapshot = {
        "symbol": "XAUUSD",
        "current_price": current_price,
        "iraq_time": iraq_time,
        "ny_time": ny_str,
        "session_name": session_name,
        "in_killzone": in_killzone,
        "step0_news": news_info,
        "step0_daily_and_adr": daily_adr,
        "ny_key_levels": ny_levels,
        "H1": {
            "last_8_candles": xau_h1.tail(8).round(2).reset_index().astype(str).to_dict("records"),
            "chaos_box": compute_chaos_box(xau_h1, 24),
            "ict": detect_ict_features(xau_h1, 24),
        },
        "M15": {
            "last_10_candles": xau_m15.tail(10).round(2).reset_index().astype(str).to_dict("records"),
            "chaos_box": compute_chaos_box(xau_m15, 30),
            "ict": detect_ict_features(xau_m15, 30),
            "silver_smt": detect_silver_smt(xau_m15, xag_m15, 20),
        },
        "M5": {
            "last_14_candles": xau_m5.tail(14).round(2).reset_index().astype(str).to_dict("records"),
            "chaos_box": compute_chaos_box(xau_m5, 36),
            "ict": detect_ict_features(xau_m5, 36),
            "silver_smt": detect_silver_smt(xau_m5, xag_m5, 24),
        },
    }

    system_prompt = (
        load_rules()
        + "\n\nافحص البيانات الرقمية الحية المرفقة لـ XAUUSD وفق بروتوكول ICT Master AI 2026 + الفوضى التراكمية.\n"
        "قواعد صارمة:\n"
        "- لا تخترع أي فرصة ولا تفترض أرقاماً غير موجودة في البيانات.\n"
        "- اجعل has_signal = true و decision = APPROVE فقط إذا اكتملت شروط الدخول الآن وقرب السعر الحالي وبنسبة عائد لا تقل عن 1:2 (أو صفقة ارتداد نظيفة إذا كان ADR فوق 85%).\n"
        "- وحّد قاعدة الستوب ونقل الـ BE داخل الصفقة الواحدة.\n"
        "- أضف دائماً خطة الانعكاس/الإبطال الإلزامية (flip_plan) لتحديد السعر الذي يبطل السيناريو الأساسي ويقلب الاتجاه.\n"
        "أجب بصيغة JSON فقط بهذا الهيكل:\n"
        "{\n"
        '  "has_signal": true أو false,\n'
        '  "decision": "APPROVE" أو "REJECT",\n'
        '  "score": رقم صحيح من 0 إلى 100,\n'
        '  "strategy": "ICT Master (TYS/TTrades/Faiz)" أو "الفوضى التراكمية" أو "توافق ICT Master + الفوضى التراكمية",\n'
        '  "setup_model": "اسم النموذج بدقة مثل CISD + FVG أو Unicorn أو iFVG أو مربع الفوضى",\n'
        '  "timeframe": "H1" أو "M15" أو "M5",\n'
        '  "direction": "شراء (BUY) 🟢" أو "بيع (SELL) 🔴",\n'
        '  "grade": "A+ (Gold Standard)" أو "A (Valid)" أو "Reject",\n'
        '  "entry": 0.0,\n'
        '  "sl": 0.0,\n'
        '  "tp1": 0.0,\n'
        '  "tp2": 0.0,\n'
        '  "tp3": 0.0,\n'
        '  "be_rule": "قاعدة نقل الستوب لـ BE الموحدة لهذه الصفقة",\n'
        '  "flip_level": 0.0,\n'
        '  "flip_plan": "سطر واحد يشرح متى يبطل السيناريو وينقلب الاتجاه",\n'
        '  "macro_alignment": "متوافق ✅ أو محايد ⚪ أو تحذير أخبار ⚠️",\n'
        '  "silver_smt": "ملخص حالة SMT الفضة",\n'
        '  "top_down_summary": "ملخص Daily -> 1H -> 15m -> 5m في سطرين",\n'
        '  "reason": "سبب الدخول الفني والمؤسساتي في سطرين",\n'
        '  "warning": "تحذير ADR أو أخبار أو لا يوجد"\n'
        "}"
    )

    user_prompt = f"حلّل البيانات الحية التالية لـ XAUUSD لمحمد:\n{json.dumps(snapshot, ensure_ascii=False)}"
    res, err = call_gemini_json(system_prompt, user_prompt)

    if res is None:
        print(f"[ERROR] Gemini failed: {err}")
        if is_manual_test:
            send_telegram(f"⚠️ <b>فشل اختبار Gemini API:</b>\n<code>{esc(err)}</code>")
        return

    print("[AI RESULT]", json.dumps(res, ensure_ascii=False))

    approved = (
        bool(res.get("has_signal"))
        and str(res.get("decision", "")).upper() == "APPROVE"
        and int(res.get("score", 0)) >= MIN_AI_SCORE
    )

    if not approved:
        if is_manual_test:
            market_note = "مفتوح ✅" if market_open else "مغلق حالياً (عطلة نهاية الأسبوع) ⏸"
            test_msg = (
                f"✅ <b>وكيل ICT Master 2026 + الفوضى التراكمية جاهز يا محمد!</b>\n"
                f"━━━━━━━━━━━━━━\n"
                f"💵 <b>آخر سعر XAUUSD:</b> <code>{current_price:.2f}</code> | <b>السوق:</b> {market_note}\n"
                f"🤖 <b>العقل الذكي:</b> متصل ({esc(ACTIVE_MODEL)})\n"
                f"━━━━━━━━━━━━━━\n"
                f"🏛 <b>شريط الفحص المؤسساتي (Step 0):</b>\n"
                f"• <b>الأخبار:</b> {esc(news_info['status'])}\n"
                f"• <b>استهلاك ADR:</b> {esc(daily_adr.get('adr_status', '-'))}\n"
                f"• <b>SMT الفضة (M15):</b> {esc(snapshot['M15']['silver_smt'])}\n"
                f"• <b>سيولة الأمس:</b> PDH <code>{daily_adr.get('PDH', '-')}</code> | PDL <code>{daily_adr.get('PDL', '-')}</code>\n"
                f"━━━━━━━━━━━━━━\n"
                f"🧭 <b>القراءة التنازلية الحالية:</b>\n{esc(res.get('top_down_summary', 'لا توجد فرصة مكتملة الشروط حالياً'))}\n"
                f"🕒 <i>توقيت العراق: {iraq_time}</i>"
            )
            send_telegram(test_msg)
        return

    if not is_manual_test and is_duplicate(res):
        print("[INFO] Duplicate signal suppressed.")
        return

    entry = float(res["entry"])
    sl = float(res["sl"])
    tp1 = float(res["tp1"])
    tp2 = float(res["tp2"])
    tp3 = float(res.get("tp3", tp2))
    smart_lot = calc_xau_lot(entry, sl, RISK_USD)

    alert_msg = (
        f"🎯 <b>تعال حصلنا صيدة — XAUUSD (يا محمد)</b>\n"
        f"━━━━━━━━━━━━━━\n"
        f"🏛 <b>Step 0:</b> {esc(res.get('macro_alignment'))} | <b>ADR:</b> {daily_adr.get('adr_pct', 0)}%\n"
        f"📰 <b>الأخبار:</b> {esc(news_info['status'])}\n"
        f"🪙 <b>SMT الفضة:</b> {esc(res.get('silver_smt'))}\n"
        f"━━━━━━━━━━━━━━\n"
        f"📌 <b>المدرسة:</b> {esc(res.get('strategy'))}\n"
        f"🧩 <b>النموذج:</b> {esc(res.get('setup_model'))} | ⏱ <b>{esc(res.get('timeframe'))}</b>\n"
        f"📊 <b>الاتجاه:</b> {esc(res.get('direction'))} | 🏅 <b>{esc(res.get('grade'))}</b> ({int(res.get('score', 0))}/100)\n"
        f"🪟 <b>الجلسة:</b> {esc(session_name)}\n"
        f"━━━━━━━━━━━━━━\n"
        f"🟢 <b>الدخول (Entry):</b> <code>{entry:.2f}</code>\n"
        f"🔴 <b>الستوب (SL):</b> <code>{sl:.2f}</code>\n"
        f"⚖️ <b>اللوت المقترح (مخاطرة ${int(RISK_USD)}):</b> <code>{esc(smart_lot)}</code>\n"
        f"🎯 <b>TP1 (تأمين):</b> <code>{tp1:.2f}</code>\n"
        f"🎯 <b>TP2:</b> <code>{tp2:.2f}</code>\n"
        f"🏆 <b>TP3:</b> <code>{tp3:.2f}</code>\n"
        f"🛡 <b>قاعدة BE:</b> {esc(res.get('be_rule', 'نقل الستوب للدخول عند TP1'))}\n"
        f"━━━━━━━━━━━━━━\n"
        f"🧭 <b>محاذاة الفريمات:</b> {esc(res.get('top_down_summary'))}\n"
        f"🧠 <b>سبب الدخول:</b> {esc(res.get('reason'))}\n"
        f"🔄 <b>خطة الانعكاس (إبطال عند {esc(res.get('flip_level', '-'))}):</b> {esc(res.get('flip_plan'))}\n"
        f"⚠️ <b>تحذير:</b> {esc(res.get('warning', 'لا يوجد'))}\n"
        f"💵 <b>السعر الحالي:</b> <code>{current_price:.2f}</code> | 🕒 <i>{iraq_time}</i>"
    )
    send_telegram(alert_msg)


if __name__ == "__main__":
    main()

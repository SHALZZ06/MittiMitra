"""
Mitti Mitra - Soil Health Card AI Advisor (Kisan Diwas Ideathon prototype)

Flow: photo of Soil Health Card -> AI reads values -> farmer picks crop + area
      -> fertilizer bags, cost, timing -> Hindi / Kannada voice explanation.

Run:
    pip install -r requirements.txt
    streamlit run app.py
Free Gemini API key: https://aistudio.google.com/apikey

requirements.txt
    streamlit>=1.35
    pillow
    google-genai
    gTTS
"""

import io
import json
import math

import streamlit as st
from PIL import Image

# ---------------------------------------------------------------------------
# 1. AGRONOMY TABLES  (VERIFY every number with your state agri university / KVK)
# ---------------------------------------------------------------------------


def S(en, hi, kn):
    """A growth stage name in three languages."""
    return {"en": en, "hi": hi, "kn": kn}


SOW = S("At sowing", "बुवाई के समय", "ಬಿತ್ತನೆ ಸಮಯದಲ್ಲಿ")
SOW_T = S("At sowing / transplanting", "बुवाई या रोपाई के समय", "ಬಿತ್ತನೆ ಅಥವಾ ನಾಟಿ ಸಮಯದಲ್ಲಿ")
TRANSPLANT = S("At transplanting", "रोपाई के समय", "ನಾಟಿ ಸಮಯದಲ್ಲಿ")
PLANTING = S("At planting", "रोपण के समय", "ನಾಟಿ ಸಮಯದಲ್ಲಿ")
IRR1 = S("At first irrigation", "पहली सिंचाई पर", "ಮೊದಲ ನೀರಾವರಿ ಸಮಯದಲ್ಲಿ")
IRR21 = S("First irrigation (~21 days)", "पहली सिंचाई (लगभग 21 दिन)",
          "ಮೊದಲ ನೀರಾವರಿ (ಸುಮಾರು 21 ದಿನ)")
D30 = S("At ~30 days", "लगभग 30 दिन पर", "ಸುಮಾರು 30 ದಿನಗಳಲ್ಲಿ")
D45 = S("At ~45 days", "लगभग 45 दिन पर", "ಸುಮಾರು 45 ದಿನಗಳಲ್ಲಿ")
TILLER25 = S("At tillering (~25 days)", "कल्ले निकलते समय (लगभग 25 दिन)",
             "ಕವಲೊಡೆಯುವ ಸಮಯ (ಸುಮಾರು 25 ದಿನ)")
PANICLE50 = S("At panicle formation (~50 days)", "बाली बनते समय (लगभग 50 दिन)",
              "ತೆನೆ ಬರುವ ಸಮಯ (ಸುಮಾರು 50 ದಿನ)")
PREFLOWER50 = S("Before flowering (~50 days)", "फूल आने से पहले (लगभग 50 दिन)",
                "ಹೂ ಬಿಡುವ ಮೊದಲು (ಸುಮಾರು 50 ದಿನ)")
EARTH25 = S("Earthing up (~25 days)", "मिट्टी चढ़ाते समय (लगभग 25 दिन)",
            "ಮಣ್ಣು ಏರಿಸುವಾಗ (ಸುಮಾರು 25 ದಿನ)")
SQUARE45 = S("At square formation (~45 days)", "कलियाँ बनते समय (लगभग 45 दिन)",
             "ಮೊಗ್ಗು ಬಿಡುವ ಸಮಯ (ಸುಮಾರು 45 ದಿನ)")
BOLL75 = S("At boll formation (~75 days)", "डोडे बनते समय (लगभग 75 दिन)",
           "ಕಾಯಿ ಕಟ್ಟುವ ಸಮಯ (ಸುಮಾರು 75 ದಿನ)")
TILLER60 = S("At tillering (~60 days)", "कल्ले निकलते समय (लगभग 60 दिन)",
             "ಕವಲೊಡೆಯುವ ಸಮಯ (ಸುಮಾರು 60 ದಿನ)")
GROWTH120 = S("Grand growth (~120 days)", "तेज़ बढ़वार पर (लगभग 120 दिन)",
              "ವೇಗದ ಬೆಳವಣಿಗೆ ಹಂತ (ಸುಮಾರು 120 ದಿನ)")
POD30 = S("At pod formation (~30 days)", "फली बनते समय (लगभग 30 दिन)",
          "ಕಾಯಿ ಕಟ್ಟುವ ಸಮಯ (ಸುಮಾರು 30 ದಿನ)")
FLOWER30 = S("At flowering (~30 days)", "फूल आते समय (लगभग 30 दिन)",
             "ಹೂ ಬಿಡುವ ಸಮಯ (ಸುಮಾರು 30 ದಿನ)")
FRUIT55 = S("At fruit set (~55 days)", "फल बनते समय (लगभग 55 दिन)",
            "ಕಾಯಿ ಬಿಡುವ ಸಮಯ (ಸುಮಾರು 55 ದಿನ)")

# N, P2O5, K2O in kg per hectare.  plan = [(stage, share of urea at that stage)]
# The first stage always carries all the DAP and potash as well.
CROPS = {
    "wheat": dict(emoji="🌾", en="Wheat", hi="गेहूं", kn="ಗೋಧಿ", N=120, P=60, K=40,
                  plan=[(SOW, .5), (IRR21, .25), (D45, .25)]),
    "paddy": dict(emoji="🍚", en="Paddy", hi="धान", kn="ಭತ್ತ", N=100, P=50, K=50,
                  plan=[(TRANSPLANT, .5), (TILLER25, .25), (PANICLE50, .25)]),
    "mustard": dict(emoji="🌼", en="Mustard", hi="सरसों", kn="ಸಾಸಿವೆ", N=80, P=40, K=40,
                    plan=[(SOW, .5), (IRR1, .5)]),
    "maize": dict(emoji="🌽", en="Maize", hi="मक्का", kn="ಮೆಕ್ಕೆಜೋಳ", N=120, P=60, K=40,
                  plan=[(SOW, .5), (D30, .25), (PREFLOWER50, .25)]),
    "potato": dict(emoji="🥔", en="Potato", hi="आलू", kn="ಆಲೂಗಡ್ಡೆ", N=150, P=60, K=100,
                   plan=[(SOW, .5), (EARTH25, .5)]),
    "chickpea": dict(emoji="🫘", en="Chickpea", hi="चना", kn="ಕಡಲೆ", N=20, P=40, K=20,
                     plan=[(SOW, 1.0)]),
    "soybean": dict(emoji="🌱", en="Soybean", hi="सोयाबीन", kn="ಸೋಯಾಬೀನ್", N=30, P=60, K=40,
                    plan=[(SOW, 1.0)]),
    # --- 5 new crops ---
    "cotton": dict(emoji="☁️", en="Cotton", hi="कपास", kn="ಹತ್ತಿ", N=120, P=60, K=60,
                   plan=[(SOW, .5), (SQUARE45, .25), (BOLL75, .25)]),
    "sugarcane": dict(emoji="🎋", en="Sugarcane", hi="गन्ना", kn="ಕಬ್ಬು", N=250, P=115, K=115,
                      plan=[(PLANTING, .5), (TILLER60, .25), (GROWTH120, .25)]),
    "groundnut": dict(emoji="🥜", en="Groundnut", hi="मूंगफली", kn="ಕಡಲೆಕಾಯಿ", N=25, P=50, K=50,
                      plan=[(SOW, .5), (POD30, .5)]),
    "ragi": dict(emoji="🌿", en="Ragi (Finger millet)", hi="रागी", kn="ರಾಗಿ", N=50, P=40, K=25,
                 plan=[(SOW_T, .5), (D30, .5)]),
    "tomato": dict(emoji="🍅", en="Tomato", hi="टमाटर", kn="ಟೊಮೆಟೊ", N=150, P=75, K=75,
                   plan=[(TRANSPLANT, .5), (FLOWER30, .25), (FRUIT55, .25)]),
}

RANGES = {"N": (280, 560), "P": (23, 56), "K": (118, 280)}   # low / high limits, kg/ha
FACTOR = {"Low": 1.25, "Medium": 1.0, "High": 0.75}
CRITICAL = {"S": 10, "Zn": 0.6, "B": 0.5, "Fe": 4.5, "Cu": 0.2, "Mn": 2.0}  # ppm

DAP_N, DAP_P, UREA_N, MOP_K = 0.18, 0.46, 0.46, 0.60
HA_PER_ACRE = 0.4047
BAG_KG = {"urea": 45, "dap": 50, "mop": 50}
DEFAULT_PRICES = {"urea": 266.5, "dap": 1350.0, "mop": 1700.0, "zn": 60.0}

SOIL_KEYS = ["N", "P", "K", "S", "Zn", "Fe", "Cu", "Mn", "B", "pH", "EC", "OC"]
LABELS = {"N": "Nitrogen N", "P": "Phosphorus P", "K": "Potash K", "S": "Sulphur S",
          "Zn": "Zinc Zn", "Fe": "Iron Fe", "Cu": "Copper Cu", "Mn": "Manganese Mn",
          "B": "Boron B", "pH": "pH", "EC": "EC (dS/m)", "OC": "Org. carbon %"}
SAMPLE_CARD = {"N": 210, "P": 30, "K": 150, "S": 8, "Zn": 0.45, "Fe": 5.0, "Cu": 0.4,
               "Mn": 3.0, "B": 0.6, "pH": 7.8, "EC": 0.4, "OC": 0.38,
               "N_rating": "", "P_rating": "", "K_rating": ""}

FERT_NAME = {"urea": "Urea", "dap": "DAP", "mop": "MOP (Potash)", "zn": "Zinc sulphate"}
FERT_COLOR = {"urea": "#43a047", "dap": "#fb8c00", "mop": "#8e24aa", "zn": "#546e7a"}

# ---------------------------------------------------------------------------
# 2. LANGUAGE PACKS  (text spoken / shown to the farmer)
# ---------------------------------------------------------------------------

L = {
    "en": dict(
        name="English", level={"Low": "Low", "Medium": "Medium", "High": "High"},
        fr={1.0: "all", .5: "half", .25: "a quarter"}, all="all", and_="and",
        urea="urea", dap="DAP", mop="MOP", apply="Apply {what}."),
    "hi": dict(
        name="हिन्दी", tts="hi", bag="बोरी", and_="और", all="सारा",
        level={"Low": "कम", "Medium": "मध्यम", "High": "ज़्यादा"},
        fr={1.0: "सारा", .5: "आधा", .25: "एक चौथाई"},
        urea="यूरिया", dap="डीएपी", mop="पोटाश", apply="{what} डालें।",
        greet="नमस्ते किसान भाई।",
        soil="आपकी मिट्टी में नाइट्रोजन {N}, फॉस्फोरस {P} और पोटाश {K} है।",
        buy="{acres} एकड़ {crop} के लिए {items} खरीदें।",
        total="कुल खर्च लगभग {n} रुपये।"),
    "kn": dict(
        name="ಕನ್ನಡ", tts="kn", bag="ಚೀಲ", and_="ಮತ್ತು", all="ಎಲ್ಲಾ",
        level={"Low": "ಕಡಿಮೆ", "Medium": "ಮಧ್ಯಮ", "High": "ಹೆಚ್ಚು"},
        fr={1.0: "ಎಲ್ಲಾ", .5: "ಅರ್ಧ", .25: "ಕಾಲು ಭಾಗ"},
        urea="ಯೂರಿಯಾ", dap="ಡಿಎಪಿ", mop="ಪೊಟ್ಯಾಶ್", apply="{what} ಹಾಕಿ.",
        greet="ನಮಸ್ಕಾರ ರೈತ ಬಂಧುಗಳೇ.",
        soil="ನಿಮ್ಮ ಮಣ್ಣಿನಲ್ಲಿ ಸಾರಜನಕ {N}, ರಂಜಕ {P} ಮತ್ತು ಪೊಟ್ಯಾಶ್ {K} ಇದೆ.",
        buy="{acres} ಎಕರೆ {crop} ಬೆಳೆಗೆ {items} ಖರೀದಿಸಿ.",
        total="ಒಟ್ಟು ಖರ್ಚು ಸುಮಾರು {n} ರೂಪಾಯಿ."),
}
VOICE_LANGS = ("hi", "kn")


def join_list(items, and_word):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {and_word} " + items[-1]


# ---------------------------------------------------------------------------
# 3. AI CARD READER (Gemini)
# ---------------------------------------------------------------------------

PROMPT = """You are reading an Indian Soil Health Card. Extract the soil test
values and return ONLY JSON with these keys (numbers, or null if missing):
N, P, K (available, kg/ha), S, Zn, Fe, Cu, Mn, B (ppm), pH, EC (dS/m), OC (%).
Also N_rating, P_rating, K_rating as "Low", "Medium" or "High" if printed on
the card, else "". Do not guess values that are not on the card."""


def read_card(image, api_key):
    from google import genai  # lazy import so the app still opens without it

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[image, PROMPT],
        config={"response_mime_type": "application/json"},
    )
    data = json.loads(resp.text)
    if isinstance(data, list):                      # model sometimes wraps in a list
        data = data[0] if data else {}
    card = {}
    for k in SOIL_KEYS:
        try:
            card[k] = float(data[k]) if data.get(k) is not None else None
        except (TypeError, ValueError):
            card[k] = None
    for k in ("N_rating", "P_rating", "K_rating"):
        v = str(data.get(k) or "").strip().capitalize()
        card[k] = v if v in FACTOR else ""
    return card


# ---------------------------------------------------------------------------
# 4. RECOMMENDATION ENGINE (fixed rules - AI never guesses the numbers)
# ---------------------------------------------------------------------------

def rate(nutrient, value, printed=""):
    if printed in FACTOR:
        return printed
    if value is None:
        return "Medium"
    low, high = RANGES[nutrient]
    return "Low" if value < low else ("High" if value > high else "Medium")


def half_round(x):
    """Nearest half bag (0.5 rounds up). Under a quarter bag counts as none."""
    if x < 0.25:
        return 0.0
    return max(math.floor(x * 2 + 0.5) / 2, 0.5)


def recommend(soil, crop_key, acres, prices):
    crop = CROPS[crop_key]
    ha = acres * HA_PER_ACRE
    ratings = {n: rate(n, soil.get(n), soil.get(f"{n}_rating", "")) for n in "NPK"}
    need = {n: crop[n] * FACTOR[ratings[n]] * ha for n in "NPK"}

    dap = need["P"] / DAP_P
    urea = max(need["N"] - dap * DAP_N, 0) / UREA_N      # DAP already supplies some N
    mop = need["K"] / MOP_K

    rows = []
    for key, kg in (("urea", urea), ("dap", dap), ("mop", mop)):
        bags = half_round(kg / BAG_KG[key])
        rows.append({"key": key, "name": FERT_NAME[key], "kg": round(kg),
                     "bags": bags, "cost": round(bags * prices[key])})

    extras = []   # each extra is {"en":..., "hi":..., "kn":...}
    g = soil.get

    if g("Zn") is not None and g("Zn") < 0.6:
        zkg = max(round(25 * ha), 1)
        rows.append({"key": "zn", "name": FERT_NAME["zn"], "kg": zkg, "bags": None,
                     "cost": round(zkg * prices["zn"])})
        extras.append(S(f"Zinc is low: add {zkg} kg zinc sulphate at sowing.",
                        f"जिंक कम है, बुवाई पर {zkg} किलो जिंक सल्फेट डालें।",
                        f"ಸತು (ಜಿಂಕ್) ಕಡಿಮೆ ಇದೆ, ಬಿತ್ತನೆ ಸಮಯದಲ್ಲಿ {zkg} ಕಿಲೋ ಜಿಂಕ್ ಸಲ್ಫೇಟ್ ಹಾಕಿ."))
    if g("B") is not None and g("B") < 0.5:
        extras.append(S("Boron is low: ask KVK about borax dose for this crop.",
                        "बोरॉन कम है, बोरेक्स के लिए कृषि विज्ञान केंद्र से सलाह लें।",
                        "ಬೋರಾನ್ ಕಡಿಮೆ ಇದೆ, ಬೊರಾಕ್ಸ್ ಪ್ರಮಾಣಕ್ಕಾಗಿ ಕೃಷಿ ವಿಜ್ಞಾನ ಕೇಂದ್ರದ ಸಲಹೆ ಪಡೆಯಿರಿ."))
    if g("S") is not None and g("S") < 10:
        extras.append(S("Sulphur is low: consider SSP instead of DAP, or gypsum.",
                        "सल्फर कम है, DAP की जगह SSP या जिप्सम पर विचार करें।",
                        "ಗಂಧಕ ಕಡಿಮೆ ಇದೆ, ಡಿಎಪಿ ಬದಲು ಎಸ್‌ಎಸ್‌ಪಿ ಅಥವಾ ಜಿಪ್ಸಂ ಬಳಸುವುದನ್ನು ಪರಿಗಣಿಸಿ."))
    if g("pH") is not None and g("pH") > 0:
        if g("pH") < 6.5:
            extras.append(S("Soil is acidic: apply agricultural lime (ask KVK for dose).",
                            "मिट्टी अम्लीय है, चूना डालें।",
                            "ಮಣ್ಣು ಆಮ್ಲೀಯವಾಗಿದೆ, ಸುಣ್ಣ ಹಾಕಿ."))
        elif g("pH") > 8.5:
            extras.append(S("Soil is alkaline: apply gypsum (ask KVK for dose).",
                            "मिट्टी क्षारीय है, जिप्सम डालें।",
                            "ಮಣ್ಣು ಕ್ಷಾರೀಯವಾಗಿದೆ, ಜಿಪ್ಸಂ ಹಾಕಿ."))
    if g("EC") is not None and g("EC") > 1.0:
        extras.append(S("Soil is salty (high EC): improve drainage, avoid salty water.",
                        "मिट्टी में नमक ज़्यादा है, पानी की निकासी ठीक करें।",
                        "ಮಣ್ಣಿನಲ್ಲಿ ಉಪ್ಪಿನ ಅಂಶ ಹೆಚ್ಚಾಗಿದೆ, ನೀರಿನ ಬಸಿಗಾಲುವೆ ಸರಿಪಡಿಸಿ."))
    if g("OC") is not None and g("OC") < 0.5:
        fym = f"{round(4 * acres, 1):g}"
        extras.append(S(f"Organic carbon is low: add about {fym} tonnes of farmyard manure/compost before sowing.",
                        f"जैविक कार्बन कम है, बुवाई से पहले लगभग {fym} टन गोबर की खाद डालें।",
                        f"ಸಾವಯವ ಇಂಗಾಲ ಕಡಿಮೆ ಇದೆ, ಬಿತ್ತನೆಗೆ ಮೊದಲು ಸುಮಾರು {fym} ಟನ್ ತಿಪ್ಪೆ ಗೊಬ್ಬರ ಹಾಕಿ."))

    return {"ratings": ratings, "rows": rows, "extras": extras,
            "total": sum(r["cost"] for r in rows),
            "urea_on": rows[0]["bags"] > 0}


def application_steps(crop_key, lang, urea_on):
    """[(stage text, what text)] in the given language."""
    l = L[lang]
    steps = []
    for i, (stage, frac) in enumerate(CROPS[crop_key]["plan"]):
        parts = []
        if i == 0:
            parts += [f"{l['all']} {l['dap']}", f"{l['all']} {l['mop']}"]
        if frac and urea_on:
            parts.append(f"{l['fr'][frac]} {l['urea']}")
        if parts:
            steps.append((stage[lang], l["apply"].format(what=join_list(parts, l["and_"]))))
    return steps


def voice_message(res, crop_key, acres, lang):
    l, crop = L[lang], CROPS[crop_key]
    r = res["ratings"]
    items = [f"{row['bags']:g} {l['bag']} {l[row['key']]}"
             for row in res["rows"] if row["key"] in BAG_KG and row["bags"] > 0]
    lines = [l["greet"],
             l["soil"].format(N=l["level"][r["N"]], P=l["level"][r["P"]], K=l["level"][r["K"]]),
             l["buy"].format(acres=f"{acres:g}", crop=crop[lang], items=join_list(items, l["and_"]))]
    lines += [e[lang] for e in res["extras"]]
    lines += [f"{stage}: {what}" for stage, what in application_steps(crop_key, lang, res["urea_on"])]
    lines.append(l["total"].format(n=f"{res['total']:,}"))
    return " ".join(lines)


@st.cache_data(show_spinner=False)
def speak(text, lang_code):
    from gtts import gTTS
    buf = io.BytesIO()
    gTTS(text=text, lang=lang_code).write_to_fp(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 5. LOOK & FEEL
# ---------------------------------------------------------------------------

CSS = """
<style>
#MainMenu, footer {visibility: hidden;}
.block-container {padding-top: 1.5rem; max-width: 880px;}
.hero {background: linear-gradient(135deg,#1b5e20 0%,#43a047 55%,#9ccc65 100%);
  color:#fff; border-radius:22px; padding:28px 30px; margin-bottom:22px;
  box-shadow:0 8px 24px rgba(27,94,32,.28); position:relative; overflow:hidden;}
.hero:after {content:"🌾"; position:absolute; right:18px; bottom:-18px; font-size:7.5rem; opacity:.18;}
.hero h1 {margin:0; font-size:2.2rem; font-weight:800; color:#fff;}
.hero .sub {font-size:1.05rem; opacity:.95; margin-top:4px;}
.hero .tags {margin-top:12px;}
.hero .tag {display:inline-block; background:rgba(255,255,255,.2); border-radius:999px;
  padding:4px 12px; margin:0 6px 6px 0; font-size:.85rem;}
.step {display:flex; align-items:center; gap:12px; margin:26px 0 10px;}
.step .n {background:#2e7d32; color:#fff; width:34px; height:34px; border-radius:50%;
  display:grid; place-items:center; font-weight:800;}
.step .t {font-size:1.3rem; font-weight:700;}
.card {background:#fff; color:#1f2d1f; border:1px solid #e3eee0; border-radius:16px;
  padding:16px 18px; margin-bottom:12px; box-shadow:0 2px 12px rgba(0,0,0,.07);}
.card h4 {margin:0 0 10px; color:#2e7d32; font-size:1.05rem;}
.kpi {text-align:center;}
.kpi .v {font-size:1.55rem; font-weight:800; color:#2e7d32;}
.kpi .l {font-size:.75rem; color:#607060; text-transform:uppercase; letter-spacing:.06em;}
.badge {display:inline-block; padding:2px 10px; border-radius:999px; color:#fff;
  font-size:.75rem; font-weight:700; margin-left:8px;}
.g-row {margin-bottom:16px;}
.g-head {display:flex; justify-content:space-between; font-weight:600; margin-bottom:6px;}
.trackwrap {position:relative; padding:4px 0;}
.track {display:flex; height:14px; border-radius:8px; overflow:hidden;}
.z1 {background:#ef9a9a;} .z2 {background:#ffe082;} .z3 {background:#a5d6a7;}
.mk {position:absolute; top:0; width:5px; height:22px; background:#1b5e20;
  border:2px solid #fff; border-radius:4px; transform:translateX(-50%);
  box-shadow:0 1px 4px rgba(0,0,0,.4);}
.scale {display:flex; justify-content:space-between; font-size:.7rem; color:#78907a; margin-top:2px;}
.chips {display:grid; grid-template-columns:repeat(auto-fit,minmax(120px,1fr)); gap:10px;}
.chip {border-radius:14px; padding:10px 12px; border:1px solid;}
.chip.ok {background:#e8f5e9; border-color:#a5d6a7;}
.chip.low {background:#ffebee; border-color:#ef9a9a;}
.chip.na {background:#f1f1f1; border-color:#d0d0d0;}
.chip .c1 {font-size:.78rem; color:#546e54;}
.chip .c2 {font-size:1.2rem; font-weight:800; color:#1f2d1f;}
.chip .c3 {font-size:.72rem; font-weight:700;}
.chip.ok .c3 {color:#2e7d32;} .chip.low .c3 {color:#c62828;} .chip.na .c3 {color:#777;}
table.plan {width:100%; border-collapse:collapse;}
table.plan th {text-align:left; font-size:.75rem; text-transform:uppercase; color:#607060;
  letter-spacing:.05em; padding:6px 8px; border-bottom:2px solid #e3eee0;}
table.plan td {padding:10px 8px; border-bottom:1px solid #eef3ec;}
table.plan tr:last-child td {border-bottom:none;}
.dot {display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:8px;}
.donutbox {display:flex; align-items:center; gap:24px; flex-wrap:wrap;}
.donut {width:150px; height:150px; border-radius:50%; display:grid; place-items:center;}
.hole {width:92px; height:92px; border-radius:50%; background:#fff; display:grid;
  place-items:center; font-weight:800; color:#2e7d32; font-size:1.05rem; text-align:center;}
.legend div {margin:4px 0; font-size:.92rem;}
.tl {border-left:3px solid #a5d6a7; margin-left:12px; padding-left:22px;}
.tl .it {position:relative; margin-bottom:16px;}
.tl .it:before {content:""; position:absolute; left:-31px; top:4px; width:14px; height:14px;
  border-radius:50%; background:#43a047; border:3px solid #fff; box-shadow:0 0 0 2px #43a047;}
.tl .when {font-weight:700; color:#1f2d1f;}
.tl .what {color:#1f2d1f;}
.tl .en {font-size:.82rem; color:#6f836f;}
.warn {background:#fff8e1; color:#4e3b00; border-left:5px solid #ffb300; border-radius:10px;
  padding:10px 14px; margin-bottom:8px;}
.voice {background:linear-gradient(135deg,#e8f5e9,#f1f8e9); color:#1f2d1f; border-radius:16px;
  padding:16px 18px; border:1px solid #c8e6c9; line-height:1.7; font-size:1.02rem;}
</style>
"""


def H(html):
    """Render HTML. Lines are stripped so Markdown never treats them as code blocks."""
    st.markdown("\n".join(s.strip() for s in html.splitlines() if s.strip()),
                unsafe_allow_html=True)


def step_header(n, title):
    H(f'<div class="step"><div class="n">{n}</div><div class="t">{title}</div></div>')


def kpi(value, label):
    return f'<div class="card kpi"><div class="v">{value}</div><div class="l">{label}</div></div>'


RATING_COLOR = {"Low": "#e53935", "Medium": "#fb8c00", "High": "#43a047"}


def gauge(title, key, value, rating):
    lo, hi = RANGES[key]
    scale = hi * 1.5
    w1, w2 = lo / scale * 100, (hi - lo) / scale * 100
    marker = ""
    shown = "not on card"
    if value is not None:
        shown = f"{value:g} kg/ha"
        marker = f'<div class="mk" style="left:{min(value / scale, 1) * 100:.1f}%"></div>'
    return (f'<div class="g-row"><div class="g-head"><span>{title}</span><span>{shown}'
            f'<span class="badge" style="background:{RATING_COLOR[rating]}">{rating}</span></span></div>'
            f'<div class="trackwrap"><div class="track"><div class="z1" style="width:{w1:.1f}%"></div>'
            f'<div class="z2" style="width:{w2:.1f}%"></div>'
            f'<div class="z3" style="width:{100 - w1 - w2:.1f}%"></div></div>{marker}</div>'
            f'<div class="scale"><span>Low &lt; {lo}</span><span>Medium</span><span>High &gt; {hi}</span></div></div>')


def donut(rows, total):
    acc, stops, legend = 0.0, [], []
    for r in rows:
        if r["cost"] <= 0 or total <= 0:
            continue
        pct = r["cost"] / total * 100
        stops.append(f"{FERT_COLOR[r['key']]} {acc:.2f}% {acc + pct:.2f}%")
        legend.append(f'<div><span class="dot" style="background:{FERT_COLOR[r["key"]]}"></span>'
                      f'{r["name"]} · ₹{r["cost"]:,} ({pct:.0f}%)</div>')
        acc += pct
    ring = ", ".join(stops) if stops else "#e0e0e0 0% 100%"
    return (f'<div class="donutbox"><div class="donut" style="background:conic-gradient({ring})">'
            f'<div class="hole">₹{total:,}</div></div><div class="legend">{"".join(legend)}</div></div>')


def bags_text(b):
    return "–" if b is None else f"{b:g}"


def plan_table(rows):
    body = "".join(
        f'<tr><td><span class="dot" style="background:{FERT_COLOR[r["key"]]}"></span>{r["name"]}</td>'
        f'<td>{r["kg"]} kg</td><td>{bags_text(r["bags"])}</td><td><b>₹{r["cost"]:,}</b></td></tr>'
        for r in rows)
    return (f'<table class="plan"><tr><th>Fertilizer</th><th>Quantity</th><th>Bags</th>'
            f'<th>Cost</th></tr>{body}</table>')


def micro_chips(soil):
    names = {"S": "Sulphur", "Zn": "Zinc", "B": "Boron", "Fe": "Iron", "Cu": "Copper", "Mn": "Manganese"}
    out = []
    for k, minimum in CRITICAL.items():
        v = soil.get(k)
        if v is None:
            cls, val, tag = "na", "–", "Not on card"
        elif v < minimum:
            cls, val, tag = "low", f"{v:g} ppm", f"LOW (need {minimum:g})"
        else:
            cls, val, tag = "ok", f"{v:g} ppm", "OK"
        out.append(f'<div class="chip {cls}"><div class="c1">{names[k]}</div>'
                   f'<div class="c2">{val}</div><div class="c3">{tag}</div></div>')
    return f'<div class="chips">{"".join(out)}</div>'


def timeline(crop_key, lang, urea_on):
    local = application_steps(crop_key, lang, urea_on)
    english = application_steps(crop_key, "en", urea_on)
    items = "".join(
        f'<div class="it"><div class="when">{lw}</div><div class="what">{lt}</div>'
        f'<div class="en">{ew} · {et}</div></div>'
        for (lw, lt), (ew, et) in zip(local, english))
    return f'<div class="tl">{items}</div>'


# ---------------------------------------------------------------------------
# 6. APP
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Mitti Mitra", page_icon="🌾", layout="centered")
H(CSS)
H("""<div class="hero"><h1>🌾 Mitti Mitra</h1>
<div class="sub">मिट्टी मित्र · ಮಣ್ಣಿನ ಮಿತ್ರ — your Soil Health Card, explained</div>
<div class="tags"><span class="tag">📷 Scan card</span><span class="tag">🧮 Exact bags &amp; cost</span>
<span class="tag">🔊 Hindi &amp; Kannada voice</span><span class="tag">12 crops</span></div></div>""")

ss = st.session_state
ss.setdefault("card", None)     # values as read from the card
ss.setdefault("ver", 0)         # bumps on each new card so input boxes refresh
ss.setdefault("show_plan", False)


def load_card(data):
    ss.card, ss.show_plan = dict(data), False
    ss.ver += 1


with st.sidebar:
    st.header("⚙️ Settings")
    lang = st.radio("Voice & advice language", VOICE_LANGS, format_func=lambda k: L[k]["name"],
                    horizontal=True)
    try:
        saved_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        saved_key = ""
    api_key = saved_key or st.text_input("Gemini API key", type="password")
    if saved_key:
        st.success("API key loaded")
    st.subheader("Local prices (₹)")
    prices = {
        "urea": st.number_input("Urea, 45 kg bag", min_value=0.0, value=DEFAULT_PRICES["urea"]),
        "dap": st.number_input("DAP, 50 kg bag", min_value=0.0, value=DEFAULT_PRICES["dap"]),
        "mop": st.number_input("MOP, 50 kg bag", min_value=0.0, value=DEFAULT_PRICES["mop"]),
        "zn": st.number_input("Zinc sulphate, per kg", min_value=0.0, value=DEFAULT_PRICES["zn"]),
    }

# ---- Step 1: card ----------------------------------------------------------
step_header(1, "Scan the Soil Health Card")
photo = st.file_uploader("Upload or click a photo of the card", type=["jpg", "jpeg", "png"])
c1, c2 = st.columns(2)
if c1.button("🔍 Read card with AI", disabled=photo is None, use_container_width=True):
    if not api_key:
        st.error("Add your Gemini API key in the sidebar.")
    else:
        with st.spinner("Reading the card..."):
            try:
                load_card(read_card(Image.open(io.BytesIO(photo.getvalue())), api_key))
            except Exception as e:
                st.error(f"Could not read the card: {e}. Try the sample card or a clearer photo.")
if c2.button("🧪 Use sample card (demo)", use_container_width=True):
    load_card(SAMPLE_CARD)
if photo:
    st.image(photo, width=300)

# ---- Steps 2-4 -------------------------------------------------------------
if ss.card:
    card = ss.card
    step_header(2, "Check the values (edit if needed)")
    st.caption("Leave a box empty if the value is not on the card.")
    soil, cols = {}, st.columns(4)
    for i, k in enumerate(SOIL_KEYS):
        v = card.get(k)
        soil[k] = cols[i % 4].number_input(
            LABELS[k], value=None if v is None else float(v), min_value=0.0,
            key=f"in_{k}_{ss.ver}")
    for n in "NPK":    # an edited value makes the printed rating on the card stale
        soil[f"{n}_rating"] = "" if soil[n] != card.get(n) else card.get(f"{n}_rating", "")

    step_header(3, "Your crop")
    k1, k2 = st.columns([3, 1])
    crop_key = k1.selectbox(
        "Crop", list(CROPS),
        format_func=lambda k: f"{CROPS[k]['emoji']}  {CROPS[k]['en']} · {CROPS[k]['hi']} · {CROPS[k]['kn']}")
    acres = k2.number_input("Land (acres)", min_value=0.25, value=1.0, step=0.25)

    if st.button("🌱 Get my fertilizer plan", type="primary", use_container_width=True):
        ss.show_plan = True

    if ss.show_plan:
        crop = CROPS[crop_key]
        res = recommend(soil, crop_key, acres, prices)
        r = res["ratings"]

        step_header(4, f"Your plan for {crop['emoji']} {crop['en']}")
        if any(soil[n] is None for n in "NPK"):
            st.info("N, P or K is missing, so that nutrient was treated as Medium.")

        k = st.columns(4)
        for col, (v, lab) in zip(k, [(f"₹{res['total']:,}", "Total cost"),
                                     (f"{acres:g}", "Acres"),
                                     (f"{sum(x['bags'] or 0 for x in res['rows']):g}", "Fertilizer bags"),
                                     (crop["emoji"], crop["en"].split(" (")[0])]):
            col.markdown(kpi(v, lab), unsafe_allow_html=True)

        H('<div class="card"><h4>🧪 Your soil vs healthy level</h4>'
          + gauge("Nitrogen · नाइट्रोजन · ಸಾರಜನಕ", "N", soil["N"], r["N"])
          + gauge("Phosphorus · फॉस्फोरस · ರಂಜಕ", "P", soil["P"], r["P"])
          + gauge("Potash · पोटाश · ಪೊಟ್ಯಾಶ್", "K", soil["K"], r["K"]) + "</div>")

        H(f'<div class="card"><h4>🛒 What to buy</h4>{plan_table(res["rows"])}</div>')
        H(f'<div class="card"><h4>💰 Where the money goes</h4>{donut(res["rows"], res["total"])}</div>')
        H(f'<div class="card"><h4>🔬 Micronutrients</h4>{micro_chips(soil)}</div>')

        for e in res["extras"]:
            H(f'<div class="warn">⚠️ {e["en"]}</div>')

        H(f'<div class="card"><h4>📅 When to apply</h4>{timeline(crop_key, lang, res["urea_on"])}</div>')

        st.subheader(f"🔊 {L[lang]['name']} voice advice")
        msg = voice_message(res, crop_key, acres, lang)
        H(f'<div class="voice">{msg}</div>')
        try:
            st.audio(speak(msg, L[lang]["tts"]), format="audio/mp3")
        except Exception as e:
            st.info(f"Voice needs internet and the gTTS package ({e}).")

st.divider()
st.caption("Prototype. Doses are general guidelines; confirm with your local KVK / "
           "state agricultural university before use.")

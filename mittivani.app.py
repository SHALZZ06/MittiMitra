"""
# ===== MittiMitra add-on: read aloud, no balloons, cleaner look =====
import io
import re

import streamlit as st
from gtts import gTTS

# Turns off balloons and snow everywhere in the app
st.balloons = lambda *args, **kwargs: None
st.snow = lambda *args, **kwargs: None

VOICES = {
    "English": "en", "हिन्दी": "hi", "मराठी": "mr", "বাংলা": "bn",
    "தமிழ்": "ta", "తెలుగు": "te", "ગુજરાતી": "gu", "ಕನ್ನಡ": "kn",
    "മലയാളം": "ml", "ਪੰਜਾਬੀ": "pa",
}


@st.cache_data(show_spinner=False, max_entries=100)
def make_audio(text, lang):
    buffer = io.BytesIO()
    gTTS(text=text, lang=lang).write_to_fp(buffer)
    return buffer.getvalue()


def read_aloud(text, language="English"):
    """Shows an audio player for the text. The text must already be in that language."""
    clean = re.sub(r"<[^>]+>|[*_#`>|]", " ", str(text))
    clean = re.sub(r"[ \t]+", " ", clean).strip()
    if not clean:
        return
    try:
        with st.spinner("Preparing audio..."):
            audio = make_audio(clean, VOICES.get(language, "en"))
    except Exception:
        st.info("Audio is not available right now. Please try again in a moment.")
        return
    st.caption("🔊 Listen")
    st.audio(audio, format="audio/mp3")


def clean_style():
    st.markdown(
        """
        <style>
        footer {visibility: hidden;}
        .block-container {max-width: 760px; padding-top: 3.5rem;}
        .stButton > button {width: 100%; border-radius: 10px; min-height: 3rem;}
        </style>
        """,
        unsafe_allow_html=True,
    )
# ===== end of add-on =====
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
# 5. LOOK & FEEL  (pure HTML / CSS / SVG - no extra libraries)
# ---------------------------------------------------------------------------

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;600;800&family=Noto+Sans+Devanagari:wght@400;600&family=Noto+Sans+Kannada:wght@400;600&display=swap');
.stApp {background: linear-gradient(180deg,#f3faf0 0%,#e6f4df 100%) fixed;
  font-family:'Poppins','Noto Sans Devanagari','Noto Sans Kannada',sans-serif;}
section[data-testid="stSidebar"] {background: linear-gradient(180deg,#e8f5e9,#dcedc8);}
[data-testid="stHeading"] *, [data-testid="stCaptionContainer"] *, [data-testid="stWidgetLabel"] * {color:#1f2d1f !important;}
#MainMenu, footer {visibility:hidden;}
.block-container {padding-top:1.2rem; max-width:900px;}

@keyframes fadeUp {from {opacity:0; transform:translateY(18px);} to {opacity:1; transform:none;}}
@keyframes floaty {0%,100% {transform:translateY(0) rotate(0);} 50% {transform:translateY(-14px) rotate(8deg);}}
@keyframes shift {0% {background-position:0% 50%;} 50% {background-position:100% 50%;} 100% {background-position:0% 50%;}}
@keyframes grow {from {width:0;}}
@keyframes ringIn {from {stroke-dashoffset:326.73;}}
@keyframes pop {from {opacity:0; transform:translateY(-16px) scale(.6);} to {opacity:1; transform:none;}}
@keyframes eq {0%,100% {height:6px;} 50% {height:34px;}}
@keyframes pulse {0%,100% {box-shadow:0 0 0 0 rgba(67,160,71,.5);} 50% {box-shadow:0 0 0 10px rgba(67,160,71,0);}}

/* ---------- hero ---------- */
.hero {position:relative; overflow:hidden; color:#fff; border-radius:26px; padding:34px 32px 56px; margin-bottom:22px;
  background:linear-gradient(120deg,#1b5e20,#2e7d32,#7cb342,#2e7d32); background-size:300% 300%;
  animation:shift 12s ease infinite; box-shadow:0 12px 32px rgba(27,94,32,.35);}
.hero h1 {margin:0; font-size:2.5rem; font-weight:800; color:#fff; letter-spacing:-.5px; text-shadow:0 2px 8px rgba(0,0,0,.25);}
.hero .sub {font-size:1.05rem; opacity:.96; margin-top:6px;}
.hero .tags {margin-top:14px;}
.hero .tag {display:inline-block; background:rgba(255,255,255,.22); backdrop-filter:blur(4px); border-radius:999px;
  padding:5px 14px; margin:0 6px 6px 0; font-size:.85rem; border:1px solid rgba(255,255,255,.35);}
.hero .fl {position:absolute; font-size:2rem; opacity:.55; animation:floaty 5s ease-in-out infinite;}
.hero .wave {position:absolute; left:0; bottom:-1px; width:100%; height:44px;}
.sun {position:absolute; right:26px; top:18px; font-size:3.4rem; animation:floaty 7s ease-in-out infinite;
  filter:drop-shadow(0 0 18px rgba(255,235,59,.9));}

/* ---------- how it works ---------- */
.how {display:flex; align-items:stretch; justify-content:center; gap:8px; flex-wrap:wrap; margin-bottom:6px;}
.hw {flex:1; min-width:150px; background:#fff; border-radius:18px; padding:16px 12px; text-align:center;
  box-shadow:0 4px 16px rgba(0,0,0,.08); border:1px solid #e3eee0; animation:fadeUp .6s both; color:#1f2d1f;}
.hw .hi {font-size:2.4rem; animation:floaty 4s ease-in-out infinite;}
.hw b {display:block; color:#2e7d32; margin-top:4px;}
.hw span {font-size:.8rem; color:#607060;}
.arr {align-self:center; font-size:1.6rem; color:#43a047; font-weight:800;}

/* ---------- section headers ---------- */
.step {display:flex; align-items:center; gap:12px; margin:28px 0 12px; animation:fadeUp .5s both;}
.step .n {background:linear-gradient(135deg,#2e7d32,#9ccc65); color:#fff; width:38px; height:38px; border-radius:50%;
  display:grid; place-items:center; font-weight:800; box-shadow:0 4px 10px rgba(46,125,50,.4); animation:pulse 2.4s infinite;}
.step .t {font-size:1.35rem; font-weight:800; color:#1b3d1f;}

/* ---------- cards ---------- */
.card {background:#fff; color:#1f2d1f; border:1px solid #e3eee0; border-radius:18px; padding:16px 18px; margin-bottom:12px;
  box-shadow:0 3px 14px rgba(0,0,0,.07); animation:fadeUp .6s both; transition:transform .2s, box-shadow .2s;}
.card:hover {transform:translateY(-3px); box-shadow:0 10px 24px rgba(46,125,50,.18);}
.card h4 {margin:0 0 12px; color:#2e7d32; font-size:1.05rem; font-weight:700;}
.center {text-align:center;}
.tiny {font-size:.74rem; color:#78907a; margin-top:6px;}
.grid2 {display:grid; grid-template-columns:1fr 1fr; gap:12px;}
@media (max-width:680px) {.grid2 {grid-template-columns:1fr;} .hero h1 {font-size:1.9rem;}}

/* ---------- KPI tiles ---------- */
.kpi {border-radius:18px; padding:14px 10px; text-align:center; color:#fff; animation:fadeUp .6s both;
  box-shadow:0 6px 16px rgba(0,0,0,.18); transition:transform .2s;}
.kpi:hover {transform:translateY(-4px) scale(1.02);}
.kpi .ki {font-size:1.5rem;} .kpi .v {font-size:1.45rem; font-weight:800;}
.kpi .l {font-size:.7rem; text-transform:uppercase; letter-spacing:.07em; opacity:.92;}
.k1 {background:linear-gradient(135deg,#2e7d32,#66bb6a);} .k2 {background:linear-gradient(135deg,#ef6c00,#ffb74d);}
.k3 {background:linear-gradient(135deg,#6a1b9a,#ba68c8);} .k4 {background:linear-gradient(135deg,#00838f,#4dd0e1);}

/* ---------- crop card + field ---------- */
.cropcard {display:flex; gap:18px; align-items:center; flex-wrap:wrap;}
.bigemoji {font-size:3.6rem; width:96px; height:96px; border-radius:50%; display:grid; place-items:center;
  background:radial-gradient(circle,#f1f8e9,#c5e1a5); box-shadow:inset 0 0 0 4px #fff, 0 4px 12px rgba(0,0,0,.15);
  animation:floaty 5s ease-in-out infinite;}
.cc-name {font-size:1.4rem; font-weight:800; color:#1b3d1f;} .cc-sub {color:#607060; margin-bottom:8px;}
.dose {display:flex; align-items:center; gap:8px; margin:4px 0; min-width:230px;}
.dose .dl {width:16px; font-weight:800; color:#2e5d34;} .dose .dv {width:34px; font-size:.85rem; color:#455;}
.dt, .mb-t {flex:1; height:10px; background:#edf3ea; border-radius:6px; overflow:hidden;}
.df, .mb-f {height:100%; border-radius:6px; animation:grow 1.1s ease-out;}
.field {display:grid; grid-template-columns:repeat(auto-fill,minmax(34px,1fr)); gap:5px;
  background:repeating-linear-gradient(0deg,#8d6e63 0 6px,#795548 6px 12px); padding:10px; border-radius:12px;}
.tile {text-align:center; font-size:1.2rem; background:rgba(255,255,255,.18); border-radius:8px; padding:3px 0; animation:pop .5s both;}

/* ---------- gauges, meters, chips ---------- */
.g-row {margin-bottom:16px;}
.g-head {display:flex; justify-content:space-between; flex-wrap:wrap; font-weight:600; margin-bottom:6px;}
.badge {display:inline-block; padding:2px 10px; border-radius:999px; color:#fff; font-size:.72rem; font-weight:700; margin-left:8px;}
.trackwrap {position:relative; padding:4px 0;}
.track {display:flex; height:14px; border-radius:8px; overflow:hidden;}
.z1 {background:#ef9a9a;} .z2 {background:#ffe082;} .z3 {background:#a5d6a7;}
.mk {position:absolute; top:0; width:6px; height:22px; background:#1b5e20; border:2px solid #fff; border-radius:4px;
  transform:translateX(-50%); box-shadow:0 1px 5px rgba(0,0,0,.45);}
.scale {display:flex; justify-content:space-between; font-size:.7rem; color:#78907a; margin-top:2px;}
.phbar {position:relative; height:16px; border-radius:9px; margin:22px 0 4px;
  background:linear-gradient(90deg,#e53935 0%,#fb8c00 20%,#fdd835 35%,#66bb6a 50%,#26a69a 62%,#42a5f5 80%,#7e57c2 100%);}
.phpin {position:absolute; top:-22px; transform:translateX(-50%); font-size:.72rem; font-weight:800; color:#1b3d1f;
  text-align:center;} .phpin:after {content:"▼"; display:block; font-size:.8rem; line-height:.7;}
.mb {margin-top:12px;} .mb-h {display:flex; justify-content:space-between; font-size:.88rem; font-weight:600; margin-bottom:4px;}
.chips {display:grid; grid-template-columns:repeat(auto-fit,minmax(125px,1fr)); gap:10px;}
.chip {border-radius:14px; padding:10px 12px; border:1px solid; transition:transform .2s;} .chip:hover {transform:scale(1.04);}
.chip.ok {background:#e8f5e9; border-color:#a5d6a7;} .chip.low {background:#ffebee; border-color:#ef9a9a;}
.chip.na {background:#f1f1f1; border-color:#d0d0d0;}
.chip .c1 {font-size:.78rem; color:#546e54;} .chip .c2 {font-size:1.15rem; font-weight:800; color:#1f2d1f;}
.chip .c3 {font-size:.7rem; font-weight:700; margin-bottom:4px;}
.chip.ok .c3 {color:#2e7d32;} .chip.low .c3 {color:#c62828;} .chip.na .c3 {color:#777;}
.chip .mb-t {height:6px;}

/* ---------- buying table, bags, donut ---------- */
table.plan {width:100%; border-collapse:collapse;}
table.plan th {text-align:left; font-size:.72rem; text-transform:uppercase; color:#607060; letter-spacing:.05em;
  padding:6px 8px; border-bottom:2px solid #e3eee0;}
table.plan td {padding:10px 8px; border-bottom:1px solid #eef3ec;} table.plan tr:last-child td {border-bottom:none;}
.dot {display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:8px;}
.shelf-row {display:flex; align-items:center; gap:14px; padding:10px 0; border-bottom:2px dashed #e3eee0; flex-wrap:wrap;}
.shelf-row:last-child {border-bottom:none;} .shelf-name {width:150px; font-weight:700;}
.shelf-name small {font-weight:400; color:#607060;} .bags {display:flex; gap:6px; flex-wrap:wrap; align-items:flex-end;}
.bag {position:relative; overflow:hidden; width:42px; height:56px; border-radius:6px 6px 10px 10px; animation:pop .5s both;
  background-image:linear-gradient(180deg,rgba(255,255,255,.35),rgba(0,0,0,.14)); box-shadow:0 3px 6px rgba(0,0,0,.25);}
.bag:before {content:""; position:absolute; top:5px; left:4px; right:4px; border-top:2px dashed rgba(255,255,255,.75);}
.bag span {display:block; width:42px; text-align:center; margin-top:24px; font-size:.62rem; font-weight:800; color:#fff;}
.bag.half {width:21px; border-radius:6px 0 0 10px;}
.none {color:#2e7d32; font-weight:600;}
.donutbox {display:flex; align-items:center; gap:24px; flex-wrap:wrap;}
.donut {width:160px; height:160px; border-radius:50%; display:grid; place-items:center; box-shadow:0 6px 16px rgba(0,0,0,.18);}
.hole {width:100px; height:100px; border-radius:50%; background:#fff; display:grid; place-items:center;
  font-weight:800; color:#2e7d32; font-size:1.1rem; text-align:center;}
.legend div {margin:5px 0; font-size:.92rem;}

/* ---------- timeline ---------- */
.split {display:flex; height:30px; border-radius:15px; overflow:hidden; margin:6px 0 18px; box-shadow:inset 0 2px 5px rgba(0,0,0,.2);}
.seg {display:grid; place-items:center; color:#fff; font-weight:700; font-size:.82rem; animation:grow 1.1s ease-out;}
.tl {border-left:4px solid #a5d6a7; margin-left:12px; padding-left:24px;}
.tl .it {position:relative; margin-bottom:18px; background:#f6fbf3; border-radius:12px; padding:10px 14px;}
.tl .it:before {content:"🌱"; position:absolute; left:-43px; top:6px; font-size:1.1rem; background:#fff; border-radius:50%;
  width:30px; height:30px; display:grid; place-items:center; box-shadow:0 0 0 3px #66bb6a;}
.tl .when {font-weight:800; color:#1b3d1f;} .tl .what {color:#1f2d1f;} .tl .en {font-size:.8rem; color:#6f836f;}
.warn {background:#fff8e1; color:#4e3b00; border-left:5px solid #ffb300; border-radius:12px; padding:10px 14px;
  margin-bottom:8px; animation:fadeUp .5s both;}

/* ---------- voice ---------- */
.voice {background:linear-gradient(135deg,#e8f5e9,#f1f8e9); color:#1f2d1f; border-radius:18px; padding:18px 20px;
  border:1px solid #c8e6c9; line-height:1.8; font-size:1.02rem; box-shadow:0 4px 14px rgba(0,0,0,.08);}
.eq {display:flex; align-items:flex-end; gap:4px; height:36px; margin-bottom:10px;}
.eq i {display:block; width:6px; border-radius:3px; background:linear-gradient(#66bb6a,#2e7d32); animation:eq 1s ease-in-out infinite;}
.eq i:nth-child(2n) {animation-delay:.15s;} .eq i:nth-child(3n) {animation-delay:.3s;} .eq i:nth-child(5n) {animation-delay:.45s;}

/* ---------- Streamlit buttons ---------- */
div.stButton > button {border-radius:14px; font-weight:700; transition:all .2s; box-shadow:0 3px 10px rgba(0,0,0,.12);}
div.stButton > button:hover {transform:translateY(-2px); box-shadow:0 8px 18px rgba(46,125,50,.35);}
div.stButton > button[kind="secondary"], div.stButton > button[data-testid="stBaseButton-secondary"]
  {background:#fff; color:#2e7d32; border:2px solid #a5d6a7;}
div.stButton > button[kind="primary"], div.stButton > button[data-testid="stBaseButton-primary"]
  {background:linear-gradient(135deg,#2e7d32,#7cb342); color:#fff; border:0; font-size:1.05rem; padding:.6rem 1rem;}
</style>
"""


def H(html):
    """Render HTML. Lines are stripped so Markdown never treats them as code blocks."""
    st.markdown("\n".join(s.strip() for s in html.splitlines() if s.strip()),
                unsafe_allow_html=True)


def step_header(n, title):
    H(f'<div class="step"><div class="n">{n}</div><div class="t">{title}</div></div>')


def kpi(value, label, icon, cls):
    return (f'<div class="kpi {cls}"><div class="ki">{icon}</div><div class="v">{value}</div>'
            f'<div class="l">{label}</div></div>')


HERO = """
<div class="hero"><div class="sun">☀️</div>
<span class="fl" style="left:52%;top:16%">🌱</span><span class="fl" style="left:68%;top:52%;animation-delay:1s">🚜</span>
<span class="fl" style="left:40%;top:60%;animation-delay:2s">💧</span><span class="fl" style="left:82%;top:30%;animation-delay:.5s">🌾</span>
<h1>🌾 Mitti Mitra</h1>
<div class="sub">मिट्टी मित्र · ಮಣ್ಣಿನ ಮಿತ್ರ — your Soil Health Card, explained</div>
<div class="tags"><span class="tag">📸 Scan card</span><span class="tag">🧮 Exact bags &amp; cost</span>
<span class="tag">🔊 Hindi &amp; Kannada voice</span><span class="tag">🌽 12 crops</span></div>
<svg class="wave" viewBox="0 0 1200 60" preserveAspectRatio="none"><path d="M0,30 C150,60 350,0 600,30 C850,60 1050,0 1200,30 L1200,60 L0,60Z" fill="#eef7e9"/></svg></div>
"""

HOW = """
<div class="how">
<div class="hw"><div class="hi">📸</div><b>Scan · स्कैन · ಸ್ಕ್ಯಾನ್</b><span>Photo of your Soil Health Card</span></div><div class="arr">➜</div>
<div class="hw" style="animation-delay:.15s"><div class="hi">🔬</div><b>Analyse · जांच · ತಪಾಸಣೆ</b><span>AI reads the soil values</span></div><div class="arr">➜</div>
<div class="hw" style="animation-delay:.3s"><div class="hi">🔊</div><b>Advise · सलाह · ಸಲಹೆ</b><span>Bags, cost, timing &amp; voice</span></div>
</div>
"""

# ---- soil health score ------------------------------------------------------
LEVELS = [("#43a047", "💚", S("Healthy soil", "स्वस्थ मिट्टी", "ಆರೋಗ್ಯಕರ ಮಣ್ಣು")),
          ("#fb8c00", "🟠", S("Needs attention", "ध्यान चाहिए", "ಗಮನ ಬೇಕು")),
          ("#e53935", "🔴", S("Needs care", "देखभाल ज़रूरी", "ಆರೈಕೆ ಬೇಕು"))]


def soil_score(soil, ratings):
    pts = [0 if ratings[n] == "Low" else 1 for n in "NPK" if soil.get(n) is not None]
    pts += [1 if soil[k] >= m else 0 for k, m in CRITICAL.items() if soil.get(k) is not None]
    if soil.get("pH"):
        pts.append(1 if 6.5 <= soil["pH"] <= 8.5 else 0)
    if soil.get("EC") is not None:
        pts.append(1 if soil["EC"] <= 1.0 else 0)
    if soil.get("OC") is not None:
        pts.append(1 if soil["OC"] >= .75 else (.7 if soil["OC"] >= .5 else 0))
    return round(100 * sum(pts) / len(pts)) if pts else None


def ring(score):
    color = LEVELS[0 if score >= 75 else 1 if score >= 50 else 2][0]
    c = 326.73                                   # circumference of r=52
    return (f'<svg viewBox="0 0 140 140" width="160" height="160">'
            f'<circle cx="70" cy="70" r="52" fill="none" stroke="#e8efe6" stroke-width="14"/>'
            f'<circle cx="70" cy="70" r="52" fill="none" stroke="{color}" stroke-width="14" stroke-linecap="round" '
            f'stroke-dasharray="{c}" stroke-dashoffset="{c * (1 - score / 100):.1f}" transform="rotate(-90 70 70)" '
            f'style="animation:ringIn 1.5s ease-out"/>'
            f'<text x="70" y="70" text-anchor="middle" font-size="32" font-weight="800" fill="#1f2d1f">{score}</text>'
            f'<text x="70" y="90" text-anchor="middle" font-size="11" fill="#607060">out of 100</text></svg>')


RADAR = [("N", 280), ("P", 23), ("K", 118), ("S", 10), ("Zn", .6), ("B", .5), ("Fe", 4.5), ("OC", .5)]


def radar(soil):
    n, cx, cy, rad = len(RADAR), 150, 150, 100

    def pt(i, frac):
        a = math.radians(-90 + i * 360 / n)
        return cx + rad * frac * math.cos(a), cy + rad * frac * math.sin(a)

    def poly(fracs):
        return " ".join("%.1f,%.1f" % pt(i, f) for i, f in enumerate(fracs))

    grid = "".join(f'<polygon points="{poly([f] * n)}" fill="none" stroke="#d6e4d3"/>' for f in (1 / 3, 2 / 3, 1))
    spokes = "".join('<line x1="150" y1="150" x2="%.1f" y2="%.1f" stroke="#e3eee0"/>' % pt(i, 1) for i in range(n))
    mine = [min((soil.get(k) or 0) / thr, 1.5) / 1.5 for k, thr in RADAR]
    dots = "".join('<circle cx="%.1f" cy="%.1f" r="4" fill="#2e7d32" stroke="#fff" stroke-width="2"/>' % pt(i, f)
                   for i, f in enumerate(mine))
    labels = "".join('<text x="%.1f" y="%.1f" text-anchor="middle" dominant-baseline="middle" font-size="12" '
                     'font-weight="700" fill="#2e5d34">%s</text>' % (*pt(i, 1.2), k) for i, (k, _) in enumerate(RADAR))
    return (f'<svg viewBox="0 0 300 300" width="100%" style="max-width:290px">{grid}{spokes}'
            f'<polygon points="{poly([1 / 1.5] * n)}" fill="none" stroke="#ef6c00" stroke-width="2" stroke-dasharray="5 4"/>'
            f'<polygon points="{poly(mine)}" fill="rgba(67,160,71,.38)" stroke="#2e7d32" stroke-width="2.5"/>{dots}{labels}</svg>')


# ---- meters -----------------------------------------------------------------
RATING_COLOR = {"Low": "#e53935", "Medium": "#fb8c00", "High": "#43a047"}


def gauge(title, key, value, rating):
    lo, hi = RANGES[key]
    scale = hi * 1.5
    w1, w2 = lo / scale * 100, (hi - lo) / scale * 100
    marker, shown = "", "not on card"
    if value is not None:
        shown = f"{value:g} kg/ha"
        marker = f'<div class="mk" style="left:{min(value / scale, 1) * 100:.1f}%"></div>'
    return (f'<div class="g-row"><div class="g-head"><span>{title}</span><span>{shown}'
            f'<span class="badge" style="background:{RATING_COLOR[rating]}">{rating}</span></span></div>'
            f'<div class="trackwrap"><div class="track"><div class="z1" style="width:{w1:.1f}%"></div>'
            f'<div class="z2" style="width:{w2:.1f}%"></div>'
            f'<div class="z3" style="width:{100 - w1 - w2:.1f}%"></div></div>{marker}</div>'
            f'<div class="scale"><span>Low &lt; {lo}</span><span>Medium</span><span>High &gt; {hi}</span></div></div>')


def mini_bar(label, pct, color, text):
    return (f'<div class="mb"><div class="mb-h"><span>{label}</span><span>{text}</span></div>'
            f'<div class="mb-t"><div class="mb-f" style="width:{pct:.0f}%;background:{color}"></div></div></div>')


def soil_meters(soil):
    out = []
    ph = soil.get("pH")
    if ph:
        word = ("Acidic" if ph < 6.5 else "Neutral" if ph <= 7.5 else "Slightly alkaline" if ph <= 8.5 else "Alkaline")
        pos = min(max((ph - 4) / 6, 0), 1) * 100
        out.append(f'<div class="mb-h"><span>pH · {word}</span><span>{ph:g}</span></div>'
                   f'<div class="phbar"><div class="phpin" style="left:{pos:.0f}%">{ph:g}</div></div>'
                   f'<div class="scale"><span>4 acidic</span><span>7 neutral</span><span>10 alkaline</span></div>')
    ec = soil.get("EC")
    if ec is not None:
        ok = ec <= 1.0
        out.append(mini_bar("Salts (EC)", min(ec / 2, 1) * 100, "#43a047" if ok else "#e53935",
                            f"{ec:g} dS/m · {'Normal' if ok else 'Salty'}"))
    oc = soil.get("OC")
    if oc is not None:
        col, word = ("#43a047", "Good") if oc >= .75 else ("#fb8c00", "Medium") if oc >= .5 else ("#e53935", "Low")
        out.append(mini_bar("Organic carbon", min(oc / 1.0, 1) * 100, col, f"{oc:g}% · {word}"))
    return "".join(out) or '<div class="tiny">pH, EC and OC were not on the card.</div>'


def micro_chips(soil):
    names = {"S": "🟡 Sulphur", "Zn": "⚪ Zinc", "B": "🧪 Boron", "Fe": "🟤 Iron", "Cu": "🟠 Copper", "Mn": "🟣 Manganese"}
    out = []
    for k, minimum in CRITICAL.items():
        v = soil.get(k)
        if v is None:
            cls, val, tag, pct, col = "na", "–", "Not on card", 0, "#bbb"
        elif v < minimum:
            cls, val, tag, pct, col = "low", f"{v:g} ppm", f"LOW (need {minimum:g})", v / (2 * minimum) * 100, "#e53935"
        else:
            cls, val, tag, pct, col = "ok", f"{v:g} ppm", "OK", min(v / (2 * minimum), 1) * 100, "#43a047"
        out.append(f'<div class="chip {cls}"><div class="c1">{names[k]}</div><div class="c2">{val}</div>'
                   f'<div class="c3">{tag}</div><div class="mb-t"><div class="mb-f" '
                   f'style="width:{pct:.0f}%;background:{col}"></div></div></div>')
    return f'<div class="chips">{"".join(out)}</div>'


# ---- crop, field, bags, money -----------------------------------------------
def crop_card(crop, acres):
    bars = "".join(
        f'<div class="dose"><span class="dl">{n}</span><div class="dt"><div class="df" '
        f'style="width:{crop[n] / 250 * 100:.0f}%;background:{c}"></div></div><span class="dv">{crop[n]}</span></div>'
        for n, c in (("N", "#43a047"), ("P", "#fb8c00"), ("K", "#8e24aa")))
    tiles = min(math.ceil(acres / 0.25), 32)
    field = "".join(f'<span class="tile" style="animation-delay:{i * 0.03:.2f}s">{crop["emoji"]}</span>'
                    for i in range(tiles))
    note = "Each tile = ¼ acre" + (" (first 32 shown)" if math.ceil(acres / 0.25) > 32 else "")
    return (f'<div class="grid2"><div class="card cropcard"><div class="bigemoji">{crop["emoji"]}</div>'
            f'<div><div class="cc-name">{crop["en"]}</div><div class="cc-sub">{crop["hi"]} · {crop["kn"]}</div>'
            f'<div class="tiny" style="margin:0 0 4px">Standard dose, kg per hectare</div>{bars}</div></div>'
            f'<div class="card"><h4>🚜 Your field · {acres:g} acre</h4><div class="field">{field}</div>'
            f'<div class="tiny">{note}</div></div></div>')


def bag_shelf(rows):
    short = {"urea": "UREA", "dap": "DAP", "mop": "MOP"}
    out = []
    for r in rows:
        if r["key"] not in BAG_KG:
            continue
        b, col = r["bags"], FERT_COLOR[r["key"]]
        if b <= 0:
            items = '<span class="none">Not needed ✅</span>'
        else:
            full, half = int(b), (b - int(b)) >= 0.5
            items = "".join(f'<div class="bag" style="background-color:{col};animation-delay:{i * .07:.2f}s">'
                            f'<span>{short[r["key"]]}</span></div>' for i in range(min(full, 12)))
            if full > 12:
                items += f'<b>+{full - 12}</b>'
            if half:
                items += (f'<div class="bag half" style="background-color:{col};animation-delay:{full * .07:.2f}s">'
                          f'<span>{short[r["key"]]}</span></div>')
        out.append(f'<div class="shelf-row"><div class="shelf-name">{r["name"]}<br><small>{b:g} bags · {r["kg"]} kg</small>'
                   f'</div><div class="bags">{items}</div></div>')
    return "".join(out)


def bags_text(b):
    return "–" if b is None else f"{b:g}"


def plan_table(rows):
    body = "".join(
        f'<tr><td><span class="dot" style="background:{FERT_COLOR[r["key"]]}"></span>{r["name"]}</td>'
        f'<td>{r["kg"]} kg</td><td>{bags_text(r["bags"])}</td><td><b>₹{r["cost"]:,}</b></td></tr>' for r in rows)
    return (f'<table class="plan"><tr><th>Fertilizer</th><th>Quantity</th><th>Bags</th><th>Cost</th></tr>{body}</table>')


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
    ring_css = ", ".join(stops) if stops else "#e0e0e0 0% 100%"
    return (f'<div class="donutbox"><div class="donut" style="background:conic-gradient({ring_css})">'
            f'<div class="hole">₹{total:,}</div></div><div class="legend">{"".join(legend)}</div></div>')


# ---- timeline ---------------------------------------------------------------
def urea_split(crop_key, urea_on):
    plan = [f for _, f in CROPS[crop_key]["plan"] if f]
    if not urea_on or len(plan) < 2:
        return ""
    shades = ["#1b5e20", "#388e3c", "#66bb6a", "#9ccc65"]
    segs = "".join(f'<div class="seg" style="flex:{f};background:{shades[i % 4]}">{f * 100:.0f}%</div>'
                   for i, f in enumerate(plan))
    return f'<div class="tiny" style="margin:0 0 2px">Urea split across the season</div><div class="split">{segs}</div>'


def timeline(crop_key, lang, urea_on):
    local = application_steps(crop_key, lang, urea_on)
    english = application_steps(crop_key, "en", urea_on)
    items = "".join(
        f'<div class="it"><div class="when">{lw}</div><div class="what">{lt}</div><div class="en">{ew} · {et}</div></div>'
        for (lw, lt), (ew, et) in zip(local, english))
    return f'{urea_split(crop_key, urea_on)}<div class="tl">{items}</div>'


# ---------------------------------------------------------------------------
# 6. APP
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Mitti Mitra", page_icon="🌾", layout="centered")
H(CSS)
H(HERO)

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
if not ss.card:
    H(HOW)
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
            LABELS[k], value=None if v is None else float(v), min_value=0.0, key=f"in_{k}_{ss.ver}")
    for n in "NPK":    # an edited value makes the printed rating on the card stale
        soil[f"{n}_rating"] = "" if soil[n] != card.get(n) else card.get(f"{n}_rating", "")

    step_header(3, "Your crop")
    k1, k2 = st.columns([3, 1])
    crop_key = k1.selectbox(
        "Crop", list(CROPS),
        format_func=lambda k: f"{CROPS[k]['emoji']}  {CROPS[k]['en']} · {CROPS[k]['hi']} · {CROPS[k]['kn']}")
    acres = k2.number_input("Land (acres)", min_value=0.25, value=1.0, step=0.25)
    crop = CROPS[crop_key]
    H(crop_card(crop, acres))

    if st.button("🌱 Get my fertilizer plan", type="primary", use_container_width=True):
        ss.show_plan = True
        st.balloons()

    if ss.show_plan:
        res = recommend(soil, crop_key, acres, prices)
        r = res["ratings"]
        score = soil_score(soil, r)

        step_header(4, f"Your plan for {crop['emoji']} {crop['en']}")
        if any(soil[n] is None for n in "NPK"):
            st.info("N, P or K is missing, so that nutrient was treated as Medium.")

        tiles = [(f"₹{res['total']:,}", "Total cost", "💰", "k1"),
                 (f"₹{res['total'] / acres:,.0f}", "Cost per acre", "📐", "k2"),
                 (f"{sum(x['bags'] or 0 for x in res['rows']):g}", "Fertilizer bags", "🛍️", "k3"),
                 (f"{score}/100" if score is not None else "–", "Soil health", "🌱", "k4")]
        for col, t in zip(st.columns(4), tiles):
            col.markdown(kpi(*t), unsafe_allow_html=True)

        ring_card = ""
        if score is not None:
            color, emoji, names = LEVELS[0 if score >= 75 else 1 if score >= 50 else 2]
            ring_card = (f'<div class="card center"><h4>🌱 Soil health score</h4>{ring(score)}'
                         f'<div style="font-weight:800;color:{color}">{emoji} {names["en"]}</div>'
                         f'<div class="tiny">{names["hi"]} · {names["kn"]}</div></div>')
        H(f'<div class="grid2">{ring_card}<div class="card center"><h4>🕸️ Nutrient radar</h4>{radar(soil)}'
          f'<div class="tiny">Green area = your soil · dashed line = healthy minimum</div></div></div>')

        H('<div class="card"><h4>🧪 Main nutrients vs healthy level</h4>'
          + gauge("Nitrogen · नाइट्रोजन · ಸಾರಜನಕ", "N", soil["N"], r["N"])
          + gauge("Phosphorus · फॉस्फोरस · ರಂಜಕ", "P", soil["P"], r["P"])
          + gauge("Potash · पोटाश · ಪೊಟ್ಯಾಶ್", "K", soil["K"], r["K"]) + "</div>")
        H(f'<div class="card"><h4>⚗️ pH, salts &amp; organic carbon</h4>{soil_meters(soil)}</div>')
        H(f'<div class="card"><h4>🔬 Micronutrients</h4>{micro_chips(soil)}</div>')

        H(f'<div class="card"><h4>🛒 What to buy</h4>{bag_shelf(res["rows"])}{plan_table(res["rows"])}</div>')
        H(f'<div class="card"><h4>💰 Where the money goes</h4>{donut(res["rows"], res["total"])}</div>')

        for e in res["extras"]:
            H(f'<div class="warn">⚠️ {e["en"]}</div>')

        H(f'<div class="card"><h4>📅 When to apply</h4>{timeline(crop_key, lang, res["urea_on"])}</div>')

        st.subheader(f"🔊 {L[lang]['name']} voice advice")
        msg = voice_message(res, crop_key, acres, lang)
        H(f'<div class="voice"><div class="eq">{"<i></i>" * 14}</div>{msg}</div>')
        try:
            st.audio(speak(msg, L[lang]["tts"]), format="audio/mp3")
        except Exception as e:
            st.info(f"Voice needs internet and the gTTS package ({e}).")

st.divider()
st.caption("Prototype. Doses are general guidelines; confirm with your local KVK / "
           "state agricultural university before use.")

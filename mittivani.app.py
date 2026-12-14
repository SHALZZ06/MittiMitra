"""
Mitti Mitra - Soil Health Card AI Advisor (Kisan Diwas Ideathon prototype)

Flow: photo of Soil Health Card -> AI reads values -> farmer picks crop + area
      -> fertilizer bags, cost, timing -> Hindi voice explanation.

Run:
    pip install -r requirements.txt
    streamlit run app.py
Get a free Gemini API key at https://aistudio.google.com/apikey
"""

import io
import json
import math
import pandas as pd

import streamlit as st
from PIL import Image

# ---------------------------------------------------------------------------
# 1. AGRONOMY TABLES  (VERIFY with your state agricultural university / KVK)
# ---------------------------------------------------------------------------

# Standard recommended dose, kg per hectare: N, P2O5, K2O
CROPS = {
    "Wheat (गेहूं)": {
        "hindi": "गेहूं", "N": 120, "P": 60, "K": 40,
        "timing": [
            ("बुवाई के समय", "सारा DAP, सारा पोटाश और आधा यूरिया", 0.5),
            ("पहली सिंचाई (लगभग 21 दिन)", "एक चौथाई यूरिया", 0.25),
            ("लगभग 45 दिन पर", "बचा हुआ एक चौथाई यूरिया", 0.25),
        ],
    },
    "Paddy (धान)": {
        "hindi": "धान", "N": 100, "P": 50, "K": 50,
        "timing": [
            ("रोपाई के समय", "सारा DAP, सारा पोटाश और आधा यूरिया", 0.5),
            ("कल्ले निकलते समय (लगभग 25 दिन)", "एक चौथाई यूरिया", 0.25),
            ("बाली बनते समय (लगभग 50 दिन)", "बचा हुआ एक चौथाई यूरिया", 0.25),
        ],
    },
    "Mustard (सरसों)": {
        "hindi": "सरसों", "N": 80, "P": 40, "K": 40,
        "timing": [
            ("बुवाई के समय", "सारा DAP, सारा पोटाश और आधा यूरिया", 0.5),
            ("पहली सिंचाई पर", "बचा हुआ आधा यूरिया", 0.5),
        ],
    },
"Maize (मक्का)": {
        "hindi": "मक्का", "N": 120, "P": 60, "K": 40,
        "timing": [
            ("बुवाई के समय", "सारा DAP, सारा पोटाश और आधा यूरिया", 0.5),
            ("लगभग 30 दिन पर", "एक चौथाई यूरिया", 0.25),
            ("फूल आने से पहले (लगभग 50 दिन)", "बचा हुआ एक चौथाई यूरिया", 0.25),
        ],
    },
    "Potato (आलू)": {
        "hindi": "आलू", "N": 150, "P": 60, "K": 100,
        "timing": [
            ("बुवाई के समय", "सारा DAP, सारा पोटाश और आधा यूरिया", 0.5),
            ("मिट्टी चढ़ाते समय (लगभग 25 दिन)", "बचा हुआ आधा यूरिया", 0.5),
        ],
    },
    "Chickpea (चना)": {
        "hindi": "चना", "N": 20, "P": 40, "K": 20,
        "timing": [
            ("बुवाई के समय", "सारा DAP और सारा पोटाश", 1.0),
        ],
    },
    "Soybean (सोयाबीन)": {
        "hindi": "सोयाबीन", "N": 30, "P": 60, "K": 40,
        "timing": [
            ("बुवाई के समय", "सारा DAP, सारा पोटाश और सारा यूरिया", 1.0),
        ],
    },
}
# Soil test rating thresholds (common Indian ranges, kg/ha)
RANGES = {"N": (280, 560), "P": (23, 56), "K": (118, 280)}
FACTOR = {"Low": 1.25, "Medium": 1.0, "High": 0.75}

# Fertilizer nutrient content
DAP_N, DAP_P = 0.18, 0.46
UREA_N = 0.46
MOP_K = 0.60
HA_PER_ACRE = 0.4047

DEFAULT_PRICES = {"urea_bag": 266.5, "dap_bag": 1350.0, "mop_bag": 1700.0,
                  "znso4_kg": 60.0}
BAG_KG = {"urea": 45, "dap": 50, "mop": 50}

SAMPLE_CARD = {"N": 210, "P": 30, "K": 150, "S": 8, "Zn": 0.45, "Fe": 5.0,
               "Cu": 0.4, "Mn": 3.0, "B": 0.6, "pH": 7.8, "EC": 0.4, "OC": 0.38,
               "N_rating": "", "P_rating": "", "K_rating": ""}

# ---------------------------------------------------------------------------
# 2. AI CARD READER (Gemini)
# ---------------------------------------------------------------------------

PROMPT = """You are reading an Indian Soil Health Card. Extract the soil test
values and return ONLY JSON with these keys (numbers, or null if missing):
N, P, K (available, kg/ha), S, Zn, Fe, Cu, Mn, B (ppm), pH, EC (dS/m), OC (%).
Also N_rating, P_rating, K_rating as "Low", "Medium" or "High" if printed on
the card, else "". Do not guess values that are not on the card."""


def read_card(image: Image.Image, api_key: str) -> dict:
    from google import genai  # imported here so the app runs without it

    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[image, PROMPT],
        config={"response_mime_type": "application/json"},
    )
    return json.loads(resp.text)


# ---------------------------------------------------------------------------
# 3. RECOMMENDATION ENGINE (fixed rules - no AI guessing for numbers)
# ---------------------------------------------------------------------------

def rate(nutrient: str, value, printed: str = "") -> str:
    if printed in FACTOR:
        return printed
    if value is None:
        return "Medium"
    low, high = RANGES[nutrient]
    return "Low" if value < low else ("High" if value > high else "Medium")


def half_round(x: float) -> float:
    if x <= 0:
        return 0.0
    return max(round(x * 2) / 2, 0.5)  # nearest half bag, at least half


def recommend(soil: dict, crop_key: str, acres: float, prices: dict) -> dict:
    crop = CROPS[crop_key]
    ha = acres * HA_PER_ACRE
    ratings = {n: rate(n, soil.get(n), soil.get(f"{n}_rating", ""))
               for n in ("N", "P", "K")}

    need_n = crop["N"] * FACTOR[ratings["N"]] * ha
    need_p = crop["P"] * FACTOR[ratings["P"]] * ha
    need_k = crop["K"] * FACTOR[ratings["K"]] * ha

    dap = need_p / DAP_P
    urea = max(need_n - dap * DAP_N, 0) / UREA_N
    mop = need_k / MOP_K

    items = [
        ("Urea", urea, half_round(urea / BAG_KG["urea"]), prices["urea_bag"]),
        ("DAP", dap, half_round(dap / BAG_KG["dap"]), prices["dap_bag"]),
        ("MOP (पोटाश)", mop, half_round(mop / BAG_KG["mop"]), prices["mop_bag"]),
    ]
    rows = [{"Fertilizer": name, "kg": round(kg), "Bags": bags,
             "Cost ₹": round(bags * price)} for name, kg, bags, price in items]

    extras, extras_hi = [], []
    zn = soil.get("Zn")
    if zn is not None and zn < 0.6:
        zkg = round(25 * ha)
        rows.append({"Fertilizer": "Zinc sulphate", "kg": zkg, "Bags": "-",
                     "Cost ₹": round(zkg * prices["znso4_kg"])})
        extras.append(f"Zinc is low: add {zkg} kg zinc sulphate at sowing.")
        extras_hi.append(f"जिंक कम है, बुवाई पर {zkg} किलो जिंक सल्फेट डालें।")
    b = soil.get("B")
    if b is not None and b < 0.5:
        extras.append("Boron is low: ask KVK about borax dose for this crop.")
        extras_hi.append("बोरॉन कम है, बोरेक्स के लिए कृषि विज्ञान केंद्र से सलाह लें।")
    s = soil.get("S")
    if s is not None and s < 10:
        extras.append("Sulphur is low: consider SSP instead of DAP, or gypsum.")
        extras_hi.append("सल्फर कम है, DAP की जगह SSP या जिप्सम पर विचार करें।")
    ph = soil.get("pH")
    if ph is not None and ph < 6.5:
        extras.append("Soil is acidic: apply agricultural lime (ask KVK for dose).")
        extras_hi.append("मिट्टी अम्लीय है, चूना डालें।")
    elif ph is not None and ph > 8.5:
        extras.append("Soil is alkaline: apply gypsum (ask KVK for dose).")
        extras_hi.append("मिट्टी क्षारीय है, जिप्सम डालें।")
    ec = soil.get("EC")
    if ec is not None and ec > 1.0:
        extras.append("Soil is salty (high EC): improve drainage, avoid salty water.")
        extras_hi.append("मिट्टी में नमक ज़्यादा है, पानी की निकासी ठीक करें।")
    oc = soil.get("OC")
    if oc is not None and oc < 0.5:
        fym = f"{round(4 * acres, 1):g}"
        extras.append(f"Organic carbon is low: add about {fym} tonnes of "
                      "farmyard manure/compost before sowing.")
        extras_hi.append(f"जैविक कार्बन कम है, बुवाई से पहले लगभग {fym} टन "
                         "गोबर की खाद डालें।")

    total = sum(r["Cost ₹"] for r in rows)
    return {"ratings": ratings, "rows": rows, "extras": extras,
            "extras_hi": extras_hi, "total": total, "urea_kg": urea}


def hindi_message(res: dict, crop_key: str, acres: float) -> str:
    crop = CROPS[crop_key]
    hi_rating = {"Low": "कम", "Medium": "मध्यम", "High": "ज़्यादा"}
    r = res["ratings"]
    bags = {row["Fertilizer"]: row["Bags"] for row in res["rows"]}

    def b(x):
        return f"{x:g}"

    lines = [
        f"नमस्ते किसान भाई। आपकी मिट्टी में नाइट्रोजन {hi_rating[r['N']]}, "
        f"फॉस्फोरस {hi_rating[r['P']]} और पोटाश {hi_rating[r['K']]} है।",
        f"{acres:g} एकड़ {crop['hindi']} के लिए {b(bags['Urea'])} बोरी यूरिया, "
        f"{b(bags['DAP'])} बोरी डीएपी और {b(bags['MOP (पोटाश)'])} बोरी पोटाश खरीदें।",
    ]
    lines += res["extras_hi"]
    for when, what, _ in crop["timing"]:
        lines.append(f"{when}: {what}।")
    lines.append(f"कुल खर्च लगभग {res['total']:,} रुपये।")
    return " ".join(lines)


def speak(text: str) -> bytes:
    from gtts import gTTS
   expect ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable,"-m","pip","install","gTTs"])
    from gtts import gTTs

    buf = io.BytesIO()
    gTTS(text=text, lang="hi").write_to_fp(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 4. USER INTERFACE
# ---------------------------------------------------------------------------

st.set_page_config(page_title="Mitti Mitra", page_icon="🌾", layout="centered")
st.title("🌾 Mitti Mitra")
st.caption("Soil Health Card ➜ exact fertilizer plan, cost and Hindi voice advice")

with st.sidebar:
    st.header("Settings")
    try:
        saved_key = st.secrets.get("GEMINI_API_KEY", "")
    except Exception:
        saved_key = ""
    api_key = saved_key or st.text_input("Gemini API key", type="password")
    if saved_key:
        st.success("API key loaded")
    st.subheader("Local prices (₹)")
    prices = {
        "urea_bag": st.number_input("Urea, 45 kg bag", value=DEFAULT_PRICES["urea_bag"]),
        "dap_bag": st.number_input("DAP, 50 kg bag", value=DEFAULT_PRICES["dap_bag"]),
        "mop_bag": st.number_input("MOP, 50 kg bag", value=DEFAULT_PRICES["mop_bag"]),
        "znso4_kg": st.number_input("Zinc sulphate, per kg", value=DEFAULT_PRICES["znso4_kg"]),
    }

if "soil" not in st.session_state:
    st.session_state.soil = None

st.subheader("1. Scan the Soil Health Card")
photo = st.file_uploader("Upload or click a photo of the card",
                         type=["jpg", "jpeg", "png"])
c1, c2 = st.columns(2)
if c1.button("🔍 Read card with AI", disabled=photo is None):
    if not api_key:
        st.error("Add your Gemini API key in the sidebar.")
    else:
        with st.spinner("Reading the card..."):
            try:
                st.session_state.soil = read_card(Image.open(photo), api_key)
            except Exception as e:  # keep the demo alive
                st.error(f"Could not read the card: {e}. Enter values below.")
if c2.button("Use sample card (demo)"):
    st.session_state.soil = dict(SAMPLE_CARD)

if photo:
    st.image(photo, width=300)

soil = st.session_state.soil
if soil:
    st.subheader("2. Check the values (edit if needed)")
    cols = st.columns(4)
    for i, key in enumerate(["N", "P", "K", "S", "Zn", "Fe", "Cu", "Mn",
                             "B", "pH", "EC", "OC"]):
        val = soil.get(key)
        soil[key] = cols[i % 4].number_input(
            key, value=float(val) if val is not None else 0.0, key=f"in_{key}")

    st.subheader("3. Your crop")
    crop_key = st.selectbox("Crop", list(CROPS))
    acres = st.number_input("Land (acres)", min_value=0.25, value=1.0, step=0.25)

    if st.button("🌱 Get my fertilizer plan", type="primary"):
        res = recommend(soil, crop_key, acres, prices)
        r = res["ratings"]
        st.subheader("4. Your plan")
        st.write(f"**Soil status:** Nitrogen **{r['N']}**, "
                 f"Phosphorus **{r['P']}**, Potash **{r['K']}**")
        st.table(res["rows"])
        st.metric("Estimated total cost", f"₹{res['total']:,}")
          # Graphic 1: nutrient level bars
        st.write("**Your soil vs healthy level**")
        for n, name in [("N", "Nitrogen"), ("P", "Phosphorus"), ("K", "Potash")]:
            high = RANGES[n][1]
            val = soil.get(n) or 0
            st.write(f"{name}: {val:g} kg/ha ({r[n]})")
            st.progress(min(val / high, 1.0))

        # Graphic 2: where the money goes
        st.write("**Cost by fertilizer (₹)**")
        df = pd.DataFrame(res["rows"]).set_index("Fertilizer")
        st.bar_chart(df["Cost ₹"])

        # Graphic 3: micronutrients vs minimum needed
        crit = {"S": 10, "Zn": 0.6, "B": 0.5, "Fe": 4.5, "Cu": 0.2, "Mn": 2.0}
        pct = {k: round((soil.get(k) or 0) / v * 100) for k, v in crit.items()}
        st.write("**Micronutrients (% of minimum needed; below 100 means low)**")
        st.bar_chart(pd.Series(pct))

        for x in res["extras"]:
            st.warning(x)

        st.write("**When to apply**")
        for when, what, _ in CROPS[crop_key]["timing"]:
            st.write(f"• **{when}:** {what}")

        msg = hindi_message(res, crop_key, acres)
        st.subheader("🔊 Hindi voice advice")
        st.write(msg)
        try:
            st.audio(speak(msg), format="audio/mp3")
        except Exception as e:
            st.info(f"Voice needs internet ({e}).")

st.divider()
st.caption("Prototype. Doses are general guidelines; confirm with your "
           "local KVK / state agricultural university.")

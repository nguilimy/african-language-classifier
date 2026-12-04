"""Names and descriptions for everything the interfaces show.

Plain Python with no web-framework code. The web app (webapp/server.py), the CLI
and the reports read from here, so a language, dataset, model or label is named
the same way everywhere.

    lang_name("kin")          -> "Kinyarwanda"
    nllb_code("kin")          -> "kin_Latn"   (code the translation model expects)
    label_info("pay_bill")    -> {"en": "Pay a bill", "group": "Banking", ...}
"""
from __future__ import annotations

from .data import INJONGO_LANGS, KINNEWS_LANGS, MASAKHANEWS_LANGS, SIB200_AFRICA, SIB200_ARABIC

# --------------------------------------------------------------------------- datasets
DATASET_INFO = {
    "masakhanews": ("MasakhaNEWS", "News topics, 16 African languages"),
    "kinnews": ("KINNEWS / KIRNEWS", "News topics, Kinyarwanda and Kirundi"),
    "dikgang": ("Daily News – Dikgang (DSFSI)", "News topics, Setswana"),
    "sib200": ("SIB-200", "Topic classification, 53 African languages + 10 Arabic varieties"),
    "injongo": ("InjongoIntent", "Short-message intents (SMS-like), 16 African languages"),
}
SHORT_NAMES = {"masakhanews": "MasakhaNEWS", "kinnews": "KINNEWS", "dikgang": "Dikgang", "sib200": "SIB-200",
               "injongo": "InjongoIntent"}


def dataset_langs(dataset: str) -> list[str]:
    """The language codes a dataset provides, in that dataset's own coding."""
    return {
        "masakhanews": list(MASAKHANEWS_LANGS),
        "kinnews": list(KINNEWS_LANGS),
        "dikgang": ["tsn"],
        "sib200": ["eng_Latn", "fra_Latn"] + list(dict.fromkeys(SIB200_AFRICA + SIB200_ARABIC)),
        "injongo": list(INJONGO_LANGS),
    }[dataset]


def dataset_splits(dataset: str) -> list[str]:
    return ["train", "test"] if dataset == "kinnews" else ["train", "validation", "test"]


# --------------------------------------------------------------------------- models
MODEL_NAMES = {"afriberta": "AfriBERTa-base", "afriberta-small": "AfriBERTa-small", "afriberta-large": "AfriBERTa-large",
               "xlmr": "XLM-R base", "xlmr-large": "XLM-R large", "puoberta": "PuoBERTa", "tfidf-char": "TF-IDF"}


def model_name(m: str) -> str:
    return MODEL_NAMES.get(m, m)


# --------------------------------------------------------------------------- languages
_NAMES = {
    "afr": "Afrikaans", "aka": "Akan", "amh": "Amharic", "bam": "Bambara", "bem": "Bemba", "cjk": "Chokwe",
    "dik": "Dinka", "dyu": "Dyula", "ewe": "Ewe", "fon": "Fon", "fuv": "Nigerian Fulfulde", "gaz": "Oromo",
    "orm": "Oromo", "hau": "Hausa", "ibo": "Igbo", "kab": "Kabyle", "kam": "Kamba", "kbp": "Kabiyè",
    "kea": "Kabuverdianu", "kik": "Kikuyu", "kin": "Kinyarwanda", "kmb": "Kimbundu", "knc": "Central Kanuri",
    "kon": "Kikongo", "lin": "Lingala", "lua": "Luba-Kasai", "lug": "Luganda", "luo": "Luo", "mos": "Mossi",
    "nso": "Sepedi", "nus": "Nuer", "nya": "Chichewa", "plt": "Malagasy", "run": "Kirundi", "kir": "Kirundi",
    "sag": "Sango", "sna": "Shona", "som": "Somali", "sot": "Sesotho", "ssw": "Siswati", "swh": "Swahili",
    "swa": "Swahili", "taq": "Tamasheq", "tir": "Tigrinya", "tsn": "Setswana", "tso": "Xitsonga",
    "tum": "Tumbuka", "twi": "Twi", "tzm": "Central Atlas Tamazight", "umb": "Umbundu", "wol": "Wolof",
    "xho": "isiXhosa", "yor": "Yoruba", "zul": "isiZulu", "pcm": "Nigerian Pidgin", "eng": "English",
    "fra": "French", "ary": "Moroccan Arabic", "arz": "Egyptian Arabic", "aeb": "Tunisian Arabic",
    "arb": "Modern Standard Arabic", "ars": "Najdi Arabic", "apc": "North Levantine Arabic",
    "ajp": "South Levantine Arabic", "acm": "Iraqi Arabic", "acq": "Ta'izzi-Adeni Arabic",
}
_SCRIPTS = {"Latn": "Latin", "Arab": "Arabic script", "Tfng": "Tifinagh", "Ethi": "Ge'ez"}
_MULTI_SCRIPT = {"knc", "taq", "arb"}

# Datasets use different codes for the same language; this picks one.
_CANON = {"swh": "swa", "gaz": "orm", "kir": "run"}
ARABIC = {"arb", "ary", "arz", "aeb", "ars", "apc", "ajp", "acm", "acq"}


def lang_name(code: str | None) -> str:
    if not code:
        return "—"
    base, _, script = str(code).partition("_")
    name = _NAMES.get(base) or _cldr_name(base) or code
    if script and base in _MULTI_SCRIPT:
        name += f" ({_SCRIPTS.get(script, script)})"
    return name


def _cldr_name(code: str) -> str | None:
    """English name from the Unicode CLDR data (babel), for codes not in _NAMES."""
    try:
        from babel import Locale
        return Locale("en").languages.get(code)
    except Exception:  # babel missing or unknown code
        return None


def base_code(code: str) -> str:
    """'swh_Latn', 'swh' and 'swa' all become 'swa'."""
    b = str(code).split("_")[0]
    return _CANON.get(b, b)


def language_group(base: str) -> str:
    if base in ARABIC:
        return "Arabic"
    if base in ("eng", "fra"):
        return "Source (high-resource)"
    return "African"


def coverage() -> list[dict]:
    """One row per language: which datasets have it (and under which code)."""
    rows: dict[str, dict] = {}
    for ds in DATASET_INFO:
        for code in dataset_langs(ds):
            b = base_code(code)
            row = rows.setdefault(b, {"base": b, "name": lang_name(b), "group": language_group(b),
                                      "codes": {}})
            row["codes"].setdefault(ds, code)
    for row in rows.values():
        row["n_datasets"] = len(row["codes"])
    return sorted(rows.values(), key=lambda r: (r["group"], -r["n_datasets"], r["name"]))


def nllb_code(code: str) -> str | None:
    """FLORES-200 code used by the NLLB translation model, e.g. 'kin' -> 'kin_Latn'.

    SIB-200 is built on FLORES-200, so its codes are exactly NLLB's. Nigerian Pidgin is
    not in NLLB; it is close enough to English to be read as English.
    """
    if "_" in str(code):
        return code
    b = base_code(code)
    if b == "pcm":
        return "eng_Latn"
    for flores in dataset_langs("sib200"):
        if base_code(flores) == b:
            return flores
    return None


# --------------------------------------------------------------------------- labels, in plain English
# Every label the models can predict, with an English name, a one-line meaning and a
# broad group, so a prediction is understandable whatever language the text was in.
_TOPICS = {
    "business": ("Business", "Companies, trade, markets and money"),
    "economy": ("Economy", "Prices, trade, markets, jobs and money"),
    "economy_business_and_finance": ("Economy & business", "Prices, trade, companies and finance"),
    "entertainment": ("Entertainment", "Music, film, celebrities and shows"),
    "arts_culture_entertainment_and_media": ("Arts & entertainment", "Culture, arts, music and media"),
    "health": ("Health", "Illness, hospitals, medicine and wellbeing"),
    "politics": ("Politics", "Government, elections, parties and laws"),
    "religion": ("Religion", "Faith, churches, mosques and beliefs"),
    "religion_and_belief": ("Religion", "Faith, churches, mosques and beliefs"),
    "sports": ("Sport", "Football, athletics, matches and players"),
    "sport": ("Sport", "Football, athletics, matches and players"),
    "technology": ("Technology", "Phones, internet, science and innovation"),
    "science/technology": ("Science & technology", "Research, science and new technology"),
    "geography": ("Geography", "Places, nature, countries and the planet"),
    "travel": ("Travel", "Journeys, tourism, transport and places to visit"),
    "tourism": ("Tourism", "Visitors, hotels, parks and places to visit"),
    "history": ("History", "Past events, heritage and memory"),
    "culture": ("Culture", "Traditions, language, arts and heritage"),
    "fashion": ("Fashion", "Clothes, style and beauty"),
    "environment": ("Environment", "Climate, nature, pollution and weather"),
    "education": ("Education", "Schools, students, teachers and universities"),
    "relationship": ("Relationships", "Love, family and social life"),
    "crime_law_and_justice": ("Crime & justice", "Police, courts, crime and the law"),
    "disaster_accident_and_emergency_incident": ("Accidents & disasters", "Accidents, floods, fires, emergencies"),
    "society": ("Society", "Communities, social issues and daily life"),
}
_INTENT_GROUPS = {
    "Banking": ["balance", "bill_balance", "exchange_rate", "freeze_account", "interest_rate", "min_payment",
                "pay_bill", "pin_change", "spending_history", "transactions", "transfer"],
    "Travel": ["book_flight", "book_hotel", "car_rental", "international_visa", "plug_type", "travel_notification",
               "travel_suggestion", "timezone", "translate", "exchange_rate"],
    "Food & dining": ["cancel_reservation", "confirm_reservation", "cook_time", "food_last", "ingredients_list",
                      "meal_suggestion", "recipe", "restaurant_reservation", "restaurant_reviews",
                      "restaurant_suggestion"],
    "Home & phone": ["alarm", "calendar_update", "make_call", "play_music", "share_location", "shopping_list_update",
                     "text", "time", "update_playlist", "weather"],
}
_INTENT_EN = {
    "alarm": "Set an alarm", "balance": "Check account balance", "bill_balance": "Check what a bill costs",
    "book_flight": "Book a flight", "book_hotel": "Book a hotel", "calendar_update": "Update the calendar",
    "cancel_reservation": "Cancel a reservation", "car_rental": "Rent a car",
    "confirm_reservation": "Confirm a reservation", "cook_time": "Ask how long to cook something",
    "exchange_rate": "Ask the exchange rate", "food_last": "Ask how long food keeps",
    "freeze_account": "Freeze a bank account", "ingredients_list": "Ask for a recipe's ingredients",
    "interest_rate": "Ask the interest rate", "international_visa": "Ask about a visa", "make_call": "Make a call",
    "meal_suggestion": "Suggest a meal", "min_payment": "Ask the minimum payment", "pay_bill": "Pay a bill",
    "pin_change": "Change a PIN", "play_music": "Play music", "plug_type": "Ask which plug a country uses",
    "recipe": "Ask for a recipe", "restaurant_reservation": "Book a restaurant table",
    "restaurant_reviews": "Ask for restaurant reviews", "restaurant_suggestion": "Suggest a restaurant",
    "share_location": "Share my location", "shopping_list_update": "Update the shopping list",
    "spending_history": "Show what I spent", "text": "Send a text message", "time": "Ask the time",
    "timezone": "Ask a time zone", "transactions": "Show recent transactions", "transfer": "Transfer money",
    "translate": "Translate something", "travel_notification": "Tell the bank I'm travelling",
    "travel_suggestion": "Suggest a place to travel", "update_playlist": "Update a playlist",
    "weather": "Ask the weather",
}


def label_info(label: str) -> dict:
    """English name, meaning and group for any predicted label."""
    if label in _TOPICS:
        en, meaning = _TOPICS[label]
        return {"label": label, "en": en, "meaning": meaning, "group": "News topic"}
    if label in _INTENT_EN:
        group = next((g for g, items in _INTENT_GROUPS.items() if label in items), "Other")
        return {"label": label, "en": _INTENT_EN[label], "meaning": f"A message asking to: {_INTENT_EN[label].lower()}",
                "group": group}
    pretty = label.replace("_", " ").capitalize()
    return {"label": label, "en": pretty, "meaning": pretty, "group": "Other"}


# --------------------------------------------------------------------------- countries and their languages
# Official ("o") and widely spoken ("w") languages of every African country, the Arabic-speaking Middle East
# and the European countries whose languages are official in Africa. Names match the map (Natural Earth).
# Sources: national constitutions and Ethnologue/CIA World Factbook summaries; simplified to the main languages.
_MORE_NAMES = {
    "por": "Portuguese", "spa": "Spanish", "ber": "Tamazight (Berber)", "arq": "Algerian Arabic",
    "shu": "Chadian Arabic", "ayl": "Libyan Arabic", "apd": "Sudanese Arabic", "pga": "Juba Arabic",
    "mey": "Hassaniya Arabic", "bci": "Baoulé", "aar": "Afar", "fan": "Fang", "mnk": "Mandinka", "sus": "Susu",
    "dje": "Zarma", "ndo": "Oshiwambo", "her": "Otjiherero", "naq": "Khoekhoe", "kri": "Krio", "ven": "Tshivenda",
    "nbl": "isiNdebele (South Africa)", "nde": "isiNdebele (Zimbabwe)", "vmw": "Makhuwa", "swb": "Comorian",
    "mfe": "Mauritian Creole", "crs": "Seychellois Creole", "ckb": "Kurdish", "heb": "Hebrew", "ita": "Italian",
    "tur": "Turkish", "fas": "Persian", "ell": "Greek",
}
_NAMES.update({k: v for k, v in _MORE_NAMES.items() if k not in _NAMES})

COUNTRY_LANGUAGES: dict[str, dict[str, list[str]]] = {
    # North Africa
    "Algeria": {"o": ["arb", "ber"], "w": ["arq", "kab", "fra"]},
    "Egypt": {"o": ["arb"], "w": ["arz", "eng"]},
    "Libya": {"o": ["arb"], "w": ["ayl", "ber"]},
    "Morocco": {"o": ["arb", "ber"], "w": ["ary", "tzm", "fra"]},
    "Tunisia": {"o": ["arb"], "w": ["aeb", "fra"]},
    "Sudan": {"o": ["arb", "eng"], "w": ["apd"]},
    "W. Sahara": {"o": [], "w": ["arb", "mey", "spa"]},
    "Mauritania": {"o": ["arb"], "w": ["mey", "fra", "wol", "fuv"]},
    # West Africa
    "Benin": {"o": ["fra"], "w": ["fon", "yor"]},
    "Burkina Faso": {"o": ["mos", "dyu", "fuv"], "w": ["fra"]},
    "Cabo Verde": {"o": ["por"], "w": ["kea"]},
    "Côte d'Ivoire": {"o": ["fra"], "w": ["dyu", "bci"]},
    "Gambia": {"o": ["eng"], "w": ["wol", "mnk", "fuv"]},
    "Ghana": {"o": ["eng"], "w": ["aka", "twi", "ewe"]},
    "Guinea": {"o": ["fra"], "w": ["fuv", "sus"]},
    "Guinea-Bissau": {"o": ["por"], "w": ["fuv"]},
    "Liberia": {"o": ["eng"], "w": []},
    "Mali": {"o": ["bam", "fuv", "taq"], "w": ["fra"]},
    "Niger": {"o": ["hau"], "w": ["fra", "dje", "fuv", "taq", "knc"]},
    "Nigeria": {"o": ["eng"], "w": ["hau", "yor", "ibo", "pcm", "fuv", "knc"]},
    "Senegal": {"o": ["fra"], "w": ["wol", "fuv"]},
    "Sierra Leone": {"o": ["eng"], "w": ["kri"]},
    "Togo": {"o": ["fra"], "w": ["ewe", "kbp"]},
    # Central Africa
    "Cameroon": {"o": ["fra", "eng"], "w": ["fuv"]},
    "Central African Rep.": {"o": ["sag", "fra"], "w": []},
    "Chad": {"o": ["fra", "arb"], "w": ["shu", "knc"]},
    "Congo": {"o": ["fra"], "w": ["lin", "kon"]},
    "Dem. Rep. Congo": {"o": ["fra"], "w": ["lin", "swa", "lua", "kon"]},
    "Eq. Guinea": {"o": ["spa", "fra", "por"], "w": ["fan"]},
    "Gabon": {"o": ["fra"], "w": ["fan"]},
    "São Tomé and Príncipe": {"o": ["por"], "w": []},
    # East Africa and the Horn
    "Burundi": {"o": ["run", "fra", "eng"], "w": ["swa"]},
    "Comoros": {"o": ["swb", "arb", "fra"], "w": []},
    "Djibouti": {"o": ["fra", "arb"], "w": ["som", "aar"]},
    "Eritrea": {"o": [], "w": ["tir", "arb", "eng"]},
    "Ethiopia": {"o": ["amh", "orm", "tir", "som", "aar"], "w": ["eng"]},
    "Kenya": {"o": ["swa", "eng"], "w": ["kik", "luo", "kam"]},
    "Madagascar": {"o": ["plt", "fra"], "w": []},
    "Mauritius": {"o": ["eng"], "w": ["fra", "mfe"]},
    "Rwanda": {"o": ["kin", "eng", "fra", "swa"], "w": []},
    "S. Sudan": {"o": ["eng"], "w": ["pga", "dik", "nus"]},
    "Seychelles": {"o": ["crs", "eng", "fra"], "w": []},
    "Somalia": {"o": ["som", "arb"], "w": []},
    "Somaliland": {"o": ["som", "arb"], "w": ["eng"]},
    "Tanzania": {"o": ["swa", "eng"], "w": []},
    "Uganda": {"o": ["eng", "swa"], "w": ["lug"]},
    # Southern Africa
    "Angola": {"o": ["por"], "w": ["umb", "kmb", "kon", "cjk"]},
    "Botswana": {"o": ["eng"], "w": ["tsn"]},
    "eSwatini": {"o": ["ssw", "eng"], "w": []},
    "Lesotho": {"o": ["sot", "eng"], "w": []},
    "Malawi": {"o": ["eng"], "w": ["nya", "tum"]},
    "Mozambique": {"o": ["por"], "w": ["vmw", "tso", "nya", "swa"]},
    "Namibia": {"o": ["eng"], "w": ["ndo", "afr", "her", "naq"]},
    "South Africa": {"o": ["zul", "xho", "afr", "eng", "nso", "tsn", "sot", "tso", "ssw", "ven", "nbl"], "w": []},
    "Zambia": {"o": ["eng"], "w": ["bem", "nya"]},
    "Zimbabwe": {"o": ["eng", "sna", "nde"], "w": []},
    # Arabic-speaking Middle East
    "Saudi Arabia": {"o": ["arb"], "w": ["ars"]},
    "Yemen": {"o": ["arb"], "w": ["acq"]},
    "Oman": {"o": ["arb"], "w": []},
    "United Arab Emirates": {"o": ["arb"], "w": ["eng"]},
    "Qatar": {"o": ["arb"], "w": ["eng"]},
    "Kuwait": {"o": ["arb"], "w": []},
    "Bahrain": {"o": ["arb"], "w": []},
    "Iraq": {"o": ["arb", "ckb"], "w": ["acm"]},
    "Syria": {"o": ["arb"], "w": ["apc"]},
    "Lebanon": {"o": ["arb"], "w": ["apc", "fra"]},
    "Jordan": {"o": ["arb"], "w": ["ajp"]},
    "Palestine": {"o": ["arb"], "w": ["ajp"]},
    "Israel": {"o": ["heb"], "w": ["arb"]},
    # Europe / Asia (languages that are also official in Africa)
    "France": {"o": ["fra"], "w": []},
    "Spain": {"o": ["spa"], "w": []},
    "Portugal": {"o": ["por"], "w": []},
    "Italy": {"o": ["ita"], "w": []},
    "Turkey": {"o": ["tur"], "w": []},
    "Iran": {"o": ["fas"], "w": []},
    "Cyprus": {"o": ["ell", "tur"], "w": []},
}

# Small island countries that are too small for the map's outlines: drawn as markers (lat, lon).
ISLAND_COUNTRIES = {"Cabo Verde": (15.1, -23.6), "Comoros": (-11.9, 43.9), "Mauritius": (-20.3, 57.6),
                    "Seychelles": (-4.7, 55.5), "São Tomé and Príncipe": (0.3, 6.7), "Bahrain": (26.0, 50.6)}


# Languages that cross borders: extra countries where each is a national language or widely spoken
# (by a large community or as a lingua franca), on top of the per-country lists above.
CROSS_BORDER: dict[str, list[str]] = {
    "hau": ["Ghana", "Cameroon", "Chad", "Sudan", "Benin"],
    "swa": ["S. Sudan", "Somalia"],
    "yor": ["Togo"],
    "som": ["Kenya"],
    "orm": ["Kenya"],
    "lin": ["Central African Rep.", "Angola"],
    "sna": ["Mozambique"],
    "tsn": ["Namibia", "Zimbabwe"],
    "zul": ["eSwatini", "Lesotho"],
    # Zimbabwe's constitution lists 16 official languages
    "xho": ["Zimbabwe"], "tso": ["Zimbabwe"], "ven": ["Zimbabwe"], "sot": ["Zimbabwe"], "nya": ["Zimbabwe"],
    "aka": ["Côte d'Ivoire"],
    "fon": ["Togo"],
    "mnk": ["Senegal", "Guinea-Bissau"],
    "aar": ["Eritrea"],
    "knc": ["Cameroon"],
    "luo": ["Tanzania"],
    "taq": ["Algeria", "Libya", "Burkina Faso"],
    "fan": ["Cameroon"],
    "kin": ["Uganda", "Dem. Rep. Congo"],
    "shu": ["Cameroon", "Nigeria"],
    "mey": ["Mali", "Morocco"],
    "fuv": ["Chad", "Benin", "Sierra Leone", "Ghana", "Togo", "Côte d'Ivoire", "Central African Rep.", "Sudan"],
}
for _code, _countries in CROSS_BORDER.items():
    for _c in _countries:
        _w = COUNTRY_LANGUAGES[_c]["w"]
        if _code not in _w and _code not in COUNTRY_LANGUAGES[_c]["o"]:
            _w.append(_code)


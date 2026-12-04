"""Which languages are spoken in which countries - and the reverse: every country for a language.

Three sources are merged, and a country is never dropped because one source misses it:

  1. Unicode CLDR territory data (shipped offline with the `babel` package): for every country, the languages
     spoken there, the share of the population that speaks each one, and its official status. CLDR is the
     standard reference used by operating systems and browsers.
  2. The project's own per-country lists (catalog.COUNTRY_LANGUAGES / CROSS_BORDER), which add varieties
     CLDR lacks, e.g. Chadian Arabic and Kanuri in Chad.
  3. NATIONAL below: languages a country's constitution or law recognises as national languages.

Each language gets one role per country - the strongest that any source gives:
  official       an official language of the country
  national       a recognised national / regional language
  widely spoken  used by at least 1% of the population (CLDR) or listed as a major community language

Close varieties are grouped into a family for the map (FAMILIES): detecting Egyptian Arabic, or any Fula
variety, shows every country where that language is spoken, with the detected variety's home countries marked.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

from lrlc.catalog import COUNTRY_LANGUAGES, base_code, lang_name

ROLES = ("official", "national", "widely spoken")          # strongest first
WIDELY_SPOKEN_SHARE = 1.0                                     # % of the population (CLDR)

# Country names as drawn on the map -> ISO 3166 code used by CLDR.
ISO2 = {
    "Algeria": "DZ", "Egypt": "EG", "Libya": "LY", "Morocco": "MA", "Tunisia": "TN", "Sudan": "SD", "W. Sahara": "EH",
    "Mauritania": "MR", "Benin": "BJ", "Burkina Faso": "BF", "Cabo Verde": "CV", "Côte d'Ivoire": "CI", "Gambia": "GM",
    "Ghana": "GH", "Guinea": "GN", "Guinea-Bissau": "GW", "Liberia": "LR", "Mali": "ML", "Niger": "NE", "Nigeria": "NG",
    "Senegal": "SN", "Sierra Leone": "SL", "Togo": "TG", "Cameroon": "CM", "Central African Rep.": "CF", "Chad": "TD",
    "Congo": "CG", "Dem. Rep. Congo": "CD", "Eq. Guinea": "GQ", "Gabon": "GA", "São Tomé and Príncipe": "ST",
    "Burundi": "BI", "Comoros": "KM", "Djibouti": "DJ", "Eritrea": "ER", "Ethiopia": "ET", "Kenya": "KE",
    "Madagascar": "MG", "Mauritius": "MU", "Rwanda": "RW", "S. Sudan": "SS", "Seychelles": "SC", "Somalia": "SO",
    "Tanzania": "TZ",   # Somaliland has no CLDR entry of its own: it uses the project list only "Uganda": "UG", "Angola": "AO", "Botswana": "BW", "eSwatini": "SZ",
    "Lesotho": "LS", "Malawi": "MW", "Mozambique": "MZ", "Namibia": "NA", "South Africa": "ZA", "Zambia": "ZM",
    "Zimbabwe": "ZW",
    # outside Africa (shown on the map for context)
    "Saudi Arabia": "SA", "Yemen": "YE", "Oman": "OM", "United Arab Emirates": "AE", "Qatar": "QA", "Kuwait": "KW",
    "Bahrain": "BH", "Iraq": "IQ", "Syria": "SY", "Lebanon": "LB", "Jordan": "JO", "Palestine": "PS", "Israel": "IL",
    "France": "FR", "Spain": "ES", "Portugal": "PT", "Italy": "IT", "Turkey": "TR", "Iran": "IR", "Cyprus": "CY",
}
OUTSIDE_AFRICA = {"Saudi Arabia", "Yemen", "Oman", "United Arab Emirates", "Qatar", "Kuwait", "Bahrain", "Iraq", "Syria",
                  "Lebanon", "Jordan", "Palestine", "Israel", "France", "Spain", "Portugal", "Italy", "Turkey", "Iran", "Cyprus"}

# CLDR uses two-letter codes where they exist; the project uses three-letter (ISO 639-3) codes.
TO3 = {
    "ar": "arb", "fr": "fra", "en": "eng", "pt": "por", "es": "spa", "it": "ita", "de": "deu", "el": "ell", "he": "heb",
    "tr": "tur", "fa": "fas", "ku": "ckb", "sw": "swa", "ha": "hau", "yo": "yor", "ig": "ibo", "am": "amh", "om": "orm",
    "so": "som", "ti": "tir", "aa": "aar", "ff": "ful", "wo": "wol", "ln": "lin", "kg": "kon", "lu": "lub", "rw": "kin",
    "rn": "run", "lg": "lug", "ny": "nya", "sn": "sna", "st": "sot", "tn": "tsn", "ts": "tso", "ve": "ven", "xh": "xho",
    "zu": "zul", "nr": "nbl", "nd": "nde", "ss": "ssw", "af": "afr", "mg": "plt", "ak": "aka", "tw": "twi", "ee": "ewe",
    "bm": "bam", "ki": "kik", "sg": "sag", "kr": "knc", "hz": "her", "ng": "ndo", "kj": "kua", "zgh": "tzm",
}

# Recognised national languages (constitutions and language laws).
NATIONAL = {
    "Dem. Rep. Congo": ["lin", "kon", "swa", "lua"],
    "Congo": ["lin", "kon"],
    "Mali": ["bam", "ful", "taq", "snk", "ses"],
    "Niger": ["hau", "dje", "ful", "taq", "knc", "arb"],
    "Burkina Faso": ["mos", "dyu", "ful"],
    "Senegal": ["wol", "ful", "srr", "dyo", "mnk", "snk"],
    "Mauritania": ["ful", "snk", "wol"],
    "Guinea": ["ful", "emk", "sus"],
    "Gambia": ["mnk", "wol", "ful"],
    "Nigeria": ["hau", "ibo", "yor"],
    "Ghana": ["aka", "ewe", "gaa", "dag"],
    "Togo": ["ewe", "kbp"],
    "Benin": ["fon", "yor", "bba", "ful"],
    "Ethiopia": ["orm", "som", "tir", "aar"],
    "Eritrea": ["tir", "aar", "tig"],
    "Djibouti": ["som", "aar"],
    "S. Sudan": ["dik", "nus", "zne"],
    "Libya": ["ber"],
    "Namibia": ["ndo", "her", "naq", "afr", "tsn", "loz", "kwn"],
    "Botswana": ["tsn"],
    "Zambia": ["bem", "nya", "loz", "toi"],
    "Malawi": ["nya"],
    "Mozambique": ["vmw", "tso", "nya", "sna"],
    "Angola": ["umb", "kmb", "kon", "cjk"],
    "Cabo Verde": ["kea"],
}

# Varieties shown together on the map: family key -> (display name, member codes).
FAMILIES = {
    "ara": ("Arabic", {"arb", "ara", "ary", "arz", "aeb", "ars", "apc", "ajp", "acm", "acq", "shu", "apd", "ayl", "arq",
                       "mey", "pga", "ssh", "afb", "acw", "acx", "adf", "aao", "abv", "ayn", "ayp"}),
    "ful": ("Fula (Fulfulde / Pulaar)", {"ful", "fuv", "fuc", "ffm", "fue", "fuh", "fuq", "fub", "fuf"}),
    "aka": ("Akan (Twi / Fante)", {"aka", "twi", "fat"}),
    "kau": ("Kanuri", {"knc", "kau", "kby", "krt"}),
    "swa": ("Swahili", {"swa", "swh", "swc"}),
    "mlg": ("Malagasy", {"plt", "mlg"}),
    "orm": ("Oromo", {"orm", "gaz", "hae"}),
    "kon": ("Kikongo", {"kon", "kng", "ldi", "kwy"}),
    "ber": ("Berber (Tamazight)", {"ber", "tzm", "zgh", "kab", "shi", "rif", "taq", "thv", "ttq", "tmh"}),
}
_FAMILY_OF = {code: key for key, (_, codes) in FAMILIES.items() for code in codes}


def family_of(code: str) -> str:
    b = base_code(code)
    return _FAMILY_OF.get(b, b)


@lru_cache(maxsize=1)
def country_languages() -> dict[str, dict[str, dict]]:
    """country -> language code -> {"role", "share" (% of the population, if known), "sources"}."""
    table: dict[str, dict[str, dict]] = defaultdict(dict)

    def add(country: str, code: str, role: str, source: str, share: float | None = None) -> None:
        b = base_code(code)
        entry = table[country].setdefault(b, {"role": role, "share": None, "sources": []})
        if ROLES.index(role) < ROLES.index(entry["role"]):
            entry["role"] = role
        if share is not None:
            entry["share"] = max(entry["share"] or 0, round(share, 1))
        if source not in entry["sources"]:
            entry["sources"].append(source)

    # 1. CLDR
    from babel.languages import get_territory_language_info
    for country, cc in ISO2.items():
        for code, info in get_territory_language_info(cc).items():
            c = code.split("_")[0]
            c = TO3.get(c, c)
            status, share = info.get("official_status"), info.get("population_percent") or 0
            if status in ("official", "de_facto_official"):
                add(country, c, "official", "CLDR", share)
            elif status == "official_regional":
                add(country, c, "national", "CLDR", share)
            elif share >= WIDELY_SPOKEN_SHARE:
                add(country, c, "widely spoken", "CLDR", share)
    # 2. the project's own lists (catalog.py)
    for country, roles in COUNTRY_LANGUAGES.items():
        for code in roles["o"]:
            add(country, code, "official", "project")
        for code in roles["w"]:
            add(country, code, "widely spoken", "project")
    # 3. recognised national languages
    for country, codes in NATIONAL.items():
        for code in codes:
            add(country, code, "national", "national law")
    return {c: dict(sorted(langs.items(), key=lambda kv: (ROLES.index(kv[1]["role"]), -(kv[1]["share"] or 0))))
            for c, langs in table.items()}


def language_geo(code: str) -> dict:
    """Every country where a language (or its family, e.g. any Arabic variety) is official, national or widely spoken.

    Each country says whether the detected variety itself is listed there (`home`) and which varieties are,
    so "Egyptian Arabic" highlights all Arabic-speaking countries and marks Egypt as its home.
    """
    b, key = base_code(code), family_of(code)
    generic = b == key or b in {"arb", "ara"}                  # Swahili, Hausa, Modern Standard Arabic, ...
    countries = []
    for country, langs in country_languages().items():
        members = {c: e for c, e in langs.items() if family_of(c) == key}
        if not members:
            continue
        role = min((e["role"] for e in members.values()), key=ROLES.index)
        share = max((e["share"] or 0 for e in members.values()), default=0) or None
        countries.append({
            "name": country, "role": role, "share": share, "africa": country not in OUTSIDE_AFRICA,
            "home": generic or b in members, "varieties": [lang_name(c) for c in members],
        })
    countries.sort(key=lambda c: (not c["africa"], ROLES.index(c["role"]), -(c["share"] or 0), c["name"]))
    family = FAMILIES.get(key, (None,))[0]
    return {"code": b, "name": lang_name(code), "family": family if family and family != lang_name(code) else None,
            "countries": countries, "n_africa": sum(c["africa"] for c in countries)}

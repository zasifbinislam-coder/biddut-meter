"""Map (brand, model) -> 80+ efficiency rating using a curated pattern table.

Coverage focuses on PSUs commonly sold in Bangladesh: Corsair, EVGA, Seasonic,
Cooler Master, MSI, Antec, Thermaltake, Be Quiet, NZXT, Gigabyte, ASUS, FSP,
Super Flower, XPG / ADATA, Lian Li, Phanteks, Deepcool.

If a brand or model isn't recognised the lookup returns None and the wizard
falls back to a safe 85% default.
"""
from __future__ import annotations

import re
from typing import Optional, Dict


# Efficiency at typical (~50%) load
RATING_EFFICIENCY = {
    "white":    0.82,
    "bronze":   0.85,
    "silver":   0.88,
    "gold":     0.90,
    "platinum": 0.92,
    "titanium": 0.94,
}


# Each entry: list of (regex_against_normalised_model, rating).
# Patterns are tested top-to-bottom; first match wins. Be specific first.
PSU_PATTERNS: Dict[str, list] = {
    "corsair": [
        (r"^ax\d{3,4}i?$",               "titanium"),
        (r"^hxi?\d{3,4}i?$",             "platinum"),
        (r"^sf\d{3,4}l?$",               "platinum"),
        (r"^rm\d{3,4}[exi]?$",           "gold"),       # RM, RMx, RMe, RMi
        (r"^rmx\s*\d{3,4}$",             "gold"),
        (r"^tx\d{3,4}m?$",               "gold"),
        (r"^cx\d{3,4}m?$",               "bronze"),
        (r"^cv\d{3,4}$",                 "bronze"),
        (r"^vs\d{3,4}$",                 "white"),
    ],
    "evga": [
        (r"^supernova\s*\d{3,4}\s*t2?$", "titanium"),
        (r"^supernova\s*\d{3,4}\s*p[t236]?$", "platinum"),
        (r"^supernova\s*\d{3,4}\s*p2?$", "platinum"),
        (r"^supernova\s*\d{3,4}\s*g[t23a56]?$", "gold"),
        (r"^supernova\s*\d{3,4}\s*g\+?$", "gold"),
        (r"^supernova\s*\d{3,4}\s*ga$", "gold"),
        (r"^supernova\s*\d{3,4}\s*b[123aqr]?$", "bronze"),
        (r"^\d{3,4}\s*g[23456]$",        "gold"),       # "750 G3"
        (r"^g[23456]\s*\d{3,4}$",        "gold"),       # "G3 750"
        (r"^ga\d{3,4}$",                 "gold"),       # GA750
        (r"^gq\d{3,4}$",                 "gold"),
        (r"^bq\s*\d{3,4}$",              "bronze"),
        (r"^br\s*\d{3,4}$",              "bronze"),
        (r"^b\d{3,4}$",                  "bronze"),
    ],
    "seasonic": [
        (r"^prime\s*(tx|titanium).*",    "titanium"),
        (r"^prime\s*(px|platinum).*",    "platinum"),
        (r"^prime\s*(gx|gold).*",        "gold"),
        (r"^focus\s*gx.*",               "gold"),
        (r"^focus\s*px.*",               "platinum"),
        (r"^focus\s*plus\s*gold.*",      "gold"),
        (r"^focus\s*plus\s*platinum.*",  "platinum"),
        (r"^focus\s*\d+\s*gold$",        "gold"),
        (r"^vertex\s*gx.*",              "gold"),
        (r"^vertex\s*px.*",              "platinum"),
        (r"^core\s*gx.*",                "gold"),
        (r"^core\s*gc.*",                "bronze"),
        (r"^s12\s*ii.*",                 "bronze"),
        (r"^m12\s*ii.*",                 "bronze"),
    ],
    "cooler master": [
        (r"^v\d{3,4}\s*platinum.*",      "platinum"),
        (r"^v\d{3,4}\s*gold.*",          "gold"),
        (r"^v\d{3,4}$",                  "gold"),
        (r"^mwe\s*gold.*",               "gold"),
        (r"^mwe\s*\d{3,4}\s*gold.*",     "gold"),
        (r"^mwe\s*bronze.*",             "bronze"),
        (r"^mwe\s*\d{3,4}\s*bronze.*",   "bronze"),
        (r"^mwe\s*white.*",              "white"),
        (r"^gx\s*gold.*",                "gold"),
        (r"^gx\s*ii\s*gold.*",           "gold"),
        (r"^xg.*platinum.*",             "platinum"),
        (r"^elite\s*v\d.*",              "white"),
        (r"^b\d{3,4}$",                  "bronze"),
    ],
    "msi": [
        (r"^meg\s*ai?\d{3,4}\s*p.*",     "platinum"),
        (r"^mag\s*a\d{3,4}\s*gl?$",      "gold"),
        (r"^mpg\s*a\d{3,4}\s*g.*",       "gold"),
        (r"^mag\s*a\d{3,4}\s*bn?$",      "bronze"),
        (r"^mag\s*pcie5?.*",             "gold"),
        (r"^a\d{3,4}\s*gf$",             "gold"),
        (r"^a\d{3,4}\s*bn?$",            "bronze"),
    ],
    "antec": [
        (r"^hcg.*platinum.*",            "platinum"),
        (r"^hcg.*gold.*",                "gold"),
        (r"^hcg\s*\d+$",                 "gold"),       # newer HCGs are Gold
        (r"^cuprum.*",                   "bronze"),
        (r"^neoeco.*gold.*",             "gold"),
        (r"^neoeco.*",                   "bronze"),
        (r"^earthwatts.*",               "bronze"),
        (r"^ea\d+g$",                    "gold"),
        (r"^ea\d+",                      "bronze"),
        (r"^csk\d+h?$",                  "bronze"),
        (r"^vp\d+",                      "white"),
    ],
    "thermaltake": [
        (r"^toughpower\s*pf.*",          "platinum"),
        (r"^toughpower\s*grand.*",       "gold"),
        (r"^toughpower\s*gf[12]?.*",     "gold"),
        (r"^toughpower\s*gf3.*",         "gold"),
        (r"^toughpower\s*tt\s*premium.*", "gold"),
        (r"^toughpower\s*irgb.*",        "platinum"),
        (r"^smart\s*bm\d+.*",            "bronze"),
        (r"^smart\s*pro\s*rgb.*",        "bronze"),
        (r"^smart\s*\d+w?.*",            "white"),
        (r"^smart\s*standard.*",         "white"),
        (r"^litepower.*",                "white"),
    ],
    "be quiet": [
        (r"^dark\s*power\s*pro.*",       "titanium"),
        (r"^dark\s*power.*",             "platinum"),
        (r"^straight\s*power.*",         "gold"),
        (r"^pure\s*power\s*\d+\s*fm.*",  "gold"),
        (r"^pure\s*power\s*11.*",        "gold"),
        (r"^pure\s*power.*",             "bronze"),
        (r"^system\s*power.*",           "bronze"),
    ],
    "nzxt": [
        (r"^c\d{3,4}\s*platinum.*",      "platinum"),
        (r"^c\d{3,4}\s*gold$",           "gold"),
        (r"^c\d{3,4}$",                  "gold"),
        (r"^e\d{3,4}.*",                 "gold"),
        (r"^h\d{3,4}",                   "bronze"),
    ],
    "gigabyte": [
        (r"^aorus.*p\d+w?$",             "platinum"),
        (r"^aorus.*p\d{3,4}$",           "platinum"),
        (r"^p\d{3,4}gm$",                "gold"),
        (r"^p\d{3,4}b$",                 "bronze"),
        (r"^ud\d{3,4}gm$",               "gold"),
        (r"^gp\s*p\d+gm$",               "gold"),
    ],
    "asus": [
        (r"^rog\s*loki.*platinum.*",     "platinum"),
        (r"^rog\s*loki.*",               "gold"),
        (r"^rog\s*thor.*titanium.*",     "titanium"),
        (r"^rog\s*thor.*platinum.*",     "platinum"),
        (r"^rog\s*thor.*",               "platinum"),
        (r"^rog\s*strix.*platinum.*",    "platinum"),
        (r"^rog\s*strix.*gold.*",        "gold"),
        (r"^rog\s*strix.*",              "gold"),
        (r"^tuf\s*gaming.*\s*gold.*",    "gold"),
        (r"^tuf\s*gaming.*\s*bronze.*",  "bronze"),
        (r"^tuf.*gold.*",                "gold"),
        (r"^tuf.*",                      "bronze"),
        (r"^prime.*gold.*",              "gold"),
    ],
    "fsp": [
        (r"^hydro\s*ptm.*",              "platinum"),
        (r"^hydro\s*g(e|t|pro|m)?.*",    "gold"),
        (r"^hydro.*gold.*",              "gold"),
        (r"^hyper\s*\d+.*",              "bronze"),
        (r"^dagger.*",                   "gold"),
    ],
    "super flower": [
        (r"^leadex\s*titanium.*",        "titanium"),
        (r"^leadex.*platinum.*",         "platinum"),
        (r"^leadex.*gold.*",             "gold"),
        (r"^leadex.*iii.*",              "gold"),
        (r"^leadex.*",                   "gold"),
    ],
    "xpg": [
        (r"^core\s*reactor.*",           "gold"),
        (r"^cybercore.*",                "platinum"),
        (r"^kyber.*",                    "gold"),
        (r"^fusion.*",                   "titanium"),
        (r"^pylon.*",                    "bronze"),
    ],
    "adata": [
        (r"^core\s*reactor.*",           "gold"),
        (r"^pylon.*",                    "bronze"),
    ],
    "lian li": [
        (r"^sp\s*\d+$",                  "gold"),
    ],
    "phanteks": [
        (r"^revolt.*pro.*platinum.*",    "platinum"),
        (r"^revolt.*pro.*",              "gold"),
        (r"^revolt.*x.*",                "platinum"),
        (r"^amp.*",                      "gold"),
    ],
    "deepcool": [
        (r"^pq.*gm.*",                   "gold"),
        (r"^pq\d+m?$",                   "gold"),
        (r"^pm\d+d?$",                   "gold"),
        (r"^pf\d+$",                     "bronze"),
        (r"^da-?\d+m?$",                 "bronze"),
    ],
}


def _norm(s: str) -> str:
    return re.sub(r"[\s_\-]+", " ", (s or "").strip().lower())


def lookup(brand: str, model: str) -> Optional[dict]:
    """Match brand+model against the pattern table.

    Returns dict {rating, efficiency, source} on a hit, else None.
    """
    b = _norm(brand)
    m = _norm(model)
    if not b or not m:
        return None

    # Normalise brand aliases
    alias = {
        "cm": "cooler master",
        "coolermaster": "cooler master",
        "be quiet!": "be quiet",
        "bequiet": "be quiet",
        "tt": "thermaltake",
    }
    b = alias.get(b, b)

    patterns = PSU_PATTERNS.get(b)
    if not patterns:
        return None

    # Try to strip the brand name if user included it
    m = re.sub(rf"^{re.escape(b)}\s+", "", m)

    for pat, rating in patterns:
        if re.search(pat, m):
            return {
                "rating": rating,
                "efficiency": RATING_EFFICIENCY[rating],
                "source": f"pattern '{pat}'",
            }
    return None


def all_brands() -> list[str]:
    return ["Corsair", "EVGA", "Seasonic", "Cooler Master", "MSI", "Antec",
            "Thermaltake", "Be Quiet!", "NZXT", "Gigabyte", "ASUS", "FSP",
            "Super Flower", "XPG", "ADATA", "Lian Li", "Phanteks", "Deepcool",
            "Other / Not listed"]


if __name__ == "__main__":
    samples = [
        ("Corsair", "RM850"), ("Corsair", "RM850x"), ("Corsair", "HX1000"),
        ("Corsair", "CX550M"), ("Corsair", "AX1000"), ("EVGA", "Supernova 750 G3"),
        ("EVGA", "BR 600"), ("Seasonic", "Focus GX-650"), ("Seasonic", "Prime TX-850"),
        ("Cooler Master", "MWE 650 Gold"), ("Cooler Master", "MWE 600 Bronze"),
        ("MSI", "MAG A650BN"), ("MSI", "MPG A850GF"), ("Antec", "NeoEco 650M"),
        ("Antec", "HCG 750 Gold"), ("Thermaltake", "Smart 500"),
        ("Thermaltake", "Toughpower GF1 750"), ("Be Quiet", "Pure Power 11 600"),
        ("Gigabyte", "P750GM"), ("ASUS", "TUF Gaming 750W Bronze"),
        ("FSP", "Hydro G Pro 750"), ("XPG", "Core Reactor 750"),
        ("Deepcool", "PQ750M"),
        ("UnknownBrand", "RandomModel"),  # should miss
    ]
    for brand, model in samples:
        r = lookup(brand, model)
        if r:
            print(f"{brand:<14} {model:<28} -> {r['rating']:<8} "
                  f"({r['efficiency']*100:.0f}%)")
        else:
            print(f"{brand:<14} {model:<28} -> not found")

"""Fertilizer lookup — maps product names to nutrient profiles.

Known products are keyed by common trade name. lookup() does a
case-insensitive partial match and also recognises N:P:K patterns
typed directly into the item_name field.
"""
import re

KNOWN_FERTILIZERS: dict[str, dict] = {
    "NPK 25:5:5":    {"formulation": "25:5:5",   "n": 25, "p": 5,  "k": 5,  "s": 0},
    "NPK 26:5:5":    {"formulation": "26:5:5",   "n": 26, "p": 5,  "k": 5,  "s": 0},
    "NPKS 25:5:5:5": {"formulation": "25:5:5:5", "n": 25, "p": 5,  "k": 5,  "s": 5},
    "Urea":          {"formulation": "46:0:0",   "n": 46, "p": 0,  "k": 0,  "s": 0},
    "CAN":           {"formulation": "26:0:0",   "n": 26, "p": 0,  "k": 0,  "s": 0},
    "ASN":           {"formulation": "26:0:0:15","n": 26, "p": 0,  "k": 0,  "s": 15},
    "SAO":           {"formulation": "21:0:0:24","n": 21, "p": 0,  "k": 0,  "s": 24},
    "DAP":           {"formulation": "18:46:0",  "n": 18, "p": 46, "k": 0,  "s": 0},
    "MoP":           {"formulation": "0:0:60",   "n": 0,  "p": 0,  "k": 60, "s": 0},
    "SoP":           {"formulation": "0:0:50:18","n": 0,  "p": 0,  "k": 50, "s": 18},
}


def lookup(item_name: str) -> dict | None:
    """Match item_name against known fertilizers.

    Returns dict with item_type, item_name, formulation, n, p, k, s
    or None if no match.
    """
    name_lower = item_name.lower().strip()

    # Exact / partial product name match
    for product, profile in KNOWN_FERTILIZERS.items():
        if product.lower() in name_lower or name_lower in product.lower():
            return {"item_type": "fertilizer", "item_name": product, **profile}

    # Try N:P:K pattern like "26:5:5" or "25:5:5:5"
    m4 = re.search(r'(\d+):(\d+):(\d+):(\d+)', item_name)
    if m4:
        return {
            "item_type": "fertilizer",
            "formulation": m4.group(0),
            "n": int(m4.group(1)),
            "p": int(m4.group(2)),
            "k": int(m4.group(3)),
            "s": int(m4.group(4)),
        }

    m3 = re.search(r'(\d+):(\d+):(\d+)', item_name)
    if m3:
        return {
            "item_type": "fertilizer",
            "formulation": m3.group(0),
            "n": int(m3.group(1)),
            "p": int(m3.group(2)),
            "k": int(m3.group(3)),
            "s": 0,
        }

    return None

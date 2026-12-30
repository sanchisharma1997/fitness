"""Packaged food by its barcode, from Open Food Facts (openfoodfacts.org, open data under the ODbL licence).

Only the barcode number leaves our server: never who scanned it. The app must say where the numbers come from.
Anyone can add products there, so numbers can be missing or wrong: people see them before anything is saved.
"""
import logging
import threading
import time
from collections import OrderedDict, deque
from typing import Optional

import requests
from fastapi import APIRouter, Depends, HTTPException

from .auth import current_user
from .models import User

log = logging.getLogger("barcodes")
router = APIRouter(prefix="/api/me")

URL = "https://world.openfoodfacts.org/api/v2/product/{}.json"
FIELDS = "product_name,product_name_en,brands,serving_quantity,serving_quantity_unit,product_quantity,product_quantity_unit,nutriments"
KEEP = 24 * 3600  # seconds a looked-up product is remembered
MOST_KEPT = 500
A_MINUTE = 12  # lookups a minute for everyone together: the database asks apps to go easy on it
NUTRIENTS = {"calories": ("energy-kcal", 900), "protein_g": ("proteins", 100), "carbs_g": ("carbohydrates", 100),
             "fat_g": ("fat", 100), "fiber_g": ("fiber", 100)}  # and the most 100 g can hold

_found: "OrderedDict[str, tuple]" = OrderedDict()
_asked: deque = deque()
_lock = threading.Lock()


def valid(code: str) -> bool:
    """A real shop barcode: EAN-8, UPC-A, EAN-13 or GTIN-14, with the right check digit."""
    if not (code.isascii() and code.isdigit()) or len(code) not in (8, 12, 13, 14):
        return False
    digits = [int(c) for c in code]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    return (10 - total % 10) % 10 == digits[-1]


def _number(value, top: float) -> Optional[float]:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return round(n, 1) if 0 <= n <= top else None  # also drops "not a number"


def _grams(amount, unit) -> Optional[float]:
    n = _number(amount, 5000)
    return n if n and (unit or "g").lower() in ("g", "ml") else None


def read(product: dict) -> Optional[dict]:
    """The parts we use, for 100 g (or 100 ml). None when it has no name or no calories."""
    values = product.get("nutriments") or {}
    per100, missing = {}, []
    for key, (name, top) in NUTRIENTS.items():
        n = _number(values.get(f"{name}_100g"), top)
        if n is None:
            n = _number(values.get(f"{name}_prepared_100g"), top)
        if n is None and key == "calories":
            kj = _number(values.get("energy_100g"), 3800)
            n = None if kj is None else round(kj / 4.184, 1)
        if n is None:
            missing.append(key)
        per100[key] = n or 0
    title = " ".join(str(product.get("product_name_en") or product.get("product_name") or "").split())
    if not title or "calories" in missing:
        return None
    brand = " ".join(str(product.get("brands") or "").split(",")[0].split())
    if brand and len(brand) <= 25 and brand.lower() not in title.lower():  # longer ones are company names
        title = f"{brand} {title}"
    ml = (product.get("product_quantity_unit") or product.get("serving_quantity_unit") or "g").lower() == "ml"
    return {"name": title[:60], "per100": per100, "missing": missing, "unit": "ml" if ml else "g",
            "serving": _grams(product.get("serving_quantity"), product.get("serving_quantity_unit")),
            "pack": _grams(product.get("product_quantity"), product.get("product_quantity_unit"))}


def _ask(code: str) -> Optional[dict]:
    now = time.monotonic()
    with _lock:
        while _asked and now - _asked[0] > 60:
            _asked.popleft()
        if len(_asked) >= A_MINUTE:
            raise HTTPException(429, "Lots of scanning right now. Try again in a minute.")
        _asked.append(now)
    try:
        r = requests.get(URL.format(code), params={"fields": FIELDS}, timeout=8, headers={"User-Agent": "food-lookup/1.0"})
        if r.status_code == 404:
            return None
        r.raise_for_status()
        body = r.json()
    except (requests.RequestException, ValueError) as exc:
        log.warning("Food database didn't answer: %s", type(exc).__name__)
        raise HTTPException(502, "The food database didn't answer. Try again, or type what you ate.")
    product = body.get("product") if isinstance(body, dict) else None
    return read(product) if isinstance(product, dict) else None


@router.get("/food/barcode/{code}")
def look_up(code: str, user: User = Depends(current_user)):
    """Look only: nothing is saved until they add it to their day."""
    if not valid(code):
        raise HTTPException(400, "That isn't a complete barcode. Check the numbers under the lines.")
    now = time.monotonic()
    with _lock:
        hit = _found.get(code)
    if not hit or now - hit[0] > KEEP:
        hit = (now, _ask(code))
        with _lock:
            _found[code] = hit
            _found.move_to_end(code)
            while len(_found) > MOST_KEPT:
                _found.popitem(last=False)
    if not hit[1]:
        raise HTTPException(404, "That product isn't in the food database yet. Type what you ate instead.")
    return {"code": code, **hit[1]}

"""Build Amazon links. Direct and uncloaked, as the Associates policies require."""
from __future__ import annotations

from urllib.parse import quote_plus

STORES = {"us": ("www.amazon.com", "Amazon US"), "uk": ("www.amazon.co.uk", "Amazon UK")}


def tags(cfg: dict) -> dict[str, str]:
    a = cfg.get("amazon") or {}
    return {s: (a.get(f"{s}_tag") or "").strip() for s in STORES}


def link(product: dict, store: str, tag: str) -> dict:
    """Pick the best link we have: a pasted Amazon link, then an ASIN, then a search."""
    host, label = STORES[store]
    pasted = (product.get(f"link_{store}") or "").strip()
    asin = (product.get(f"asin_{store}") or "").strip()
    if pasted:
        # Copied from Amazon's own link tool, so it already carries the tracking ID.
        return {"url": pasted, "label": label, "kind": "pasted", "paid": True}
    if asin:
        url = f"https://{host}/dp/{asin}" + (f"?tag={quote_plus(tag)}" if tag else "")
        return {"url": url, "label": label, "kind": "product", "paid": bool(tag)}
    url = f"https://{host}/s?k={quote_plus(product.get('search') or product['name'])}"
    if tag:
        url += f"&tag={quote_plus(tag)}"
    return {"url": url, "label": label, "kind": "search", "paid": bool(tag)}


def is_live(cfg: dict, products: dict) -> bool:
    """True once any link on the site can earn commission."""
    t = tags(cfg)
    return any(link(p, s, t[s])["paid"] for p in products.values() for s in STORES)

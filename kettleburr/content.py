"""Load settings, products and guides."""
from __future__ import annotations

import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config() -> dict:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    cfg["site"]["base_url"] = (os.environ.get("SITE_BASE_URL") or cfg["site"]["base_url"]).rstrip("/")
    return cfg


def load_products() -> dict[str, dict]:
    products = yaml.safe_load((ROOT / "data" / "products.yaml").read_text(encoding="utf-8"))
    for slug, p in products.items():
        p["slug"] = slug
    return products


def load_guides() -> list[dict]:
    guides = []
    for path in sorted((ROOT / "content" / "guides").glob("*.md")):
        m = re.match(r"^---\n(.*?)\n---\n(.*)$", path.read_text(encoding="utf-8"), re.S)
        if not m:
            raise ValueError(f"{path.name}: missing the --- header block")
        g = yaml.safe_load(m.group(1))
        g.update(slug=path.stem, body=m.group(2).strip())
        guides.append(g)
    return sorted(guides, key=lambda g: g["order"])

"""Build the static website into _site/."""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import shutil
from email.utils import format_datetime
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import amazon
from .content import ROOT, load_guides, load_products
from .images import make_card

SHORTCODE = re.compile(r"^\[\[(product|compare):\s*([^\]|]+?)\s*(?:\|\s*([^\]]+?)\s*)?\]\]$", re.M)


def build_site(cfg: dict, out: Path | None = None, preview: bool = False) -> int:
    """preview=True writes explicit index.html links so the site opens without a web server."""
    out = out or ROOT / "_site"
    site, base, tags = cfg["site"], cfg["site"]["base_url"], amazon.tags(cfg)
    products, guides = load_products(), load_guides()
    live = amazon.is_live(cfg, products)
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))
    env.globals.update(site=site, live=live, year=dt.date.today().year,
                       icon=lambda name: (ROOT / "static" / "icons" / f"{name}.svg").read_text(encoding="utf-8"))
    by_slug = {g["slug"]: g for g in guides}

    for p in products.values():
        p["links"] = [amazon.link(p, s, tags[s]) for s in amazon.STORES]

    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "static", out / "static")

    def write(path: str, template: str, **ctx) -> None:
        """path is '' for the homepage or like 'guides/slug/'."""
        root = "../" * path.count("/") or "./"

        def u(target: str = "") -> str:
            return root + target + ("index.html" if preview else "")

        target = out / path / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        ctx = {"canonical": f"{base}/{path}", "og_type": "website", "og_image": None, **ctx}
        if "md" in ctx:
            ctx["body_html"] = render_body(ctx.pop("md"), u)
        target.write_text(env.get_template(template).render(u=u, root=root, **ctx), encoding="utf-8")

    def render_body(md: str, u) -> str:
        blocks: list[str] = []

        def expand(m: re.Match) -> str:
            kind, slugs, extra = m.groups()
            if kind == "product":
                p = products[slugs]
                block = env.get_template("_product.html").render(p=p, verdict=extra or p["best_for"])
            else:
                rows = [products[s.strip()] for s in slugs.split(",")]
                cols = [c.strip() for c in extra.split(",")]
                block = env.get_template("_compare.html").render(rows=rows, cols=cols)
            blocks.append(block)
            return f"\n\nBLOCK{len(blocks) - 1}END\n\n"

        def guide_link(m: re.Match) -> str:
            by_slug[m.group(1)]  # a typo in a guide link should stop the build
            return f"({u('guides/' + m.group(1) + '/')})"

        md = re.sub(r"\(guide:([\w-]+)\)", guide_link, SHORTCODE.sub(expand, md))
        body = markdown.markdown(md, extensions=["extra", "sane_lists", "smarty"])
        body = body.replace('<a href="http', '<a rel="noopener" target="_blank" href="http')
        return re.sub(r"<p>BLOCK(\d+)END</p>", lambda m: blocks[int(m.group(1))], body)

    for g in guides:
        g["published"] = dt.date.fromisoformat(str(g["date"]))
        g["when"] = g["published"].strftime("%-d %B %Y")
        path = f"guides/{g['slug']}/"
        make_card(g["title"], site["name"], out / path / "card.png")
        image = f"{base}/{path}card.png"
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"],
              "description": g["description"], "datePublished": str(g["date"]), "image": [image],
              "mainEntityOfPage": f"{base}/{path}",
              "author": {"@type": "Organization", "name": site["name"]},
              "publisher": {"@type": "Organization", "name": site["name"]}}
        g["short_html"] = [markdown.markdown(s).removeprefix("<p>").removesuffix("</p>") for s in g["short"]]
        write(path, "guide.html", g=g, md=g["body"], page_title=g["title"], description=g["description"],
              related=[by_slug[s] for s in g["related"]], og_type="article", og_image=image,
              json_ld=json.dumps(ld, ensure_ascii=False).replace("</", "<\\/"))

    write("", "index.html", guides=guides, page_title=f"{site['name']}: {site['tagline']}", description=site["tagline"])

    email = site.get("contact_email")
    contact = f"[{email}](mailto:{email})" if email else f"[send a message on GitHub]({site['contact_url']})"
    pages = []
    for f in sorted((ROOT / "pages").glob("*.md")):
        text = f.read_text(encoding="utf-8")
        text = text.replace("{{site_name}}", site["name"]).replace("{{contact}}", contact)
        title, _, body = text.partition("\n")
        title = title.lstrip("# ").strip()
        write(f"{f.stem}/", "page.html", title=title, md=body, page_title=f"{title} · {site['name']}", description=title)
        pages.append(f.stem)

    write_extras(out, site, base, guides, pages)
    return len(guides)


def write_extras(out: Path, site: dict, base: str, guides: list[dict], pages: list[str]) -> None:
    urls = [f"{base}/"] + [f"{base}/guides/{g['slug']}/" for g in guides] + [f"{base}/{p}/" for p in pages]
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(f"<url><loc>{html.escape(x)}</loc></url>" for x in urls) + "\n</urlset>\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    items = "".join(
        f"<item><title>{html.escape(g['title'])}</title><link>{base}/guides/{g['slug']}/</link>"
        f"<guid>{base}/guides/{g['slug']}/</guid>"
        f"<pubDate>{format_datetime(dt.datetime.combine(g['published'], dt.time(12), dt.timezone.utc))}</pubDate>"
        f"<description>{html.escape(g['description'])}</description></item>" for g in guides)
    (out / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{html.escape(site["name"])}</title>'
        f"<link>{base}/</link><description>{html.escape(site['tagline'])}</description>{items}</channel></rss>\n",
        encoding="utf-8")
    (out / "404.html").write_text(
        f'<!DOCTYPE html><meta charset="utf-8"><title>Page not found</title><p>That page does not exist. '
        f'<a href="{base}/">Go to {html.escape(site["name"])}</a>.</p>', encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")

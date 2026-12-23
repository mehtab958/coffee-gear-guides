import html
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from kettleburr import amazon, cli, content, site, threads


def build(tmp_path, us="", uk="", preview=False):
    cfg = content.load_config()
    cfg["amazon"] = {"us_tag": us, "uk_tag": uk}
    site.build_site(cfg, out=tmp_path / "s", preview=preview)
    return {str(p.relative_to(tmp_path / "s")): p.read_text(encoding="utf-8") for p in (tmp_path / "s").rglob("*.html")}


def amazon_links(pages):
    found = re.findall(r'<a [^>]*href="(https://www\.amazon\.[^"]+)"[^>]*>([^<]*)<', "".join(pages.values()))
    return [(html.unescape(u), text) for u, text in found]


def test_enough_original_posts_for_amazon():
    assert len(content.load_guides()) >= 10


def test_links_carry_the_right_tag_and_label(tmp_path):
    pages = build(tmp_path, us="me-20", uk="me-21")
    links = amazon_links(pages)
    assert links
    for url, text in links:
        u = urlparse(url)
        assert parse_qs(u.query)["tag"] == ["me-21" if u.netloc.endswith(".co.uk") else "me-20"]
        assert "(paid link)" in text and "Amazon" in text
    for name, page in pages.items():
        if name != "404.html":
            assert "As an Amazon Associate I earn from qualifying purchases." in page


def test_no_affiliate_claim_before_tags_exist(tmp_path):
    pages = build(tmp_path)
    everything = "".join(pages.values())
    assert "As an Amazon Associate" not in everything and "tag=" not in everything
    assert not any("(paid link)" in t for _, t in amazon_links(pages))


def test_one_store_tagged_labels_only_that_store(tmp_path):
    for url, text in amazon_links(build(tmp_path, us="me-20")):
        assert ("(paid link)" in text) == ("amazon.com/" in url)


def test_no_prices_ratings_or_remote_images(tmp_path):
    for name, page in build(tmp_path, us="me-20").items():
        text = re.sub(r"<[^>]+>", " ", page)
        assert not re.search(r"[$£€]\s?\d", text), name
        assert "aggregateRating" not in page and "★" not in page
        assert not re.search(r'<(img|script)[^>]+src="http', page), name


@pytest.mark.parametrize("preview", [False, True])
def test_internal_links_resolve(tmp_path, preview):
    root = tmp_path / "s"
    for name, page in build(tmp_path, preview=preview).items():
        assert "[[" not in page and "**" not in page and "BLOCK" not in page and "(guide:" not in page, name
        ids = set(re.findall(r'id="([^"]+)"', page))
        for href in re.findall(r'href="([^"]+)"', page):
            if re.match(r"https?:|mailto:", href):
                continue
            path, _, frag = href.partition("#")
            if not path:
                assert frag in ids, (name, href)
                continue
            target = (root / name).parent / path
            assert (target / "index.html" if target.is_dir() else target).exists(), (name, href)


def test_threads_posts_fit_and_disclose():
    for g in content.load_guides():
        assert len(g["threads"]) == 2
        for post in g["threads"]:
            main, _, reply = threads.compose(post, "https://x.test/g/", "reply", True)
            assert main == post and len(post.encode()) <= 500
            assert "affiliate links" in reply
        text, link, _ = threads.compose("a" * 600, "https://x.test/", "attach", True)
        assert len(text) <= 500 and "affiliate links" in text and link
        assert "affiliate" not in threads.compose("hi", "u", "reply", False)[2]


def test_posts_never_repeat():
    guides, state, seen = content.load_guides(), {}, []
    while found := cli.next_post(guides, state):
        state[found[0]] = 1
        seen.append(found[2])
    assert len(seen) == len(set(seen)) == 24


def test_failed_reply_does_not_repost(tmp_path, monkeypatch):
    f = tmp_path / "state.json"
    f.write_text("{}")
    monkeypatch.setattr(cli, "STATE", f)
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    monkeypatch.setenv("THREADS_ACCESS_TOKEN", "t")
    calls = []

    def publish(self, text, link=None, reply_to=None, topic_tag=None):
        calls.append(text)
        if reply_to:
            raise threads.ThreadsError("boom")
        return "1"

    monkeypatch.setattr(threads.ThreadsClient, "publish_text", publish)
    with pytest.raises(threads.ThreadsError):
        cli.main(["promote"])
    assert len(json.loads(f.read_text())) == 1


def test_pasted_link_wins():
    p = {"name": "X", "asin_us": "B000000000", "link_us": "https://amzn.to/abc"}
    assert amazon.link(p, "us", "me-20")["url"] == "https://amzn.to/abc"

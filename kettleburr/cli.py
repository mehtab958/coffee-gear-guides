"""Commands:

  python -m kettleburr.cli build                   build the website into _site/
  python -m kettleburr.cli links                   list every Amazon link, to check by hand
  python -m kettleburr.cli promote [--dry-run]     post the next guide to Threads
  python -m kettleburr.cli refresh-threads-token   renew the Threads token
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time

from . import amazon
from .content import ROOT, load_config, load_guides, load_products

STATE = ROOT / "data" / "threads-state.json"


def cmd_build(args) -> int:
    from .site import build_site

    cfg = load_config()
    n = build_site(cfg, preview=args.preview)
    print(f"Built {n} guides into _site/")
    for store, tag in amazon.tags(cfg).items():
        if not tag:
            print(f"NOTE: no {store.upper()} tracking ID in config.yaml, so {store.upper()} links earn nothing yet")
    return 0


def cmd_links(args) -> int:
    tags = amazon.tags(load_config())
    print("# Amazon links to check\n\nOpen each one and make sure it shows the right product.\n")
    print("| Product | Amazon US | Amazon UK |\n|---|---|---|")
    for p in load_products().values():
        cells = [f"[{ln['kind']}]({ln['url']})" for ln in (amazon.link(p, s, tags[s]) for s in amazon.STORES)]
        print(f"| {p['name']} | " + " | ".join(cells) + " |")
    return 0


def next_post(guides: list[dict], state: dict) -> tuple[str, dict, str] | None:
    """Every guide's first post goes out before any guide's second. Nothing is ever repeated."""
    for i in range(max(len(g["threads"]) for g in guides)):
        for g in guides:
            key = f"{g['slug']}#{i + 1}"
            if i < len(g["threads"]) and key not in state:
                return key, g, g["threads"][i]
    return None


def cmd_promote(args) -> int:
    from .threads import ThreadsClient, compose

    cfg = load_config()
    state = json.loads(STATE.read_text(encoding="utf-8"))
    found = next_post(load_guides(), state)
    if not found:
        print("Every prepared post has been published. Add more under 'threads:' in the guides.")
        return 0
    key, guide, text = found
    url = f"{cfg['site']['base_url']}/guides/{guide['slug']}/"
    main_text, link, reply = compose(text, url, cfg["threads"]["link_mode"], amazon.is_live(cfg, load_products()))
    if args.dry_run:
        print(f"{key}\nPOST:  {main_text}\nLINK:  {link}\nREPLY: {reply}\nTOPIC: {guide['threads_topic']}")
        return 0
    client = ThreadsClient(os.environ.get("THREADS_ACCESS_TOKEN", ""), os.environ.get("THREADS_USER_ID", "me"))
    post_id = client.publish_text(main_text, link=link, topic_tag=guide["threads_topic"])
    # Save before the reply: if the reply fails, the post must not be published twice.
    state[key] = {"id": post_id, "posted_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print(f"Posted {key}")
    if reply:
        time.sleep(10)
        client.publish_text(reply, link=url, reply_to=post_id)
    return 0


def cmd_refresh(args) -> int:
    from .threads import refresh_long_lived_token

    data = refresh_long_lived_token(os.environ.get("THREADS_ACCESS_TOKEN", ""))
    if os.environ.get("NEW_TOKEN_FILE"):  # goes to a file for the workflow, never to the log
        with open(os.environ["NEW_TOKEN_FILE"], "w") as f:
            f.write(data["access_token"])
    print(f"Token renewed for about {int(data.get('expires_in', 0)) // 86400} days")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kettleburr")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--preview", action="store_true", help="make links that work when opened as plain files")
    sub.add_parser("links")
    sub.add_parser("promote").add_argument("--dry-run", action="store_true")
    sub.add_parser("refresh-threads-token")
    args = ap.parse_args(argv)
    return {"build": cmd_build, "links": cmd_links, "promote": cmd_promote,
            "refresh-threads-token": cmd_refresh}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

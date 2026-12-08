#!/usr/bin/env python3
"""Update the live status of the links in data/links.json.

Only public, reachable networks are checked:
  * clearnet http(s) pages   -> HEAD, then GET if HEAD is rejected
  * Discord invites         -> the public invite API
  * .onion / .i2p           -> skipped (needs Tor/I2P; upstream status is kept)
  * t.me                   -> skipped (upstream status is kept)

Results are written in place, so the site can show online / offline / expired
without ever adding duplicates.

Usage:
    python scripts/check_status.py [--limit N] [--workers 32] [--timeout 10]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "links.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
DISCORD_INVITE = re.compile(r"https?://(?:discord\.gg|discord(?:app)?\.com/invite)/([A-Za-z0-9-]+)", re.I)


def classify(code: int) -> str:
    if code in (404, 410):
        return "expired"
    if 200 <= code < 400 or code in (401, 403, 405, 429):
        return "online"
    if code >= 500:
        return "offline"
    return "unknown"


def check_http(url: str, timeout: int) -> tuple[str, int, str]:
    try:
        resp = requests.head(url, timeout=timeout, allow_redirects=True,
                             headers={"User-Agent": UA})
        if resp.status_code in (400, 401, 403, 405, 501):
            resp = requests.get(url, timeout=timeout, allow_redirects=True, stream=True,
                                headers={"User-Agent": UA})
        code = resp.status_code
        resp.close()
        return classify(code), code, ""
    except requests.RequestException as exc:
        return "offline", 0, type(exc).__name__


def check_discord(url: str, timeout: int) -> tuple[str, int, str]:
    match = DISCORD_INVITE.search(url)
    if not match:
        return check_http(url, timeout)
    code = match.group(1)
    try:
        resp = requests.get(f"https://discord.com/api/v10/invites/{code}?with_counts=true",
                            timeout=timeout, headers={"User-Agent": UA})
        if resp.status_code == 200:
            return "online", 200, ""
        if resp.status_code == 404:
            return "expired", 404, ""
        return classify(resp.status_code), resp.status_code, ""
    except requests.RequestException as exc:
        return "offline", 0, type(exc).__name__


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="check at most N links (0 = all)")
    parser.add_argument("--workers", type=int, default=32)
    parser.add_argument("--timeout", type=int, default=10)
    args = parser.parse_args()

    if not DATA.exists():
        print(f"missing {DATA}", file=sys.stderr)
        return 1
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    links = payload.get("links", [])

    targets = [
        link for link in links
        if link.get("network") in ("clearnet", "discord")
        and link.get("url", "").startswith(("http://", "https://"))
    ]
    if args.limit:
        targets = targets[: args.limit]
    print(f"checking {len(targets)} links with {args.workers} workers...")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    by_id = {link["id"]: link for link in links}
    done = 0
    changed = 0
    alive = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {}
        for link in targets:
            fn = check_discord if link.get("network") == "discord" else check_http
            futures[pool.submit(fn, link["url"], args.timeout)] = link
        for future in as_completed(futures):
            link = futures[future]
            status, code, _error = future.result()
            entry = by_id[link["id"]]
            if entry.get("status") != status or entry.get("http_status") != code:
                changed += 1
            entry["status"] = status
            entry["http_status"] = code
            entry["checked_at"] = now
            if status == "online":
                alive += 1
            done += 1
            if done % 50 == 0:
                print(f"  {done}/{len(targets)} | {alive} online | {changed} changed")

    payload["checked_at"] = now
    DATA.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"done: {done} checked, {alive} online, {changed} status changes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

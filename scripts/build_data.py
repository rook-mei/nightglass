#!/usr/bin/env python3
"""Build data/links.json from the deepdarkCTI markdown collections.

The upstream project (https://github.com/fastfire/deepdarkCTI) keeps its
sources in markdown tables. This script parses every table, normalises the
URLs, drops duplicates and writes a compact JSON file used by the website.

Usage:
    python scripts/build_data.py [path-to-deepdarkCTI-checkout]
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "links.json"

# file -> (id, display name, short description, accent colour)
FILES: dict[str, tuple[str, str, str, str]] = {
    "forum.md": ("forums", "Forums", "Hacking and cybercrime forums", "#2ee6a8"),
    "markets.md": ("markets", "Markets", "Dark-web marketplaces", "#d9a441"),
    "ransomware_gang.md": ("ransomware", "Ransomware", "Ransomware gangs and leak sites", "#ff7b72"),
    "telegram_threat_actors.md": ("telegram-actors", "Telegram Actors", "Threat actors on Telegram", "#58A6FF"),
    "telegram_infostealer.md": ("telegram-stealers", "Telegram Stealers", "Infostealer channels on Telegram", "#a371f7"),
    "discord.md": ("discord", "Discord", "Discord servers and communities", "#5865F2"),
    "search_engines.md": ("search-engines", "Search Engines", "Dark-web search engines", "#39d2c0"),
    "twitter.md": ("twitter", "Twitter / X", "Security researchers to follow", "#1d9bf0"),
    "twitter_threat_actors.md": ("twitter-actors", "Twitter Actors", "Threat actors on Twitter / X", "#f778ba"),
    "exploits.md": ("exploits", "Exploits", "Exploit databases and resources", "#ffa657"),
    "cve_most_exploited.md": ("cves", "Most Exploited CVEs", "CVEs with public PoCs", "#f85149"),
    "maas.md": ("maas", "Malware-as-a-Service", "MaaS offerings", "#d2a8ff"),
    "malware_samples.md": ("malware-samples", "Malware Samples", "Sample sources and archives", "#8b949e"),
    "phishing.md": ("phishing", "Phishing", "Phishing kits and resources", "#f0883e"),
    "commercial_services.md": ("services", "Commercial Services", "Criminal service providers", "#79c0ff"),
    "counterfeit_goods.md": ("counterfeit", "Counterfeit Goods", "Counterfeit shops", "#e3b341"),
    "defacement.md": ("defacement", "Defacement", "Defacement archives", "#bc8cff"),
    "others.md": ("others", "Others", "Everything else worth tracking", "#7d8590"),
    "rat.md": ("rats", "RATs", "Remote access trojans", "#ff9492"),
}

# Columns that hold a description of some kind (never credentials).
DESC_KEYS = (
    "description", "threat actor name", "type of attacks", "type", "details",
    "notes", "category", "tags",
)

STATUS_MAP = {
    "online": "online", "valid": "online", "active": "online", "alive": "online",
    "up": "online", "working": "online",
    "offline": "offline", "dead": "offline", "down": "offline",
    "expired": "expired", "invalid": "expired", "deleted": "expired",
}

MD_LINK = re.compile(r"\[([^\]]*)\]\(\s*([^)\s]+)\s*\)")
BARE_URL = re.compile(r"(?:https?://|www\.)[^\s<>|\]\)]+", re.I)
ONION_URL = re.compile(r"[a-z2-7]{16,56}\.onion(?::\d+)?(?:/[^\s<>|)\]]*)?", re.I)
I2P_URL = re.compile(r"[a-z2-7]{40,64}\.b32\.i2p(?::\d+)?(?:/[^\s<>|)\]]*)?", re.I)
TELEGRAM_URL = re.compile(r"(?:https?://)?t\.me/[A-Za-z0-9_+\-/]+", re.I)
SEPARATOR = re.compile(r"^:?-{2,}:?$")


def table_rows(text: str):
    """Yield (header, rows) for every markdown table in a file."""
    header: list[str] | None = None
    rows: list[list[str]] = []
    for raw in text.splitlines() + [""]:
        line = raw.strip()
        if not line.startswith("|"):
            if header is not None and rows:
                yield header, rows
            header, rows = None, []
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if header is None:
            header = [c.lower() for c in cells]
            continue
        if cells and all(SEPARATOR.match(c) for c in cells if c):
            continue
        rows.append(cells)


def clean_text(value: str) -> str:
    value = MD_LINK.sub(lambda m: m.group(1) or m.group(2), value or "")
    value = re.sub(r"[*_`#>]+", "", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" -|")


def normalize_url(url: str) -> str:
    url = (url or "").strip().strip("<>").replace("&amp;", "&")
    if not url:
        return ""
    url = url.rstrip(".,;")
    if url.startswith("//"):
        url = "https:" + url
    if url.lower().startswith("mailto:"):
        return ""
    if re.match(r"^[\w.-]+\.onion", url, re.I):
        url = "http://" + url
    elif re.match(r"^[\w.-]+\.b32\.i2p", url, re.I):
        url = "http://" + url
    elif re.match(r"^t\.me/", url, re.I):
        url = "https://" + url
    elif not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        if "." in url.split("/")[0]:
            url = "https://" + url
        else:
            return ""
    # unwrap common redirectors
    m = re.match(r"https?://href\.li/\?(.+)$", url, re.I)
    if m:
        url = m.group(1)
    return url


def network_of(url: str) -> str:
    try:
        host = (urlsplit(url).hostname or "").lower()
    except ValueError:
        host = ""
    if host.endswith(".onion"):
        return "tor"
    if host.endswith(".i2p"):
        return "i2p"
    if "discord" in host:
        return "discord"
    if host in ("t.me", "telegram.me", "telegram.dog"):
        return "telegram"
    return "clearnet"


def norm_status(raw: str) -> str:
    value = (raw or "").strip().lower()
    for key, status in STATUS_MAP.items():
        if key in value:
            return status
    return "unknown"


def first_url(text: str) -> tuple[str, str]:
    """Return (url, link text) from a table row."""
    m = MD_LINK.search(text)
    if m:
        return normalize_url(m.group(2)), clean_text(m.group(1))
    for pattern in (TELEGRAM_URL, BARE_URL, ONION_URL, I2P_URL):
        m = pattern.search(text)
        if m:
            return normalize_url(m.group(0)), ""
    return "", ""


def parse_file(path: Path, category: str):
    entries = []
    text = path.read_text(encoding="utf-8", errors="replace")
    for header, rows in table_rows(text):
        index = {name: i for i, name in enumerate(header)}
        for cells in rows:
            row = {name: (cells[i] if i < len(cells) else "") for name, i in index.items()}
            joined = " | ".join(cells)

            if category == "cves":
                vendor = clean_text(row.get("vendor", ""))
                cve = clean_text(row.get("cve", ""))
                kind = clean_text(row.get("type", ""))
                url, _ = first_url(row.get("poc", ""))
                name = " · ".join(p for p in (vendor, cve) if p) or "CVE"
                if not url and cve:
                    url = f"https://nvd.nist.gov/vuln/detail/{cve}"
                desc = " · ".join(p for p in (cve, kind) if p)
            else:
                url, link_text = first_url(joined)
                name = link_text or clean_text(next((c for c in cells if c), "")) or (urlsplit(url).hostname or "")
                desc = " · ".join(
                    clean_text(row.get(key, "")) for key in DESC_KEYS
                    if clean_text(row.get(key, ""))
                )

            if not url:
                continue
            status_col = next((v for k, v in row.items() if "status" in k), "")
            entries.append({
                "category": category,
                "name": name[:160],
                "url": url[:500],
                "description": desc[:300],
                "status": norm_status(status_col),
                "network": network_of(url),
                "source_file": path.name,
            })
    return entries


def source_commit(src: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(src), "rev-parse", "--short", "HEAD"],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return ""


def main() -> int:
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
    else:
        src = Path(os.environ.get("DEEPDARK_SRC", Path.cwd() / "deepdarkCTI"))
    if not src.is_dir():
        print(f"deepdarkCTI checkout not found: {src}", file=sys.stderr)
        return 1

    links = []
    categories = []
    for filename, (cat_id, name, description, color) in FILES.items():
        path = src / filename
        if not path.exists():
            continue
        entries = parse_file(path, cat_id)
        seen = set()
        unique = []
        for entry in entries:
            key = entry["url"].lower().rstrip("/")
            if key in seen:
                continue
            seen.add(key)
            unique.append(entry)
        if not unique:
            continue
        links.extend(unique)
        categories.append({
            "id": cat_id, "name": name, "description": description,
            "color": color, "count": len(unique),
        })

    for i, entry in enumerate(links, 1):
        entry["id"] = i
        entry["checked_at"] = ""
        entry["http_status"] = 0

    # Keep the last live-check result for URLs that are still listed upstream.
    if OUT.exists():
        try:
            previous = {
                item["url"].lower(): item
                for item in json.loads(OUT.read_text(encoding="utf-8")).get("links", [])
            }
        except (OSError, ValueError):
            previous = {}
        for entry in links:
            old = previous.get(entry["url"].lower())
            if old and old.get("checked_at"):
                entry["status"] = old.get("status", entry["status"])
                entry["checked_at"] = old["checked_at"]
                entry["http_status"] = old.get("http_status", 0)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "fastfire/deepdarkCTI",
        "source_url": "https://github.com/fastfire/deepdarkCTI",
        "source_commit": source_commit(src),
        "count": len(links),
        "categories": categories,
        "links": links,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT} - {len(links)} links in {len(categories)} categories")
    for cat in categories:
        print(f"  {cat['name']:<22} {cat['count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

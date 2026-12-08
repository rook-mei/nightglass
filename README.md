<div align="center">

<img src="assets/logo.svg" alt="NIGHTGLASS logo" width="92" height="92">

# NIGHTGLASS

<samp>a dark-web &amp; threat-actor index</samp>

[![Live site](https://img.shields.io/badge/live-rook--mei.github.io%2Fnightglass-2ee6a8?style=flat-square)](https://rook-mei.github.io/nightglass/)
![Sources](https://img.shields.io/badge/sources-2%2C810-d9a441?style=flat-square)
![Categories](https://img.shields.io/badge/categories-19-58A6FF?style=flat-square)
![License](https://img.shields.io/badge/license-GPL--3.0-8957e5?style=flat-square)
![No framework](https://img.shields.io/badge/frontend-vanilla%20JS-f7df1e?style=flat-square)

<img src="docs/preview.jpg" alt="NIGHTGLASS panel" width="100%">

</div>

A searchable index of the deep/dark web and threat-intelligence sources collected by
[deepdarkCTI](https://github.com/fastfire/deepdarkCTI) - cleaned, deduplicated and refreshed
automatically.

## What it is

NIGHTGLASS turns the deepdarkCTI markdown collections into a fast, filterable web index:

- **2,800+ sources** across 19 categories - forums, markets, ransomware crews, Telegram actors and stealers, Discord servers, dark-web search engines, exploits, CVEs, MaaS, phishing, RATs and more
- **Search** by name, description or domain
- **Filter** by category and status, sort by name, status or last check
- **Status badges** - online / offline / expired / unknown, checked automatically
- **Per-category colours**, counts and shareable filter URLs
- **Light and dark theme**, remembered per browser
- **Responsive** - one column on phones, three or more on desktop
- **No framework, no build step, no tracking** - plain HTML, CSS and JavaScript

## Data pipeline

```
fastfire/deepdarkCTI  ──►  scripts/build_data.py  ──►  data/links.json  ──►  index.html
                                   ▲                        │
                                   │                        ▼
                            GitHub Actions  ◄──  scripts/check_status.py
                            (daily cron)          (live status checks)
```

### `scripts/build_data.py`

Parses every markdown table in the upstream repository, normalises URLs
(`ip:port`, `t.me/...`, `.onion`, `.i2p`, redirectors), maps the status column, drops
duplicates and keeps the last live-check result for URLs that are still listed.
It writes a compact `data/links.json` with the category metadata.

### `scripts/check_status.py`

Checks the reachable links and updates their status in place:

- clearnet pages: `HEAD`, then `GET` when the server rejects `HEAD`
- Discord invites: the public invite API
- `.onion` / `.i2p`: skipped (needs Tor / I2P)
- `t.me`: skipped (the upstream status is kept)

`404`/`410` become **expired**, connection errors and `5xx` become **offline**,
`2xx`/`3xx` (and `401`/`403`/`429`) become **online**.

### Automatic updates

`.github/workflows/update.yml` runs every day:

1. clones the latest deepdarkCTI
2. rebuilds `data/links.json`
3. checks the live status of the reachable links
4. commits the result - GitHub Pages redeploys automatically

You can also run it by hand from **Actions → Update index → Run workflow**.

## Run it locally

```bash
git clone https://github.com/rook-mei/nightglass.git
cd nightglass

# fetch the upstream collections and build the data
git clone --depth 1 https://github.com/fastfire/deepdarkCTI.git upstream
python scripts/build_data.py upstream

# optional: refresh the live statuses (needs requests)
python scripts/check_status.py --workers 32 --timeout 10

# serve the site
python -m http.server 8080
```

Open <http://127.0.0.1:8080>.

## Project layout

```
index.html              the page
styles.css              hand-written theme (light + dark)
app.js                  search, filters, rendering, theme
assets/                 logo and favicon
docs/preview.jpg        panel screenshot
data/links.json         generated index
scripts/build_data.py   deepdarkCTI -> links.json
scripts/check_status.py live status checker
.github/workflows/      daily refresh
```

## Credits and license

- Data: [deepdarkCTI](https://github.com/fastfire/deepdarkCTI) by fastfire - **GPL-3.0**.
- This project is therefore released under the **GNU General Public License v3.0**.
- Built by [OnionVuln](https://github.com/ovulndeveloper) in the [rook-mei](https://github.com/rook-mei) organization.

> For defensive research and awareness only. The links point to third-party sites -
> never open them on a machine you care about, and follow your local law.

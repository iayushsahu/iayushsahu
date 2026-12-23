# Repository Redesign Notes (`iayushsahu2`)

This repository is an upgraded clone of [`iayushsahu/iayushsahu`](https://github.com/iayushsahu/iayushsahu) with broken elements fixed, content brought up to date, and every dynamic card replaced by **self-hosted, dual-theme (light + dark) animated SVGs**.

## What Was Broken in the Original README

| Old Element | Issue Found | Fix Applied |
| :--- | :--- | :--- |
| `github-readme-activity-graph.vercel.app` | Returned **HTTP 402 Payment Required** | Replaced with self-hosted `assets/activity-{dark,light}.svg` (trend curve + 52-week heatmap) |
| `github-profile-trophy.vercel.app` | Returned **HTTP 402 Payment Required** | Removed dead widget; unified metrics into `assets/stats-{dark,light}.svg` |
| `github-readme-stats` & `streak-stats` | Rate limits, unreliable free hosting, misses private contributions | Replaced with self-hosted `stats` & `languages` SVGs driven by GraphQL |
| `img-for-projects/blob/main/...gif` | Served `text/html` instead of raw image (missing `?raw=true`) | Replaced with custom animated `assets/hero-{dark,light}.svg` |
| `[![Typing SVG](...)](...)` inside `<div>` | Rendered raw markdown inside HTML block without blank lines | Replaced with pure SVG blinking-cursor terminal tagline in the hero banner |
| `<div size='20px'>` & unclosed `<a>` tags | Invalid HTML & broken layout alignment | Clean semantic HTML and `<picture>` light/dark switching |
| `youtube.com/c/iayushsahu` & unverified links | Returned **HTTP 404** / `403` errors | Curated working social/contact buttons with verified icons |
| Broken Shields.io logo slugs | `amazon-aws`, `visual-studio-code`, `java`, `microgen`, `code`, `azure`, `linkedin` rendered blank icons | Replaced with verified `img.shields.io` & `custom-icon-badges.demolab.com` slugs |

## Repository Structure

```text
.
├── .github/workflows/update-stats.yml   # Daily auto-refresh workflow (02:30 UTC)
├── assets/
│   ├── hero-{dark,light}.svg            # Animated hero & conversational AI motif
│   ├── architecture-{dark,light}.svg    # 5-stage production architecture diagram
│   ├── stats-{dark,light}.svg           # GitHub overview Bento card
│   ├── languages-{dark,light}.svg       # Top languages breakdown bar
│   ├── activity-{dark,light}.svg        # Weekly trend curve + 52-week heatmap
│   └── footer-{dark,light}.svg          # Minimal animated footer divider
├── data/stats.json                      # Cached GraphQL snapshot for offline runs
├── scripts/generate_assets.py           # Zero-dependency Python SVG generator
├── ayush_sahu_cv.pdf                    # Updated CV from my-resume repository
├── GUIDE.md                             # This guide
└── README.md                            # Live GitHub profile README
```

## Updating Stats Locally or via Actions

### Automatic (GitHub Actions)
`.github/workflows/update-stats.yml` runs daily at **02:30 UTC** (and supports manual **Run workflow** in the Actions tab).

> **Note on private contributions:** By default, GitHub's built-in `GITHUB_TOKEN` only reads public data unless a personal access token with `read:user` scope is added as a repository secret named `PROFILE_STATS_TOKEN`. If you want private/restricted contribution counts to stay included automatically, create a fine-grained/classic read-only token (`read:user`) and save it under **Settings → Secrets and variables → Actions → `PROFILE_STATS_TOKEN`**.

### Local Manual Refresh
```bash
gh api graphql -f query='...' > stats_raw.json
python3 scripts/generate_assets.py --input stats_raw.json
```
Or simply with `GH_TOKEN`:
```bash
GH_TOKEN="$(gh auth token)" python3 scripts/generate_assets.py
```

## Making This Your Live GitHub Profile

GitHub only displays a repository's README on your profile page when the repo name matches your username (`iayushsahu/iayushsahu`). Once you're happy with `iayushsahu2`, copy `README.md`, `assets/`, `data/`, `scripts/`, and `.github/workflows/` into `iayushsahu/iayushsahu`.

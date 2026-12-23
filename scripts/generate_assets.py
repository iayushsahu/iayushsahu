#!/usr/bin/env python3
"""
Generate self-hosted, dual-theme (light + dark) animated SVG cards for
Ayush Sahu's GitHub profile README.

Zero external dependencies (Python 3.10+ stdlib only).
Data sources (in priority order):
  1. Live GitHub GraphQL API when GITHUB_TOKEN (or GH_TOKEN) is set.
  2. Local JSON snapshot via --input <path> (e.g. from `gh api graphql`).
  3. Committed snapshot at data/stats.json (graceful offline fallback).
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
DATA_PATH = ROOT / "data" / "stats.json"

GITHUB_USERNAME = os.environ.get("PROFILE_USERNAME", "iayushsahu")

FONT_SANS = (
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Inter', "
    "Helvetica, Arial, sans-serif"
)
FONT_MONO = (
    "'JetBrains Mono', 'SFMono-Regular', Consolas, "
    "'Liberation Mono', Menlo, monospace"
)

THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "bg": "#0d1117",
        "surface": "#121722",
        "surface_alt": "#161d2c",
        "border": "#212938",
        "border_soft": "#1a2230",
        "fg": "#edf0f6",
        "muted": "#9aa4b8",
        "dim": "#6e7a90",
        "accent": "#6d7bff",
        "accent_soft": "#8b96ff",
        "cyan": "#38c8e0",
        "green": "#34d399",
        "amber": "#f5b96a",
        "glow_a": "#6d7bff",
        "glow_b": "#38c8e0",
        "grid": "#1e2736",
        "heat": ["#161b22", "#1e2a54", "#32459a", "#5266df", "#38c8e0"],
        "badge_bg": "#182032",
        "badge_border": "#29354d",
        "dot_ring": "#0d1117",
    },
    "light": {
        "bg": "#ffffff",
        "surface": "#f6f8fa",
        "surface_alt": "#eef2f7",
        "border": "#d0d7de",
        "border_soft": "#e1e6ec",
        "fg": "#1f2328",
        "muted": "#57606a",
        "dim": "#6e7781",
        "accent": "#4f5bd5",
        "accent_soft": "#6366f1",
        "cyan": "#0891b2",
        "green": "#059669",
        "amber": "#b45309",
        "glow_a": "#6366f1",
        "glow_b": "#06b6d4",
        "grid": "#e5e9ef",
        "heat": ["#ebedf0", "#c7d2fe", "#818cf8", "#4f5bd5", "#0891b2"],
        "badge_bg": "#eef2ff",
        "badge_border": "#c7d2fe",
        "dot_ring": "#ffffff",
    },
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    location
    createdAt
    followers { totalCount }
    following { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            color
          }
        }
      }
    }
  }
}
"""


def esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _graphql_post(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "iayushsahu-profile-generator/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    if "errors" in raw:
        raise RuntimeError(f"GraphQL errors: {raw['errors']}")
    return raw["data"]["user"]


def fetch_github_data(username: str, token: str) -> dict[str, Any]:
    return _graphql_post(GRAPHQL_QUERY, {"login": username}, token)


def fetch_lifetime_data(username: str, created_year: int, token: str) -> dict[str, Any]:
    end_year = dt.date.today().year
    aliases = []
    for y in range(created_year, end_year + 1):
        aliases.append(
            f'  y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") {{\n'
            "    totalCommitContributions\n"
            "    restrictedContributionsCount\n"
            "    contributionCalendar { totalContributions }\n"
            "  }"
        )
    query = "query($login: String!) {\n  user(login: $login) {\n" + "\n".join(aliases) + "\n  }\n}"
    return _graphql_post(query, {"login": username}, token)


def summarize_lifetime(lifetime_user: dict[str, Any] | None, created_year: int) -> dict[str, Any]:
    if not lifetime_user:
        return {}
    yearly: dict[str, dict[str, int]] = {}
    pub_total = 0
    res_total = 0
    cal_total = 0
    for key in sorted(lifetime_user.keys()):
        if not key.startswith("y") or not key[1:].isdigit():
            continue
        col = lifetime_user[key] or {}
        pub = int(col.get("totalCommitContributions", 0))
        res = int(col.get("restrictedContributionsCount", 0))
        cal = int((col.get("contributionCalendar") or {}).get("totalContributions", 0))
        yearly[key[1:]] = {"public_commits": pub, "restricted": res, "total": cal}
        pub_total += pub
        res_total += res
        cal_total += cal
    return {
        "created_year": created_year,
        "lifetime_public_commits": pub_total,
        "lifetime_restricted": res_total,
        "lifetime_commits": pub_total + res_total,
        "lifetime_contributions": cal_total,
        "yearly_contributions": yearly,
    }


def normalize_stats(
    user: dict[str, Any],
    lifetime: dict[str, Any] | None = None,
    cached: dict[str, Any] | None = None,
) -> dict[str, Any]:
    repos_info = user.get("repositories", {})
    repo_nodes = repos_info.get("nodes", [])
    total_repos = int(repos_info.get("totalCount", len(repo_nodes)))
    total_stars = sum(int(r.get("stargazerCount", 0)) for r in repo_nodes)
    total_forks = sum(int(r.get("forkCount", 0)) for r in repo_nodes)

    lang_totals: dict[str, list[Any]] = {}
    for repo in repo_nodes:
        for edge in repo.get("languages", {}).get("edges", []):
            node = edge.get("node") or {}
            name = node.get("name")
            if not name:
                continue
            color = node.get("color") or "#6d7bff"
            size = int(edge.get("size", 0))
            if name in lang_totals:
                lang_totals[name][0] += size
            else:
                lang_totals[name] = [size, color]

    sorted_langs = sorted(
        lang_totals.items(), key=lambda kv: kv[1][0], reverse=True
    )[:6]
    lang_sum = sum(v[0] for _, v in sorted_langs) or 1
    languages = [
        {
            "name": name,
            "bytes": int(size),
            "pct": round(size / lang_sum * 100, 1),
            "color": color,
        }
        for name, (size, color) in sorted_langs
    ]

    cc = user.get("contributionsCollection", {})
    calendar = cc.get("contributionCalendar", {})
    weeks = calendar.get("weeks", [])
    days = [d for w in weeks for d in w.get("contributionDays", [])]

    total_contributions = int(
        calendar.get("totalContributions", sum(d["contributionCount"] for d in days))
    )
    public_commits = int(cc.get("totalCommitContributions", 0))
    restricted = int(cc.get("restrictedContributionsCount", 0))
    total_prs = int(cc.get("totalPullRequestContributions", 0))
    total_issues = int(cc.get("totalIssueContributions", 0))
    active_days = sum(1 for d in days if d.get("contributionCount", 0) > 0)

    peak_day = max(
        days, key=lambda d: d.get("contributionCount", 0), default={"date": "", "contributionCount": 0}
    )

    longest_streak = 0
    running = 0
    for d in days:
        if d.get("contributionCount", 0) > 0:
            running += 1
            longest_streak = max(longest_streak, running)
        else:
            running = 0

    current_streak = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx].get("contributionCount", 0) == 0:
        idx -= 1
    while idx >= 0 and days[idx].get("contributionCount", 0) > 0:
        current_streak += 1
        idx -= 1

    weekly_totals = [
        sum(int(d.get("contributionCount", 0)) for d in w.get("contributionDays", []))
        for w in weeks
    ]

    month_labels: list[dict[str, Any]] = []
    last_month = None
    for wi, w in enumerate(weeks):
        wdays = w.get("contributionDays", [])
        if not wdays:
            continue
        date_str = wdays[0].get("date", "")
        try:
            d_obj = dt.date.fromisoformat(date_str)
        except ValueError:
            continue
        if d_obj.month != last_month and d_obj.day <= 7:
            month_labels.append({"week": wi, "label": d_obj.strftime("%b")})
            last_month = d_obj.month

    updated_date = days[-1]["date"] if days else dt.date.today().isoformat()

    created_raw = user.get("createdAt") or ""
    try:
        created_year = int(created_raw[:4])
    except (ValueError, TypeError):
        created_year = int((cached or {}).get("created_year", 2021))

    life_pub = int((lifetime or {}).get("lifetime_public_commits", (cached or {}).get("lifetime_public_commits", public_commits)))
    life_res = int((lifetime or {}).get("lifetime_restricted", (cached or {}).get("lifetime_restricted", restricted)))
    life_commits = int((lifetime or {}).get("lifetime_commits", (cached or {}).get("lifetime_commits", life_pub + life_res)))
    life_contrib = int((lifetime or {}).get("lifetime_contributions", (cached or {}).get("lifetime_contributions", total_contributions)))
    yearly = (lifetime or {}).get("yearly_contributions") or (cached or {}).get("yearly_contributions") or {}

    return {
        "username": user.get("login", GITHUB_USERNAME),
        "name": user.get("name") or "Ayush Sahu",
        "created_year": created_year,
        "followers": int(user.get("followers", {}).get("totalCount", 0)),
        "following": int(user.get("following", {}).get("totalCount", 0)),
        "public_repos": total_repos,
        "total_stars": total_stars,
        "lifetime_stars": total_stars,
        "total_forks": total_forks,
        "total_contributions": total_contributions,
        "public_commits": public_commits,
        "restricted_contributions": restricted,
        "lifetime_public_commits": life_pub,
        "lifetime_restricted": life_res,
        "lifetime_commits": life_commits,
        "lifetime_contributions": life_contrib,
        "yearly_contributions": yearly,
        "total_prs": total_prs,
        "total_issues": total_issues,
        "active_days": active_days,
        "longest_streak": longest_streak,
        "current_streak": current_streak,
        "peak_day": {
            "date": peak_day.get("date", ""),
            "count": int(peak_day.get("contributionCount", 0)),
        },
        "languages": languages,
        "weekly_totals": weekly_totals,
        "month_labels": month_labels,
        "weeks": [
            [int(d.get("contributionCount", 0)) for d in w.get("contributionDays", [])]
            for w in weeks
        ],
        "updated_at": updated_date,
    }


def format_short_date(iso_date: str) -> str:
    try:
        d = dt.date.fromisoformat(iso_date)
        return d.strftime("%b %-d, %Y")
    except ValueError:
        return iso_date


def format_month_year(iso_date: str) -> str:
    try:
        d = dt.date.fromisoformat(iso_date)
        return d.strftime("%b %Y")
    except ValueError:
        return iso_date


# ---------------------------------------------------------------------------
# SVG Renderers
# ---------------------------------------------------------------------------

def render_hero(stats: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 232
    bg_grad_end = "#101624" if theme_name == "dark" else "#f4f7fb"
    glow_opacity = "0.18" if theme_name == "dark" else "0.12"
    cyan_opacity = "0.14" if theme_name == "dark" else "0.09"
    pill_text = t["green"]
    pill_bg = "#102821" if theme_name == "dark" else "#ecfdf5"
    pill_border = "#1b4d3e" if theme_name == "dark" else "#a7f3d0"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Ayush Sahu — Senior Conversational AI and Gen-AI Engineer">
  <defs>
    <linearGradient id="bg-{theme_name}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['bg']}"/>
      <stop offset="100%" stop-color="{bg_grad_end}"/>
    </linearGradient>
    <radialGradient id="glowA-{theme_name}" cx="82%" cy="18%" r="48%">
      <stop offset="0%" stop-color="{t['glow_a']}" stop-opacity="{glow_opacity}"/>
      <stop offset="100%" stop-color="{t['glow_a']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="glowB-{theme_name}" cx="16%" cy="92%" r="42%">
      <stop offset="0%" stop-color="{t['glow_b']}" stop-opacity="{cyan_opacity}"/>
      <stop offset="100%" stop-color="{t['glow_b']}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="lineGrad-{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="55%" stop-color="{t['cyan']}"/>
      <stop offset="100%" stop-color="{t['green']}"/>
    </linearGradient>
    <linearGradient id="markGrad-{theme_name}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="100%" stop-color="{t['cyan']}"/>
    </linearGradient>
    <clipPath id="cardClip-{theme_name}">
      <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="16"/>
    </clipPath>
    <style>
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      @keyframes blink {{
        0%, 48% {{ opacity: 1; }}
        52%, 100% {{ opacity: 0; }}
      }}
      @keyframes floatA {{
        0%, 100% {{ transform: translateY(0px); }}
        50% {{ transform: translateY(-5px); }}
      }}
      @keyframes floatB {{
        0%, 100% {{ transform: translateY(0px); }}
        50% {{ transform: translateY(5px); }}
      }}
      @keyframes pulse {{
        0%, 100% {{ opacity: 0.95; transform: scale(1); }}
        50% {{ opacity: 0.45; transform: scale(0.85); }}
      }}
      @keyframes dashFlow {{
        0% {{ stroke-dashoffset: 36; }}
        100% {{ stroke-dashoffset: 0; }}
      }}
      .cursor {{ animation: blink 1.1s step-end infinite; }}
      .float-a {{ animation: floatA 6s ease-in-out infinite; }}
      .float-b {{ animation: floatB 7s ease-in-out infinite; }}
      .status-dot {{ transform-origin: center; transform-box: fill-box; animation: pulse 2.6s ease-in-out infinite; }}
      .flow-line {{ stroke-dasharray: 4 5; animation: dashFlow 2.8s linear infinite; }}
    </style>
  </defs>

  <g clip-path="url(#cardClip-{theme_name})">
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#bg-{theme_name})"/>
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#glowA-{theme_name})"/>
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#glowB-{theme_name})"/>

    <!-- Right-side subtle conversational AI node graphic -->
    <g transform="translate(650, 28)" opacity="0.92">
      <!-- Connecting animated signal edges -->
      <path class="flow-line" d="M 48 64 C 95 64, 100 34, 148 34" fill="none" stroke="{t['accent']}" stroke-width="1.4" opacity="0.55"/>
      <path class="flow-line" d="M 48 64 C 95 64, 100 94, 148 94" fill="none" stroke="{t['cyan']}" stroke-width="1.4" opacity="0.55"/>
      <path class="flow-line" d="M 48 134 C 95 134, 100 94, 148 94" fill="none" stroke="{t['green']}" stroke-width="1.4" opacity="0.45"/>
      <path class="flow-line" d="M 148 34 C 180 34, 182 64, 206 64" fill="none" stroke="{t['accent_soft']}" stroke-width="1.2" opacity="0.45"/>
      <path class="flow-line" d="M 148 94 C 180 94, 182 64, 206 64" fill="none" stroke="{t['cyan']}" stroke-width="1.2" opacity="0.45"/>

      <!-- Floating minimal node pills -->
      <g class="float-a">
        <rect x="4" y="44" width="84" height="36" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
        <circle cx="20" cy="62" r="4" fill="{t['accent']}"/>
        <text x="31" y="66" class="mono" font-size="10.5" font-weight="600" fill="{t['fg']}">Intent</text>
      </g>
      <g class="float-b">
        <rect x="4" y="114" width="84" height="36" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
        <circle cx="20" cy="132" r="4" fill="{t['green']}"/>
        <text x="31" y="136" class="mono" font-size="10.5" font-weight="600" fill="{t['fg']}">RAG</text>
      </g>
      <g class="float-b">
        <rect x="108" y="16" width="84" height="36" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
        <circle cx="124" cy="34" r="4" fill="{t['accent_soft']}"/>
        <text x="135" y="38" class="mono" font-size="10.5" font-weight="600" fill="{t['fg']}">BPN</text>
      </g>
      <g class="float-a">
        <rect x="108" y="76" width="84" height="36" rx="10" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
        <circle cx="124" cy="94" r="4" fill="{t['cyan']}"/>
        <text x="135" y="98" class="mono" font-size="10.5" font-weight="600" fill="{t['fg']}">APIs</text>
      </g>
      <g class="float-a">
        <circle cx="212" cy="64" r="16" fill="{t['surface']}" stroke="{t['cyan']}" stroke-width="1.3"/>
        <path d="M206 64 l4 4 l8 -8" fill="none" stroke="{t['green']}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      </g>
      <!-- Mini response preview bar -->
      <rect x="108" y="130" width="120" height="22" rx="6" fill="{t['surface']}" stroke="{t['border_soft']}" stroke-width="1"/>
      <rect x="118" y="139" width="46" height="4" rx="2" fill="url(#lineGrad-{theme_name})" opacity="0.85"/>
      <rect x="170" y="139" width="28" height="4" rx="2" fill="{t['dim']}" opacity="0.4"/>
      <rect x="204" y="139" width="14" height="4" rx="2" fill="{t['dim']}" opacity="0.28"/>
    </g>

    <!-- Monogram mark -->
    <rect x="36" y="34" width="42" height="42" rx="11" fill="url(#markGrad-{theme_name})"/>
    <text x="57" y="61" text-anchor="middle" class="sans" font-size="18" font-weight="800" fill="#ffffff" letter-spacing="-0.5">AS</text>

    <!-- Live availability badge -->
    <rect x="92" y="42" width="184" height="26" rx="13" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>
    <circle cx="107" cy="55" r="3.5" fill="{pill_text}" class="status-dot"/>
    <text x="118" y="59" class="sans" font-size="11.5" font-weight="600" fill="{pill_text}">Open to Remote / Global</text>

    <!-- Name & role -->
    <text x="36" y="121" class="sans" font-size="38" font-weight="800" fill="{t['fg']}" letter-spacing="-1">Ayush Sahu</text>
    <text x="36" y="149" class="sans" font-size="16" font-weight="500" fill="{t['muted']}">Senior Conversational AI &amp; Gen-AI Engineer</text>

    <!-- Terminal tagline with blinking cursor -->
    <rect x="36" y="166" width="516" height="32" rx="8" fill="{t['surface']}" stroke="{t['border_soft']}" stroke-width="1"/>
    <text x="50" y="186.5" class="mono" font-size="12.5" fill="{t['cyan']}">&gt;</text>
    <text x="66" y="186.5" class="mono" font-size="12" fill="{t['fg']}">Amelia (SoundHound AI) · Dialogflow CX · Node.js &amp; FastAPI · RAG</text>
    <rect x="530" y="176" width="7" height="13" rx="1" fill="{t['accent_soft']}" class="cursor"/>

    <!-- Subtle bottom accent hairline -->
    <rect x="0" y="{h-3}" width="{w}" height="3" fill="url(#lineGrad-{theme_name})" opacity="0.85"/>
  </g>

  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="16" fill="none" stroke="{t['border']}" stroke-width="1"/>
</svg>
"""


def render_stats(stats: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 442, 236
    updated = format_month_year(stats["updated_at"])
    total_contrib = f"{stats['total_contributions']:,}"
    pub = stats["public_commits"]
    priv = stats["restricted_contributions"]
    sub_contrib = f"{pub} public · {priv:,} private" if priv > 0 else f"{pub} commits this year"

    life_commits = int(stats.get("lifetime_commits", pub + priv))
    life_pub = int(stats.get("lifetime_public_commits", pub))
    life_res = int(stats.get("lifetime_restricted", priv))
    created_year = int(stats.get("created_year", 2021))
    sub_life = (
        f"{life_pub:,} public · {life_res:,} private"
        if life_res > 0
        else f"Public commits since {created_year}"
    )

    life_stars = int(stats.get("lifetime_stars", stats["total_stars"]))
    fork_lbl = "fork" if stats["total_forks"] == 1 else "forks"
    items = [
        ("CONTRIBUTIONS (1Y)", total_contrib, sub_contrib, t["accent_soft"]),
        ("LIFETIME COMMITS", f"{life_commits:,}", sub_life, t["cyan"]),
        ("LIFETIME STARS", f"{life_stars:,}", f"{stats['public_repos']} public repos · {stats['total_forks']} {fork_lbl}", t["amber"]),
        ("LONGEST STREAK", f"{stats['longest_streak']} days", f"Current: {stats['current_streak']}d · {stats['active_days']} active days", t["green"]),
    ]

    cells = []
    positions = [(24, 62), (229, 62), (24, 134), (229, 134)]
    for i, ((label, value, sub, color), (cx, cy)) in enumerate(zip(items, positions)):
        delay = f"{0.45 * i:.2f}s"
        cells.append(f"""
  <g>
    <circle cx="{cx + 4}" cy="{cy + 7}" r="3.5" fill="{color}" class="pulse-dot" style="animation-delay: {delay}"/>
    <text x="{cx + 14}" y="{cy + 11}" class="mono" font-size="9.5" font-weight="600" fill="{t['dim']}" letter-spacing="0.6">{esc(label)}</text>
    <text x="{cx}" y="{cy + 39}" class="sans" font-size="25" font-weight="700" fill="{t['fg']}" letter-spacing="-0.6">{esc(value)}</text>
    <text x="{cx}" y="{cy + 55}" class="sans" font-size="11" fill="{t['muted']}">{esc(sub)}</text>
  </g>""")

    footer_line = (
        f"Followers: {stats['followers']} · Following: {stats['following']} · "
        f"Peak day: {stats['peak_day']['count']} · Since {created_year}"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="GitHub Overview Stats for Ayush Sahu">
  <defs>
    <style>
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      @keyframes pulseDot {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.45; }}
      }}
      .pulse-dot {{ animation: pulseDot 3s ease-in-out infinite; }}
    </style>
  </defs>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>

  <!-- Header -->
  <text x="24" y="34" class="mono" font-size="11" font-weight="700" fill="{t['muted']}" letter-spacing="1">GITHUB OVERVIEW</text>
  <text x="{w-24}" y="34" text-anchor="end" class="mono" font-size="10.5" fill="{t['dim']}">Updated {esc(updated)}</text>
  <line x1="24" y1="48" x2="{w-24}" y2="48" stroke="{t['border_soft']}" stroke-width="1"/>

  <!-- Crosshair dividers -->
  <line x1="215" y1="62" x2="215" y2="196" stroke="{t['border_soft']}" stroke-width="1"/>
  <line x1="24" y1="124" x2="{w-24}" y2="124" stroke="{t['border_soft']}" stroke-width="1"/>

  {''.join(cells)}

  <line x1="24" y1="200" x2="{w-24}" y2="200" stroke="{t['border_soft']}" stroke-width="1"/>
  <text x="24" y="219" class="mono" font-size="10" fill="{t['dim']}">{esc(footer_line)}</text>
</svg>
"""


def render_languages(stats: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 442, 236
    langs = stats.get("languages", [])[:6]
    bar_x, bar_y, bar_w, bar_h = 24, 68, w - 48, 12

    segments = []
    cur_x = bar_x
    total_pct = sum(l["pct"] for l in langs) or 100
    for i, lang in enumerate(langs):
        seg_w = (lang["pct"] / total_pct) * bar_w
        if i == len(langs) - 1:
            seg_w = (bar_x + bar_w) - cur_x
        segments.append(
            f'<rect x="{cur_x:.2f}" y="{bar_y}" width="{max(seg_w, 2):.2f}" height="{bar_h}" fill="{esc(lang["color"])}"/>'
        )
        cur_x += seg_w

    legend = []
    for i, lang in enumerate(langs):
        col = i % 2
        row = i // 2
        lx = 24 + col * 204
        ly = 106 + row * 24
        legend.append(f"""
  <g>
    <circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{esc(lang['color'])}"/>
    <text x="{lx + 16}" y="{ly}" class="sans" font-size="12.5" font-weight="600" fill="{t['fg']}">{esc(lang['name'])}</text>
    <text x="{lx + 184}" y="{ly}" text-anchor="end" class="mono" font-size="11.5" fill="{t['muted']}">{lang['pct']:.1f}%</text>
  </g>""")

    yearly = stats.get("yearly_contributions") or {}
    if yearly:
        year_parts = [f"{yr}: {vals.get('total', 0)}" for yr, vals in sorted(yearly.items())[-6:]]
        bottom_note = " · ".join(year_parts)
    else:
        bottom_note = "Enterprise work also uses Groovy, Apache Camel, SQL & Amelia BPN"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Top Languages on GitHub for Ayush Sahu">
  <defs>
    <clipPath id="barClip-{theme_name}">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6"/>
    </clipPath>
    <linearGradient id="sheen-{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="50%" stop-color="#ffffff" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <style>
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      @keyframes sheenMove {{
        0% {{ transform: translateX(-160px); }}
        100% {{ transform: translateX({bar_w + 160}px); }}
      }}
      .sheen {{ animation: sheenMove 4.5s ease-in-out infinite; }}
    </style>
  </defs>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>

  <text x="24" y="34" class="mono" font-size="11" font-weight="700" fill="{t['muted']}" letter-spacing="1">TOP LANGUAGES</text>
  <text x="{w-24}" y="34" text-anchor="end" class="mono" font-size="10.5" fill="{t['dim']}">Public repo bytes</text>
  <line x1="24" y1="48" x2="{w-24}" y2="48" stroke="{t['border_soft']}" stroke-width="1"/>

  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6" fill="{t['surface_alt']}"/>
  <g clip-path="url(#barClip-{theme_name})">
    {''.join(segments)}
    <rect x="{bar_x}" y="{bar_y}" width="120" height="{bar_h}" fill="url(#sheen-{theme_name})" class="sheen"/>
  </g>

  {''.join(legend)}

  <text x="24" y="182" class="sans" font-size="11" fill="{t['muted']}">Enterprise stack: Groovy, Apache Camel, SQL &amp; Amelia BPN</text>
  <line x1="24" y1="200" x2="{w-24}" y2="200" stroke="{t['border_soft']}" stroke-width="1"/>
  <text x="24" y="219" class="mono" font-size="9.5" fill="{t['dim']}">{esc(bottom_note)}</text>
</svg>
"""


def _smooth_path(points: list[tuple[float, float]]) -> str:
    if not points:
        return ""
    if len(points) == 1:
        return f"M {points[0][0]:.2f} {points[0][1]:.2f}"
    parts = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
    for i in range(len(points) - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < len(points) else p2
        c1x = p1[0] + (p2[0] - p0[0]) / 6.0
        c1y = p1[1] + (p2[1] - p0[1]) / 6.0
        c2x = p2[0] - (p3[0] - p1[0]) / 6.0
        c2y = p2[1] - (p3[1] - p1[1]) / 6.0
        # Clamp control y to prevent overshoot beyond baseline
        min_y = min(p1[1], p2[1])
        max_y = max(p1[1], p2[1])
        c1y = max(min_y - 4, min(max_y + 4, c1y))
        c2y = max(min_y - 4, min(max_y + 4, c2y))
        parts.append(f"C {c1x:.2f} {c1y:.2f}, {c2x:.2f} {c2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}")
    return " ".join(parts)


def render_activity(stats: dict[str, Any], theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 326

    weekly = stats.get("weekly_totals", [])
    weeks = stats.get("weeks", [])
    n_weeks = max(len(weekly), 1)
    max_week = max(weekly) if weekly else 1
    max_week = max(max_week, 10)

    chart_x, chart_y, chart_w, chart_h = 56, 66, w - 84, 86
    step_x = chart_w / max(n_weeks - 1, 1)

    pts: list[tuple[float, float]] = []
    for i, val in enumerate(weekly):
        px = chart_x + i * step_x
        py = chart_y + chart_h - (val / max_week) * chart_h
        pts.append((px, py))

    line_d = _smooth_path(pts)
    area_d = (
        f"{line_d} L {pts[-1][0]:.2f} {chart_y + chart_h:.2f} "
        f"L {pts[0][0]:.2f} {chart_y + chart_h:.2f} Z"
        if pts else ""
    )

    peak_idx = max(range(len(weekly)), key=lambda i: weekly[i]) if weekly else 0
    peak_px, peak_py = pts[peak_idx] if pts else (chart_x, chart_y)
    peak_week_val = weekly[peak_idx] if weekly else 0
    peak_label_x = max(chart_x + 48, min(w - 92, peak_px))
    peak_anchor = "middle"
    if peak_px > w - 135:
        peak_anchor = "end"
        peak_label_x = peak_px - 10
    elif peak_px < chart_x + 70:
        peak_anchor = "start"
        peak_label_x = peak_px + 10

    # Horizontal gridlines
    grid_lines = []
    for frac in (0.0, 0.5, 1.0):
        gy = chart_y + chart_h - frac * chart_h
        label = str(int(round(frac * max_week)))
        grid_lines.append(
            f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x + chart_w}" y2="{gy:.1f}" stroke="{t["grid"]}" stroke-width="1" stroke-dasharray="3 4"/>'
        )
        grid_lines.append(
            f'<text x="{chart_x - 10}" y="{gy + 3.5:.1f}" text-anchor="end" class="mono" font-size="9.5" fill="{t["dim"]}">{label}</text>'
        )

    # Heatmap below
    heat_x, heat_y = 56, 174
    cell = 11
    gap = 4.35
    total_cols = len(weeks)
    if total_cols > 0:
        avail_w = w - 84
        gap = max(2.2, (avail_w - total_cols * cell) / max(total_cols - 1, 1))

    heat_rects = []
    heat_colors = t["heat"]
    for wi, wdays in enumerate(weeks):
        for di, cnt in enumerate(wdays):
            if cnt == 0:
                lvl = 0
            elif cnt <= 3:
                lvl = 1
            elif cnt <= 12:
                lvl = 2
            elif cnt <= 35:
                lvl = 3
            else:
                lvl = 4
            rx = heat_x + wi * (cell + gap)
            ry = heat_y + di * (cell + 2.5)
            heat_rects.append(
                f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{cell}" height="{cell}" rx="2.4" fill="{heat_colors[lvl]}"/>'
            )

    # Day labels
    day_labels = []
    for di, lbl in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        dy = heat_y + di * (cell + 2.5) + 8.5
        day_labels.append(
            f'<text x="{heat_x - 10}" y="{dy:.1f}" text-anchor="end" class="mono" font-size="9" fill="{t["dim"]}">{lbl}</text>'
        )

    # Month labels under heatmap (cleanly above footer divider)
    month_svg = []
    prev_mx = -100.0
    for ml in stats.get("month_labels", []):
        mx = heat_x + ml["week"] * (cell + gap)
        if mx <= w - 42 and (mx - prev_mx) >= 34:
            month_svg.append(
                f'<text x="{mx:.1f}" y="{heat_y + 7 * (cell + 2.5) + 12:.1f}" class="mono" font-size="9.5" fill="{t["dim"]}">{esc(ml["label"])}</text>'
            )
            prev_mx = mx

    legend_boxes = []
    lx0 = w - 122
    ly0 = h - 14
    for i, col in enumerate(heat_colors):
        legend_boxes.append(
            f'<rect x="{lx0 + i * 13}" y="{ly0 - 8.5}" width="10" height="10" rx="2" fill="{col}"/>'
        )

    peak_day_info = stats.get("peak_day", {})
    life_total = int(stats.get("lifetime_contributions", stats["total_contributions"]))
    summary_pill = (
        f"{stats['total_contributions']:,} (1Y) · {life_total:,} lifetime · Peak: {peak_day_info.get('count', 0)}/d"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Contribution Activity Graph and Heatmap for Ayush Sahu">
  <defs>
    <linearGradient id="areaGrad-{theme_name}" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0.34"/>
      <stop offset="70%" stop-color="{t['cyan']}" stop-opacity="0.10"/>
      <stop offset="100%" stop-color="{t['cyan']}" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="strokeGrad-{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent']}"/>
      <stop offset="65%" stop-color="{t['cyan']}"/>
      <stop offset="100%" stop-color="{t['green']}"/>
    </linearGradient>
    <style>
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      @keyframes pulseRing {{
        0%, 100% {{ opacity: 0.42; transform: scale(1); }}
        50% {{ opacity: 0.08; transform: scale(1.7); }}
      }}
      .peak-ring {{ transform-origin: {peak_px:.1f}px {peak_py:.1f}px; animation: pulseRing 2.6s ease-in-out infinite; }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>

  <text x="24" y="34" class="mono" font-size="11" font-weight="700" fill="{t['muted']}" letter-spacing="1">CONTRIBUTION ACTIVITY</text>
  <text x="{w-24}" y="34" text-anchor="end" class="mono" font-size="10.5" fill="{t['cyan']}">{esc(summary_pill)}</text>
  <line x1="24" y1="48" x2="{w-24}" y2="48" stroke="{t['border_soft']}" stroke-width="1"/>

  <!-- Weekly trend curve -->
  {''.join(grid_lines)}
  <path d="{area_d}" fill="url(#areaGrad-{theme_name})"/>
  <path d="{line_d}" fill="none" stroke="url(#strokeGrad-{theme_name})" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="{peak_px:.1f}" cy="{peak_py:.1f}" r="7" fill="{t['cyan']}" class="peak-ring"/>
  <circle cx="{peak_px:.1f}" cy="{peak_py:.1f}" r="3.6" fill="{t['cyan']}" stroke="{t['dot_ring']}" stroke-width="1.5"/>
  <text x="{peak_label_x:.1f}" y="{max(58, peak_py - 8):.1f}" text-anchor="{peak_anchor}" class="mono" font-size="9.5" font-weight="600" fill="{t['fg']}">Peak week: {peak_week_val}</text>

  <!-- Mini heatmap -->
  {''.join(day_labels)}
  {''.join(heat_rects)}
  {''.join(month_svg)}

  <!-- Dedicated footer legend row -->
  <line x1="24" y1="{h-34}" x2="{w-24}" y2="{h-34}" stroke="{t['border_soft']}" stroke-width="1"/>
  <text x="24" y="{h-14}" class="mono" font-size="9.5" fill="{t['dim']}">Self-hosted SVG · Auto-refreshed daily via GitHub Actions</text>
  <text x="{lx0 - 8}" y="{h-14}" text-anchor="end" class="mono" font-size="9.5" fill="{t['dim']}">Less</text>
  {''.join(legend_boxes)}
  <text x="{lx0 + 5 * 13 + 3}" y="{h-14}" class="mono" font-size="9.5" fill="{t['dim']}">More</text>
</svg>
"""


def render_architecture(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 188
    stages = [
        ("01", "CHANNELS", "Web · Teams · Voice", "React · Copilot · IVR", t["accent"]),
        ("02", "NLU & DIALOG", "Amelia BPN", "Dialogflow CX flows", t["accent_soft"]),
        ("03", "MIDDLEWARE", "Node.js · FastAPI", "OAuth 2.0 · Redis", t["cyan"]),
        ("04", "APIS & RAG", "SAP · UKG · Camel", "pgvector · LangChain", t["green"]),
        ("05", "QA & TELEMETRY", "400+ intent tests", "CI/CD · SSE logs", t["amber"]),
    ]

    box_w = 152
    box_h = 98
    gap = 23
    start_x = 24
    box_y = 66

    nodes = []
    for i, (num, title, line1, line2, color) in enumerate(stages):
        bx = start_x + i * (box_w + gap)
        if i < len(stages) - 1:
            ax1 = bx + box_w
            ax2 = bx + box_w + gap
            ay = box_y + box_h / 2
            nodes.append(
                f'<line class="flow" x1="{ax1}" y1="{ay:.1f}" x2="{ax2}" y2="{ay:.1f}" stroke="{t["accent_soft"]}" stroke-width="1.6" stroke-dasharray="4 4"/>'
                f'<polygon points="{ax2-2},{ay-3.5:.1f} {ax2+3},{ay:.1f} {ax2-2},{ay+3.5:.1f}" fill="{t["cyan"]}"/>'
            )
        nodes.append(f"""
  <g>
    <rect x="{bx}" y="{box_y}" width="{box_w}" height="{box_h}" rx="11" fill="{t['surface']}" stroke="{t['border']}" stroke-width="1"/>
    <rect x="{bx+14}" y="{box_y+14}" width="26" height="16" rx="4" fill="{t['badge_bg']}" stroke="{t['badge_border']}" stroke-width="0.8"/>
    <text x="{bx+27}" y="{box_y+25.5}" text-anchor="middle" class="mono" font-size="9" font-weight="700" fill="{color}">{num}</text>
    <circle cx="{bx+box_w-16}" cy="{box_y+22}" r="3.5" fill="{color}"/>
    <text x="{bx+14}" y="{box_y+49}" class="mono" font-size="10" font-weight="700" fill="{t['fg']}" letter-spacing="0.5">{esc(title)}</text>
    <text x="{bx+14}" y="{box_y+68}" class="sans" font-size="11.5" font-weight="500" fill="{t['muted']}">{esc(line1)}</text>
    <text x="{bx+14}" y="{box_y+84}" class="mono" font-size="9.5" fill="{t['dim']}">{esc(line2)}</text>
  </g>""")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Conversational AI Production Architecture Pipeline">
  <defs>
    <style>
      .sans {{ font-family: {FONT_SANS}; }}
      .mono {{ font-family: {FONT_MONO}; }}
      @keyframes flowDash {{
        from {{ stroke-dashoffset: 16; }}
        to {{ stroke-dashoffset: 0; }}
      }}
      .flow {{ animation: flowDash 1.8s linear infinite; }}
    </style>
  </defs>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{t['bg']}" stroke="{t['border']}" stroke-width="1"/>

  <text x="24" y="34" class="mono" font-size="11" font-weight="700" fill="{t['muted']}" letter-spacing="1">CONVERSATIONAL AI ARCHITECTURE</text>
  <text x="{w-24}" y="34" text-anchor="end" class="mono" font-size="10.5" fill="{t['dim']}">Banking · Telecom · Healthcare · Enterprise HR</text>
  <line x1="24" y1="48" x2="{w-24}" y2="48" stroke="{t['border_soft']}" stroke-width="1"/>

  {''.join(nodes)}
</svg>
"""


def render_footer(theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 900, 62
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Footer divider">
  <defs>
    <linearGradient id="footGrad-{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t['accent']}" stop-opacity="0"/>
      <stop offset="30%" stop-color="{t['accent']}" stop-opacity="0.7"/>
      <stop offset="50%" stop-color="{t['cyan']}" stop-opacity="0.9"/>
      <stop offset="70%" stop-color="{t['green']}" stop-opacity="0.7"/>
      <stop offset="100%" stop-color="{t['green']}" stop-opacity="0"/>
    </linearGradient>
    <style>
      .mono {{ font-family: {FONT_MONO}; }}
      @keyframes blinkDot {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
      .dot {{ animation: blinkDot 2.8s ease-in-out infinite; }}
    </style>
  </defs>
  <rect x="24" y="13.25" width="{w-48}" height="1.5" rx="0.75" fill="url(#footGrad-{theme_name})"/>
  <circle cx="{w//2}" cy="14" r="3" fill="{t['cyan']}" class="dot"/>
  <text x="{w//2}" y="42" text-anchor="middle" class="mono" font-size="11" fill="{t['dim']}">Built by Ayush Sahu · Self-hosted SVGs refreshed daily via GitHub Actions</text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate profile README SVG assets.")
    parser.add_argument("--input", type=Path, help="Optional path to raw GraphQL JSON response.")
    parser.add_argument("--lifetime-input", type=Path, help="Optional path to raw lifetime GraphQL JSON response.")
    parser.add_argument("--username", default=GITHUB_USERNAME, help="GitHub username.")
    args = parser.parse_args()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    cached = json.loads(DATA_PATH.read_text(encoding="utf-8")) if DATA_PATH.exists() else {}
    stats: dict[str, Any]

    if args.input and args.input.exists():
        raw = json.loads(args.input.read_text(encoding="utf-8"))
        user = raw.get("data", {}).get("user", raw)
        created_year = int((user.get("createdAt") or str(cached.get("created_year", 2021)))[:4])
        lifetime = None
        if args.lifetime_input and args.lifetime_input.exists():
            lraw = json.loads(args.lifetime_input.read_text(encoding="utf-8"))
            luser = lraw.get("data", {}).get("user", lraw)
            lifetime = summarize_lifetime(luser, created_year)
        stats = normalize_stats(user, lifetime=lifetime, cached=cached)
        DATA_PATH.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
        print(f"Loaded stats from {args.input} and updated {DATA_PATH.relative_to(ROOT)}")
    elif token:
        try:
            user = fetch_github_data(args.username, token)
            created_year = int((user.get("createdAt") or "2021")[:4])
            lifetime = None
            try:
                luser = fetch_lifetime_data(args.username, created_year, token)
                lifetime = summarize_lifetime(luser, created_year)
            except Exception as lexc:
                print(f"Warning: lifetime fetch failed ({lexc}); keeping cached lifetime totals", file=sys.stderr)
            stats = normalize_stats(user, lifetime=lifetime, cached=cached)
            DATA_PATH.write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
            print(f"Fetched live GitHub stats for {args.username} (lifetime commits: {stats['lifetime_commits']})")
        except Exception as exc:
            print(f"Warning: live fetch failed ({exc}); falling back to {DATA_PATH}", file=sys.stderr)
            if not DATA_PATH.exists():
                raise
            stats = cached
    elif cached:
        stats = cached
        print(f"Using cached stats snapshot from {DATA_PATH.relative_to(ROOT)}")
    else:
        print("Error: no --input, no GITHUB_TOKEN, and no cached data/stats.json", file=sys.stderr)
        return 1

    for theme in ("dark", "light"):
        (ASSETS_DIR / f"hero-{theme}.svg").write_text(render_hero(stats, theme), encoding="utf-8")
        (ASSETS_DIR / f"stats-{theme}.svg").write_text(render_stats(stats, theme), encoding="utf-8")
        (ASSETS_DIR / f"languages-{theme}.svg").write_text(render_languages(stats, theme), encoding="utf-8")
        (ASSETS_DIR / f"activity-{theme}.svg").write_text(render_activity(stats, theme), encoding="utf-8")
        (ASSETS_DIR / f"architecture-{theme}.svg").write_text(render_architecture(theme), encoding="utf-8")
        (ASSETS_DIR / f"footer-{theme}.svg").write_text(render_footer(theme), encoding="utf-8")

    print(f"Generated 12 SVG assets in {ASSETS_DIR.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

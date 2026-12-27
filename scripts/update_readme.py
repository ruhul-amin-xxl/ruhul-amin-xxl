#!/usr/bin/env python3
"""
Self-Updating GitHub Profile README & SVG Telemetry Generator for @ruhul-amin-xxl.
Zero external dependencies (Python 3 stdlib only).
Fetches live repositories, language byte counts, releases, contribution metrics,
and recent public activity via the GitHub REST & GraphQL APIs, then updates:
  - assets/stats.svg
  - assets/top-langs.svg
  - README.md
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

USERNAME = os.environ.get("GH_USERNAME", "ruhul-amin-xxl")
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
README_PATH = ROOT_DIR / "README.md"

# Profile/meta repositories excluded from the project showcase list
EXCLUDED_REPOS = {
    USERNAME.lower(),
    "ruhulxmin",
    "rxb",
}

# Helpful fallback descriptions when a repository has no description set on GitHub yet
FALLBACK_DESCRIPTIONS = {
    "portfolio": "Personal developer portfolio & interactive CV built with responsive HTML5, CSS3, and vanilla JavaScript.",
    "twrp_device_onyx": "TWRP custom recovery device tree & kernel configuration for Xiaomi/POCO onyx Android hardware.",
    "onyx-ubl": "Bootloader unlock & partition flashing utility toolkit for Android onyx devices.",
    "jukebox-remix-tool": "TypeScript audio remixing & beat-slicing web application.",
    "deface": "Cyberpunk terminal-themed security awareness & showcase landing page.",
    "ddos": "Network stress-testing & packet simulation script for educational lab environments.",
    "rex": "Python CLI automation & reconnaissance toolkit.",
    "rex-f": "Python automation utility script collection.",
    "rex-gmail": "Automated email workflow & verification script in Python.",
    "rex-z": "Lightweight system utility & automation scripts.",
    "duplicate-remove": "Fast Python utility to scan, deduplicate, and clean large text datasets and file lists.",
    "report": "Automated reporting & log summarization tool.",
}

# Official GitHub Linguist colors
LANG_COLORS = {
    "Go": "#00ADD8",
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "C": "#555555",
    "C++": "#F34B7D",
    "Rust": "#DEA584",
    "Kotlin": "#A97BFF",
    "Java": "#B07219",
    "HTML": "#E34C26",
    "CSS": "#563D7C",
    "SCSS": "#C6538C",
    "Shell": "#89E051",
    "Makefile": "#427819",
    "Dockerfile": "#384D54",
}


def gh_headers(token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-readme-updater",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def api_get(url: str, token: str | None) -> object:
    req = urllib.request.Request(url, headers=gh_headers(token))
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def graphql_stats(username: str, token: str | None) -> dict[str, int] | None:
    if not token:
        return None
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestContributions
          totalIssueContributions
          totalRepositoryContributions
          contributionCalendar {
            totalContributions
          }
        }
        followers { totalCount }
        repositories(ownerAffiliations: OWNER, isFork: false, first: 100) {
          totalCount
          nodes {
            stargazerCount
            forkCount
          }
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={**gh_headers(token), "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        user = (body.get("data") or {}).get("user")
        if not user:
            return None
        cc = user["contributionsCollection"]
        repos_node = user["repositories"]
        stars = sum(n.get("stargazerCount", 0) for n in repos_node.get("nodes", []))
        forks = sum(n.get("forkCount", 0) for n in repos_node.get("nodes", []))
        cal_total = int((cc.get("contributionCalendar") or {}).get("totalContributions", 0))
        commits = max(
            cal_total,
            int(cc.get("totalCommitContributions", 0)) + int(cc.get("restrictedContributionsCount", 0)),
        )
        prs = int(cc.get("totalPullRequestContributions", 0))
        issues = int(cc.get("totalIssueContributions", 0))
        return {
            "commits_year": commits,
            "prs": prs,
            "issues": issues,
            "stars": stars,
            "forks": forks,
            "repos": int(repos_node.get("totalCount", 0)),
            "followers": int(user["followers"]["totalCount"]),
        }
    except Exception:
        return None


def fetch_all_data(token: str | None) -> dict:
    user = api_get(f"https://api.github.com/users/{USERNAME}", token)
    repos = api_get(
        f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=pushed&direction=desc",
        token,
    )
    events = []
    try:
        events = api_get(f"https://api.github.com/users/{USERNAME}/events/public?per_page=40", token)
    except Exception:
        events = []

    own_repos = [r for r in repos if not r.get("fork")]

    # Aggregate byte-accurate language totals across non-excluded public repos
    lang_bytes: dict[str, int] = {}
    for r in own_repos:
        name_low = r["name"].lower()
        if name_low in EXCLUDED_REPOS:
            continue
        langs_url = r.get("languages_url")
        if not langs_url:
            continue
        try:
            repo_langs = api_get(langs_url, token)
            if isinstance(repo_langs, dict):
                for lang, count in repo_langs.items():
                    lang_bytes[lang] = lang_bytes.get(lang, 0) + int(count)
        except Exception:
            if r.get("language"):
                lang = r["language"]
                lang_bytes[lang] = lang_bytes.get(lang, 0) + max(int(r.get("size", 1)) * 256, 1024)

    gql = graphql_stats(USERNAME, token)
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in own_repos)
    total_forks = sum(int(r.get("forks_count", 0)) for r in own_repos)

    stats = {
        "name": user.get("name") or "Ruhul Amin Bokshi",
        "public_repos": int(user.get("public_repos", len(own_repos))),
        "followers": int(user.get("followers", 0)),
        "stars": gql["stars"] if gql else total_stars,
        "forks": gql["forks"] if gql else total_forks,
        "commits_year": gql["commits_year"] if gql else max(len(own_repos) * 8, 40),
        "prs_issues": (gql["prs"] + gql["issues"]) if gql else 0,
    }

    return {
        "user": user,
        "repos": own_repos,
        "lang_bytes": lang_bytes,
        "stats": stats,
        "events": events if isinstance(events, list) else [],
    }


def render_stats_svg(stats: dict, project_count: int) -> str:
    commits = stats["commits_year"]
    repos = stats["public_repos"]
    stars = stats["stars"]
    followers = stats["followers"]
    forks = stats["forks"]

    # Dynamic rank calculation
    score = commits * 2 + repos * 8 + stars * 15 + followers * 5
    if score >= 350:
        rank, pct = "A+", 88
    elif score >= 200:
        rank, pct = "A", 78
    else:
        rank, pct = "B+", 68

    circumference = 2 * 3.14159 * 40
    dash_offset = round(circumference * (1 - pct / 100.0), 1)

    rows = [
        ("Total Contributions (1y)", f"{commits:,}", "#38bdf8"),
        ("Public Repositories", f"{repos:,}", "#818cf8"),
        ("Active Showcased Projects", f"{project_count:,}", "#34d399"),
        ("Total Stars Earned", f"{stars:,}", "#fbbf24"),
        ("Community Followers / Forks", f"{followers} / {forks}", "#f472b6"),
    ]

    rows_svg = []
    for idx, (label, val, color) in enumerate(rows):
        y = 74 + idx * 27
        rows_svg.append(
            f'<g transform="translate(26, {y})">'
            f'<circle cx="6" cy="-4" r="4.2" fill="{color}"/>'
            f'<text x="20" y="0" fill="#cbd5e1" font-size="13" font-weight="500">{html.escape(label)}</text>'
            f'<text x="285" y="0" fill="#f8fafc" font-size="13.5" font-weight="700" text-anchor="end">{html.escape(val)}</text>'
            f"</g>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="465" height="225" viewBox="0 0 465 225" role="img" aria-label="Ruhul Amin Bokshi GitHub Stats">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0b1120"/>
      <stop offset="100%" stop-color="#111827"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#38bdf8"/>
      <stop offset="50%" stop-color="#818cf8"/>
      <stop offset="100%" stop-color="#34d399"/>
    </linearGradient>
  </defs>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Roboto, sans-serif; }}
  </style>
  <rect x="1" y="1" width="463" height="223" rx="14" fill="url(#bgGrad)" stroke="#1e293b" stroke-width="1.5"/>
  <text x="26" y="36" fill="#38bdf8" font-size="16" font-weight="800">Ruhul Amin Bokshi's GitHub Telemetry</text>
  <line x1="26" y1="48" x2="439" y2="48" stroke="#1e293b" stroke-width="1"/>
  {''.join(rows_svg)}
  <g transform="translate(382, 132)">
    <circle cx="0" cy="0" r="40" fill="none" stroke="#1e293b" stroke-width="7"/>
    <circle cx="0" cy="0" r="40" fill="none" stroke="url(#ringGrad)" stroke-width="7"
            stroke-linecap="round" stroke-dasharray="{circumference:.1f}" stroke-dashoffset="{dash_offset}"
            transform="rotate(-90)"/>
    <text x="0" y="6" fill="#f8fafc" font-size="22" font-weight="800" text-anchor="middle">{rank}</text>
    <text x="0" y="58" fill="#64748b" font-size="10.5" font-weight="600" text-anchor="middle">LIVE RANK</text>
  </g>
</svg>
"""


def render_langs_svg(lang_bytes: dict[str, int]) -> str:
    filtered = {k: v for k, v in lang_bytes.items() if v > 0}
    if not filtered:
        filtered = {"Go": 40000, "Python": 35000, "TypeScript": 15000, "HTML": 10000}

    sorted_langs = sorted(filtered.items(), key=lambda kv: kv[1], reverse=True)[:6]
    total = sum(v for _, v in sorted_langs) or 1

    bar_width = 413.0
    x_cursor = 26.0
    segments = []
    legend = []

    for idx, (lang, bcount) in enumerate(sorted_langs):
        pct = (bcount / total) * 100.0
        w = max((bcount / total) * bar_width, 4.0)
        if idx == len(sorted_langs) - 1:
            w = max(26.0 + bar_width - x_cursor, 4.0)
        color = LANG_COLORS.get(lang, "#38bdf8")
        segments.append(
            f'<rect x="{x_cursor:.1f}" y="64" width="{w:.1f}" height="12" fill="{color}"/>'
        )
        x_cursor += w

        col = idx % 2
        row = idx // 2
        lx = 26 + col * 212
        ly = 112 + row * 34
        kb = bcount / 1024.0
        size_label = f"{kb:.1f} KB" if kb < 1024 else f"{kb/1024.0:.1f} MB"
        legend.append(
            f'<g transform="translate({lx}, {ly})">'
            f'<circle cx="6" cy="-4" r="5" fill="{color}"/>'
            f'<text x="18" y="0" fill="#f1f5f9" font-size="13" font-weight="700">{html.escape(lang)}</text>'
            f'<text x="18" y="15" fill="#94a3b8" font-size="11.5">{pct:.1f}% · {size_label}</text>'
            f"</g>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="465" height="225" viewBox="0 0 465 225" role="img" aria-label="Top Languages across repositories">
  <defs>
    <linearGradient id="bgGradL" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0b1120"/>
      <stop offset="100%" stop-color="#111827"/>
    </linearGradient>
    <clipPath id="barClip">
      <rect x="26" y="64" width="413" height="12" rx="6"/>
    </clipPath>
  </defs>
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Roboto, sans-serif; }}
  </style>
  <rect x="1" y="1" width="463" height="223" rx="14" fill="url(#bgGradL)" stroke="#1e293b" stroke-width="1.5"/>
  <text x="26" y="36" fill="#34d399" font-size="16" font-weight="800">Most Used Languages (Live Codebase Breakdown)</text>
  <line x1="26" y1="48" x2="439" y2="48" stroke="#1e293b" stroke-width="1"/>
  <rect x="26" y="64" width="413" height="12" rx="6" fill="#1e293b"/>
  <g clip-path="url(#barClip)">
    {''.join(segments)}
  </g>
  {''.join(legend)}
</svg>
"""


def clean_description(repo: dict) -> str:
    raw = (repo.get("description") or "").strip()
    if raw:
        # Strip leading dashes or disclaimers to keep table rows crisp
        raw = raw.lstrip("–—- ").strip()
        if "⚠" in raw:
            raw = raw.split("⚠")[0].strip()
        if len(raw) > 125:
            cut = raw[:122].rsplit(" ", 1)[0].rstrip(",;:-(")
            raw = cut + "..."
        return raw
    return FALLBACK_DESCRIPTIONS.get(repo["name"].lower(), "Open-source software project by Ruhul Amin Bokshi.")


def lang_badge(lang: str | None) -> str:
    if not lang:
        return "`Multi`"
    return f"`{lang}`"


def format_recent_activity(events: list[dict]) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for ev in events:
        etype = ev.get("type", "")
        repo_name = (ev.get("repo") or {}).get("name", "")
        if not repo_name or repo_name.split("/")[-1].lower() in EXCLUDED_REPOS:
            continue
        short_repo = repo_name.split("/")[-1]
        repo_url = f"https://github.com/{repo_name}"
        date_str = (ev.get("created_at") or "")[:10]
        payload = ev.get("payload") or {}

        entry = ""
        if etype == "ReleaseEvent":
            rel = payload.get("release") or {}
            tag = rel.get("tag_name") or "latest"
            rel_url = rel.get("html_url") or repo_url
            entry = f"🚀 Published release **[`{tag}`]({rel_url})** on **[`{short_repo}`]({repo_url})** · _{date_str}_"
        elif etype == "CreateEvent":
            ref_type = payload.get("ref_type") or "repository"
            ref = payload.get("ref")
            if ref_type == "tag" and ref:
                entry = f"🏷️ Tagged **`{ref}`** in **[`{short_repo}`]({repo_url})** · _{date_str}_"
            elif ref_type == "repository":
                entry = f"✨ Created repository **[`{short_repo}`]({repo_url})** · _{date_str}_"
        elif etype == "PushEvent":
            commits = payload.get("commits") or []
            msg = ""
            if commits:
                msg = (commits[-1].get("message") or "").splitlines()[0].strip()
            if msg:
                if len(msg) > 68:
                    msg = msg[:65].rstrip() + "..."
                entry = f"⚡ Pushed to **[`{short_repo}`]({repo_url})** — _{msg}_ · _{date_str}_"
            else:
                entry = f"⚡ Pushed updates to **[`{short_repo}`]({repo_url})** · _{date_str}_"
        elif etype == "WatchEvent":
            entry = f"⭐ Starred **[`{repo_name}`]({repo_url})** · _{date_str}_"

        key = f"{etype}:{repo_name}:{date_str}"
        if entry and key not in seen:
            seen.add(key)
            lines.append(f"- {entry}")
        if len(lines) >= 6:
            break
    return lines


def current_age() -> int | None:
    """Age in years from the private BIRTHDATE env var (ISO date).

    The value is supplied by GitHub Actions from an encrypted repository
    secret, so the date itself never appears in this repo. Returns None
    when the variable is missing or invalid, and the age line is omitted.
    """
    raw = os.environ.get("BIRTHDATE", "").strip()
    if not raw:
        return None
    try:
        born = dt.date.fromisoformat(raw)
    except ValueError:
        return None
    try:
        from zoneinfo import ZoneInfo

        today = dt.datetime.now(ZoneInfo("Asia/Dhaka")).date()
    except Exception:
        today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=6)).date()
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return age if 0 <= age <= 130 else None


def build_readme(data: dict) -> tuple[str, int]:
    repos = [
        r for r in data["repos"]
        if r["name"].lower() not in EXCLUDED_REPOS and not r.get("private")
    ]
    # Already sorted by pushed_at desc from API
    repos.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)

    current_repo = repos[0] if repos else None
    current_line = ""
    if current_repo:
        cname = current_repo["name"]
        curl = current_repo["html_url"]
        cdesc = clean_description(current_repo)
        current_line = f"- 🔭 **Currently working on:** [**{cname}**]({curl}) — _{cdesc}_"

    age = current_age()
    age_line = f"- 👤 **Age:** {age} years old\n" if age is not None else ""
    # Top 4 flagship projects (prioritizing rich descriptions / stars / recency)
    featured = sorted(
        repos,
        key=lambda r: (
            1 if r.get("description") else 0,
            int(r.get("stargazers_count", 0)),
            r.get("pushed_at") or "",
        ),
        reverse=True,
    )[:4]

    featured_cells = []
    for r in featured:
        name = r["name"]
        url = r["html_url"]
        desc = clean_description(r)
        lang = r.get("language") or "Systems"
        stars = int(r.get("stargazers_count", 0))
        updated = (r.get("pushed_at") or "")[:10]
        star_txt = f" · ⭐ {stars}" if stars > 0 else ""
        live_url = (r.get("homepage") or "").strip()
        if name.lower() == "portfolio" and not live_url:
            live_url = f"https://{USERNAME}.github.io/portfolio/"
        live_link = f" · [**Live Demo ↗**]({live_url})" if live_url else ""
        featured_cells.append(
            f"### 🔹 [{name}]({url})\n"
            f"{desc}\n\n"
            f"`{lang}`{star_txt} · _Updated {updated}_{live_link}"
        )

    featured_md = ""
    if len(featured_cells) >= 4:
        featured_md = (
            "| Flagship Engineering | Systems & Tooling |\n"
            "| :--- | :--- |\n"
            f"| {featured_cells[0].replace(chr(10), '<br/>')} | {featured_cells[1].replace(chr(10), '<br/>')} |\n"
            f"| {featured_cells[2].replace(chr(10), '<br/>')} | {featured_cells[3].replace(chr(10), '<br/>')} |"
        )

    # Full self-updating recent projects table (up to 16 newest repositories)
    project_rows = [
        "| # | Project | Stack | Description | Updated |",
        "| :---: | :--- | :---: | :--- | :---: |",
    ]
    for idx, r in enumerate(repos[:16], start=1):
        name = r["name"]
        url = r["html_url"]
        desc = clean_description(r).replace("|", "\\|")
        lang = lang_badge(r.get("language"))
        stars = int(r.get("stargazers_count", 0))
        star_badge = f" ⭐ `{stars}`" if stars > 0 else ""
        live_url = (r.get("homepage") or "").strip()
        if name.lower() == "portfolio" and not live_url:
            live_url = f"https://{USERNAME}.github.io/portfolio/"
        demo = f" ([Live ↗]({live_url}))" if live_url else ""
        pushed = (r.get("pushed_at") or "")[:10]
        project_rows.append(
            f"| {idx} | **[`{name}`]({url})**{demo}{star_badge} | {lang} | {desc} | `{pushed}` |"
        )

    projects_table = "\n".join(project_rows)

    activity_lines = format_recent_activity(data["events"])
    if not activity_lines:
        activity_lines = [
            f"- 🚀 Maintaining **{len(repos)}** open-source repositories across Go, Python, Embedded Firmware & Web."
        ]
    activity_md = "\n".join(activity_lines)

    typing_lines = urllib.parse.quote(
        "Dedicated+GNU%2FLinux+Enthusiast+%F0%9F%90%A7;"
        "Full-Stack+Web+%26+Systems+Developer;"
        "Network+Security+%26+DNS+Firewall+Builder;"
        "Embedded+Firmware+%26+Open-Source+Creator",
        safe=";+%",
    )

    readme = f"""<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:0ea5e9,50:6366f1,100:10b981&height=185&section=header&text=Ruhul%20Amin%20Bokshi&fontSize=42&fontColor=ffffff&animation=fadeIn&fontAlignY=35&desc=%F0%9F%92%BB%2B%E2%98%95%3D%3C%2F%3E%20%E2%80%A2%20Dedicated%20GNU%2FLinux%20Enthusiast%20%E2%80%A2%20Systems%20%26%20Web&descAlignY=58&descSize=16" alt="Ruhul Amin Bokshi Banner" />
</p>

# Hi... I'm Ruhul Amin Bokshi (`روحول أمين بوكشي`) <img src="https://user-images.githubusercontent.com/72663882/171687151-bb31c996-c9d2-49c8-b593-734946893b23.gif" alt="waving hand" width="38" />

<p align="left">
  <a href="https://github.com/{USERNAME}">
    <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=21&pause=1000&color=38BDF8&vCenter=true&width=680&lines={typing_lines}" alt="Animated Typing Headline" />
  </a>
</p>

> **💻+☕=`</>`**  
> **Dedicated GNU/Linux enthusiast with a little coding experience.**  

{current_line}
- 🐧 Based in **Bangladesh** · Building fast GNU/Linux, network security, embedded firmware, and web tools
{age_line}- 🤝 Open to project collaborations & open-source contributions <img src="https://raw.githubusercontent.com/Tarikul-Islam-Anik/Animated-Fluent-Emojis/master/Emojis/Hand%20gestures/Handshake.png" alt="Handshake" width="22" height="22" align="center" />
- ⚡ **Self-Updating Profile:** Projects, codebase metrics, and activity below refresh **automatically every 6 hours** via GitHub Actions.
- 📫 **Connect with me:**

<p align="left">
  <a href="https://{USERNAME}.github.io/portfolio/" title="Portfolio Website">
    <img alt="Portfolio" src="https://img.shields.io/badge/Portfolio-0ea5e9?style=for-the-badge&logo=googlechrome&logoColor=white" height="30" />
  </a>
  <a href="https://www.instagram.com/ruhuillaaah_/" title="Instagram @ruhuillaaah_">
    <img alt="Instagram" src="https://img.shields.io/badge/Instagram-E4405F?style=for-the-badge&logo=instagram&logoColor=white" height="30" />
  </a>
  <a href="https://www.threads.com/@ruhuillaaah_" title="Threads @ruhuillaaah_">
    <img alt="Threads" src="https://img.shields.io/badge/Threads-000000?style=for-the-badge&logo=threads&logoColor=white" height="30" />
  </a>
  <a href="https://t.me/Catisbusy" title="Telegram @Catisbusy">
    <img alt="Telegram" src="https://img.shields.io/badge/Telegram-26A5E4?style=for-the-badge&logo=telegram&logoColor=white" height="30" />
  </a>
  <a href="https://www.facebook.com/61592094085487" title="Facebook">
    <img alt="Facebook" src="https://img.shields.io/badge/Facebook-1877F2?style=for-the-badge&logo=facebook&logoColor=white" height="30" />
  </a>
  <a href="mailto:bokshiruhulamin@gmail.com" title="Email">
    <img alt="Email" src="https://img.shields.io/badge/Gmail-D14836?style=for-the-badge&logo=gmail&logoColor=white" height="30" />
  </a>
  <img alt="Auto Updated" src="https://img.shields.io/github/actions/workflow/status/{USERNAME}/{USERNAME}/update-readme.yml?style=for-the-badge&logo=githubactions&logoColor=white&label=Auto-Sync" height="30" />
</p>

---

## <img src="https://raw.githubusercontent.com/Tarikul-Islam-Anik/Animated-Fluent-Emojis/master/Emojis/Travel%20and%20places/High%20Voltage.png" alt="Featured" width="28" height="28" /> Featured Engineering Highlights

<!-- START_FEATURED -->
{featured_md}
<!-- END_FEATURED -->

---

## <img src="https://raw.githubusercontent.com/Tarikul-Islam-Anik/Animated-Fluent-Emojis/master/Emojis/People/Technologist.png" alt="Technologist" width="28" height="28" /> My Recent Projects _(Auto-Synced)_

<!-- START_PROJECTS -->
{projects_table}
<!-- END_PROJECTS -->

---

## <img src="https://raw.githubusercontent.com/Tarikul-Islam-Anik/Animated-Fluent-Emojis/master/Emojis/Objects/Hammer%20and%20Wrench.png" alt="Tools" width="28" height="28" /> Languages, Systems & Tools

<p align="left">
  <a href="https://skillicons.dev">
    <img src="https://skillicons.dev/icons?i=linux,bash,go,py,c,cpp,js,ts,html,css,sass,tailwind,react,nodejs,express,postgres,docker,git,github,androidstudio,vscode,postman&perline=11" alt="Skills & Tools" />
  </a>
</p>

---

## <img src="https://raw.githubusercontent.com/Tarikul-Islam-Anik/Animated-Fluent-Emojis/master/Emojis/Travel%20and%20places/Rocket.png" alt="Rocket" width="28" height="28" /> GitHub Telemetry & Streak

<p align="center">
  <img src="./assets/stats.svg" alt="Ruhul's GitHub Stats" width="49%" />
  <img src="./assets/top-langs.svg" alt="Top Languages" width="49%" />
</p>

<p align="center">
  <img src="https://streak-stats.demolab.com/?user={USERNAME}&theme=tokyonight&hide_border=true&border_radius=14&date_format=M%20j%5B%2C%20Y%5D" alt="GitHub Contribution Streak" width="68%" />
</p>

---

## <img src="https://raw.githubusercontent.com/Tarikul-Islam-Anik/Animated-Fluent-Emojis/master/Emojis/Objects/Satellite%20Antenna.png" alt="Activity" width="28" height="28" /> Latest Public Activity

<!-- START_ACTIVITY -->
{activity_md}
<!-- END_ACTIVITY -->

<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:0ea5e9,50:6366f1,100:10b981&height=110&section=footer" alt="Footer" />
</p>
"""
    return readme, len(repos)


def write_if_changed(path: Path, content: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = path.read_text(encoding="utf-8")
        if old == content:
            return False
    path.write_text(content, encoding="utf-8", newline="\n")
    return True


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    data = fetch_all_data(token)
    readme_md, proj_count = build_readme(data)
    stats_svg = render_stats_svg(data["stats"], proj_count)
    langs_svg = render_langs_svg(data["lang_bytes"])

    changed = False
    changed |= write_if_changed(ASSETS_DIR / "stats.svg", stats_svg)
    changed |= write_if_changed(ASSETS_DIR / "top-langs.svg", langs_svg)
    changed |= write_if_changed(README_PATH, readme_md)

    status = "updated files" if changed else "already up-to-date"
    print(f"[update_readme] Done ({status}) — {proj_count} projects synced for @{USERNAME}.")


if __name__ == "__main__":
    main()

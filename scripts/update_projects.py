"""Fetch the latest created public repositories for a GitHub user and update README.md."""

from __future__ import annotations

import json
import math
import os
import re
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

START_MARKER = "<!-- LATEST_PROJECTS:START -->"
END_MARKER = "<!-- LATEST_PROJECTS:END -->"

LANG_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "HTML": "#E34C26",
    "CSS": "#663399",
    "C": "#A8B9CC",
    "C++": "#F34B7D",
    "Go": "#00ADD8",
    "Shell": "#89E051",
    "PowerShell": "#012456",
    "Jupyter Notebook": "#DA5B0B",
    "PHP": "#4F5D95",
    "Rust": "#DEA584",
    "Java": "#B07219",
}
FALLBACK_COLORS = ["#58A6FF", "#3FB950", "#D29922", "#BC8CFF", "#FF7B72", "#79C0FF"]


def fetch_all_repos(username: str, sort_by: str = "created", token: str | None = None) -> list[dict]:
    """Return all non-fork, non-archived, non-profile repositories for `username`."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{username}-profile-updater",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    repos: list[dict] = []
    page = 1
    while True:
        url = (
            f"https://api.github.com/users/{username}/repos"
            f"?type=owner&sort={sort_by}&direction=desc&per_page=100&page={page}"
        )
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            batch = json.loads(resp.read().decode("utf-8"))
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    return [
        repo
        for repo in repos
        if not repo.get("fork")
        and not repo.get("archived")
        and repo.get("name", "").lower() != username.lower()
    ]


def format_projects_table(repos: list[dict], sort_by: str = "created") -> str:
    """Format repositories as a clean Markdown table."""
    if not repos:
        return "_No public repositories found._"

    date_label = "Created" if sort_by == "created" else "Updated"
    date_field = "created_at" if sort_by == "created" else "pushed_at"
    lines = [
        f"| Project | Description | Stack | {date_label} |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for repo in repos:
        name = repo["name"]
        url = repo["html_url"]
        desc = (repo.get("description") or "No description provided yet.").strip()
        desc = desc.replace("|", "\\|").replace("\n", " ")
        lang = repo.get("language") or "—"
        date_raw = repo.get(date_field) or repo.get("created_at") or ""
        formatted_date = (
            datetime.strptime(date_raw[:10], "%Y-%m-%d").strftime("%b %Y")
            if date_raw
            else "—"
        )
        stars = repo.get("stargazers_count", 0)
        star_badge = f" (★ {stars})" if stars > 0 else ""
        lines.append(f"| [**{name}**]({url}){star_badge} | {desc} | `{lang}` | {formatted_date} |")

    return "\n".join(lines)


def update_readme(readme_path: Path, block_content: str) -> bool:
    """Replace the content between START_MARKER and END_MARKER in `readme_path`."""
    original = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
        re.DOTALL,
    )
    replacement = f"{START_MARKER}\n{block_content}\n{END_MARKER}"
    if not pattern.search(original):
        raise ValueError(f"Markers {START_MARKER} / {END_MARKER} not found in {readme_path}")

    updated = pattern.sub(replacement, original, count=1)
    if updated == original:
        return False

    readme_path.write_text(updated, encoding="utf-8")
    return True


def _donut_arc(cx: float, cy: float, r_out: float, r_in: float, a0: float, a1: float) -> str:
    """Build an SVG path for a donut sector from angle `a0` to `a1` (radians)."""
    if a1 - a0 >= 2 * math.pi - 1e-4:
        a1 = a0 + 2 * math.pi - 1e-4
    large = 1 if (a1 - a0) > math.pi else 0
    x0_o, y0_o = cx + r_out * math.sin(a0), cy - r_out * math.cos(a0)
    x1_o, y1_o = cx + r_out * math.sin(a1), cy - r_out * math.cos(a1)
    x1_i, y1_i = cx + r_in * math.sin(a1), cy - r_in * math.cos(a1)
    x0_i, y0_i = cx + r_in * math.sin(a0), cy - r_in * math.cos(a0)
    return (
        f"M {x0_o:.2f} {y0_o:.2f} "
        f"A {r_out:.2f} {r_out:.2f} 0 {large} 1 {x1_o:.2f} {y1_o:.2f} "
        f"L {x1_i:.2f} {y1_i:.2f} "
        f"A {r_in:.2f} {r_in:.2f} 0 {large} 0 {x0_i:.2f} {y0_i:.2f} Z"
    )


def update_language_chart(chart_path: Path, repos: list[dict]) -> bool:
    """Generate a donut chart SVG with every language kept strictly separate."""
    counts = Counter(repo["language"] for repo in repos if repo.get("language"))
    if not counts:
        return False

    items = counts.most_common()
    total = sum(c for _, c in items)
    row_step = 30
    height = max(360, 108 + len(items) * row_step)
    cx, cy, r_out, r_in = 175.0, height / 2.0 + 18.0, 114.0, 54.0

    paths: list[str] = []
    legend: list[str] = []
    angle = 0.0
    for idx, (lang, count) in enumerate(items):
        color = LANG_COLORS.get(lang, FALLBACK_COLORS[idx % len(FALLBACK_COLORS)])
        sweep = (count / total) * 2 * math.pi
        d = _donut_arc(cx, cy, r_out, r_in, angle, angle + sweep)
        paths.append(f'  <path d="{d}" fill="{color}" stroke="#0D1117" stroke-width="2.5"/>')
        angle += sweep

        pct = (count / total) * 100
        pct_str = f"{pct:.1f}%" if pct < 10 else f"{round(pct)}%"
        repo_word = "repo" if count == 1 else "repos"
        y_box = 92 + idx * row_step
        y_txt = y_box + 12
        legend.extend([
            f'  <rect x="360" y="{y_box}" width="14" height="14" rx="3" fill="{color}"/>',
            f'  <text x="386" y="{y_txt}" fill="#F0F6FC" font-family="Arial, Helvetica, sans-serif" font-size="14" font-weight="700">{lang}</text>',
            f'  <text x="565" y="{y_txt}" fill="#58A6FF" font-family="Consolas, monospace" font-size="13" font-weight="700">{pct_str}</text>',
            f'  <text x="625" y="{y_txt}" fill="#8B949E" font-family="Arial, Helvetica, sans-serif" font-size="12">{count} {repo_word}</text>',
        ])

    svg = "\n".join([
        f'<svg width="960" height="{height}" viewBox="0 0 960 {height}" fill="none" xmlns="http://www.w3.org/2000/svg">',
        f'  <rect width="960" height="{height}" rx="12" fill="#0D1117"/>',
        f'  <rect x="0.5" y="0.5" width="959" height="{height - 1}" rx="11.5" stroke="#21262D"/>',
        f'  <text x="28" y="42" fill="#F0F6FC" font-family="Arial, Helvetica, sans-serif" font-size="20" font-weight="700">Language Distribution ({total} Repositories)</text>',
        *paths,
        f'  <text x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle" fill="#F0F6FC" font-family="Arial, Helvetica, sans-serif" font-size="22" font-weight="700">{total}</text>',
        f'  <text x="{cx:.1f}" y="{cy + 15:.1f}" text-anchor="middle" fill="#8B949E" font-family="Arial, Helvetica, sans-serif" font-size="11" letter-spacing="1.5">REPOS</text>',
        *legend,
        "</svg>",
        "",
    ])

    chart_path.parent.mkdir(parents=True, exist_ok=True)
    if chart_path.exists() and chart_path.read_text(encoding="utf-8") == svg:
        return False
    chart_path.write_text(svg, encoding="utf-8")
    return True


def main() -> None:
    username = os.getenv("GITHUB_USERNAME", "PTejasKr")
    limit = int(os.getenv("PROJECT_LIMIT", "6"))
    sort_by = os.getenv("SORT_BY", "created")
    token = os.getenv("GITHUB_TOKEN")
    readme_path = Path(os.getenv("README_PATH", "README.md"))
    chart_path = Path(os.getenv("CHART_PATH", "assets/tech_usage_chart.svg"))

    all_repos = fetch_all_repos(username=username, sort_by=sort_by, token=token)
    date_field = "created_at" if sort_by == "created" else "pushed_at"
    latest_repos = sorted(all_repos, key=lambda r: r.get(date_field) or "", reverse=True)[:limit]

    table = format_projects_table(latest_repos, sort_by=sort_by)
    readme_changed = update_readme(readme_path, table)
    chart_changed = update_language_chart(chart_path, all_repos)
    print(
        f"Updated {readme_path}: {readme_changed} ({len(latest_repos)} projects), "
        f"{chart_path}: {chart_changed}"
    )


if __name__ == "__main__":
    main()

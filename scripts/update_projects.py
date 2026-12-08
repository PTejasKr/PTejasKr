"""Fetch the latest created public repositories for a GitHub user and update README.md."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime
from pathlib import Path

START_MARKER = "<!-- LATEST_PROJECTS:START -->"
END_MARKER = "<!-- LATEST_PROJECTS:END -->"


def fetch_latest_repos(
    username: str,
    limit: int = 6,
    sort_by: str = "created",
    token: str | None = None,
) -> list[dict]:
    """Return the latest non-fork, non-profile repositories for `username`."""
    url = (
        f"https://api.github.com/users/{username}/repos"
        f"?type=owner&sort={sort_by}&direction=desc&per_page=30"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{username}-profile-updater",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        repos = json.loads(resp.read().decode("utf-8"))

    filtered = [
        repo
        for repo in repos
        if not repo.get("fork")
        and not repo.get("archived")
        and repo.get("name", "").lower() != username.lower()
    ]
    date_field = "created_at" if sort_by == "created" else "pushed_at"
    filtered.sort(key=lambda r: r.get(date_field) or "", reverse=True)
    return filtered[:limit]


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


def main() -> None:
    username = os.getenv("GITHUB_USERNAME", "PTejasKr")
    limit = int(os.getenv("PROJECT_LIMIT", "6"))
    sort_by = os.getenv("SORT_BY", "created")
    token = os.getenv("GITHUB_TOKEN")
    readme_path = Path(os.getenv("README_PATH", "README.md"))

    repos = fetch_latest_repos(username=username, limit=limit, sort_by=sort_by, token=token)
    table = format_projects_table(repos, sort_by=sort_by)
    changed = update_readme(readme_path, table)
    print(f"Updated {readme_path}: {changed} ({len(repos)} projects)")


if __name__ == "__main__":
    main()

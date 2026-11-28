"""Shared helpers for finding the GitHub repositories behind a directory entry."""

from __future__ import annotations

import re
from urllib.parse import urlparse

# github.com/<owner>/<repo> with an optional .git suffix and any trailing path.
_GITHUB_URL = re.compile(
    r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)",
    re.IGNORECASE,
)
# Slugs we must never call the API for.
_RESERVED = {
    "features",
    "topics",
    "collections",
    "sponsors",
    "marketplace",
    "about",
    "pricing",
    "login",
    "join",
    "settings",
    "orgs",
    "users",
    "site",
    "apps",
    "explore",
}


def repo_slug(url: str) -> str:
    """``https://github.com/Owner/Repo/tree/main`` -> ``owner/repo`` (lower-cased key)."""
    if not url:
        return ""
    match = _GITHUB_URL.match(str(url).strip())
    if not match:
        return ""
    owner, repo = match.group(1), match.group(2)
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if owner.lower() in _RESERVED or not repo or repo.lower() in _RESERVED:
        return ""
    return f"{owner}/{repo}"


def entry_urls(entry: dict) -> list[str]:
    urls: list[str] = []
    for value in (entry.get("url"),):
        if value:
            urls.append(str(value))
    for value in entry.get("other_urls") or []:
        if value:
            urls.append(str(value))
    for value in entry.get("sources") or []:
        if value:
            urls.append(str(value))
    return urls


def entry_repos(entry: dict) -> list[str]:
    """All distinct GitHub slug keys an entry points at, in priority order."""
    seen: dict[str, str] = {}
    for url in entry_urls(entry):
        slug = repo_slug(url)
        if slug and slug.lower() not in seen:
            seen[slug.lower()] = slug
    return list(seen.values())


def primary_repo(entry: dict) -> str:
    """The repository a card should show stars for: the project URL first."""
    for value in (entry.get("url"), *(entry.get("other_urls") or [])):
        slug = repo_slug(str(value or ""))
        if slug:
            return slug
    return ""


def repo_html_url(slug: str) -> str:
    return f"https://github.com/{slug}"


def is_github_url(url: str) -> bool:
    try:
        host = urlparse(str(url)).netloc.lower()
    except ValueError:
        return False
    return host in ("github.com", "www.github.com")

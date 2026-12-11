#!/usr/bin/env python3
"""Co-op Hub Web Tracker - automatic scout.

Runs every 6 hours from GitHub Actions (see ``.github/workflows/scout.yml``) and
does two things without any server:

1. **Directory sync** - pulls the latest ``data/directory.yaml`` from
   ``cranebeaker/coop-anything`` and stores it as ``data/directory.source.json``
   when it actually changed, recording new / removed projects and status moves
   in ``data/changelog.json``.
2. **Repository refresh** - for every public GitHub repository the directory
   points at, reads stars, the last push and the archived flag through the
   GitHub REST API, then rebuilds the site data with fresher activity dates.

The run is deliberately gentle on the API: it keeps a reserve, honours
``Retry-After`` and ``X-RateLimit-Reset``, retries transient failures with
exponential backoff, skips 404s, and only refreshes the oldest records each run
(``--max-age-hours``), so a full sweep of ~500 repositories completes across a
few scheduled runs even without a token.

Usage
  GITHUB_TOKEN=... python scripts/scout.py
  python scripts/scout.py --limit 40 --dry-run
  python scripts/scout.py --offline          # only rebuild local data
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_data  # noqa: E402
import github_repos  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE_PATH = DATA / "github-cache.json"
CHANGELOG_PATH = DATA / "changelog.json"
SOURCE_PATH = DATA / "directory.source.json"
SOURCE_URL = "https://raw.githubusercontent.com/cranebeaker/coop-anything/main/data/directory.yaml"
API_ROOT = "https://api.github.com"
USER_AGENT = "coophub-web-tracker-scout/1.0 (+https://github.com/cranebeaker/coop-anything)"
CHANGELOG_LIMIT = 600
RESERVE_UNAUTHENTICATED = 3
RESERVE_AUTHENTICATED = 50


def now_iso(tz: dt.tzinfo | None = None) -> str:
    return dt.datetime.now(tz or dt.timezone.utc).isoformat(timespec="seconds")


class RateLimited(RuntimeError):
    """The GitHub quota is spent; stop this run cleanly and keep the cache."""

    def __init__(self, message: str, reset_epoch: int | None = None) -> None:
        super().__init__(message)
        self.reset_epoch = reset_epoch


class FetchError(RuntimeError):
    pass


def _header(headers, name: str, default: str = "") -> str:
    if headers is None:
        return default
    try:
        value = headers.get(name)
    except AttributeError:
        return default
    return str(value) if value is not None else default


class GitHubClient:
    """Small REST client with the rate-limit handling a scheduled job needs."""

    def __init__(
        self,
        token: str | None = None,
        opener: Callable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 20.0,
        max_retries: int = 3,
    ) -> None:
        self.token = (token or "").strip()
        self._opener = opener or urllib.request.urlopen
        self._sleep = sleep
        self.timeout = timeout
        self.max_retries = max_retries
        self.remaining: int | None = None
        self.reset_epoch: int | None = None
        self.requests = 0
        self._lock = threading.Lock()

    def _request(self, url: str) -> tuple[int, dict, bytes]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with self._opener(request, timeout=self.timeout) as response:
                return response.getcode(), dict(response.headers), response.read()
        except urllib.error.HTTPError as error:  # 4xx/5xx still carries headers
            body = b""
            try:
                body = error.read()
            except Exception:  # pragma: no cover - body is best effort
                pass
            return error.code, dict(error.headers or {}), body
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise FetchError(str(error)) from error

    def _track_limit(self, headers: dict) -> None:
        remaining = _header(headers, "X-RateLimit-Remaining")
        reset = _header(headers, "X-RateLimit-Reset")
        with self._lock:
            if remaining.isdigit():
                self.remaining = int(remaining)
            if reset.isdigit():
                self.reset_epoch = int(reset)

    def get_json(self, path: str) -> tuple[int, dict, dict]:
        url = path if path.startswith("http") else f"{API_ROOT}{path}"
        attempt = 0
        while True:
            attempt += 1
            with self._lock:
                self.requests += 1
            status, headers, body = self._request(url)
            self._track_limit(headers)
            with self._lock:
                remaining = self.remaining
                reset_epoch = self.reset_epoch
            if status in (403, 429):
                retry_after = _header(headers, "Retry-After")
                if remaining == 0 or retry_after:
                    raise RateLimited(
                        f"GitHub rate limit reached (HTTP {status})", reset_epoch
                    )
                # Secondary limit / abuse detection: back off, then retry.
                if attempt > self.max_retries:
                    raise RateLimited(f"GitHub kept refusing (HTTP {status})", reset_epoch)
                self._sleep(min(60, 2 ** attempt * 5))
                continue
            if status >= 500:
                if attempt > self.max_retries:
                    raise FetchError(f"GitHub HTTP {status} for {url}")
                self._sleep(2 ** attempt)
                continue
            payload = {}
            if body:
                try:
                    payload = json.loads(body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    payload = {}
            if status == 401:
                raise RateLimited("GitHub token rejected (HTTP 401)", reset_epoch)
            return status, headers, payload

    def repo(self, slug: str) -> dict | None:
        """Stars / push date / archived for one repository; ``None`` when 404."""
        status, _, payload = self.get_json(f"/repos/{slug}")
        if status == 404:
            return None
        if status != 200 or not isinstance(payload, dict):
            raise FetchError(f"unexpected GitHub response {status} for {slug}")
        return {
            "slug": payload.get("full_name") or slug,
            "stars": int(payload.get("stargazers_count") or 0),
            "forks": int(payload.get("forks_count") or 0),
            "pushed_at": str(payload.get("pushed_at") or ""),
            "archived": bool(payload.get("archived")),
            "default_branch": payload.get("default_branch") or "",
        }

    def prime(self) -> None:
        """Read the quota up front; ``/rate_limit`` itself is free."""
        try:
            status, headers, payload = self.get_json("/rate_limit")
        except (RateLimited, FetchError):
            return
        resources = (payload or {}).get("resources") or {}
        core = resources.get("core") or {}
        with self._lock:
            if core.get("remaining") is not None:
                self.remaining = int(core["remaining"])
            if core.get("reset") is not None:
                self.reset_epoch = int(core["reset"])

    def budget(self) -> int:
        with self._lock:
            limit = self.remaining
        if limit is None:
            return 0
        reserve = RESERVE_AUTHENTICATED if self.token else RESERVE_UNAUTHENTICATED
        return max(0, limit - reserve)


# ---------------------------------------------------------------------------
# Directory sync
# ---------------------------------------------------------------------------


def http_get(url: str, opener: Callable | None = None, timeout: float = 30.0) -> bytes:
    opener = opener or urllib.request.urlopen
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        raise FetchError(f"HTTP {error.code} for {url}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise FetchError(str(error)) from error


def _normalise_value(value):
    """YAML reads an unquoted ``2026-10-16`` as a date; keep every value JSON-shaped."""
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _normalise_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalise_value(item) for item in value]
    return value


def parse_directory_yaml(raw: bytes) -> list[dict]:
    """Parse coop-anything's ``directory.yaml`` into the same row shape as the snapshot."""
    try:
        import yaml  # PyYAML ships in the scout workflow's requirements
    except ImportError as error:  # pragma: no cover - environment guard
        raise FetchError("PyYAML is required to sync the upstream directory") from error
    try:
        document = yaml.safe_load(raw) or {}
    except yaml.YAMLError as error:
        raise FetchError(f"upstream directory.yaml is not valid YAML: {error}") from error
    if isinstance(document, dict):
        rows = document.get("entries") or document.get("projects") or []
    else:
        rows = document
    if not isinstance(rows, list):
        raise FetchError("upstream directory.yaml has no project list")
    entries: list[dict] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("game"):
            continue
        entry = {str(key): _normalise_value(value) for key, value in row.items()}
        entry.setdefault("other_urls", [])
        entry.setdefault("sources", [])
        if not isinstance(entry.get("coop_scope"), dict):
            entry["coop_scope"] = {}
        entries.append(entry)
    return entries


def _identity(entry: dict) -> str:
    return build_data.entry_id(entry)


def diff_directories(old: Iterable[dict], new: Iterable[dict], at: str) -> list[dict]:
    """Changelog events for projects that appeared, vanished or changed status."""
    old_map = {_identity(entry): entry for entry in old}
    new_map = {_identity(entry): entry for entry in new}
    events: list[dict] = []
    for key, entry in new_map.items():
        previous = old_map.get(key)
        if previous is None:
            events.append(
                {
                    "at": at,
                    "type": "new-project",
                    "game": build_data._text(entry.get("game")),
                    "project": build_data._text(entry.get("project")),
                    "to": build_data._text(entry.get("status"), "unknown"),
                    "url": build_data._text(entry.get("url")),
                }
            )
        elif build_data._text(previous.get("status"), "unknown") != build_data._text(
            entry.get("status"), "unknown"
        ):
            events.append(
                {
                    "at": at,
                    "type": "status",
                    "game": build_data._text(entry.get("game")),
                    "project": build_data._text(entry.get("project")),
                    "from": build_data._text(previous.get("status"), "unknown"),
                    "to": build_data._text(entry.get("status"), "unknown"),
                    "url": build_data._text(entry.get("url")),
                }
            )
    for key in old_map.keys() - new_map.keys():
        entry = old_map[key]
        events.append(
            {
                "at": at,
                "type": "removed-project",
                "game": build_data._text(entry.get("game")),
                "project": build_data._text(entry.get("project")),
                "from": build_data._text(entry.get("status"), "unknown"),
                "url": build_data._text(entry.get("url")),
            }
        )
    return events[:120]


def _canonical_entry(entry: dict) -> dict:
    cleaned = {
        str(key): _normalise_value(value)
        for key, value in (entry or {}).items()
        if key != "score"
    }
    cleaned.setdefault("other_urls", [])
    cleaned.setdefault("sources", [])
    if not isinstance(cleaned.get("coop_scope"), dict):
        cleaned["coop_scope"] = {}
    return cleaned


def _same_content(old: dict, new_entries: list[dict]) -> bool:
    old_entries = old.get("entries") or []
    if len(old_entries) != len(new_entries):
        return False
    return [_canonical_entry(entry) for entry in old_entries] == [
        _canonical_entry(entry) for entry in new_entries
    ]


def sync_source(
    source_path: Path = SOURCE_PATH,
    url: str = SOURCE_URL,
    opener: Callable | None = None,
    at: str | None = None,
    write: bool = True,
) -> tuple[list[dict], list[dict], bool]:
    """Download the upstream directory. Returns (entries, events, changed)."""
    at = at or now_iso()
    old = build_data._load_json(source_path, {}) or {}
    raw = http_get(url, opener=opener)
    entries = parse_directory_yaml(raw)
    if len(entries) < 100:
        raise FetchError(f"upstream directory looks truncated ({len(entries)} projects)")
    if _same_content(old, entries):
        return entries, [], False
    events = diff_directories(old.get("entries") or [], entries, at)
    payload = {
        "schema": 1,
        "source_url": url,
        "synced_at": at,
        "generated_at": at,
        "entries": entries,
    }
    if write:
        build_data._write_json(source_path, payload)
    return entries, events, True


# ---------------------------------------------------------------------------
# Repository refresh
# ---------------------------------------------------------------------------


def load_cache(path: Path = CACHE_PATH) -> dict:
    raw = build_data._load_json(path, {}) or {}
    if not isinstance(raw.get("repos"), dict):
        raw["repos"] = {}
    raw.setdefault("schema", 1)
    raw.setdefault("meta", {})
    return raw


def repo_targets(entries: Iterable[dict]) -> list[tuple[str, dict]]:
    """(slug, entry) pairs, primary repository first, best-scored projects ahead."""
    scored = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        score = int(entry.get("score") or 0)
        primary = github_repos.primary_repo(entry)
        for slug in github_repos.entry_repos(entry):
            scored.append((0 if slug == primary else 1, -score, slug.lower(), slug, entry))
    seen: set[str] = set()
    ordered: list[tuple[str, dict]] = []
    for _, _, key, slug, entry in sorted(scored, key=lambda row: (row[0], row[1], row[2])):
        if key in seen:
            continue
        seen.add(key)
        ordered.append((slug, entry))
    return ordered


def _age_hours(record: dict, now: dt.datetime) -> float:
    stamp = build_data._text(record.get("checked_at"))
    if not stamp:
        return float("inf")
    try:
        checked = dt.datetime.fromisoformat(stamp)
    except ValueError:
        return float("inf")
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=dt.timezone.utc)
    return (now - checked).total_seconds() / 3600.0


def due_targets(
    targets: list[tuple[str, dict]],
    cache: dict,
    max_age_hours: float,
    now: dt.datetime,
) -> list[tuple[str, dict]]:
    repos = cache.get("repos") or {}
    due: list[tuple[str, dict]] = []
    for slug, entry in targets:
        record = repos.get(slug) or repos.get(slug.lower()) or {}
        if _age_hours(record, now) >= max_age_hours:
            due.append((slug, entry))
    return due


def diff_repo(previous: dict | None, fresh: dict | None, slug: str, entry: dict, at: str) -> list[dict]:
    """Turn one repository refresh into change events (star deltas, archive, gone)."""
    events: list[dict] = []
    base = {
        "game": build_data._text(entry.get("game")),
        "project": build_data._text(entry.get("project")),
        "slug": slug,
        "url": github_repos.repo_html_url(slug),
    }
    if fresh is None:
        if previous and not previous.get("missing"):
            events.append({"at": at, "type": "repo-gone", **base})
        return events
    if previous is None:
        events.append(
            {
                "at": at,
                "type": "repo-tracked",
                **base,
                "to": fresh.get("stars", 0),
            }
        )
        return events
    if previous.get("missing"):
        events.append({"at": at, "type": "repo-back", **base, "to": fresh.get("stars", 0)})
    old_stars = int(previous.get("stars") or 0)
    new_stars = int(fresh.get("stars") or 0)
    if new_stars != old_stars:
        events.append(
            {
                "at": at,
                "type": "stars",
                **base,
                "from": old_stars,
                "to": new_stars,
                "delta": new_stars - old_stars,
            }
        )
    if bool(previous.get("archived")) != bool(fresh.get("archived")):
        events.append(
            {
                "at": at,
                "type": "archived" if fresh.get("archived") else "unarchived",
                **base,
            }
        )
    if build_data._text(previous.get("pushed_at"))[:10] != build_data._text(fresh.get("pushed_at"))[:10]:
        events.append(
            {
                "at": at,
                "type": "push",
                **base,
                "from": build_data._text(previous.get("pushed_at"))[:10],
                "to": build_data._text(fresh.get("pushed_at"))[:10],
            }
        )
    return events


def _event_sort_key(event: dict) -> tuple[float, str]:
    stamp = str(event.get("at") or "").strip()
    if not stamp:
        return (float("-inf"), "")
    try:
        parsed = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return (parsed.astimezone(dt.timezone.utc).timestamp(), stamp)
    except ValueError:
        return (float("-inf"), stamp)


def append_changelog(path: Path, events: list[dict], at: str, limit: int = CHANGELOG_LIMIT) -> dict:
    changelog = build_data._load_json(path, {}) or {}
    existing = changelog.get("events") or []
    merged = sorted([*events, *existing], key=_event_sort_key, reverse=True)[:limit]
    payload = {"schema": 1, "updated_at": at, "events": merged}
    build_data._write_json(path, payload)
    return payload


def run_scout(
    *,
    limit: int = 120,
    max_age_hours: float = 18.0,
    concurrency: int = 4,
    token: str | None = None,
    offline: bool = False,
    dry_run: bool = False,
    client: GitHubClient | None = None,
    opener: Callable | None = None,
    sleep: Callable[[float], None] = time.sleep,
    data_dir: Path = DATA,
    source_path: Path | None = None,
    today: dt.date | None = None,
    steam_limit: int = 120,
    steam_max_age_hours: float = 72.0,
    steam_client=None,
    log: Callable[[str], None] = print,
) -> dict:
    """One scout pass. Returns a summary dict (also used by the tests)."""
    data_dir = Path(data_dir)
    source_path = Path(source_path or data_dir / "directory.source.json")
    cache_path = data_dir / "github-cache.json"
    changelog_path = data_dir / "changelog.json"
    at = now_iso()
    today = today or dt.date.today()
    summary = {
        "at": at,
        "source_changed": False,
        "source_events": 0,
        "repos_checked": 0,
        "repos_due": 0,
        "events": 0,
        "budget": 0,
        "stopped": "",
        "errors": 0,
    }

    cache = load_cache(cache_path)
    entries: list[dict] = []
    events: list[dict] = []

    if offline:
        entries = (build_data._load_json(source_path, {}) or {}).get("entries") or []
        log("offline: rebuild from the local snapshot only")
    else:
        try:
            entries, source_events, changed = sync_source(
                source_path, opener=opener, at=at, write=not dry_run
            )
            summary["source_changed"] = changed
            summary["source_events"] = len(source_events)
            events.extend(source_events)
            log(
                "directory synced: "
                + (f"{len(entries)} projects, {len(source_events)} change events" if changed else "no upstream change")
            )
        except FetchError as error:
            log(f"directory sync failed ({error}); keeping the local snapshot")
            summary["errors"] += 1
            entries = (build_data._load_json(source_path, {}) or {}).get("entries") or []
        if not entries:
            raise SystemExit("no directory data: cannot scout")

    client = client or GitHubClient(token=token, sleep=sleep, opener=opener)

    # Current scores decide which repositories matter most for this run.
    for entry in entries:
        entry["score"] = _score(entry, today)["score"]
    targets = repo_targets(entries)

    due = due_targets(targets, cache, max_age_hours, dt.datetime.now(dt.timezone.utc))
    summary["repos_due"] = len(due)

    if offline or dry_run:
        summary["budget"] = 0 if offline else client.budget()
        log(f"{'dry-run' if dry_run else 'offline'}: {len(due)} of {len(targets)} repositories are due")
    else:
        client.prime()
        if client.remaining is None and client.token:
            # A stale or revoked token must not stop the run: retry anonymously.
            client.token = ""
            log("GitHub token was rejected; continuing unauthenticated")
            client.prime()
        budget = client.budget()
        summary["budget"] = budget
        queue = due[: min(limit, budget if budget else 0)]
        if not queue:
            log("nothing to fetch: no due repositories or no API budget left")
        else:
            log(f"fetching {len(queue)} repositories ({len(due)} due, budget {budget})")

            stop_event = threading.Event()

            def fetch(pair: tuple[str, dict]) -> tuple[str, dict, dict | None, str]:
                slug, entry = pair
                if stop_event.is_set():
                    return slug, entry, None, "cancelled"
                try:
                    return slug, entry, client.repo(slug), ""
                except RateLimited as error:
                    stop_event.set()
                    return slug, entry, None, f"rate-limit: {error}"
                except (FetchError, ValueError) as error:
                    return slug, entry, None, f"error: {error}"

            with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
                futures = [pool.submit(fetch, pair) for pair in queue]
                for future in as_completed(futures):
                    if future.cancelled():
                        continue
                    slug, entry, fresh, error = future.result()
                    if error == "cancelled":
                        continue
                    if error:
                        summary["errors"] += 1
                        if error.startswith("rate-limit"):
                            summary["stopped"] = "rate-limit"
                            stop_event.set()
                            for pending in futures:
                                pending.cancel()
                            log(f"  ! {slug}: {error}")
                            break
                        log(f"  ! {slug}: {error}")
                        continue
                    key = slug.lower()
                    previous = cache["repos"].get(key)
                    if fresh is not None:
                        fresh["checked_at"] = at
                        cache["repos"][key] = fresh
                    else:
                        cache["repos"][key] = {
                            "slug": slug,
                            "stars": int((previous or {}).get("stars") or 0),
                            "pushed_at": (previous or {}).get("pushed_at", ""),
                            "archived": bool((previous or {}).get("archived")),
                            "missing": True,
                            "checked_at": at,
                        }
                    events.extend(diff_repo(previous, fresh, slug, entry, at))
                    summary["repos_checked"] += 1
                    with client._lock:
                        remaining = client.remaining
                    if remaining is not None and remaining <= 2:
                        summary["stopped"] = "budget"
                        stop_event.set()
                        for pending in futures:
                            pending.cancel()
                        break

        cache["meta"] = {
            "last_run": at,
            "rate_limit_remaining": client.remaining,
            "rate_limit_reset": client.reset_epoch,
        }
        if not dry_run:
            build_data._write_json(cache_path, cache)

    if not dry_run:
        # Steam review counts ride along with the same six-hourly run: a slice of
        # the games is refreshed each time, and a Steam failure never stops the
        # GitHub part - the previous cache stays in place.
        # (Skipped whenever a test injects its own opener/client.)
        if not offline and opener is None and steam_limit > 0:
            try:
                import fetch_steam_stats

                steam_summary = fetch_steam_stats.refresh(
                    limit=steam_limit,
                    max_age_hours=steam_max_age_hours,
                    concurrency=2,
                    client=steam_client,
                    data_dir=data_dir,
                    source_path=source_path,
                    cache_path=data_dir / "steam-cache.json",
                    log=log,
                )
                summary["steam"] = {
                    key: steam_summary.get(key)
                    for key in ("games", "due", "fetched", "failed", "with_stats")
                }
            except Exception as error:  # noqa: BLE001 - a scout run must still finish
                log(f"steam stats skipped ({error}); keeping the cached numbers")

        entries_out, meta = build_data.build(
            source_path,
            data_dir,
            cache_path=cache_path if cache_path.exists() else None,
            today=today,
            changelog_path=changelog_path,
            steam_path=data_dir / "steam-cache.json",
        )
        if events:
            append_changelog(changelog_path, events, at)
        summary["events"] = len(events)
        summary["projects"] = len(entries_out)
        summary["stars"] = meta["totals"]["stars"]
        log(
            f"rebuilt {summary['projects']} projects | {summary.get('stars', 0)} stars | "
            f"{len(events)} change events | {summary['repos_checked']} repos refreshed"
        )
    return summary


def _score(entry: dict, today: dt.date) -> dict:
    import scoring

    return scoring.score_entry(entry, today)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Co-op Hub Web Tracker scout")
    parser.add_argument("--limit", type=int, default=120, help="max repositories per run")
    parser.add_argument("--max-age-hours", type=float, default=18.0)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--offline", action="store_true", help="rebuild local data only")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--steam-limit", type=int, default=120, help="Steam games per run (0 = skip)")
    parser.add_argument("--steam-max-age-hours", type=float, default=72.0)
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    args = parser.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    summary = run_scout(
        limit=args.limit,
        max_age_hours=args.max_age_hours,
        concurrency=args.concurrency,
        token=token,
        offline=args.offline,
        dry_run=args.dry_run,
        steam_limit=args.steam_limit,
        steam_max_age_hours=args.steam_max_age_hours,
        log=(lambda message: None) if args.json else print,
    )
    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

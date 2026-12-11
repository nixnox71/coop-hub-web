#!/usr/bin/env python3
"""Build the static tracker's data files from the coop-anything directory.

Inputs
  data/directory.source.json   raw upstream snapshot (cranebeaker/coop-anything)
  data/github-cache.json       optional: stars / last commit / archived per repo (scout.py)

Outputs
  data/directory.json          web-optimised entries, each with a 0-100 score
  data/meta.json               KPI totals, distributions and the recent-activity feed
  data/changelog.json          created empty when missing; scout.py appends changes

Usage
  python scripts/build_data.py
  python scripts/build_data.py --source ../coop-hub/assets/directory.json --today 2026-11-28
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import github_repos  # noqa: E402
import scoring  # noqa: E402
import steam_stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCE_NAME = "cranebeaker/coop-anything"
SOURCE_PAGE = "https://github.com/cranebeaker/coop-anything"
SOURCE_URL = "https://raw.githubusercontent.com/cranebeaker/coop-anything/main/data/directory.yaml"

NOTES_LIMIT = 1400
SOURCE_URL_LIMIT = 6


def _text(value, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, bool):
        return "yes" if value else "no"
    text = str(value).strip()
    return text if text else default


def _dedupe(values, limit: int | None = None) -> list[str]:
    seen: list[str] = []
    for value in values or []:
        text = _text(value)
        if text and text not in seen:
            seen.append(text)
    return seen[:limit] if limit else seen


def entry_id(entry: dict) -> str:
    raw = "|".join((_text(entry.get("game")), _text(entry.get("project")), _text(entry.get("url"))))
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]


def _load_json(path: Path, default):
    try:
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def load_source(path: Path) -> dict:
    raw = _load_json(path, None)
    if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
        raise SystemExit(f"directory source is missing or has no entries: {path}")
    if not raw["entries"]:
        raise SystemExit(f"directory source has no entries: {path}")
    # A fully empty upstream download is caught here; scout.sync_source refuses
    # truncated downloads before they ever reach this point.
    return raw


def _repo_state(entry: dict, cache: dict) -> tuple[str, dict | None]:
    """Attach the freshest repository facts we have for this entry."""
    slug = github_repos.primary_repo(entry)
    if not slug:
        return "", None
    record = (cache.get("repos") or {}).get(slug) or (cache.get("repos") or {}).get(slug.lower())
    if not isinstance(record, dict):
        return slug, None
    return slug, record


def build_entry(entry: dict, cache: dict, today: dt.date, steam: dict | None = None) -> dict:
    """One web entry: identity, scoring, display fields, repository facts."""
    activity = scoring.activity_info(entry, today)
    slug, repo = _repo_state(entry, cache)
    repo_info = None
    if repo:
        pushed = _text(repo.get("pushed_at"))
        repo_info = {
            "slug": repo.get("slug") or slug,
            "stars": int(repo.get("stars") or 0),
            "pushed": pushed[:10],
            "archived": bool(repo.get("archived")),
            "missing": bool(repo.get("missing")),
        }
        pushed_date = scoring.parse_activity(pushed[:10]) if pushed else None
        if pushed_date and (not activity["known"] or pushed_date > scoring.parse_activity(activity["date"])):
            days = (today - pushed_date).days
            activity = {
                "date": pushed_date.isoformat(),
                "months_ago": round(scoring.months_between(pushed_date, today), 1),
                "days_ago": days,
                "known": True,
                "source": "github",
            }
    if activity["known"] and "source" not in activity:
        activity["source"] = "directory"

    score_input = dict(entry, last_activity=activity["date"]) if activity.get("source") == "github" else entry
    scored = scoring.score_entry(score_input, today)

    scope = entry.get("coop_scope") if isinstance(entry.get("coop_scope"), dict) else {}
    scope_clean = {
        key: _text(scope.get(key, "unknown")) or "unknown" for key in scoring.SCOPE_KEYS
    }

    notes = _text(entry.get("notes"))
    if len(notes) > NOTES_LIMIT:
        notes = notes[: NOTES_LIMIT - 1].rstrip() + "…"

    return {
        "id": entry_id(entry),
        "game": _text(entry.get("game")),
        "year": _text(entry.get("year")),
        "engine": _text(entry.get("engine")) or "unknown",
        "project": _text(entry.get("project")),
        "kind": _text(entry.get("kind")),
        "status": scored["status"],
        "bucket": scored["bucket"],
        "score": scored["score"],
        "quality": scored["quality"],
        "scope": scope_clean,
        "players": _text(entry.get("players"), "unknown"),
        "networking": _text(entry.get("networking"), "unknown"),
        "open_source": _text(entry.get("open_source"), "unknown"),
        "qa": _text(entry.get("qa"), "none"),
        "last_activity": _text(entry.get("last_activity"), "unknown"),
        "activity": activity,
        "checked": _text(entry.get("checked")),
        "url": _text(entry.get("url")),
        "other_urls": _dedupe(entry.get("other_urls"), 4),
        "sources": _dedupe(entry.get("sources"), SOURCE_URL_LIMIT),
        "notes": notes,
        "repo": repo_info,
        "steam": steam,
    }


def steam_index(source_entries: list[dict], cache: dict) -> tuple[dict, dict]:
    """Game-level Steam stats, plus the earliest year per game for the estimate.

    The directory lists one row per project, so the same game appears several
    times; Steam data is fetched once per game and must read the same on every
    row of that game.
    """
    rows = cache.get("games") if isinstance(cache.get("games"), dict) else {}
    years: dict[str, int] = {}
    for entry in source_entries:
        game = _text(entry.get("game"))
        if not game:
            continue
        key = steam_stats.normalise_name(game)
        try:
            year = int(_text(entry.get("year"))[:4])
        except ValueError:
            continue
        if 1950 <= year <= 2100 and (key not in years or year < years[key]):
            years[key] = year
    blocks: dict[str, dict] = {}
    for key, record in rows.items():
        block = steam_stats.compact_stats(record, years.get(key))
        if block:
            blocks[key] = block
    return blocks, years


def _top(counter: Counter, limit: int = 24) -> list[list]:
    return [[name, count] for name, count in counter.most_common(limit)]


def build_meta(entries: list[dict], source: dict, today: dt.date, cache: dict) -> dict:
    engines = Counter(entry["engine"] for entry in entries)
    networking = Counter(entry["networking"] for entry in entries)
    openness = Counter(entry["open_source"] for entry in entries)
    kinds = Counter(entry["kind"] for entry in entries)
    verified = Counter(entry["qa"] for entry in entries)

    steam_entries = [entry for entry in entries if entry.get("steam")]
    steam_games: dict[str, dict] = {}
    for entry in steam_entries:
        steam_games.setdefault(steam_stats.normalise_name(entry["game"]), entry["steam"])
    top_sales = sorted(
        steam_games.values(), key=lambda block: (-(block.get("est") or 0), block.get("name") or "")
    )[:12]

    recent = sorted(
        (entry for entry in entries if entry["activity"]["known"]),
        key=lambda item: (item["activity"]["date"], item["score"]),
        reverse=True,
    )[:14]

    stars = {
        entry["repo"]["slug"].lower(): entry["repo"]["stars"]
        for entry in entries
        if entry.get("repo")
    }
    repos = cache.get("repos") or {}

    # Totals are computed from the web entries themselves, so a repository
    # refresh that reveals newer activity also moves the "active in 7 days" KPI.
    statuses = Counter(entry["status"] for entry in entries)
    buckets = Counter(entry["bucket"] for entry in entries)
    scores = sorted(entry["score"] for entry in entries)
    active = {"d7": 0, "d30": 0, "d90": 0}
    known_activity = 0
    for entry in entries:
        info = entry["activity"]
        if not info.get("known"):
            continue
        known_activity += 1
        days = int(info.get("days_ago") or 0)
        for key, limit in (("d7", 7), ("d30", 30), ("d90", 90)):
            if days <= limit:
                active[key] += 1

    return {
        "schema": 2,
        "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "today": today.isoformat(),
        "source": {
            "name": SOURCE_NAME,
            "page": SOURCE_PAGE,
            "url": SOURCE_URL,
            "synced_at": _text(source.get("synced_at")) or _text(source.get("generated_at")),
            "snapshot_entries": len(source.get("entries") or []),
        },
        "totals": {
            "projects": len(entries),
            "games": len({entry["game"].strip().lower() for entry in entries}),
            "playable": buckets.get("playable", 0),
            "active_7d": active["d7"],
            "active_30d": active["d30"],
            "active_90d": active["d90"],
            "github_repos": len(stars),
            "stars": sum(stars.values()),
            "activity_known": known_activity,
        },
        "statuses": {status: statuses.get(status, 0) for status in scoring.STATUS_ORDER},
        "buckets": {bucket: buckets.get(bucket, 0) for bucket in scoring.BUCKETS},
        "scores": {
            "average": round(sum(scores) / len(scores), 1) if scores else 0,
            "median": scores[len(scores) // 2] if scores else 0,
            "max": scores[-1] if scores else 0,
        },
        "engines": _top(engines, 30),
        "networking": _top(networking, 12),
        "open_source": dict(openness),
        "kinds": dict(kinds),
        "qa": dict(verified),
        "recent": [
            {
                "id": entry["id"],
                "game": entry["game"],
                "project": entry["project"],
                "score": entry["score"],
                "status": entry["status"],
                "date": entry["activity"]["date"],
                "source": entry["activity"].get("source", "directory"),
            }
            for entry in recent
        ],
        "scout": {
            "repos_cached": len(repos),
            "last_run": _text((cache.get("meta") or {}).get("last_run")),
            "rate_limit_remaining": (cache.get("meta") or {}).get("rate_limit_remaining"),
        },
        "steam": {
            "games": len({entry["game"].strip().lower() for entry in entries}),
            "games_with_stats": len(steam_games),
            "projects_with_stats": len(steam_entries),
            "reviews": sum(int(block.get("reviews") or 0) for block in steam_games.values()),
            "est_copies": sum(int(block.get("est") or 0) for block in steam_games.values()),
            "review_sources": dict(
                Counter((block.get("review_source") or "unknown") for block in steam_games.values())
            ),
            "checked": max((block.get("checked") or "" for block in steam_games.values()), default=""),
            "top": [
                {
                    "name": block.get("name"),
                    "appid": block.get("appid"),
                    "reviews": block.get("reviews"),
                    "est": block.get("est"),
                }
                for block in top_sales
            ],
        },
    }


def build(
    source_path: Path,
    out_dir: Path,
    cache_path: Path | None = None,
    today: dt.date | None = None,
    changelog_path: Path | None = None,
    steam_path: Path | None = None,
) -> tuple[list[dict], dict]:
    today = today or dt.date.today()
    source = load_source(source_path)
    cache = _load_json(cache_path, {}) if cache_path else {}
    if not isinstance(cache, dict):
        cache = {}
    steam_cache = _load_json(steam_path or DATA / "steam-cache.json", {})
    if not isinstance(steam_cache, dict):
        steam_cache = {}
    steam_blocks, _years = steam_index(
        [raw for raw in source["entries"] if isinstance(raw, dict)], steam_cache
    )

    entries = [
        build_entry(raw, cache, today, steam_blocks.get(steam_stats.normalise_name(raw.get("game"))))
        for raw in source["entries"]
        if isinstance(raw, dict)
    ]
    entries.sort(key=lambda item: (-item["score"], item["game"].lower()))
    meta = build_meta(entries, source, today, cache)

    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": 2,
        "generated_at": meta["generated_at"],
        "score_rules": {
            "bands": scoring.STATUS_BANDS,
            "weights": {
                "qa": scoring.QA_WEIGHT,
                "scope": scoring.SCOPE_WEIGHT,
                "freshness": scoring.FRESHNESS_WEIGHT,
                "open_source": scoring.OPEN_WEIGHT,
                "completeness": scoring.COMPLETENESS_WEIGHT,
            },
        },
        "entries": entries,
    }
    _write_json(out_dir / "directory.json", payload)
    _write_json(out_dir / "meta.json", meta)

    if changelog_path and not changelog_path.exists():
        _write_json(changelog_path, {"schema": 1, "updated_at": meta["generated_at"], "events": []})

    return entries, meta


def _json_default(value):
    """JSON fallback for stray values YAML and APIs hand us (date, datetime, ...)."""
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return str(value)


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(
            payload,
            handle,
            ensure_ascii=False,
            separators=(",", ":"),
            default=_json_default,
        )
        handle.write("\n")
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Co-op Hub Web Tracker data")
    parser.add_argument("--source", default=str(DATA / "directory.source.json"))
    parser.add_argument("--out", default=str(DATA))
    parser.add_argument("--cache", default=str(DATA / "github-cache.json"))
    parser.add_argument("--steam", default="", help="Path to steam-cache.json")
    parser.add_argument("--today", default="", help="Override the reference date (YYYY-MM-DD)")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    today = dt.date.fromisoformat(args.today) if args.today else dt.date.today()
    cache_path = Path(args.cache) if Path(args.cache).exists() else None
    if args.steam:
        steam_path = Path(args.steam)
    else:
        source_steam = Path(args.source).resolve().parent / "steam-cache.json"
        out_steam = Path(args.out) / "steam-cache.json"
        steam_path = out_steam if out_steam.exists() else (source_steam if source_steam.exists() else DATA / "steam-cache.json")
    entries, meta = build(
        Path(args.source),
        Path(args.out),
        cache_path=cache_path,
        today=today,
        changelog_path=Path(args.out) / "changelog.json",
        steam_path=steam_path,
    )
    if not args.quiet:
        totals = meta["totals"]
        print(
            f"built {totals['projects']} projects / {totals['games']} games | "
            f"playable {totals['playable']} | active30 {totals['active_30d']} | "
            f"stars {totals['stars']} over {totals['github_repos']} repos | "
            f"avg score {meta['scores']['average']}"
        )
        print(f"  -> {Path(args.out) / 'directory.json'}")
        print(f"  -> {Path(args.out) / 'meta.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

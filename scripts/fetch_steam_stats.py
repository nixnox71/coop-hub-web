#!/usr/bin/env python3
"""Fill ``data/steam-cache.json`` with Steam AppIDs, review counts and prices.

For every game in the tracker's directory this resolves the real Steam AppID
through the public Store search API (``/api/storesearch``), then reads the
review counts. Steam's own ``/appreviews/{appid}`` endpoint is tried first; when
Steam refuses it from this host (it answers with a redirect to the store front
for some networks) the script falls back to SteamSpy's public ``appdetails``
API, which republishes Steam's positive / negative counts. Either way the count
comes from Steam's own review data, and ``review_source`` records which route
produced it.

The run is gentle and restartable: only the oldest games are refreshed
(``--max-age-hours``), failures keep the previous record, and a rate-limit
stops the run cleanly instead of hammering Steam. That is what lets the
six-hourly scout job call it without a token or a server.

Usage
  python scripts/fetch_steam_stats.py                 # refresh what is due
  python scripts/fetch_steam_stats.py --limit 40 --dry-run
  python scripts/fetch_steam_stats.py --only "Halo"   # one game, force
  python scripts/fetch_steam_stats.py --missing-only  # games without stats yet
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Iterable

sys.path.insert(0, str(Path(__file__).resolve().parent))

import steam_stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CACHE_PATH = DATA / "steam-cache.json"
OVERRIDES_PATH = ROOT / "scripts" / "steam_overrides.json"
SOURCE_PATH = DATA / "directory.source.json"

SEARCH_URL = "https://store.steampowered.com/api/storesearch/?term={term}&l=english&cc=US"
REVIEWS_URL = "https://store.steampowered.com/appreviews/{appid}?json=1&language=all&purchase_type=all&num_per_page=0"
SPY_URL = "https://steamspy.com/api.php?request=appdetails&appid={appid}"
DETAILS_URL = "https://store.steampowered.com/api/appdetails?appids={appid}&cc=US&l=english"
USER_AGENT = "coophub-web-tracker/1.1 (+https://github.com/nixnox71/coop-hub-web)"


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class FetchError(RuntimeError):
    pass


class RateLimited(RuntimeError):
    pass


# --------------------------------------------------------------------------- #
# Cache
# --------------------------------------------------------------------------- #


def load_cache(path: Path = CACHE_PATH) -> dict:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    if not isinstance(raw.get("games"), dict):
        raw["games"] = {}
    raw.setdefault("schema", steam_stats.SCHEMA)
    raw.setdefault("meta", {})
    return raw


def save_cache(cache: dict, path: Path = CACHE_PATH) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(cache, handle, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        handle.write("\n")
    tmp.replace(path)


def load_overrides(path: Path = OVERRIDES_PATH) -> dict:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {steam_stats.normalise_name(key): int(value) for key, value in raw.items() if str(value).isdigit()}


def game_rows(entries: Iterable[dict]) -> dict:
    """One row per distinct game: earliest year wins, since the age drives the divisor."""
    rows: dict[str, dict] = {}
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        game = str(entry.get("game") or "").strip()
        if steam_stats.is_skippable(game):
            continue
        key = steam_stats.normalise_name(game)
        year = str(entry.get("year") or "").strip()
        row = rows.setdefault(key, {"key": key, "game": game, "year": year, "projects": 0})
        row["projects"] += 1
        try:
            if year and int(year[:4]) < int((row["year"] or "9999")[:4] or 9999):
                row["year"] = year
        except ValueError:
            pass
    return rows


def search_term(game: str) -> str:
    """A term Steam's search understands: no year notes, no "X and Y" combos."""
    text = str(game or "")
    text = re.sub(r"\s*\([^)]*\)\s*", " ", text)  # "Prey (2006)" -> "Prey"
    text = re.sub(r"\s*\b(remake|remastered|original|standalone)\b\s*", " ", text, flags=re.I)
    text = re.sub(r"\s*,\s*(with|without)\b.*$", "", text, flags=re.I)
    parts = re.split(r"\s+(?:and|/|&)\s+", text)
    for part in parts:
        if len(part.split()) >= 1 and len(part.strip()) >= 3:
            return part.strip() or text.strip()
    return text.strip()


def _with_stats(cache: dict) -> int:
    """Games that actually carry a Steam AppID and fresh numbers."""
    return sum(
        1
        for record in (cache.get("games") or {}).values()
        if record.get("appid") and not record.get("failed")
    )


def _age_hours(record: dict, now: dt.datetime) -> float:
    stamp = str((record or {}).get("checked_at") or "")
    if not stamp:
        return float("inf")
    try:
        checked = dt.datetime.fromisoformat(stamp)
    except ValueError:
        return float("inf")
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=dt.timezone.utc)
    return (now - checked).total_seconds() / 3600.0


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #


class SteamClient:
    def __init__(
        self,
        opener: Callable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        timeout: float = 20.0,
        max_retries: int = 3,
        pause: float = 0.15,
    ) -> None:
        self._opener = opener or urllib.request.urlopen
        self._sleep = sleep
        self.timeout = timeout
        self.max_retries = max_retries
        self.pause = pause
        self.requests = 0
        self._lock = threading.Lock()

    def _raw(self, url: str) -> tuple[int, str, bytes]:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                return response.getcode(), str(response.headers.get("Content-Type") or ""), response.read()
        except urllib.error.HTTPError as error:
            body = b""
            try:
                body = error.read()
            except Exception:  # pragma: no cover - best effort
                pass
            return error.code, str((error.headers or {}).get("Content-Type") or ""), body
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise FetchError(str(error)) from error

    def get_json(self, url: str):
        attempt = 0
        while True:
            attempt += 1
            with self._lock:
                self.requests += 1
            try:
                status, content_type, body = self._raw(url)
            except FetchError:
                if attempt > self.max_retries:
                    raise
                self._sleep(2 ** attempt)
                continue
            if status == 429:
                if attempt > self.max_retries:
                    raise RateLimited("Steam answered 429")
                self._sleep(min(60, 10 * attempt))
                continue
            if status == 403:
                # Akamai answers 403 for a while once Steam's rate limit trips.
                # Treating that as "this game has no data" would quietly
                # overwrite good numbers, so stop the run instead.
                raise RateLimited("Steam refused the request (403) - backing off until the next run")
            if status >= 500:
                if attempt > self.max_retries:
                    raise FetchError(f"Steam HTTP {status}")
                self._sleep(2 ** attempt)
                continue
            if status != 200:
                return None
            text = body.decode("utf-8", "replace").strip()
            if not text or text[0] not in "{[":
                # Steam bounced us to the store front: the JSON API is not
                # reachable from this host. The caller falls back.
                return None
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return None
            finally:
                if self.pause:
                    self._sleep(self.pause)

    # -- endpoints ---------------------------------------------------------- #

    def search(self, term: str) -> list:
        payload = self.get_json(SEARCH_URL.format(term=urllib.parse.quote(term)))
        if not isinstance(payload, dict):
            return []
        return payload.get("items") or []

    def official_reviews(self, appid: int) -> dict | None:
        payload = self.get_json(REVIEWS_URL.format(appid=appid))
        if not isinstance(payload, dict):
            return None
        summary = payload.get("query_summary") or {}
        total = int(summary.get("total_reviews") or summary.get("num_reviews") or 0)
        if not total:
            return None
        positive = int(summary.get("total_positive") or 0)
        negative = int(summary.get("total_negative") or 0)
        return {
            "reviews": total,
            "positive": positive,
            "negative": negative,
            "review_source": "official",
        }

    def steamspy(self, appid: int) -> dict | None:
        payload = self.get_json(SPY_URL.format(appid=appid))
        if not isinstance(payload, dict) or not payload.get("name"):
            return None
        positive = int(payload.get("positive") or 0)
        negative = int(payload.get("negative") or 0)
        owners = payload.get("owners") or ""
        low, high = _parse_owners(owners)
        return {
            "name": payload.get("name"),
            "reviews": positive + negative,
            "positive": positive,
            "negative": negative,
            "owners_low": low,
            "owners_high": high,
            "price": _cents(payload.get("price")),
            "initial": _cents(payload.get("initialprice")),
            "source": "steamspy",
        }

    def appdetails(self, appid: int) -> dict | None:
        payload = self.get_json(DETAILS_URL.format(appid=appid))
        if not isinstance(payload, dict):
            return None
        block = payload.get(str(appid)) or {}
        if not block.get("success"):
            return None
        data = block.get("data") or {}
        price = data.get("price_overview") or {}
        return {
            "name": data.get("name"),
            "is_free": bool(data.get("is_free")),
            "type": data.get("type"),
            "release": (data.get("release_date") or {}).get("date", ""),
            "price": _cents(price.get("final")),
            "initial": _cents(price.get("initial")),
            "reviews": int((data.get("recommendations") or {}).get("total") or 0),
        }


def _cents(value) -> float | None:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return 0.0
    return round(number / 100.0, 2)


def _parse_owners(text) -> tuple[int | None, int | None]:
    numbers = [
        int(part.replace(",", ""))
        for part in re.findall(r"\d[\d,]*\d|\d", str(text or ""))
        if part.replace(",", "").isdigit()
    ]
    if len(numbers) >= 2:
        return numbers[0], numbers[1]
    if len(numbers) == 1:
        return numbers[0], numbers[0]
    return None, None


# --------------------------------------------------------------------------- #
# One game
# --------------------------------------------------------------------------- #


def fetch_game(
    client: SteamClient,
    row: dict,
    previous: dict | None = None,
    overrides: dict | None = None,
    verify_fuzzy: bool = False,
) -> dict:
    """Resolve AppID + reviews for one game. Raises FetchError on a hard failure."""
    game = row["game"]
    key = row["key"]
    overrides = overrides or {}
    record = {
        "game": game,
        "key": key,
        "year": row.get("year") or "",
        "checked_at": now_iso(),
        "failed": False,
        "error": "",
    }

    blocked = key in overrides and not overrides.get(key)
    appid = overrides.get(key) or None
    match_quality = "override" if appid else ""
    matched_name = ""
    if blocked:
        record["failed"] = True
        record["blocked"] = True
        record["error"] = "not sold on Steam"
        return record
    if not appid and previous and previous.get("appid"):
        # The search mapping rarely changes; reuse it so a refresh costs one
        # request per game instead of two.
        appid = int(previous["appid"])
        match_quality = previous.get("match") or "previous"
        matched_name = str(previous.get("matched_name") or "")
    if not appid:
        items = client.search(search_term(game))
        item, match_quality = steam_stats.pick_match(game, items)
        if item:
            appid = int(item["id"])
            matched_name = str(item.get("name") or "")
            price = item.get("price") or {}
            if price.get("final") is not None:
                record["price_usd"] = _cents(price.get("final"))
                record["price_initial_usd"] = _cents(price.get("initial"))
    if not appid:
        record["failed"] = True
        record["error"] = "no steam match"
        return record
    if appid and game and not matched_name:
        matched_name = game

    record["appid"] = int(appid)
    record["match"] = match_quality or "search"
    record["matched_name"] = matched_name

    details = None
    details_fetched = False
    if verify_fuzzy and match_quality == "fuzzy":
        details = client.appdetails(appid)
        details_fetched = True
        if details and steam_stats.normalise_name(details.get("name")) != steam_stats.normalise_name(game):
            base_ok = steam_stats.base_name(details.get("name")) == steam_stats.base_name(game)
            if not base_ok:
                record["failed"] = True
                record["error"] = f"fuzzy mismatch with {details.get('name')}"
                return record

    # Steam's own store card first: one call gives the review total, the price,
    # the free-to-play flag and the canonical name. The review endpoint and
    # SteamSpy are the fallbacks.
    if not details_fetched:
        details = client.appdetails(appid)
    spy = None if details and details.get("reviews") else client.steamspy(appid)
    if details and details.get("reviews"):
        record["reviews"] = details["reviews"]
        record["review_source"] = "appdetails"
        record["is_free"] = bool(details.get("is_free"))
        if details.get("name"):
            record["matched_name"] = details["name"]
        if details.get("price") is not None:
            record["price_usd"] = details["price"]
            record["price_initial_usd"] = details.get("initial")
    else:
        official = client.official_reviews(appid)
        spy = spy if spy is not None else client.steamspy(appid)
        if official:
            record.update(official)
            record["is_free"] = bool((details or {}).get("is_free"))
        elif spy:
            record["reviews"] = spy["reviews"]
            record["positive"] = spy["positive"]
            record["negative"] = spy["negative"]
            record["review_source"] = "steamspy"
        else:
            record["failed"] = True
            record["error"] = "no review data"
            return record

    # Positive ratio and the coarse ownership bucket still come from SteamSpy:
    # the store card carries the total only. Fetched when it is missing and the
    # review total looks small enough to matter for the estimate clamp.
    if spy is None and int(record.get("reviews") or 0):
        spy = client.steamspy(appid)

    if spy:
        record["owners_low"] = spy.get("owners_low")
        record["owners_high"] = spy.get("owners_high")
        if record.get("positive") is None and spy.get("reviews") and abs(int(spy["reviews"]) - int(record.get("reviews") or 0)) <= max(50, int(record.get("reviews") or 0) * 0.15):
            record["positive"] = spy.get("positive")
            record["negative"] = spy.get("negative")
        if record.get("price_usd") is None and spy.get("price") is not None:
            record["price_usd"] = spy["price"]
        if record.get("price_initial_usd") is None and spy.get("initial") is not None:
            record["price_initial_usd"] = spy["initial"]
        if not record.get("matched_name"):
            record["matched_name"] = spy.get("name") or ""

    total = int(record.get("reviews") or 0)
    positive = int(record.get("positive") or 0)
    if total > 0 and positive > 0:
        record["positive_pct"] = max(0, min(100, int(round(positive / total * 100))))
    else:
        # The store card gives the total only; "0% positive" would be a claim.
        record["positive_pct"] = None
    price = record.get("price_usd")
    # Only Steam's own app card can say "this is free to play". A missing or
    # zero price also happens for delisted and region-locked apps, and calling
    # a paid game F2P on the card is worse than showing no price.
    if record.get("is_free") is None:
        record["is_free"] = False
    if price is not None and price > 0:
        record["is_free"] = False
    if previous and previous.get("appid") and previous.get("reviews"):
        record["reviews_prev"] = int(previous.get("reviews") or 0)
    return record


def _merge_failure(previous: dict | None, fresh: dict, at: str) -> dict:
    """A failed refresh must not lose the stats we already had."""
    if previous and not previous.get("failed"):
        record = dict(previous)
        record["last_error"] = fresh.get("error") or "refresh failed"
        record["last_error_at"] = at
        return record
    return fresh


# --------------------------------------------------------------------------- #
# Run
# --------------------------------------------------------------------------- #


def refresh(
    *,
    limit: int = 140,
    max_age_hours: float = 72.0,
    concurrency: int = 3,
    only: str = "",
    missing_only: bool = False,
    force: bool = False,
    dry_run: bool = False,
    client: SteamClient | None = None,
    data_dir: Path = DATA,
    source_path: Path | None = None,
    cache_path: Path | None = None,
    overrides_path: Path | None = None,
    verify_fuzzy: bool = False,
    pause: float = 0.35,
    log: Callable[[str], None] = print,
) -> dict:
    data_dir = Path(data_dir)
    source_path = Path(source_path or data_dir / "directory.source.json")
    cache_path = Path(cache_path or data_dir / "steam-cache.json")
    at = now_iso()
    cache = load_cache(cache_path)
    overrides = load_overrides(overrides_path or OVERRIDES_PATH)
    client = client or SteamClient(pause=pause)

    try:
        entries = json.loads(source_path.read_text(encoding="utf-8")).get("entries") or []
    except (OSError, json.JSONDecodeError):
        entries = []
    rows = game_rows(entries)
    summary = {
        "at": at,
        "games": len(rows),
        "due": 0,
        "fetched": 0,
        "failed": 0,
        "rate_limited": False,
        "with_stats": 0,
        "requests": 0,
    }
    if not rows:
        log("no games to refresh: the directory snapshot is missing")
        return summary

    now = dt.datetime.now(dt.timezone.utc)
    due: list[dict] = []
    for key, row in rows.items():
        record = cache["games"].get(key)
        override_appid = overrides.get(key)
        unblocked = bool(record and record.get("blocked") and override_appid and override_appid > 0)
        if record and record.get("blocked") and not unblocked:
            # "Not sold on Steam" is a human decision, not a stale fact.
            continue
        if missing_only and record and not record.get("failed") and record.get("appid"):
            continue
        if force or only or unblocked or _age_hours(record or {}, now) >= max_age_hours:
            due.append(row)
    due.sort(key=lambda row: _age_hours(cache["games"].get(row["key"]) or {}, now), reverse=True)
    if only:
        wanted = steam_stats.normalise_name(only)
        due = [row for row in due if wanted and wanted in row["key"]] or due[:0]
    due = due[: max(0, limit)]
    summary["due"] = len(due)

    if dry_run:
        log(f"dry-run: {len(due)} of {len(rows)} games are due")
        summary["with_stats"] = _with_stats(cache)
        return summary
    if not due:
        log(f"nothing due: all {len(rows)} games were refreshed within {max_age_hours:g}h")
        summary["with_stats"] = _with_stats(cache)
        return summary

    log(f"fetching {len(due)} of {len(rows)} games (concurrency {concurrency})")

    stop_event = threading.Event()
    previous_snapshot = dict(cache["games"])

    def work(row: dict) -> tuple[str, dict | None]:
        if stop_event.is_set():
            return row["key"], None
        previous = previous_snapshot.get(row["key"])
        try:
            fresh = fetch_game(client, row, previous, overrides, verify_fuzzy)
        except RateLimited:
            stop_event.set()
            raise
        except FetchError as error:
            fresh = {"game": row["game"], "key": row["key"], "failed": True, "error": str(error)}
        return row["key"], fresh

    try:
        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
            futures = [pool.submit(work, row) for row in due]
            try:
                for future in as_completed(futures):
                    if future.cancelled():
                        continue
                    key, fresh = future.result()
                    if fresh is None:
                        continue
                    previous = cache["games"].get(key)
                    if fresh.get("failed"):
                        summary["failed"] += 1
                        # A manual "not sold on Steam" beats any earlier guess.
                        cache["games"][key] = fresh if fresh.get("blocked") else _merge_failure(previous, fresh, at)
                        log(f"  ! {fresh.get('game')}: {fresh.get('error')}")
                    else:
                        cache["games"][key] = fresh
                        summary["fetched"] += 1
                        if summary["fetched"] % 25 == 0:
                            # A killed run must not lose what it already collected.
                            save_cache(cache, cache_path)
                        log(
                            f"  + {fresh['game']} -> {fresh.get('matched_name') or fresh.get('appid')}"
                            f" ({fresh.get('reviews', 0):,} reviews, {fresh.get('review_source')})"
                        )
            except RateLimited:
                stop_event.set()
                for pending in futures:
                    pending.cancel()
                raise
    except RateLimited as error:
        summary["rate_limited"] = True
        log(f"stopped: {error}; keeping the cache for the next run")

    cache["meta"] = {
        "last_run": at,
        "games": len(rows),
        "with_stats": _with_stats(cache),
    }
    summary["with_stats"] = cache["meta"]["with_stats"]
    summary["requests"] = client.requests
    save_cache(cache, cache_path)
    log(f"steam cache: {summary['with_stats']}/{len(rows)} games have stats")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fill the Steam review / sales-estimate cache")
    parser.add_argument("--limit", type=int, default=140, help="max games per run")
    parser.add_argument("--max-age-hours", type=float, default=72.0)
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--pause", type=float, default=0.35, help="seconds between requests in one worker")
    parser.add_argument("--only", default="", help="substring of one game name")
    parser.add_argument("--missing-only", action="store_true", help="only games without stats")
    parser.add_argument("--force", action="store_true", help="ignore the age check")
    parser.add_argument("--verify-fuzzy", action="store_true", help="confirm fuzzy matches with appdetails")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    summary = refresh(
        limit=args.limit,
        max_age_hours=args.max_age_hours,
        concurrency=args.concurrency,
        pause=args.pause,
        only=args.only,
        missing_only=args.missing_only,
        force=args.force,
        dry_run=args.dry_run,
        verify_fuzzy=args.verify_fuzzy,
        log=(lambda message: None) if args.json else print,
    )
    if args.json:
        print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

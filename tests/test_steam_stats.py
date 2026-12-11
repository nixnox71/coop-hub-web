"""Steam stats: name matching, review-based sales estimate, cache and build glue."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

import build_data
import fetch_steam_stats
import steam_stats


# ------------------------------------------------------------------ pure rules


def test_normalise_name_flattens_punctuation_and_roman_numerals():
    assert steam_stats.normalise_name("The Elder Scrolls V: Skyrim™") == "the elder scrolls 5 skyrim"
    assert steam_stats.normalise_name("DmC: Devil May Cry") == "dmc devil may cry"
    assert steam_stats.normalise_name("  Half-Life 2  ") == "half life 2"
    assert steam_stats.normalise_name("Tom Clancy's Splinter Cell Chaos Theory®") == (
        "tom clancy's splinter cell chaos theory"
    )


def test_base_name_drops_edition_suffixes():
    assert steam_stats.base_name("The Elder Scrolls V: Skyrim Special Edition") == (
        "the elder scrolls 5 skyrim"
    )
    assert steam_stats.base_name("Bulletstorm: Full Clip Edition") == "bulletstorm"
    assert steam_stats.base_name("DARK SOULS™: REMASTERED") == "dark souls"


def test_skippable_games():
    assert steam_stats.is_skippable("(multiple)")
    assert steam_stats.is_skippable("")
    assert not steam_stats.is_skippable("Halo")


def test_pick_match_prefers_exact_then_base_then_nothing():
    items = [
        {"id": 1, "name": "Prey (2017)"},
        {"id": 2, "name": "Prey"},
    ]
    item, quality = steam_stats.pick_match("Prey", items)
    assert item["id"] == 2 and quality == "exact"

    # A name that only shares the base name is matched as "base" - the caller
    # uses an override when that edition is the wrong game (see overrides.json).
    item, quality = steam_stats.pick_match(
        "The Elder Scrolls IV: Oblivion", [{"id": 3, "name": "The Elder Scrolls IV: Oblivion Remastered"}]
    )
    assert item["id"] == 3 and quality == "base"

    item, quality = steam_stats.pick_match("Bulletstorm", [{"id": 4, "name": "Bulletstorm: Full Clip Edition"}])
    assert item["id"] == 4 and quality == "base"

    # A whole-word prefix with a short tail (a subtitle, not an edition).
    item, quality = steam_stats.pick_match("Halo", [{"id": 6, "name": "Halo: Combat Evolved"}])
    assert item["id"] == 6 and quality == "prefix"
    item, quality = steam_stats.pick_match(
        "Halo", [{"id": 7, "name": "Halo: The Master Chief Collection"}]
    )
    assert item is None and quality == "none"

    item, quality = steam_stats.pick_match("Portal 3", [{"id": 5, "name": "Portal 2"}])
    assert item is None and quality == "none"


def test_estimate_uses_year_and_price_bands():
    recent = steam_stats.estimate(100_000, 2024, 29.99, False)
    classic = steam_stats.estimate(100_000, 2004, 29.99, False)
    free = steam_stats.estimate(100_000, 2024, None, True)
    cheap = steam_stats.estimate(100_000, 2024, 4.99, False)
    assert recent["multiplier"] == steam_stats.MULTIPLIER_RECENT
    assert classic["multiplier"] == steam_stats.MULTIPLIER_CLASSIC
    assert classic["est"] > recent["est"]
    assert free["multiplier"] == steam_stats.MULTIPLIER_FREE
    assert cheap["multiplier"] == steam_stats.MULTIPLIER_CHEAP
    assert recent["low"] < recent["est"] < recent["high"]


def test_estimate_without_reviews_is_zero_not_a_guess():
    empty = steam_stats.estimate(0, 2020, 20, False)
    assert empty["est"] == 0 and empty["multiplier"] == 0.0


def test_estimate_stays_inside_steamspy_owner_bucket():
    # Formula says 100k x 32 = 3.2M, but SteamSpy owns only 0-20k.
    clamped = steam_stats.estimate(100_000, 2024, 20, False, owners=[0, 20_000])
    assert clamped["high"] <= 20_000 * 1.6


def test_round_estimate_keeps_two_significant_digits():
    assert steam_stats.round_estimate(12_345_678) == 12_000_000
    assert steam_stats.round_estimate(352_000) == 350_000
    assert steam_stats.round_estimate(64) == 64


def test_compact_stats_shape():
    record = {
        "appid": 620,
        "matched_name": "Portal 2",
        "reviews": 393_564,
        "positive": 390_000,
        "positive_pct": 99,
        "price_usd": 9.99,
        "owners_low": 10_000_000,
        "owners_high": 20_000_000,
        "review_source": "official",
        "checked_at": "2026-11-29T10:00:00+09:00",
        "match": "exact",
    }
    block = steam_stats.compact_stats(record, 2011)
    assert block["appid"] == 620
    assert block["est"] > 0 and block["est_low"] <= block["est"] <= block["est_high"]
    assert block["checked"] == "2026-11-29"
    assert steam_stats.compact_stats(None) is None
    assert steam_stats.compact_stats({"appid": 0}) is None


# ------------------------------------------------------------------- fetching


class FakeClient:
    """Stands in for the HTTP client: no network in the test-suite."""

    def __init__(self, search=None, reviews=None, spy=None, details=None):
        self._search = search or {}
        self._reviews = reviews or {}
        self._spy = spy or {}
        self._details = details or {}
        self.requests = 0

    def search(self, term):
        self.requests += 1
        return self._search.get(term, [])

    def official_reviews(self, appid):
        self.requests += 1
        return self._reviews.get(appid)

    def steamspy(self, appid):
        self.requests += 1
        return self._spy.get(appid)

    def appdetails(self, appid):
        self.requests += 1
        return self._details.get(appid)


def test_parse_owners_and_cents():
    assert fetch_steam_stats._parse_owners("5,000,000 .. 10,000,000") == (5_000_000, 10_000_000)
    assert fetch_steam_stats._parse_owners("0 .. 20,000") == (0, 20_000)
    assert fetch_steam_stats._parse_owners("") == (None, None)
    assert fetch_steam_stats._cents(1649) == 16.49
    assert fetch_steam_stats._cents("0") == 0.0
    assert fetch_steam_stats._cents(None) is None


def test_search_term_strips_year_and_lists():
    assert fetch_steam_stats.search_term("Prey (2006)") == "Prey"
    assert fetch_steam_stats.search_term("God of War (2018)") == "God of War"
    assert fetch_steam_stats.search_term("Mass Effect / Mass Effect 2") == "Mass Effect"
    assert fetch_steam_stats.search_term("Star Wars Jedi: Fallen Order and Survivor") == (
        "Star Wars Jedi: Fallen Order"
    )


def test_game_rows_uses_earliest_year_and_skips_multiple():
    entries = [
        {"game": "Skyrim", "year": "2016"},
        {"game": "Skyrim", "year": "2011"},
        {"game": "(multiple)", "year": "2001"},
    ]
    rows = fetch_steam_stats.game_rows(entries)
    assert list(rows) == ["skyrim"]
    assert rows["skyrim"]["year"] == "2011"
    assert rows["skyrim"]["projects"] == 2


def _refresh(tmp_path: Path, client, entries, **kwargs):
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return fetch_steam_stats.refresh(
        client=client,
        data_dir=tmp_path,
        source_path=source,
        cache_path=tmp_path / "steam-cache.json",
        overrides_path=tmp_path / "overrides.json",
        limit=50,
        max_age_hours=0,
        concurrency=1,
        log=lambda message: None,
        **kwargs,
    )


def test_refresh_writes_official_counts(tmp_path):
    client = FakeClient(
        search={"Portal 2": [{"id": 620, "name": "Portal 2"}]},
        reviews={620: {"reviews": 393_564, "positive": 390_000, "negative": 3_564, "review_source": "official"}},
        spy={620: {"name": "Portal 2", "reviews": 393_564, "positive": 390_000, "negative": 3_564,
                    "owners_low": 10_000_000, "owners_high": 20_000_000, "price": 9.99, "initial": 19.99,
                    "source": "steamspy"}},
    )
    _refresh(tmp_path, client, [{"game": "Portal 2", "year": "2011"}])
    cache = fetch_steam_stats.load_cache(tmp_path / "steam-cache.json")
    record = cache["games"]["portal 2"]
    assert record["appid"] == 620
    assert record["review_source"] == "official"
    assert record["positive_pct"] == 99
    assert record["owners_high"] == 20_000_000


def test_refresh_keeps_previous_numbers_when_a_refresh_fails(tmp_path):
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": [{"game": "Portal 2", "year": "2011"}]}), encoding="utf-8")
    cache_path = tmp_path / "steam-cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "games": {
                    "portal 2": {
                        "game": "Portal 2",
                        "appid": 620,
                        "reviews": 400_000,
                        "positive": 390_000,
                        "checked_at": "2026-11-01T00:00:00+00:00",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    client = FakeClient(search={"Portal 2": []})  # no search hit this time
    summary = fetch_steam_stats.refresh(
        client=client,
        data_dir=tmp_path,
        source_path=source,
        cache_path=cache_path,
        overrides_path=tmp_path / "overrides.json",
        limit=10,
        max_age_hours=0,
        concurrency=1,
        log=lambda message: None,
    )
    assert summary["failed"] == 1
    record = fetch_steam_stats.load_cache(cache_path)["games"]["portal 2"]
    assert record["reviews"] == 400_000
    assert record["last_error"] in {"no steam match", "no review data"}


def test_blocked_override_clears_a_previous_guess(tmp_path):
    overrides = tmp_path / "overrides.json"
    overrides.write_text(json.dumps({"Diablo": 0}), encoding="utf-8")
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": [{"game": "Diablo", "year": "1996"}]}), encoding="utf-8")
    cache_path = tmp_path / "steam-cache.json"
    cache_path.write_text(
        json.dumps({"schema": 1, "games": {"diablo": {"game": "Diablo", "appid": 999, "reviews": 5}}}),
        encoding="utf-8",
    )
    fetch_steam_stats.refresh(
        client=FakeClient(),
        data_dir=tmp_path,
        source_path=source,
        cache_path=cache_path,
        overrides_path=overrides,
        limit=10,
        max_age_hours=0,
        concurrency=1,
        log=lambda message: None,
    )
    record = fetch_steam_stats.load_cache(cache_path)["games"]["diablo"]
    assert record["blocked"] is True
    assert not record.get("appid")


def test_dry_run_does_not_touch_the_cache(tmp_path):
    client = FakeClient(
        search={"Portal 2": [{"id": 620, "name": "Portal 2"}]},
        reviews={620: {"reviews": 1, "positive": 1, "negative": 0, "review_source": "official"}},
    )
    _refresh(tmp_path, client, [{"game": "Portal 2", "year": "2011"}], dry_run=True)
    assert not (tmp_path / "steam-cache.json").exists()
    assert client.requests == 0


def test_steamspy_fallback_is_recorded_as_such(tmp_path):
    client = FakeClient(
        search={"Left 4 Dead 2": [{"id": 550, "name": "Left 4 Dead 2"}]},
        spy={550: {"name": "Left 4 Dead 2", "reviews": 828_143, "positive": 820_000, "negative": 8_143,
                    "owners_low": 20_000_000, "owners_high": 50_000_000, "price": 9.99, "initial": 19.99,
                    "source": "steamspy"}},
    )
    _refresh(tmp_path, client, [{"game": "Left 4 Dead 2", "year": "2009"}])
    record = fetch_steam_stats.load_cache(tmp_path / "steam-cache.json")["games"]["left 4 dead 2"]
    assert record["review_source"] == "steamspy"
    assert record["reviews"] == 828_143


# ---------------------------------------------------------------- build glue


def test_build_attaches_steam_block_per_game(tmp_path, source_file):
    steam_cache = tmp_path / "steam-cache.json"
    steam_cache.write_text(
        json.dumps(
            {
                "schema": 1,
                "games": {
                    "alpha playable": {
                        "game": "Alpha Playable",
                        "appid": 111,
                        "reviews": 10_000,
                        "positive": 9_500,
                        "positive_pct": 95,
                        "price_usd": 19.99,
                        "review_source": "official",
                        "checked_at": "2026-11-29T10:00:00+09:00",
                        "match": "exact",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    entries, meta = build_data.build(
        source_file,
        tmp_path / "out",
        cache_path=None,
        today=dt.date(2026, 11, 29),
        steam_path=steam_cache,
    )
    by_game = {entry["game"]: entry for entry in entries}
    assert by_game["Alpha Playable"]["steam"]["appid"] == 111
    assert by_game["Alpha Playable"]["steam"]["est"] > 0
    assert by_game["Beta Partial"]["steam"] is None
    assert meta["steam"]["games_with_stats"] == 1
    assert meta["steam"]["top"][0]["appid"] == 111


def test_build_without_steam_cache_still_works(tmp_path, source_file):
    entries, meta = build_data.build(
        source_file,
        tmp_path / "out",
        cache_path=None,
        today=dt.date(2026, 11, 29),
        steam_path=tmp_path / "missing.json",
    )
    assert all(entry["steam"] is None for entry in entries)
    assert meta["steam"]["games_with_stats"] == 0


def test_compact_stats_drops_failed_and_clamps_zero_owners_low():
    failed_record = {"appid": 2070, "failed": True, "reviews": 0, "error": "no review data"}
    assert steam_stats.compact_stats(failed_record, 2000) is None

    zero_low = {
        "appid": 123,
        "matched_name": "Indie Game",
        "reviews": 100_000,
        "positive": 90_000,
        "positive_pct": 90,
        "price_usd": 19.99,
        "is_free": False,
        "owners_low": 0,
        "owners_high": 20_000,
        "review_source": "appdetails",
        "checked_at": "2026-12-10T00:00:00+00:00",
    }
    block = steam_stats.compact_stats(zero_low, 2024)
    assert block is not None
    assert block["est_high"] <= 40_000


def test_delisted_zero_price_paid_game_does_not_use_cheap_multiplier():
    est = steam_stats.estimate(100_000, year=2015, price_usd=0.0, is_free=False)
    assert est["multiplier"] == steam_stats.MULTIPLIER_MODERN
    assert len(steam_stats.EDITION_WORDS) == len(set(steam_stats.EDITION_WORDS))


def test_fetch_game_clamps_positive_pct_and_avoids_double_appdetails():
    class CountingClient(FakeClient):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)
            self.appdetails_calls = 0

        def appdetails(self, appid):
            self.appdetails_calls += 1
            return super().appdetails(appid)

    client = CountingClient(
        search={"My Game": [{"id": 500, "name": "My Game!"}]},
        details={500: {"name": "My Game", "is_free": False, "price": 19.99, "initial": 19.99, "reviews": 1000}},
        spy={500: {"name": "My Game", "reviews": 1140, "positive": 1100, "negative": 40,
                   "owners_low": 20_000, "owners_high": 50_000, "price": 19.99, "initial": 19.99, "source": "steamspy"}},
    )
    record = fetch_steam_stats.fetch_game(
        client, {"game": "My Game", "key": "my game", "year": "2020"}, verify_fuzzy=True
    )
    assert record["positive_pct"] == 100
    assert client.appdetails_calls == 1


def test_refresh_unblocks_when_override_has_positive_appid_and_stops_on_rate_limit(tmp_path):
    overrides = tmp_path / "overrides.json"
    overrides.write_text(json.dumps({"Diablo": 9999}), encoding="utf-8")
    source = tmp_path / "directory.source.json"
    source.write_text(
        json.dumps({"entries": [{"game": "Diablo", "year": "1996"}, {"game": "Portal 2", "year": "2011"}]}),
        encoding="utf-8",
    )
    cache_path = tmp_path / "steam-cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "games": {
                    "diablo": {
                        "game": "Diablo",
                        "failed": True,
                        "blocked": True,
                        "checked_at": "2026-12-10T00:00:00+00:00",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    client = FakeClient(
        search={"Portal 2": [{"id": 620, "name": "Portal 2"}]},
        details={
            9999: {"name": "Diablo", "is_free": False, "price": 9.99, "initial": 9.99, "reviews": 1234},
            620: {"name": "Portal 2", "is_free": False, "price": 9.99, "initial": 9.99, "reviews": 400_000},
        },
    )
    summary = fetch_steam_stats.refresh(
        client=client,
        data_dir=tmp_path,
        source_path=source,
        cache_path=cache_path,
        overrides_path=overrides,
        limit=10,
        max_age_hours=72,
        concurrency=1,
        log=lambda message: None,
    )
    assert summary["fetched"] == 2
    rec = fetch_steam_stats.load_cache(cache_path)["games"]["diablo"]
    assert rec["appid"] == 9999 and not rec.get("blocked")

    class RateLimitClient(FakeClient):
        def search(self, term):
            self.requests += 1
            raise fetch_steam_stats.RateLimited("429")

    rl_client = RateLimitClient()
    rl_source = tmp_path / "rl.json"
    rl_source.write_text(
        json.dumps({"entries": [{"game": f"Game {i}", "year": "2020"} for i in range(10)]}),
        encoding="utf-8",
    )
    rl_summary = fetch_steam_stats.refresh(
        client=rl_client,
        data_dir=tmp_path,
        source_path=rl_source,
        cache_path=tmp_path / "rl-cache.json",
        overrides_path=tmp_path / "empty-overrides.json",
        limit=10,
        max_age_hours=0,
        concurrency=1,
        log=lambda message: None,
    )
    assert rl_summary["rate_limited"] is True
    assert rl_client.requests == 1

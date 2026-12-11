"""Data build: output shape, trimming, repository merge and metadata totals."""

from __future__ import annotations

import datetime as dt
import json

import pytest

import build_data
import scoring

TODAY = dt.date(2026, 11, 28)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_build_writes_directory_and_meta(tmp_path, source_file):
    entries, meta = build_data.build(source_file, tmp_path, today=TODAY)
    directory = read(tmp_path / "directory.json")
    written_meta = read(tmp_path / "meta.json")

    assert directory["schema"] == 2
    assert len(directory["entries"]) == len(entries) == 8
    assert written_meta["totals"]["projects"] == 8
    assert written_meta["totals"]["games"] == 8
    assert not (tmp_path / "changelog.json").exists()  # only created when a path is given

    first = directory["entries"][0]
    for key in (
        "id",
        "game",
        "project",
        "engine",
        "kind",
        "status",
        "bucket",
        "score",
        "quality",
        "scope",
        "players",
        "networking",
        "open_source",
        "qa",
        "last_activity",
        "activity",
        "checked",
        "url",
        "other_urls",
        "sources",
        "notes",
    ):
        assert key in first


def test_entries_are_sorted_by_score_then_name(tmp_path, source_file):
    entries, _ = build_data.build(source_file, tmp_path, today=TODAY)
    keys = [(-entry["score"], entry["game"].lower()) for entry in entries]
    assert keys == sorted(keys)


def test_meta_totals_match_entries(tmp_path, source_file):
    entries, meta = build_data.build(source_file, tmp_path, today=TODAY)
    assert meta["totals"]["projects"] == len(entries)
    assert meta["totals"]["playable"] == sum(1 for entry in entries if entry["bucket"] == "playable")
    assert sum(meta["statuses"].values()) == len(entries)
    assert sum(meta["buckets"].values()) == len(entries)
    assert meta["totals"]["active_30d"] >= meta["totals"]["active_7d"]
    assert meta["scores"]["max"] == max(entry["score"] for entry in entries)


def test_notes_and_sources_are_trimmed(tmp_path, sample_entries):
    sample_entries[0]["notes"] = "가" * 5000
    sample_entries[0]["sources"] = [f"https://example.com/{index}" for index in range(20)]
    sample_entries[0]["other_urls"] = [f"https://alt.example.com/{index}" for index in range(10)]
    payload = {"entries": sample_entries, "synced_at": "2026-11-26T22:00:00"}
    source = tmp_path / "src.json"
    source.write_text(json.dumps(payload), encoding="utf-8")

    entries, _ = build_data.build(source, tmp_path, today=TODAY)
    target = next(entry for entry in entries if entry["game"] == sample_entries[0]["game"])
    assert len(target["notes"]) <= build_data.NOTES_LIMIT
    assert target["notes"].endswith("…")
    assert len(target["sources"]) <= build_data.SOURCE_URL_LIMIT
    assert len(target["other_urls"]) <= 4


def test_github_cache_merges_stars_and_fresher_activity(tmp_path, source_file):
    source = read(source_file)
    for entry in source["entries"]:
        entry["last_activity"] = "2019-01"
        entry["url"] = "https://github.com/example/test-coop"
    source_file.write_text(json.dumps(source), encoding="utf-8")
    cache_path = tmp_path / "github-cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "repos": {
                    "example/test-coop": {
                        "slug": "example/test-coop",
                        "stars": 1234,
                        "pushed_at": "2026-11-25T10:00:00Z",
                        "archived": True,
                        "checked_at": "2026-11-28T00:00:00+00:00",
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    entries, meta = build_data.build(source_file, tmp_path, cache_path=cache_path, today=TODAY)
    entry = entries[0]
    assert entry["repo"]["stars"] == 1234
    assert entry["repo"]["archived"] is True
    assert entry["activity"]["source"] == "github"
    assert entry["activity"]["days_ago"] == 3
    assert meta["totals"]["github_repos"] == 1  # one distinct repository behind every entry
    assert meta["totals"]["stars"] == 1234
    assert meta["totals"]["active_7d"] == 8


def test_missing_repository_is_flagged(tmp_path, source_file):
    cache_path = tmp_path / "cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "repos": {
                    "example/test-coop": {
                        "slug": "example/test-coop",
                        "stars": 3,
                        "missing": True,
                        "checked_at": "2026-11-28T00:00:00+00:00",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    entries, _ = build_data.build(source_file, tmp_path, cache_path=cache_path, today=TODAY)
    assert entries[0]["repo"]["missing"] is True


def test_empty_source_is_refused(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"entries": []}), encoding="utf-8")
    with pytest.raises(SystemExit):
        build_data.build(bad, tmp_path, today=TODAY)


def test_missing_source_is_refused(tmp_path):
    with pytest.raises(SystemExit):
        build_data.build(tmp_path / "nope.json", tmp_path, today=TODAY)


def test_changelog_is_only_created_once(tmp_path, source_file):
    changelog = tmp_path / "changelog.json"
    changelog.write_text(json.dumps({"schema": 1, "events": [{"type": "keep", "at": "2026-01-01"}]}), encoding="utf-8")
    build_data.build(source_file, tmp_path, today=TODAY, changelog_path=changelog)
    assert read(changelog)["events"][0]["type"] == "keep"


def test_entry_id_is_stable_and_unique(sample_entries):
    ids = [build_data.entry_id(entry) for entry in sample_entries]
    assert len(ids) == len(set(ids))
    assert build_data.entry_id(sample_entries[0]) == build_data.entry_id(dict(sample_entries[0]))
    changed = dict(sample_entries[0], project="Different")
    assert build_data.entry_id(changed) != build_data.entry_id(sample_entries[0])


def test_scope_keys_are_complete(tmp_path, source_file):
    source = read(source_file)
    source["entries"][0]["coop_scope"] = {"story": "yes"}
    source_file.write_text(json.dumps(source), encoding="utf-8")
    entries, _ = build_data.build(source_file, tmp_path, today=TODAY)
    for entry in entries:
        assert set(entry["scope"]) == set(scoring.SCOPE_KEYS)
        assert all(value for value in entry["scope"].values())


def test_write_json_serialises_dates_as_iso_strings(tmp_path):
    # An unquoted YAML date reaches us as datetime.date; it must still be written.
    path = tmp_path / "payload.json"
    build_data._write_json(
        path,
        {"checked": dt.date(2026, 10, 16), "nested": [{"at": dt.datetime(2026, 10, 16, 3, 12)}]},
    )
    assert read(path) == {"checked": "2026-10-16", "nested": [{"at": "2026-10-16T03:12:00"}]}


def test_github_fresher_push_updates_freshness_and_score(tmp_path, source_file):
    source = read(source_file)
    for entry in source["entries"]:
        entry["last_activity"] = "2018-01"
        entry["url"] = "https://github.com/example/test-coop"
    source_file.write_text(json.dumps(source), encoding="utf-8")

    no_cache_entries, _ = build_data.build(source_file, tmp_path / "plain", cache_path=None, today=TODAY)
    cache_path = tmp_path / "github-cache.json"
    cache_path.write_text(
        json.dumps(
            {
                "schema": 1,
                "repos": {
                    "example/test-coop": {
                        "slug": "example/test-coop",
                        "stars": 50,
                        "pushed_at": "2026-11-26T10:00:00Z",
                        "archived": False,
                        "checked_at": "2026-11-28T00:00:00+00:00",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    cached_entries, _ = build_data.build(source_file, tmp_path / "cached", cache_path=cache_path, today=TODAY)
    plain_alpha = next(e for e in no_cache_entries if e["game"] == "Alpha Playable")
    cached_alpha = next(e for e in cached_entries if e["game"] == "Alpha Playable")
    assert cached_alpha["quality"]["freshness"] == 1.0
    assert cached_alpha["quality"]["freshness"] > plain_alpha["quality"]["freshness"]
    assert cached_alpha["score"] > plain_alpha["score"]


def test_empty_strings_fall_back_to_defaults(tmp_path, source_file):
    source = read(source_file)
    source["entries"][0]["networking"] = ""
    source["entries"][0]["players"] = "   "
    source["entries"][0]["open_source"] = ""
    source["entries"][0]["qa"] = ""
    source["entries"][0]["last_activity"] = ""
    source_file.write_text(json.dumps(source), encoding="utf-8")

    entries, meta = build_data.build(source_file, tmp_path, today=TODAY)
    alpha = next(e for e in entries if e["game"] == "Alpha Playable")
    assert alpha["networking"] == "unknown"
    assert alpha["players"] == "unknown"
    assert alpha["open_source"] == "unknown"
    assert alpha["qa"] == "none"
    assert alpha["last_activity"] == "unknown"
    assert all(name != "" for name, _ in meta["networking"])


def test_cli_finds_steam_cache_near_source_when_out_differs(tmp_path, source_file):
    steam_cache = source_file.parent / "steam-cache.json"
    steam_cache.write_text(
        json.dumps(
            {
                "schema": 1,
                "games": {
                    "alpha playable": {
                        "game": "Alpha Playable",
                        "appid": 111,
                        "reviews": 5000,
                        "price_usd": 19.99,
                        "review_source": "appdetails",
                        "checked_at": "2026-11-28T00:00:00+00:00",
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "custom-out"
    rc = build_data.main(["--source", str(source_file), "--out", str(out_dir), "--today", "2026-11-28", "--quiet"])
    assert rc == 0
    written = read(out_dir / "directory.json")
    alpha = next(e for e in written["entries"] if e["game"] == "Alpha Playable")
    assert alpha["steam"] and alpha["steam"]["appid"] == 111

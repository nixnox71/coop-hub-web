"""Scoring rules: band ordering, factor values, clamping and aggregates."""

from __future__ import annotations

import datetime as dt

import pytest

import scoring

TODAY = dt.date(2026, 11, 28)


def test_status_bands_do_not_overlap_and_keep_order():
    order = scoring.STATUS_ORDER
    previous_low = None
    for status in order:
        low, high = scoring.STATUS_BANDS[status]
        assert 0 <= low <= high <= 100
        if previous_low is not None:
            # Each status sits strictly below the one above it.
            assert high < previous_low, (status, high, previous_low)
        previous_low = low


def test_score_always_inside_its_status_band(sample_entries):
    for entry in sample_entries:
        result = scoring.score_entry(entry, TODAY)
        low, high = scoring.STATUS_BANDS[result["status"]]
        assert low <= result["score"] <= high
        assert result["status"] == entry["status"]
        assert result["bucket"] == scoring.BUCKET_OF[entry["status"]]


def test_stronger_quality_scores_higher_within_a_band():
    weak = {
        "game": "Weak",
        "project": "W",
        "status": "playable",
        "qa": "none",
        "coop_scope": {},
        "last_activity": "2014-01",
        "open_source": "no",
        "players": "unknown",
        "networking": "unknown",
        "notes": "",
        "sources": [],
        "checked": "",
    }
    strong = dict(
        weak,
        game="Strong",
        qa="automated",
        coop_scope={key: "yes" for key in scoring.SCOPE_KEYS},
        last_activity="2026-11",
        open_source="yes",
        players="4",
        networking="steam-relay",
        notes="Detailed notes about the co-op implementation and how to install it safely. " * 2,
        sources=["https://example.com"],
        checked="2026-11-20",
    )
    weak_score = scoring.score_entry(weak, TODAY)["score"]
    strong_score = scoring.score_entry(strong, TODAY)["score"]
    assert strong_score > weak_score
    assert strong_score == max(scoring.STATUS_BANDS["playable"]) or strong_score >= 85


def test_higher_status_always_outranks_lower_status():
    statuses = scoring.STATUS_ORDER
    for lower, upper in zip(statuses[1:], statuses[:-1]):
        best_lower = scoring.score_entry(
            {
                "status": lower,
                "qa": "automated",
                "coop_scope": {key: "yes" for key in scoring.SCOPE_KEYS},
                "last_activity": "2026-11",
                "open_source": "yes",
                "players": "4",
                "networking": "lan",
                "notes": "x" * 200,
                "sources": ["https://example.com"],
                "checked": "2026-11-20",
            },
            TODAY,
        )["score"]
        worst_upper = scoring.score_entry(
            {"status": upper, "qa": "none", "coop_scope": {}, "last_activity": "2010-01"},
            TODAY,
        )["score"]
        assert worst_upper > best_lower, (upper, worst_upper, lower, best_lower)


@pytest.mark.parametrize(
    "value,expected",
    [
        ("2026-11-27", dt.date(2026, 11, 27)),
        ("2026-11", dt.date(2026, 11, 1)),
        ("2020", dt.date(2020, 1, 1)),
        ("unknown", None),
        ("", None),
        (None, None),
        ("not a date", None),
        ("2026-13-01", None),
    ],
)
def test_parse_activity(value, expected):
    assert scoring.parse_activity(value) == expected


def test_freshness_prefers_recent_and_penalises_unknown():
    recent = scoring.freshness_factor("2026-11", TODAY)
    old = scoring.freshness_factor("2018-01", TODAY)
    unknown = scoring.freshness_factor("unknown", TODAY)
    assert recent == 1.0
    assert 0 < old < recent
    assert unknown <= old


def test_scope_factor_shares_partial_and_yes():
    assert scoring.scope_factor({}) == 0.0
    all_yes = scoring.scope_factor({key: "yes" for key in scoring.SCOPE_KEYS})
    all_unknown = scoring.scope_factor({key: "unknown" for key in scoring.SCOPE_KEYS})
    mixed = scoring.scope_factor({"players_visible": "yes", "story": "partial"})
    assert all_yes == 1.0
    assert 0 < all_unknown < mixed < all_yes


def test_quality_factors_are_bounded(sample_entries):
    for entry in sample_entries:
        quality = scoring.score_entry(entry, TODAY)["quality"]
        assert set(quality) == {"qa", "scope", "freshness", "open_source", "completeness"}
        for value in quality.values():
            assert 0.0 <= value <= 1.0


def test_unknown_status_is_never_scored_high():
    result = scoring.score_entry({"status": "something-new"}, TODAY)
    assert result["status"] == "unknown"
    assert result["score"] <= 2


def test_bucket_counts_and_summary(sample_entries):
    counts = scoring.bucket_counts(sample_entries)
    assert counts["playable"] == 2  # playable + official
    assert counts["beta"] == 1
    assert counts["early"] == 2  # alpha + prototype
    assert counts["stalled"] == 3  # abandoned + none + unknown

    summary = scoring.summarise(sample_entries, TODAY)
    assert summary["projects"] == len(sample_entries)
    assert summary["games"] == len({entry["game"].lower() for entry in sample_entries})
    assert summary["active"]["d30"] >= 1
    assert sum(summary["statuses"].values()) == len(sample_entries)
    assert sum(summary["buckets"].values()) == len(sample_entries)
    assert 0 < summary["score"]["average"] < 100


def test_activity_info_handles_unknown_and_future():
    assert scoring.activity_info({"last_activity": "unknown"}, TODAY)["known"] is False
    future = scoring.activity_info({"last_activity": "2030-01"}, TODAY)
    assert future["known"] is True

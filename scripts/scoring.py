"""Co-op Hub Web Tracker - scoring rules.

One place that turns a raw ``coop-anything`` directory entry into a 0-100
"how close is this game to a co-op session you can actually start" score.

The score is built in two steps so it stays explainable on the site:

1. ``status`` picks a fixed band (an abandoned port can never outrank a
   playable one, however recently it was touched).
2. Inside that band, quality factors move the score: QA evidence, how much of
   the game state is actually shared, how fresh the last activity is, whether
   the work is open source, and how complete the directory record is.

The same weights are documented in the site's "점수 기준" section and rendered
on every card, so the number is never a black box.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Iterable

# ---------------------------------------------------------------------------
# Status vocabulary (matches coop-hub/coop_hub/catalog.py)
# ---------------------------------------------------------------------------

STATUS_ORDER = (
    "official",
    "playable",
    "partial",
    "alpha",
    "prototype",
    "abandoned",
    "none",
    "unknown",
)

# Inclusive score band per status. Bands never overlap, so the ordering above
# is always respected by the final score.
STATUS_BANDS: dict[str, tuple[int, int]] = {
    "official": (90, 100),
    "playable": (70, 89),
    "partial": (50, 69),
    "alpha": (32, 49),
    "prototype": (18, 31),
    "abandoned": (8, 17),
    "none": (3, 7),
    "unknown": (0, 2),
}

# The weighted quality factors of real entries cluster between roughly 0.3 and
# 0.9; stretching that window over the full band keeps the numbers readable
# instead of collapsing every playable project onto the same score.
QUALITY_FLOOR = 0.30
QUALITY_SPAN = 0.60

# The four buckets the site filters on.
BUCKETS: dict[str, tuple[str, ...]] = {
    "playable": ("official", "playable"),
    "beta": ("partial",),
    "early": ("alpha", "prototype"),
    "stalled": ("abandoned", "none", "unknown"),
}

BUCKET_OF: dict[str, str] = {
    status: bucket for bucket, statuses in BUCKETS.items() for status in statuses
}

SCOPE_KEYS = ("players_visible", "story", "enemies", "world_state", "items")

_SCOPE_VALUE = {
    "yes": 1.0,
    "shared": 1.0,
    "partial": 0.5,
    "per-player": 0.7,
    "no": 0.0,
    "unknown": 0.15,
}

_QA_VALUE = {
    "verified-playthrough": 1.0,
    "automated": 1.0,
    "community-reports": 0.6,
    "none": 0.1,
    "community": 0.6,
}

_OPEN_VALUE = {
    "yes": 1.0,
    "partial": 0.6,
    "unknown": 0.25,
    "no": 0.15,
}

QA_WEIGHT = 0.30
SCOPE_WEIGHT = 0.30
FRESHNESS_WEIGHT = 0.20
OPEN_WEIGHT = 0.10
COMPLETENESS_WEIGHT = 0.10

FRESHNESS_STEPS = (
    (3, 1.0),  # 0-3 months old
    (6, 0.9),
    (12, 0.72),
    (24, 0.5),
    (36, 0.3),
)
FRESHNESS_UNKNOWN = 0.12


def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


def parse_activity(value: object, today: _dt.date | None = None) -> _dt.date | None:
    """Parse ``last_activity`` values: ``YYYY-MM-DD``, ``YYYY-MM``, ``YYYY`` or ``unknown``.

    A month or year is resolved to its *first* day, which understates how recent
    the activity is - the safer direction for a "recently active" count.
    """
    text = str(value or "").strip()
    if not text or text.lower() in ("unknown", "none", "n/a", "-"):
        return None
    match = re.match(r"^(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?", text)
    if not match:
        return None
    year = int(match.group(1))
    month = int(match.group(2) or 1)
    day = int(match.group(3) or 1)
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        return None
    try:
        return _dt.date(year, month, day)
    except ValueError:
        return None


def months_between(earlier: _dt.date, later: _dt.date) -> float:
    return (later - earlier).days / 30.44


def freshness_factor(last_activity: object, today: _dt.date) -> float:
    date = parse_activity(last_activity)
    if date is None:
        return FRESHNESS_UNKNOWN
    months = months_between(date, today)
    if months < 0:  # a future date in the directory: treat as current
        months = 0.0
    for limit, factor in FRESHNESS_STEPS:
        if months <= limit:
            return factor
    return 0.12


def scope_factor(scope: object) -> float:
    if not isinstance(scope, dict) or not scope:
        return 0.0
    values = [
        _SCOPE_VALUE.get(str(scope.get(key, "unknown")).strip().lower(), 0.15)
        for key in SCOPE_KEYS
    ]
    return sum(values) / len(values)


def completeness_factor(entry: dict) -> float:
    """How much of the record a reader can actually act on."""
    parts: list[float] = []
    parts.append(1.0 if str(entry.get("players", "")).strip().lower() not in ("", "unknown") else 0.0)
    parts.append(1.0 if str(entry.get("networking", "")).strip().lower() not in ("", "unknown") else 0.0)
    parts.append(1.0 if len(str(entry.get("notes", ""))) >= 80 else 0.0)
    parts.append(1.0 if entry.get("sources") else 0.0)
    parts.append(1.0 if str(entry.get("checked", "") ).strip() else 0.0)
    return sum(parts) / len(parts)


def normalise_status(value: object) -> str:
    status = str(value or "unknown").strip().lower()
    return status if status in STATUS_BANDS else "unknown"


def score_entry(entry: dict, today: _dt.date | None = None) -> dict:
    """Return the score plus every factor behind it.

    The returned ``quality`` dict is what the site shows in the modal's
    "점수 구성" bars, so each value must stay 0..1.
    """
    today = today or _dt.date.today()
    status = normalise_status(entry.get("status"))
    qa = str(entry.get("qa", "none")).strip().lower()
    quality = {
        "qa": _QA_VALUE.get(qa, 0.1),
        "scope": round(scope_factor(entry.get("coop_scope")), 4),
        "freshness": round(freshness_factor(entry.get("last_activity"), today), 4),
        "open_source": _OPEN_VALUE.get(str(entry.get("open_source", "unknown")).strip().lower(), 0.25),
        "completeness": round(completeness_factor(entry), 4),
    }
    weighted = (
        quality["qa"] * QA_WEIGHT
        + quality["scope"] * SCOPE_WEIGHT
        + quality["freshness"] * FRESHNESS_WEIGHT
        + quality["open_source"] * OPEN_WEIGHT
        + quality["completeness"] * COMPLETENESS_WEIGHT
    )
    low, high = STATUS_BANDS[status]
    stretched = clamp((weighted - QUALITY_FLOOR) / QUALITY_SPAN, 0.0, 1.0)
    score = round(low + (high - low) * stretched)
    score = int(clamp(score, low, high))
    return {
        "score": score,
        "status": status,
        "bucket": BUCKET_OF[status],
        "quality": quality,
    }


def activity_info(entry: dict, today: _dt.date) -> dict:
    """Display-ready recency information used by cards and the KPI bar."""
    date = parse_activity(entry.get("last_activity"))
    if date is None:
        return {"date": "", "months_ago": None, "days_ago": None, "known": False}
    days = (today - date).days
    return {
        "date": date.isoformat(),
        "months_ago": round(months_between(date, today), 1),
        "days_ago": days,
        "known": True,
    }


def bucket_counts(entries: Iterable[dict]) -> dict[str, int]:
    counts = {bucket: 0 for bucket in BUCKETS}
    for entry in entries:
        counts[BUCKET_OF[normalise_status(entry.get("status"))]] += 1
    return counts


def summarise(entries: list[dict], today: _dt.date | None = None) -> dict:
    """Aggregates written to ``data/meta.json`` and rendered in the KPI bar."""
    today = today or _dt.date.today()
    scored = [
        dict(entry, **score_entry(entry, today), activity=activity_info(entry, today))
        for entry in entries
    ]
    scores = [entry["score"] for entry in scored]
    statuses = {status: 0 for status in STATUS_ORDER}
    for entry in scored:
        statuses[entry["status"]] += 1
    active = {"d7": 0, "d30": 0, "d90": 0}
    for entry in scored:
        info = entry["activity"]
        if not info["known"]:
            continue
        days = info["days_ago"]
        if days <= 7:
            active["d7"] += 1
        if days <= 30:
            active["d30"] += 1
        if days <= 90:
            active["d90"] += 1
    return {
        "projects": len(scored),
        "games": len({str(entry.get("game", "")).strip().lower() for entry in scored}),
        "active": active,
        "statuses": statuses,
        "buckets": bucket_counts(scored),
        "score": {
            "average": round(sum(scores) / len(scores), 1) if scores else 0,
            "median": sorted(scores)[len(scores) // 2] if scores else 0,
            "max": max(scores) if scores else 0,
        },
    }

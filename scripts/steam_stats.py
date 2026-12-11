#!/usr/bin/env python3
"""Steam review counts and review-based sales estimates (shared, no network).

Steam never publishes how many copies a game sold, so the tracker shows an
**estimate derived from the public review count** - the "Boxleiter" method
(sales ~= reviews x multiplier). The multiplier depends on how old the game is
and whether it is free, because older and free-to-play titles collect far fewer
reviews per owner than a recent paid release.

This module holds the pure parts: game-name normalisation, choosing a Steam
search hit, and the estimate itself. ``fetch_steam_stats.py`` does the network
work; ``build_data.py`` calls :func:`estimate` so the formula lives in one
place and a change never needs a refetch.
"""

from __future__ import annotations

import re
import unicodedata

SCHEMA = 1

# Boxleiter-style multipliers: reviews x this = estimated copies.
# Rounded from the published ranges (30-60x for paid titles, 80-120x for F2P).
MULTIPLIER_RECENT = 32.0  # 2020 and later
MULTIPLIER_MODERN = 40.0  # 2014-2019
MULTIPLIER_CLASSIC = 55.0  # 2013 and earlier
MULTIPLIER_FREE = 90.0  # free-to-play: many players, few reviews
MULTIPLIER_CHEAP = 46.0  # under $10: impulse buys review less
RANGE_LOW = 0.6
RANGE_HIGH = 1.5

EDITION_WORDS = (
    "remastered",
    "remake",
    "definitive edition",
    "game of the year edition",
    "goty edition",
    "goty",
    "enhanced edition",
    "special edition",
    "ultimate edition",
    "complete edition",
    "deluxe edition",
    "director's cut",
    "directors cut",
    "anniversary edition",
    "legendary edition",
    "gold edition",
    "full clip edition",
    "emperor edition",
    "hd edition",
    "redux",
    "classic edition",
)

_ROMAN = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9"}


def normalise_name(value) -> str:
    """Lower-case, punctuation-free form used for matching, not for display."""
    raw = str(value or "")
    # Strip trademark signs before NFKC turns them into "TM" / "(R)".
    for mark in ("™", "®", "©", "℠"):
        raw = raw.replace(mark, " ")
    text = unicodedata.normalize("NFKC", raw)
    text = text.replace("&", " and ")
    text = re.sub(r"[’`´]", "'", text)
    text = re.sub(r"[^0-9A-Za-z가-힣']+", " ", text).lower()
    text = re.sub(r"\s+", " ", text).strip()
    words = []
    for word in text.split(" "):
        if word in _ROMAN:
            word = _ROMAN[word]
        if word == "i" and len(words) > 1:
            word = "1"
        words.append(word)
    return " ".join(words)


def base_name(value) -> str:
    """The name without edition suffixes, so "Skyrim SE" and "Skyrim" meet."""
    text = normalise_name(value)
    changed = True
    while changed:
        changed = False
        for word in EDITION_WORDS:
            suffix = " " + normalise_name(word)
            if text.endswith(suffix):
                text = text[: -len(suffix)].strip()
                changed = True
    return text


def is_skippable(game) -> bool:
    text = normalise_name(game)
    return not text or text in {"multiple", "various", "unknown", "n a"} or text.startswith("multiple ")


def pick_match(game, items) -> tuple[dict | None, str]:
    """Choose the search hit that is really this game.

    Returns ``(item, quality)`` with quality one of ``exact``, ``base``,
    ``fuzzy`` or ``none``. Conservative on purpose: a wrong AppID would show a
    different game's sales, which is worse than showing nothing.
    """
    candidates = [item for item in (items or []) if isinstance(item, dict) and item.get("id")]
    if not candidates:
        return None, "none"
    target = normalise_name(game)
    target_base = base_name(game)
    for item in candidates:
        if normalise_name(item.get("name")) == target:
            return item, "exact"
    for item in candidates:
        if base_name(item.get("name")) == target_base:
            return item, "base"
    try:
        from difflib import SequenceMatcher
    except ImportError:  # pragma: no cover - stdlib always present
        return None, "none"
    best = None
    best_score = 0.0
    for item in candidates[:3]:
        name = base_name(item.get("name"))
        score = SequenceMatcher(None, target_base, name).ratio()
        if score > best_score:
            best, best_score = item, score
    if best is not None and best_score >= 0.9:
        return best, "fuzzy"
    # "Bulletstorm" vs "Bulletstorm: Full Clip Edition": the base name is a
    # whole-word prefix and the rest is only an edition marker.
    if target_base:
        for item in candidates[:3]:
            name = base_name(item.get("name"))
            if name.startswith(target_base + " "):
                extra = name[len(target_base) :].split()
                if 0 < len(extra) <= 3:
                    return item, "prefix"
            if target_base.startswith(name + " ") and len(target_base.split()) - len(name.split()) <= 2:
                return item, "prefix"
    return None, "none"


def multiplier(reviews: int, year: int | None, price_usd: float | None, is_free: bool) -> float:
    if is_free:
        return MULTIPLIER_FREE
    # An unknown price (delisted app, region lock) is not the same as free.
    if price_usd is not None and 0 < price_usd < 10:
        return MULTIPLIER_CHEAP
    if year and year >= 2020:
        return MULTIPLIER_RECENT
    if year and year >= 2014:
        return MULTIPLIER_MODERN
    return MULTIPLIER_CLASSIC


def estimate(reviews, year=None, price_usd=None, is_free=False, owners=None) -> dict:
    """Review-based copies estimate plus a plausible range.

    ``owners`` is SteamSpy's coarse ownership bucket ``[low, high]`` when we have
    it; it is kept as a cross-check and never replaces the review formula.
    """
    try:
        count = int(reviews or 0)
    except (TypeError, ValueError):
        count = 0
    if count <= 0:
        return {"est": 0, "low": 0, "high": 0, "multiplier": 0.0, "basis": "reviews"}
    try:
        year_value = int(str(year)[:4]) if year else None
    except (TypeError, ValueError):
        year_value = None
    try:
        price_value = float(price_usd) if price_usd is not None else None
    except (TypeError, ValueError):
        price_value = None
    factor = multiplier(count, year_value, price_value, bool(is_free))
    mid = count * factor
    low = mid * RANGE_LOW
    high = mid * RANGE_HIGH
    if isinstance(owners, (list, tuple)) and len(owners) == 2 and owners[0] is not None and owners[1]:
        # SteamSpy's bucket is wide but real: keep the estimate inside it when
        # the formula drifts far outside.
        o_low, o_high = float(owners[0]), float(owners[1] or 0)
        if o_high > 0 and mid > o_high * 1.6:
            mid = o_high * 1.25
            low, high = o_low, o_high * 1.6
        elif o_high > 0 and mid < o_low * 0.5:
            mid = o_low * 0.75
            low, high = o_low * 0.5, o_high or o_low * 2
    return {
        "est": int(round(mid)),
        "low": int(round(low)),
        "high": int(round(high)),
        "multiplier": factor,
        "basis": "reviews",
    }


def round_estimate(value: int) -> int:
    """Keep estimates to two significant digits - they are guesses, not counts."""
    number = int(value or 0)
    if number < 100:
        return number
    step = 10 ** (len(str(number)) - 2)
    return int(round(number / step) * step)


def compact_stats(record: dict | None, year=None) -> dict | None:
    """The per-entry block baked into ``data/directory.json``."""
    if not isinstance(record, dict) or record.get("failed") or not record.get("appid"):
        return None
    reviews = int(record.get("reviews") or 0)
    owners = None
    if record.get("owners_low") is not None:
        owners = [record.get("owners_low"), record.get("owners_high")]
    est = estimate(reviews, year, record.get("price_usd"), bool(record.get("is_free")), owners)
    prices = {
        "price": record.get("price_usd"),
        "initial": record.get("price_initial_usd"),
    }
    return {
        "appid": int(record["appid"]),
        "name": record.get("matched_name") or record.get("game") or "",
        "reviews": reviews,
        "positive": int(record.get("positive") or 0),
        "positive_pct": record.get("positive_pct"),
        "is_free": bool(record.get("is_free")),
        "price_usd": prices["price"],
        "price_initial_usd": prices["initial"],
        "owners_low": record.get("owners_low"),
        "owners_high": record.get("owners_high"),
        "est": round_estimate(est["est"]),
        "est_low": round_estimate(est["low"]),
        "est_high": round_estimate(est["high"]),
        "multiplier": est["multiplier"],
        "review_source": record.get("review_source") or "",
        "checked": (record.get("checked_at") or "")[:10],
        "match": record.get("match") or "",
    }

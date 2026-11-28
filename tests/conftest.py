"""Shared fixtures for the Co-op Hub Web Tracker test-suite."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def make_entry(**overrides) -> dict:
    base = {
        "game": "Test Game",
        "year": "2004",
        "engine": "Unreal Engine 2",
        "project": "Test Co-op",
        "url": "https://github.com/example/test-coop",
        "other_urls": [],
        "kind": "mod",
        "status": "playable",
        "coop_scope": {
            "players_visible": "yes",
            "story": "yes",
            "enemies": "yes",
            "world_state": "partial",
            "items": "unknown",
        },
        "players": "2-4",
        "networking": "steam-relay",
        "open_source": "yes",
        "last_activity": "2026-11",
        "qa": "community-reports",
        "notes": "A long enough note about how the co-op mode works. " * 3,
        "sources": ["https://example.com/source"],
        "checked": "2026-11-20",
    }
    base.update(overrides)
    return base


@pytest.fixture
def sample_entries() -> list[dict]:
    return [
        make_entry(game="Alpha Playable", project="Alpha Co-op", status="playable"),
        make_entry(
            game="Beta Partial",
            project="Beta Co-op",
            status="partial",
            qa="none",
            last_activity="2019-06",
            open_source="no",
        ),
        make_entry(
            game="Gamma Alpha",
            project="Gamma Co-op",
            status="alpha",
            coop_scope={},
            players="unknown",
            networking="unknown",
            qa="none",
        ),
        make_entry(
            game="Delta Prototype",
            project="Delta Co-op",
            status="prototype",
            last_activity="unknown",
            open_source="unknown",
            qa="none",
        ),
        make_entry(game="Epsilon Abandoned", project="Epsilon Co-op", status="abandoned"),
        make_entry(game="Zeta None", project="Zeta Co-op", status="none"),
        make_entry(game="Eta Unknown", project="Eta Co-op", status="unknown"),
        make_entry(game="Theta Official", project="Official co-op", status="official", kind="official"),
    ]


@pytest.fixture
def source_file(tmp_path, sample_entries) -> Path:
    payload = {
        "schema": 1,
        "source_url": "https://raw.githubusercontent.com/cranebeaker/coop-anything/main/data/directory.yaml",
        "synced_at": "2026-11-26T22:00:00",
        "generated_at": "2026-11-26T22:25:28",
        "entries": sample_entries,
    }
    path = tmp_path / "directory.source.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path

"""Scout: repository extraction, GitHub client behaviour, change detection, run."""

from __future__ import annotations

import datetime as dt
import io
import json
import urllib.error

import pytest
import yaml

import build_data
import github_repos
import scout


class FakeResponse:
    def __init__(self, status: int, headers: dict | None, body: bytes):
        self._status = status
        self.headers = headers or {}
        self._body = body

    def read(self):
        return self._body

    def getcode(self):
        return self._status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_opener(routes):
    """routes: list of (predicate, response-or-exception) evaluated in order."""
    calls = []

    def opener(request, timeout=None):
        url = getattr(request, "full_url", str(request))
        calls.append(url)
        for predicate, response in routes:
            if predicate(url):
                if isinstance(response, Exception):
                    raise response
                return response
        raise AssertionError(f"unexpected URL {url}")

    opener.calls = calls
    return opener


def http_error(url: str, status: int, headers: dict | None = None) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, status, "error", headers or {}, io.BytesIO(b"{}"))


def api_ok(stars=10, pushed="2026-11-27T10:00:00Z", archived=False, full_name="example/repo"):
    body = json.dumps(
        {
            "full_name": full_name,
            "stargazers_count": stars,
            "forks_count": 1,
            "pushed_at": pushed,
            "archived": archived,
            "default_branch": "main",
        }
    ).encode()
    return FakeResponse(200, {"X-RateLimit-Remaining": "40", "X-RateLimit-Reset": "1000"}, body)


# --------------------------------------------------------------------------- repos


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://github.com/owner/repo", "owner/repo"),
        ("https://github.com/owner/repo/", "owner/repo"),
        ("https://github.com/owner/repo.git", "owner/repo"),
        ("https://github.com/owner/repo/tree/main/sub", "owner/repo"),
        ("http://www.github.com/Owner/Repo", "Owner/Repo"),
        ("https://github.com/features/copilot", ""),
        ("https://gitlab.com/owner/repo", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_repo_slug(url, expected):
    assert github_repos.repo_slug(url) == expected


def test_entry_repos_dedupes_and_primary_wins():
    entry = {
        "url": "https://github.com/a/one",
        "other_urls": ["https://github.com/A/One", "https://github.com/b/two"],
        "sources": ["https://moddb.com/x", "https://github.com/c/three"],
    }
    assert github_repos.entry_repos(entry) == ["a/one", "b/two", "c/three"]
    assert github_repos.primary_repo(entry) == "a/one"
    assert github_repos.primary_repo({"url": "", "other_urls": ["https://github.com/x/y"]}) == "x/y"


# ------------------------------------------------------------------------- source


def yaml_entries(count: int = 120) -> str:
    rows = [
        {
            "game": f"Game {index}",
            "year": "2020",
            "engine": "Unity",
            "project": f"Project {index}",
            "url": f"https://github.com/example/repo-{index}",
            "kind": "mod",
            "status": "playable" if index % 2 else "alpha",
            "coop_scope": {"story": "yes"},
            "players": "2",
            "networking": "steam-relay",
            "open_source": "yes",
            "last_activity": "2026-11",
            "qa": "community-reports",
            "notes": "note",
            "sources": [],
            "checked": "2026-11-20",
        }
        for index in range(count)
    ]
    return yaml.safe_dump({"entries": rows}, allow_unicode=True)


def test_parse_directory_yaml_shape():
    entries = scout.parse_directory_yaml(yaml_entries(3).encode())
    assert len(entries) == 3
    assert entries[0]["game"] == "Game 0"
    assert entries[0]["other_urls"] == []
    assert entries[0]["sources"] == []
    assert entries[0]["coop_scope"] == {"story": "yes"}


def test_parse_directory_yaml_rejects_garbage():
    with pytest.raises(scout.FetchError):
        scout.parse_directory_yaml(b"just a string, not a project list")


def test_parse_directory_yaml_drops_rows_without_a_game():
    raw = yaml.safe_dump({"entries": [{"project": "no game"}, {"game": "Kept", "project": "p"}]})
    entries = scout.parse_directory_yaml(raw.encode())
    assert [entry["game"] for entry in entries] == ["Kept"]


def test_sync_source_writes_snapshot_and_events(tmp_path):
    source_path = tmp_path / "directory.source.json"
    existing = {
        "entries": [
            {"game": "Game 0", "project": "Project 0", "url": "https://github.com/example/repo-0", "status": "alpha"},
            {"game": "Gone", "project": "Removed", "url": "", "status": "playable"},
        ]
    }
    source_path.write_text(json.dumps(existing), encoding="utf-8")
    opener = fake_opener([(lambda url: "directory.yaml" in url, FakeResponse(200, {}, yaml_entries().encode()))])

    entries, events, changed = scout.sync_source(source_path, opener=opener, at="2026-11-28T00:00:00")
    assert changed is True
    assert len(entries) == 120
    assert len(events) >= 100
    types = {event["type"] for event in events}
    assert "new-project" in types and "removed-project" in types
    assert json.loads(source_path.read_text())["entries"][0]["game"] == "Game 0"

    # An identical second sync is a no-op.
    opener_same = fake_opener([(lambda url: "directory.yaml" in url, FakeResponse(200, {}, yaml_entries().encode()))])
    _, events2, changed2 = scout.sync_source(source_path, opener=opener_same, at="2026-11-28T01:00:00")
    assert changed2 is False and events2 == []


def test_sync_source_refuses_truncated_download(tmp_path):
    source_path = tmp_path / "directory.source.json"
    opener = fake_opener([(lambda url: True, FakeResponse(200, {}, yaml_entries(3).encode()))])
    with pytest.raises(scout.FetchError):
        scout.sync_source(source_path, opener=opener)


def test_http_get_surfaces_errors():
    opener = fake_opener([(lambda url: True, http_error("https://x", 500))])
    with pytest.raises(scout.FetchError):
        scout.http_get("https://x", opener=opener)


# -------------------------------------------------------------------- github client


def test_client_reads_repo_facts():
    opener = fake_opener([(lambda url: "/repos/" in url, api_ok(stars=42, archived=True))])
    client = scout.GitHubClient(opener=opener)
    facts = client.repo("example/repo")
    assert facts == {
        "slug": "example/repo",
        "stars": 42,
        "forks": 1,
        "pushed_at": "2026-11-27T10:00:00Z",
        "archived": True,
        "default_branch": "main",
    }
    assert client.remaining == 40


def test_client_returns_none_for_404():
    opener = fake_opener([(lambda url: True, http_error("https://api.github.com/repos/x/y", 404))])
    assert scout.GitHubClient(opener=opener).repo("x/y") is None


def test_client_stops_when_quota_is_spent():
    body = FakeResponse(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "600"}, b"{}")
    opener = fake_opener([(lambda url: True, body)])
    client = scout.GitHubClient(opener=opener)
    with pytest.raises(scout.RateLimited) as error:
        client.repo("x/y")
    assert error.value.reset_epoch == 600


def test_client_retries_server_errors_then_succeeds():
    sleeps = []
    responses = [http_error("https://api.github.com/repos/x/y", 502), api_ok(stars=7)]

    def opener(request, timeout=None):
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    client = scout.GitHubClient(opener=opener, sleep=sleeps.append, max_retries=2)
    assert client.repo("x/y")["stars"] == 7
    assert sleeps  # backed off at least once


def test_client_reports_a_rejected_token():
    opener = fake_opener([(lambda url: True, http_error("https://api.github.com/repos/x/y", 401))])
    with pytest.raises(scout.RateLimited):
        scout.GitHubClient(token="bad", opener=opener).repo("x/y")


def test_budget_keeps_a_reserve():
    anonymous = scout.GitHubClient(opener=fake_opener([]))
    anonymous.remaining = 10
    assert anonymous.budget() == 10 - scout.RESERVE_UNAUTHENTICATED
    authenticated = scout.GitHubClient(token="t", opener=fake_opener([]))
    authenticated.remaining = 100
    assert authenticated.budget() == 100 - scout.RESERVE_AUTHENTICATED
    assert scout.GitHubClient(opener=fake_opener([])).budget() == 0


def test_prime_reads_the_free_rate_limit_endpoint():
    body = json.dumps({"resources": {"core": {"remaining": 57, "reset": 999}}}).encode()
    opener = fake_opener([(lambda url: url.endswith("/rate_limit"), FakeResponse(200, {}, body))])
    client = scout.GitHubClient(opener=opener)
    client.prime()
    assert client.remaining == 57 and client.budget() == 57 - scout.RESERVE_UNAUTHENTICATED


# ------------------------------------------------------------------- scheduling


def test_due_targets_uses_age_and_unknown_records():
    now = dt.datetime(2026, 11, 28, tzinfo=dt.timezone.utc)
    targets = [("a/one", {}), ("b/two", {}), ("c/three", {})]
    cache = {
        "repos": {
            "a/one": {"checked_at": "2026-11-27T22:00:00+00:00"},
            "b/two": {"checked_at": "2026-11-01T00:00:00+00:00"},
        }
    }
    due = [slug for slug, _ in scout.due_targets(targets, cache, 18, now)]
    assert due == ["b/two", "c/three"]


def test_repo_targets_prioritise_primary_then_score():
    entries = [
        {"game": "A", "project": "a", "url": "https://example.com/a", "other_urls": ["https://github.com/low/one"], "score": 10},
        {"game": "B", "project": "b", "url": "https://github.com/high/two", "score": 90},
        {"game": "C", "project": "c", "url": "https://github.com/mid/three", "score": 50},
    ]
    order = [slug for slug, _ in scout.repo_targets(entries)]
    assert order == ["high/two", "mid/three", "low/one"]


# ------------------------------------------------------------------------ diffs


def test_diff_repo_reports_stars_archive_and_push():
    previous = {"slug": "x/y", "stars": 10, "pushed_at": "2026-10-01T00:00:00Z", "archived": False}
    fresh = {"slug": "x/y", "stars": 15, "pushed_at": "2026-11-27T00:00:00Z", "archived": True}
    events = scout.diff_repo(previous, fresh, "x/y", {"game": "G", "project": "P"}, "2026-11-28T00:00:00")
    types = {event["type"] for event in events}
    assert types == {"stars", "archived", "push"}
    stars = next(event for event in events if event["type"] == "stars")
    assert stars["delta"] == 5 and stars["from"] == 10 and stars["to"] == 15


def test_diff_repo_handles_new_missing_and_returning_repositories():
    entry = {"game": "G", "project": "P"}
    tracked = scout.diff_repo(None, {"stars": 3, "pushed_at": "2026-01-01"}, "x/y", entry, "at")
    assert tracked[0]["type"] == "repo-tracked"
    gone = scout.diff_repo({"stars": 3}, None, "x/y", entry, "at")
    assert gone[0]["type"] == "repo-gone"
    back = scout.diff_repo({"missing": True, "stars": 3}, {"stars": 9}, "x/y", entry, "at")
    assert back[0]["type"] == "repo-back"


def test_diff_repo_is_quiet_when_nothing_changed():
    same = {"stars": 3, "pushed_at": "2026-01-01T00:00:00Z", "archived": False, "slug": "x/y"}
    assert scout.diff_repo(same, dict(same), "x/y", {"game": "G", "project": "P"}, "at") == []


def test_diff_directories_detects_new_status_and_removed(sample_entries):
    old = [dict(sample_entries[0]), {"game": "Old", "project": "Old", "url": "", "status": "partial"}]
    new = [dict(sample_entries[0], status="official")]
    events = scout.diff_directories(old, new, "2026-11-28T00:00:00")
    types = {event["type"] for event in events}
    assert "status" in types and "removed-project" in types
    status_event = next(event for event in events if event["type"] == "status")
    assert status_event["from"] == "playable" and status_event["to"] == "official"


def test_append_changelog_orders_and_caps(tmp_path):
    path = tmp_path / "changelog.json"
    path.write_text(json.dumps({"events": [{"at": "2026-01-01", "type": "old"}]}), encoding="utf-8")
    many = [{"at": f"2026-02-{index % 28 + 1:02d}", "type": "stars"} for index in range(scout.CHANGELOG_LIMIT + 25)]
    payload = scout.append_changelog(path, many, "2026-11-28T00:00:00")
    assert len(payload["events"]) == scout.CHANGELOG_LIMIT
    stamps = [event["at"] for event in payload["events"]]
    assert stamps == sorted(stamps, reverse=True)


# --------------------------------------------------------------------------- run


def test_run_scout_offline_rebuilds_without_network(tmp_path, sample_entries):
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": sample_entries, "synced_at": "2026-11-26T00:00:00"}))
    summary = scout.run_scout(offline=True, data_dir=tmp_path, log=lambda message: None, today=dt.date(2026, 11, 28))
    assert summary["projects"] == len(sample_entries)
    assert (tmp_path / "directory.json").exists()
    assert (tmp_path / "meta.json").exists()
    assert json.loads((tmp_path / "meta.json").read_text())["totals"]["projects"] == len(sample_entries)


def test_run_scout_dry_run_writes_nothing(tmp_path, sample_entries):
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": sample_entries, "synced_at": "2026-11-26T00:00:00"}))
    scout.run_scout(
        offline=True,
        dry_run=True,
        data_dir=tmp_path,
        log=lambda message: None,
        today=dt.date(2026, 11, 28),
    )
    assert not (tmp_path / "directory.json").exists()
    assert not (tmp_path / "github-cache.json").exists()


def test_run_scout_refreshes_repositories_and_records_changes(tmp_path):
    rows = 120
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": [], "synced_at": "2026-11-20T00:00:00"}), encoding="utf-8")

    def route(url):
        if "directory.yaml" in url:
            return FakeResponse(200, {}, yaml_entries(rows).encode())
        if url.endswith("/rate_limit"):
            body = json.dumps({"resources": {"core": {"remaining": 60, "reset": 5000}}}).encode()
            return FakeResponse(200, {"X-RateLimit-Remaining": "60"}, body)
        if "/repos/" in url:
            slug = url.split("/repos/", 1)[1]
            # First per-run response is 200 with stars; the client caches it.
            return api_ok(stars=index_for(slug), full_name=slug)
        raise AssertionError(url)

    calls = []

    def dispatch(request, timeout=None):
        url = getattr(request, "full_url", str(request))
        calls.append(url)
        return route(url)

    summary = scout.run_scout(
        limit=3,
        concurrency=1,
        opener=dispatch,
        data_dir=tmp_path,
        log=lambda message: None,
        today=dt.date(2026, 11, 28),
    )
    assert summary["source_changed"] is True
    assert summary["repos_checked"] == 3
    assert summary["events"] >= 3
    cache = json.loads((tmp_path / "github-cache.json").read_text())
    assert len(cache["repos"]) == 3
    meta = json.loads((tmp_path / "meta.json").read_text())
    assert meta["totals"]["projects"] == rows
    assert meta["totals"]["github_repos"] == 3
    changelog = json.loads((tmp_path / "changelog.json").read_text())
    assert changelog["events"]


def index_for(slug: str) -> int:
    try:
        return int(slug.rsplit("-", 1)[1])
    except (IndexError, ValueError):
        return 1


def test_run_scout_stops_cleanly_when_rate_limited(tmp_path):
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": [], "synced_at": "2026-11-20T00:00:00"}), encoding="utf-8")

    def dispatch(request, timeout=None):
        url = getattr(request, "full_url", str(request))
        if "directory.yaml" in url:
            return FakeResponse(200, {}, yaml_entries(120).encode())
        if url.endswith("/rate_limit"):
            body = json.dumps({"resources": {"core": {"remaining": 30, "reset": 5000}}}).encode()
            return FakeResponse(200, {}, body)
        return FakeResponse(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "5000"}, b"{}")

    summary = scout.run_scout(
        limit=5,
        concurrency=1,
        opener=dispatch,
        data_dir=tmp_path,
        log=lambda message: None,
        today=dt.date(2026, 11, 28),
    )
    assert summary["stopped"] == "rate-limit"
    assert summary["repos_checked"] == 0
    assert (tmp_path / "meta.json").exists()


def test_parse_directory_yaml_keeps_unquoted_dates_as_strings():
    # Upstream writes some `checked: 2026-10-16` unquoted, which YAML reads as a date.
    raw = yaml.safe_dump(
        {
            "entries": [
                {"game": "Date row", "project": "p", "checked": dt.date(2026, 10, 16)},
                {"game": "Nested row", "project": "q", "coop_scope": {"story": dt.date(2026, 10, 18)}},
            ]
        }
    )
    entries = scout.parse_directory_yaml(raw.encode())
    assert entries[0]["checked"] == "2026-10-16"
    assert isinstance(entries[0]["checked"], str)
    assert entries[1]["coop_scope"]["story"] == "2026-10-18"


def test_sync_source_writes_a_snapshot_with_unquoted_dates(tmp_path):
    source_path = tmp_path / "directory.source.json"
    rows = []
    for index in range(120):
        rows.append(
            {
                "game": f"Game {index}",
                "project": f"Project {index}",
                "url": f"https://github.com/example/repo-{index}",
                "status": "playable",
                "checked": dt.date(2026, 10, 16),
            }
        )
    body = yaml.safe_dump({"entries": rows}, allow_unicode=True).encode()
    opener = fake_opener([(lambda url: "directory.yaml" in url, FakeResponse(200, {}, body))])

    entries, _events, changed = scout.sync_source(source_path, opener=opener, at="2026-12-10T03:00:00")
    assert changed is True
    assert entries[0]["checked"] == "2026-10-16"
    assert json.loads(source_path.read_text())["entries"][0]["checked"] == "2026-10-16"


def test_repo_targets_keeps_secondary_slugs_without_duplicating_primary():
    entries = [
        {
            "game": "Multi",
            "project": "Mod",
            "url": "https://github.com/owner/primary-repo",
            "other_urls": ["https://github.com/owner/secondary-repo"],
            "sources": ["https://github.com/owner/source-repo"],
            "score": 80,
        }
    ]
    slugs = [slug for slug, _ in scout.repo_targets(entries)]
    assert slugs == ["owner/primary-repo", "owner/secondary-repo", "owner/source-repo"]
    assert len(slugs) == len(set(s.lower() for s in slugs))


def test_same_content_detects_non_status_field_updates():
    base = [
        {
            "game": "G",
            "project": "P",
            "url": "https://github.com/a/b",
            "status": "playable",
            "notes": "original note",
            "coop_scope": {"story": "partial"},
            "last_activity": "2026-10",
            "other_urls": [],
            "sources": [],
        }
    ]
    old = {"entries": base}
    assert scout._same_content(old, [dict(base[0])]) is True
    updated = [dict(base[0], notes="updated note")]
    assert scout._same_content(old, updated) is False
    updated_scope = [dict(base[0], coop_scope={"story": "yes"})]
    assert scout._same_content(old, updated_scope) is False


def test_append_changelog_sorts_mixed_timezones_chronologically(tmp_path):
    path = tmp_path / "changelog.json"
    # 10:00+09:00 is 01:00Z (earlier than 08:00+00:00)
    events = [
        {"at": "2026-12-10T10:00:00+09:00", "type": "stars", "game": "Earlier"},
        {"at": "2026-12-10T08:00:00+00:00", "type": "stars", "game": "Later"},
    ]
    payload = scout.append_changelog(path, events, "2026-12-10T08:30:00+00:00")
    assert [e["game"] for e in payload["events"]] == ["Later", "Earlier"]
    assert scout.now_iso().endswith("+00:00")


def test_run_scout_cancels_remaining_futures_on_rate_limit(tmp_path):
    source = tmp_path / "directory.source.json"
    source.write_text(json.dumps({"entries": [], "synced_at": "2026-11-20T00:00:00"}), encoding="utf-8")
    repo_calls = []

    def dispatch(request, timeout=None):
        url = getattr(request, "full_url", str(request))
        if "directory.yaml" in url:
            return FakeResponse(200, {}, yaml_entries(120).encode())
        if url.endswith("/rate_limit"):
            body = json.dumps({"resources": {"core": {"remaining": 30, "reset": 5000}}}).encode()
            return FakeResponse(200, {}, body)
        repo_calls.append(url)
        return FakeResponse(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "5000"}, b"{}")

    summary = scout.run_scout(
        limit=20,
        concurrency=1,
        opener=dispatch,
        data_dir=tmp_path,
        log=lambda message: None,
        today=dt.date(2026, 11, 28),
    )
    assert summary["stopped"] == "rate-limit"
    assert len(repo_calls) == 1

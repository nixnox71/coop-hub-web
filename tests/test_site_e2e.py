"""Headless-browser acceptance tests for the static site.

Serves ``coop-hub-web/`` on a free local port and drives it with Playwright in
desktop (1440x900) and mobile (390x844) viewports. Every test also asserts the
page produced no JavaScript errors, no failed requests and no horizontal
overflow, and the preview screenshot tests write into pytest's ``tmp_path``.

Run:  python -m pytest tests/test_site_e2e.py -q
Skips itself when Playwright or its Chromium build is unavailable.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import pathlib
import socketserver
import threading

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent

_pw_dir = WORKSPACE / ".pw-browsers"
if _pw_dir.exists():
    os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(_pw_dir))
_libdirs = [
    path
    for path in (
        WORKSPACE / ".libs" / "usr" / "lib" / "x86_64-linux-gnu",
        WORKSPACE / ".libs" / "usr" / "lib",
    )
    if path.exists()
]
if _libdirs:
    _ld = os.environ.get("LD_LIBRARY_PATH", "")
    os.environ["LD_LIBRARY_PATH"] = ":".join([str(path) for path in _libdirs] + ([_ld] if _ld else []))

sync_api = pytest.importorskip("playwright.sync_api")
sync_playwright = sync_api.sync_playwright


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep pytest output readable
        pass


@pytest.fixture(scope="session")
def site_url():
    handler = functools.partial(QuietHandler, directory=str(ROOT))
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}/"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        try:
            instance = playwright.chromium.launch()
        except Exception as error:  # pragma: no cover - environment dependent
            pytest.skip(f"Chromium is not available: {error}")
        yield instance
        instance.close()


class PageSession:
    """A page plus the diagnostics every layout test needs."""

    def __init__(self, browser, url, viewport, mobile=False):
        self.console_errors: list[str] = []
        self.page_errors: list[str] = []
        self.failed_requests: list[str] = []
        context = browser.new_context(
            viewport=viewport,
            device_scale_factor=2 if mobile else 1,
            is_mobile=mobile,
            has_touch=mobile,
            locale="ko-KR",
        )
        self.page = context.new_page()
        self.page.on(
            "console",
            lambda message: self.console_errors.append(message.text) if message.type == "error" else None,
        )
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
        self.page.on("requestfailed", lambda request: self.failed_requests.append(request.url))
        self.page.goto(url, wait_until="networkidle")
        self.page.wait_for_selector(".card", timeout=15000)
        self.page.wait_for_timeout(400)

    def overflow(self) -> int:
        return self.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")

    def assert_clean(self):
        assert not self.page_errors, f"page errors: {self.page_errors}"
        assert not self.console_errors, f"console errors: {self.console_errors}"
        assert not self.failed_requests, f"failed requests: {self.failed_requests}"
        assert self.overflow() <= 1, f"horizontal overflow: {self.overflow()}px"

    def close(self):
        self.page.context.close()


@pytest.fixture
def desktop(browser, site_url):
    session = PageSession(browser, site_url, {"width": 1440, "height": 900})
    yield session
    session.close()


@pytest.fixture
def mobile(browser, site_url):
    session = PageSession(browser, site_url, {"width": 390, "height": 844}, mobile=True)
    yield session
    session.close()


# --------------------------------------------------------------------- desktop


def test_desktop_initial_render(desktop):
    page = desktop.page
    assert page.locator(".card").count() > 0
    assert page.locator(".card").count() <= 48
    for node_id in ("kpi-projects", "kpi-playable", "kpi-active7", "kpi-active30"):
        value = page.inner_text(f"#{node_id}").strip()
        digits = value.replace(",", "")
        assert digits.isdigit() and int(digits) > 0, (node_id, value)
    assert "프로젝트" in page.inner_text("#result-count")
    assert page.get_attribute("html", "lang") == "ko"
    desktop.assert_clean()


def test_desktop_preview_screenshot(browser, site_url, tmp_path):
    # The interaction tests use 1440x900; the preview is captured a little taller
    # so one screenshot shows the hero, the KPI bar and the first row of cards.
    session = PageSession(browser, site_url, {"width": 1440, "height": 1600})
    try:
        target = tmp_path / "coophub-web-preview-desktop.png"
        session.page.screenshot(path=str(target))
        session.assert_clean()
        assert target.exists() and target.stat().st_size > 60_000
    finally:
        session.close()


def test_desktop_v11_preview_screenshot(browser, site_url, tmp_path):
    """v1.1 preview: the tracker scrolled into view with Steam badges visible."""
    session = PageSession(browser, site_url, {"width": 1440, "height": 1300})
    try:
        page = session.page
        page.select_option("#sort", "sales")
        page.wait_for_timeout(400)
        page.locator("#results").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        target = tmp_path / "coophub-web-v11-desktop.png"
        page.screenshot(path=str(target))
        session.assert_clean()
        assert target.exists() and target.stat().st_size > 50_000
    finally:
        session.close()


def test_desktop_search_and_filters(desktop):
    page = desktop.page
    total = page.locator(".card").count()

    page.fill("#search", "halo")
    page.wait_for_timeout(350)
    matched = page.locator(".card").count()
    assert 0 < matched < total
    assert f"{matched:,}" in page.inner_text("#result-count")

    page.fill("#search", "zzzz-no-such-game")
    page.wait_for_timeout(350)
    assert page.is_visible("#empty")
    page.click("#empty-reset")
    page.wait_for_timeout(350)
    assert not page.is_visible("#empty")
    assert page.locator(".card").count() == total

    page.click(".chip[data-bucket='beta']")
    page.wait_for_timeout(300)
    assert page.get_attribute(".chip[data-bucket='beta']", "aria-pressed") == "true"
    badges = page.locator(".card .badge.tone-beta")
    assert badges.count() == page.locator(".card").count()
    meta = json.loads((ROOT / "data" / "meta.json").read_text(encoding="utf-8"))
    assert f"{meta['buckets']['beta']:,}" in page.inner_text("#result-count")

    page.click(".chip[data-bucket='all']")
    page.wait_for_timeout(300)

    page.select_option("#filter-os", "yes")
    page.wait_for_timeout(300)
    cards = page.locator(".card").count()
    assert cards > 0
    assert page.locator(".card .badge", has_text="오픈소스").count() == cards

    page.select_option("#filter-os", "all")
    page.wait_for_timeout(200)

    options = page.locator("#filter-engine option")
    assert options.count() > 3
    engine_value = options.nth(1).get_attribute("value")
    page.select_option("#filter-engine", engine_value)
    page.wait_for_timeout(300)
    assert page.locator(".card").count() > 0

    page.select_option("#filter-engine", "all")
    page.wait_for_timeout(200)
    page.select_option("#sort", "name")
    page.wait_for_timeout(300)
    names = page.locator(".card .card-game").all_inner_texts()
    assert names[:10] == sorted(names[:10], key=str.casefold)
    page.select_option("#sort", "score")
    desktop.assert_clean()


def test_desktop_load_more(desktop):
    page = desktop.page
    first = page.locator(".card").count()
    assert first == 48
    remaining = page.inner_text("#load-more")
    assert "남" in remaining
    page.click("#load-more")
    page.wait_for_timeout(300)
    assert page.locator(".card").count() > first


def test_desktop_detail_modal(desktop):
    page = desktop.page
    card = page.locator(".card").first
    game = card.locator(".card-game").inner_text()
    card.click()
    page.wait_for_selector("#detail-modal[open]")
    assert page.evaluate("document.getElementById('detail-modal').open") is True
    assert page.get_attribute("#detail-modal", "aria-labelledby") == "detail-title"
    assert game in page.inner_text("#detail-title")
    assert page.locator("#detail-modal .modal-card").count() == 1
    assert page.locator(".scope-grid .scope-item").count() == 5
    assert page.locator(".quality-row").count() == 5
    assert page.locator(".install-box").count() == 1
    assert page.locator(".link-list a").count() >= 1

    page.click("#detail-modal [data-close-dialog]")
    page.wait_for_timeout(250)
    assert not page.evaluate("document.getElementById('detail-modal').open")

    page.locator(".card").nth(1).click()
    page.wait_for_selector("#detail-modal[open]")
    page.keyboard.press("Escape")
    page.wait_for_timeout(250)
    assert not page.evaluate("document.getElementById('detail-modal').open")

    # Backdrop click also closes.
    page.locator(".card").nth(2).click()
    page.wait_for_selector("#detail-modal[open]")
    page.mouse.click(6, 450)
    page.wait_for_timeout(250)
    assert not page.evaluate("document.getElementById('detail-modal').open")
    desktop.assert_clean()


def test_desktop_pc_cta_modal(desktop):
    page = desktop.page
    page.click(".hero-actions [data-open-pc]")
    page.wait_for_selector("#pc-modal[open]")
    assert page.locator("#pc-modal .pc-features li").count() == 3
    assert "Co-op Hub" in page.inner_text("#pc-modal")
    page.keyboard.press("Escape")
    page.wait_for_timeout(200)
    assert not page.evaluate("document.getElementById('pc-modal').open")

    page.click(".pc-strip-action [data-open-pc]")
    page.wait_for_selector("#pc-modal[open]")
    page.click("#pc-modal [data-close-dialog]")
    page.wait_for_timeout(200)
    assert not page.evaluate("document.getElementById('pc-modal').open")
    desktop.assert_clean()


def test_desktop_language_toggle(desktop):
    page = desktop.page
    korean_total = page.inner_text("#result-count")
    page.click("#lang-toggle")
    page.wait_for_timeout(400)
    assert page.get_attribute("html", "lang") == "en"
    assert "projects" in page.inner_text("#result-count").lower()
    assert page.inner_text("#bucket-chips .chip[data-bucket='playable']") == "Playable"
    assert page.inner_text("#lang-toggle") == "한국어"
    english_total = page.inner_text("#result-count")
    assert "projects" in english_total.lower()
    assert korean_total != english_total

    page.click("#lang-toggle")
    page.wait_for_timeout(400)
    assert page.get_attribute("html", "lang") == "ko"
    assert "프로젝트" in page.inner_text("#result-count")

    # The choice survives a reload.
    page.click("#lang-toggle")
    page.wait_for_timeout(300)
    page.reload(wait_until="networkidle")
    page.wait_for_selector(".card")
    assert page.get_attribute("html", "lang") == "en"
    page.click("#lang-toggle")
    page.wait_for_timeout(300)
    assert page.get_attribute("html", "lang") == "ko"
    desktop.assert_clean()


def test_desktop_sections_and_method(desktop):
    page = desktop.page
    assert page.locator("#band-rows tr").count() == 8
    assert page.locator("#feed-list .feed-item").count() >= 4
    assert page.locator(".safety-list li").count() == 4
    assert page.locator(".kpi-card").count() == 5
    # In-page anchors actually reach their sections. Poll with page.evaluate:
    # wait_for_function() falls back to an in-page eval that the site's own
    # Content-Security-Policy (script-src 'self') blocks.
    page.click(".nav a[href='#method']")
    for _ in range(80):
        if page.evaluate("document.getElementById('method').getBoundingClientRect().top") < 420:
            break
        page.wait_for_timeout(150)
    box = page.locator("#method").bounding_box()
    assert box, "method section has no layout box"
    # The section top sits just under the sticky header after the jump.
    assert -60 <= box["y"] <= 460, box["y"]
    desktop.assert_clean()


def test_desktop_jump_to_playable(desktop):
    page = desktop.page
    page.click("[data-jump-playable]")
    page.wait_for_timeout(600)
    assert page.get_attribute(".chip[data-bucket='playable']", "aria-pressed") == "true"
    assert page.locator(".card .badge.tone-playable").count() == page.locator(".card").count()
    desktop.assert_clean()


# ---------------------------------------------------------------------- mobile


def test_mobile_layout(browser, site_url):
    session = PageSession(browser, site_url, {"width": 390, "height": 844}, mobile=True)
    try:
        page = session.page
        assert page.locator(".card").count() > 0
        session.assert_clean()
        wide = page.evaluate(
            """() => Array.from(document.querySelectorAll('body *'))
              .filter(el => {
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.right > window.innerWidth + 1 &&
                  !el.closest('.chips') && !el.closest('.hero-bg') &&
                  getComputedStyle(el).position !== 'fixed';
              }).map(el => el.className || el.tagName).slice(0, 6)"""
        )
        assert wide == [], f"elements past the viewport: {wide}"
    finally:
        session.close()


def test_mobile_preview_screenshot(browser, site_url, tmp_path):
    session = PageSession(browser, site_url, {"width": 390, "height": 1200}, mobile=True)
    try:
        target = tmp_path / "coophub-web-preview-mobile.png"
        session.page.screenshot(path=str(target))
        session.assert_clean()
        assert target.exists() and target.stat().st_size > 40_000
    finally:
        session.close()


def test_mobile_v11_preview_screenshot(browser, site_url, tmp_path):
    session = PageSession(browser, site_url, {"width": 390, "height": 1000}, mobile=True)
    try:
        page = session.page
        page.locator("#results").scroll_into_view_if_needed()
        page.wait_for_timeout(300)
        target = tmp_path / "coophub-web-v11-mobile.png"
        page.screenshot(path=str(target))
        session.assert_clean()
        assert target.exists() and target.stat().st_size > 30_000
    finally:
        session.close()


def test_mobile_interactions(mobile):
    page = mobile.page
    page.locator(".card").first.click()
    page.wait_for_selector("#detail-modal[open]")
    assert mobile.overflow() <= 1
    assert page.locator("#detail-modal .modal-card").count() == 1
    assert page.locator(".scope-grid .scope-item").count() == 5
    page.click("#detail-modal [data-close-dialog]")
    page.wait_for_timeout(250)
    assert not page.evaluate("document.getElementById('detail-modal').open")

    page.fill("#search", "halo")
    page.wait_for_timeout(350)
    assert page.locator(".card").count() >= 1
    page.click("#search-clear")
    page.wait_for_timeout(300)
    assert page.locator(".card").count() > 1

    page.click(".chip[data-bucket='early']")
    page.wait_for_timeout(300)
    assert page.locator(".card").count() > 0

    page.click("#lang-toggle")
    page.wait_for_timeout(400)
    assert page.get_attribute("html", "lang") == "en"
    page.click("#lang-toggle")
    page.wait_for_timeout(300)
    mobile.assert_clean()


# ----------------------------------------------------------------- sanity data


def _numbers(page, attr):
    return page.eval_on_selector_all(
        ".card .card-steam", "(els, attr) => els.map(el => Number(el.dataset[attr] || 0))", attr
    )


def test_desktop_steam_badges_present(desktop):
    page = desktop.page
    assert page.locator(".card-steam").count() > 0
    pills = page.locator(".card-steam .steam-pill")
    assert pills.count() > 0
    assert page.locator(".card-steam .steam-pill .steam-ico svg").count() > 0
    # The estimate is labelled as an estimate, in one line, above the list.
    note = page.inner_text("#estimate-note")
    assert "리뷰" in note and "추정" in note


@pytest.mark.parametrize("mode,attr", [("sales", "est"), ("reviews", "reviews")])
def test_desktop_sort_by_steam_numbers(desktop, mode, attr):
    page = desktop.page
    page.select_option("#sort", mode)
    page.wait_for_timeout(400)
    values = [value for value in _numbers(page, attr) if value > 0]
    assert len(values) >= 10, values

    # Each game appears once before any game's second project, and those first
    # appearances are in strict descending order.
    games = page.locator(".card .card-game").all_inner_texts()
    values_all = _numbers(page, attr)
    first_seen = {}
    for index, game in enumerate(games):
        first_seen.setdefault(game, values_all[index])
    assert len(first_seen) >= min(len(games) - 2, 20), (len(first_seen), len(games))
    order = [value for value in first_seen.values() if value > 0]
    assert order == sorted(order, reverse=True), order[:12]

    # A game without Steam data never jumps above one that has it.
    with_data = _numbers(page, attr)
    first_zero = next((i for i, value in enumerate(with_data) if value == 0), None)
    if first_zero is not None:
        assert all(value == 0 for value in with_data[first_zero:])
    page.select_option("#sort", "score")
    desktop.assert_clean()


def test_desktop_untapped_preset(desktop):
    page = desktop.page
    page.click("#preset-untapped")
    page.wait_for_timeout(400)
    assert page.get_attribute("#preset-untapped", "aria-pressed") == "true"
    assert page.input_value("#sort") == "sales"
    assert page.get_attribute(".chip[data-bucket='stalled']", "aria-pressed") == "true"
    cards = page.locator(".card")
    assert cards.count() > 0
    assert page.locator(".card .card-badges .badge:first-child.tone-stalled").count() == cards.count()
    values = [value for value in _numbers(page, "est") if value > 0]
    assert values and values[0] == max(values)
    assert page.inner_text("#result-count").count("개") >= 1

    # The shortcut yields to a normal sort choice and clears with the filters.
    page.select_option("#sort", "name")
    page.wait_for_timeout(300)
    assert page.get_attribute("#preset-untapped", "aria-pressed") == "false"
    page.click("#preset-untapped")
    page.wait_for_timeout(300)
    page.click("#reset-filters")
    page.wait_for_timeout(300)
    assert page.get_attribute("#preset-untapped", "aria-pressed") == "false"
    assert page.input_value("#sort") == "score"
    desktop.assert_clean()


def test_desktop_detail_shows_steam_estimate(desktop):
    page = desktop.page
    page.select_option("#sort", "sales")
    page.wait_for_timeout(400)
    page.locator(".card").first.click()
    page.wait_for_selector("#detail-modal[open]")
    section = page.locator("#detail-modal .steam-section")
    assert section.count() == 1
    text = section.inner_text()
    assert "추정 판매량" in text and "리뷰" in text
    assert "store.steampowered.com/app/" in section.locator("a").first.get_attribute("href")
    page.keyboard.press("Escape")
    page.wait_for_timeout(250)
    desktop.assert_clean()


def test_desktop_steam_labels_switch_language(desktop):
    page = desktop.page
    page.click("#lang-toggle")
    page.wait_for_timeout(500)
    assert "Estimated sales" in page.inner_text("#estimate-note")
    options = page.locator("#sort option").all_inner_texts()
    assert "Most est. sales" in options and "Most reviewed" in options
    assert "Big & empty" in page.inner_text("#preset-untapped")
    page.select_option("#sort", "sales")
    page.wait_for_timeout(400)
    page.locator(".card").first.click()
    page.wait_for_selector("#detail-modal[open]")
    assert "steam sales & reviews" in page.inner_text("#detail-modal .steam-section").lower()
    page.keyboard.press("Escape")
    page.click("#lang-toggle")
    page.wait_for_timeout(400)
    desktop.assert_clean()


def test_mobile_steam_pills_fit(mobile):
    page = mobile.page
    assert page.locator(".card-steam").count() > 0
    assert mobile.overflow() <= 1
    page.select_option("#sort", "sales")
    page.wait_for_timeout(400)
    widths = page.eval_on_selector_all(
        ".card .card-steam .steam-pill",
        "els => els.map(el => el.getBoundingClientRect().right)",
    )
    assert all(width <= page.evaluate("window.innerWidth") + 1 for width in widths)
    mobile.assert_clean()


def test_data_files_are_consistent():
    data = ROOT / "data"
    directory = json.loads((data / "directory.json").read_text(encoding="utf-8"))
    meta = json.loads((data / "meta.json").read_text(encoding="utf-8"))
    assert len(directory["entries"]) == meta["totals"]["projects"]
    assert len(directory["entries"]) >= 500
    assert all(0 <= entry["score"] <= 100 for entry in directory["entries"])
    assert all(entry["bucket"] in ("playable", "beta", "early", "stalled") for entry in directory["entries"])
    assert directory["entries"][0]["score"] >= directory["entries"][-1]["score"]
    assert meta["totals"]["active_7d"] <= meta["totals"]["active_30d"] <= meta["totals"]["active_90d"]

/* Co-op Hub Web Tracker - UI logic.
   Loads the pre-built JSON, renders the catalog, and keeps language, filters,
   pagination and both modals in sync. No framework, no build step, no network
   calls beyond the three data files next to this page. */
(function () {
  "use strict";

  const i18n = window.CoopI18n;
  const Score = window.CoopScore;
  const t = i18n.t;

  const PAGE_SIZE = 48;
  const ENGINE_LIMIT = 28;

  /* SaveTime cross-promotion. Leave the URL empty until the Steam page or a
     landing page exists; the link is then hidden and the note stands alone,
     so nothing has to change in the markup when the AppID is confirmed. */
  const PROMO = {
    savetimeUrl: ""
  };

  const state = {
    entries: [],
    meta: null,
    changelog: null,
    query: "",
    bucket: "all",
    engine: "all",
    openSource: "all",
    sort: "score",
    page: 1,
    preset: "",
    filtered: [],
    currentId: "",
    lastFocus: null,
    loaded: false
  };

  const dom = {};
  const countTimers = new WeakMap();

  /* ------------------------------------------------------------- utilities */

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeHref(url) {
    const text = String(url || "").trim();
    return /^https?:\/\//i.test(text) ? text : "";
  }

  function clampScore(value) {
    const num = Number(value);
    if (!Number.isFinite(num)) return 0;
    return Math.max(0, Math.min(100, Math.round(num)));
  }

  function safeSteamAppId(value) {
    const num = Number(value);
    return Number.isInteger(num) && num > 0 ? num : 0;
  }

  const ICON_PACKAGE =
    '<svg viewBox="0 0 24 24" role="presentation"><path d="M3.5 7.5 12 3l8.5 4.5v9L12 21l-8.5-4.5v-9Z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/><path d="M3.5 7.5 12 12l8.5-4.5M12 12v9" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>';
  const ICON_REVIEWS =
    '<svg viewBox="0 0 24 24" role="presentation"><path d="M4 5.5h16v10.5H9.5L5 19.5V16H4V5.5Z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>';

  function fmtNumber(value) {
    return Number(value || 0).toLocaleString(i18n.getLang() === "ko" ? "ko-KR" : "en-US");
  }

  function fmtTimeAgo(iso) {
    if (!iso) return "";
    const then = new Date(iso);
    if (Number.isNaN(then.getTime())) return "";
    const minutes = Math.max(0, Math.round((Date.now() - then.getTime()) / 60000));
    if (minutes < 2) return t("time.now");
    if (minutes < 60) return t("time.minutes", { n: minutes });
    const hours = Math.round(minutes / 60);
    if (hours < 36) return t("time.hours", { n: hours });
    const days = Math.round(hours / 24);
    if (days < 60) return t("time.days", { n: days });
    return Score.formatDate(iso.slice(0, 10));
  }

  function debounce(fn, wait) {
    let timer = 0;
    return function () {
      const args = arguments;
      window.clearTimeout(timer);
      timer = window.setTimeout(function () {
        fn.apply(null, args);
      }, wait);
    };
  }

  /* -------------------------------------------------------------- fetching */

  async function loadData() {
    const base = "data/";
    const responses = await Promise.all([
      fetch(base + "directory.json", { cache: "no-cache" }),
      fetch(base + "meta.json", { cache: "no-cache" }),
      fetch(base + "changelog.json", { cache: "no-cache" }).catch(function () {
        return null;
      })
    ]);
    if (!responses[0] || !responses[0].ok) throw new Error("directory.json " + (responses[0] && responses[0].status));
    if (!responses[1] || !responses[1].ok) throw new Error("meta.json " + (responses[1] && responses[1].status));
    const directory = await responses[0].json();
    const meta = await responses[1].json();
    let changelog = { events: [] };
    if (responses[2] && responses[2].ok) {
      try {
        changelog = await responses[2].json();
      } catch (error) {
        changelog = { events: [] };
      }
    }
    state.entries = (directory.entries || []).map(function (entry, index) {
      entry.__index = index;
      return entry;
    });
    state.meta = meta;
    state.changelog = changelog;
    state.loaded = true;
  }

  /* ---------------------------------------------------------------- render */

  function renderAll(options) {
    const animateKpi = !(options && options.animateKpi === false);
    renderKpis({ animate: animateKpi });
    renderEngineOptions();
    renderBands();
    renderFeed();
    applyFilters({ resetPage: true });
  }

  function renderKpis(options) {
    const meta = state.meta;
    if (!meta) return;
    const animate = !(options && options.animate === false);
    const totals = meta.totals || {};
    setCount(dom.kpiProjects, totals.projects, { animate: animate });
    if (dom.kpiGames) dom.kpiGames.textContent = t("kpi.projects.sub", { games: fmtNumber(totals.games) });
    setCount(dom.kpiPlayable, totals.playable, { animate: animate });
    setCount(dom.kpiActive7, totals.active_7d, { animate: animate });
    setCount(dom.kpiActive30, totals.active_30d, { animate: animate });
    const pct = totals.projects ? Math.round((totals.active_30d / totals.projects) * 100) : 0;
    if (dom.kpiActive30Sub) dom.kpiActive30Sub.textContent = t("kpi.active30.sub", { pct: pct });
    if (dom.kpiUpdated) {
      dom.kpiUpdated.textContent = Score.formatDate((meta.generated_at || "").slice(0, 10));
      dom.kpiUpdated.title = meta.generated_at || "";
    }
    if (dom.kpiSource) {
      const synced = (meta.source && (meta.source.synced_at || "")).slice(0, 10);
      dom.kpiSource.textContent = synced ? "coop-anything · " + Score.formatDate(synced) : (meta.source && meta.source.name) || "";
    }
    if (dom.sortNote) {
      const repos = totals.github_repos || 0;
      dom.sortNote.textContent = repos
        ? t("result.coverage", { repos: fmtNumber(repos), stars: fmtNumber(totals.stars || 0) })
        : "";
    }
  }

  function setCount(node, value, options) {
    if (!node) return;
    const prev = countTimers.get(node);
    if (prev) {
      window.cancelAnimationFrame(prev);
      countTimers.delete(node);
    }
    const target = Number(value || 0);
    const animate = !(options && options.animate === false);
    const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!animate || reduce || target === 0) {
      node.textContent = fmtNumber(target);
      return;
    }
    const started = performance.now();
    const duration = 700;
    const from = 0;
    function step(now) {
      const progress = Math.min(1, (now - started) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      node.textContent = fmtNumber(Math.round(from + (target - from) * eased));
      if (progress < 1) {
        countTimers.set(node, window.requestAnimationFrame(step));
      } else {
        countTimers.delete(node);
      }
    }
    countTimers.set(node, window.requestAnimationFrame(step));
  }

  function renderEngineOptions() {
    if (!dom.engine) return;
    const counts = new Map();
    state.entries.forEach(function (entry) {
      counts.set(entry.engine, (counts.get(entry.engine) || 0) + 1);
    });
    const engines = Array.from(counts.entries()).sort(function (a, b) {
      return b[1] - a[1] || a[0].localeCompare(b[0]);
    });
    const top = engines.slice(0, ENGINE_LIMIT).map(function (row) {
      return row[0];
    });
    const keep = state.engine;
    dom.engine.innerHTML = "";
    const allOption = document.createElement("option");
    allOption.value = "all";
    allOption.textContent = t("toolbar.engine.all");
    dom.engine.appendChild(allOption);
    top.forEach(function (engine) {
      const option = document.createElement("option");
      option.value = engine;
      option.textContent = engine === "unknown" ? t("card.unknown") : engine;
      dom.engine.appendChild(option);
    });
    if (engines.length > top.length) {
      const other = document.createElement("option");
      other.value = "other";
      other.textContent = t("toolbar.engine.other");
      dom.engine.appendChild(other);
    }
    dom.engine.value = Array.from(dom.engine.options).some(function (option) {
      return option.value === keep;
    })
      ? keep
      : "all";
    state.engine = dom.engine.value;
    dom.engine.dataset.top = JSON.stringify(top);
  }

  function renderBands() {
    if (!dom.bandRows) return;
    const rows = Score.bandRows();
    dom.bandRows.innerHTML = rows
      .map(function (row) {
        return (
          '<tr><td><span class="band-dot tone-' +
          row.tone +
          '"></span>' +
          esc(row.label) +
          "</td><td>" +
          esc(row.range) +
          "</td></tr>"
        );
      })
      .join("");
  }

  function renderFeed() {
    if (!dom.feed) return;
    const events = (state.changelog && state.changelog.events) || [];
    const items = [];
    const seen = new Set();

    // The first sweep records every repository as "now tracking"; that is
    // useful data but a dull feed, so real changes are shown first and the
    // tracking notices only fill in when there is little else.
    const meaningful = events.filter(function (event) {
      return event.type !== "repo-tracked";
    });
    const tracking = events.filter(function (event) {
      return event.type === "repo-tracked";
    });
    const ordered = meaningful;

    ordered.forEach(function (event) {
      const key = [event.type, event.slug || "", event.game || "", event.project || "", event.at || ""].join("|");
      if (seen.has(key)) return;
      seen.add(key);
      items.push(feedEvent(event));
    });

    // Real changes are rare on any given run, so the feed continues with the
    // projects that moved most recently. First-time repository tracking is a
    // bulk notice and only appears when there is almost nothing else.
    const recent = (state.meta && state.meta.recent) || [];
    recent.forEach(function (row) {
      if (items.length >= 10) return;
      const key = "activity|" + row.id;
      if (seen.has(key)) return;
      seen.add(key);
      const entry = byId(row.id);
      if (!entry) return;
      items.push({
        kind: row.source === "github" ? "github" : "directory",
        text:
          "<strong>" +
          esc(Score.showGameName(entry.game)) +
          "</strong> · " +
          esc(Score.statusLabel(entry.status)) +
          '<span class="feed-sub">' + esc(entry.project) + "</span>",
        time: Score.formatAgo(entry),
        id: row.id
      });
    });

    if (items.length < 6) {
      tracking.forEach(function (event) {
        if (items.length >= 6) return;
        items.push(feedEvent(event));
      });
    }

    if (!items.length) {
      dom.feed.innerHTML = '<li class="feed-empty">' + esc(t("recent.empty")) + "</li>";
      return;
    }

    dom.feed.innerHTML = items
      .slice(0, 18)
      .map(function (item) {
        return (
          '<li class="feed-item" data-kind="' +
          esc(item.kind) +
          '"' +
          (item.id ? ' role="button" tabindex="0" data-id="' + esc(item.id) + '"' : "") +
          ">" +
          '<span class="feed-dot"></span>' +
          '<div class="feed-text">' +
          item.text +
          "</div>" +
          '<span class="feed-time">' +
          esc(item.time) +
          "</span>" +
          "</li>"
        );
      })
      .join("");
  }

  function feedEvent(event) {
    const entry = findEntry(event.game, event.project);
    const id = entry ? entry.id : "";
    const name =
      "<strong>" + esc(Score.showGameName(event.game || (entry && entry.game) || "")) + "</strong>";
    const project = event.project || (entry && entry.project) || "";
    let text = "";
    let kind = "directory";
    switch (event.type) {
      case "stars":
        kind = "github";
        text = name + " · " + esc(t("recent.stars", { delta: (event.delta > 0 ? "+" : "") + fmtNumber(event.delta) }));
        break;
      case "push":
        kind = "github";
        text = name + " · " + esc(t("recent.push")) + (event.to ? " " + esc(event.to) : "");
        break;
      case "repo-tracked":
        kind = "github";
        text = name + " · " + esc(t("recent.tracked", { stars: fmtNumber(event.to) }));
        break;
      case "repo-gone":
        kind = "github";
        text = name + " · " + esc(t("recent.gone"));
        break;
      case "repo-back":
        kind = "github";
        text = name + " · " + esc(t("recent.back"));
        break;
      case "archived":
        kind = "github";
        text = name + " · " + esc(t("recent.archived"));
        break;
      case "unarchived":
        kind = "github";
        text = name + " · " + esc(t("recent.unarchived"));
        break;
      case "status":
        kind = "status";
        text =
          name +
          " · " +
          esc(
            t("recent.status", {
              from: Score.statusLabel(event.from || "unknown"),
              to: Score.statusLabel(event.to || "unknown")
            })
          );
        break;
      case "new-project":
        kind = "status";
        text = name + " · " + esc(t("recent.newProject"));
        break;
      case "removed-project":
        kind = "status";
        text = name + " · " + esc(t("recent.removed"));
        break;
      default:
        text = name;
    }
    if (project) text += '<span class="feed-sub">' + esc(project) + "</span>";
    return { kind: kind, text: text, time: fmtTimeAgo(event.at), id: id };
  }

  /* ---------------------------------------------------------------- filters */

  function engineTopList() {
    try {
      return JSON.parse(dom.engine.dataset.top || "[]");
    } catch (error) {
      return [];
    }
  }

  function matches(entry) {
    return Score.matchesFilters(entry, {
      bucket: state.bucket,
      engine: state.engine,
      openSource: state.openSource,
      query: state.query,
      engines: engineTopList()
    });
  }

  function applyFilters(options) {
    if (options && options.resetPage) state.page = 1;
    state.filtered = Score.sortEntries(state.entries.filter(matches), state.sort);
    renderGrid();
    renderResultLine();
  }

  function renderResultLine() {
    if (!dom.resultCount) return;
    const total = state.entries.length;
    const shown = state.filtered.length;
    const filtered = isFiltered();
    dom.resultCount.innerHTML = filtered
      ? t("toolbar.filtered", { n: "<strong>" + fmtNumber(shown) + "</strong>", total: fmtNumber(total) })
      : t("toolbar.results", { n: "<strong>" + fmtNumber(shown) + "</strong>" });
    if (dom.reset) dom.reset.hidden = !filtered;
    if (dom.empty) dom.empty.hidden = shown !== 0;
    if (dom.grid) dom.grid.hidden = shown === 0;
  }

  function isFiltered() {
    return (
      (state.bucket && state.bucket !== "all") ||
      (state.engine && state.engine !== "all") ||
      (state.openSource && state.openSource !== "all") ||
      Boolean((state.query || "").trim())
    );
  }

  function renderGrid() {
    if (!dom.grid) return;
    const slice = state.filtered.slice(0, state.page * PAGE_SIZE);
    dom.grid.innerHTML = slice.map(cardHtml).join("");
    const remaining = state.filtered.length - slice.length;
    if (dom.loadMore) {
      dom.loadMore.hidden = remaining <= 0;
      dom.loadMore.textContent = t("toolbar.more", { n: fmtNumber(remaining) });
    }
  }

  function steamRowHtml(entry) {
    const steam = entry.steam;
    if (!steam) return "";
    const est = Score.estimateLabel(entry);
    const reviews = Score.reviewsLabel(entry);
    const pills = [];
    if (est) {
      pills.push(
        '<span class="steam-pill" title="' +
          esc(t("card.salesTip")) +
          '" aria-label="' +
          esc(t("card.sales") + " " + est) +
          '"><span class="steam-ico" aria-hidden="true">' +
          ICON_PACKAGE +
          "</span>" +
          esc(est) +
          (steam.is_free ? '<span class="steam-free">F2P</span>' : "") +
          "</span>"
      );
    }
    if (reviews) {
      pills.push(
        '<span class="steam-pill" title="' +
          esc(t("card.reviewsTip")) +
          '" aria-label="' +
          esc(t("card.reviews") + " " + reviews) +
          '"><span class="steam-ico" aria-hidden="true">' +
          ICON_REVIEWS +
          "</span>" +
          esc(reviews) +
          "</span>"
      );
    }
    if (!pills.length) {
      pills.push('<span class="steam-pill is-empty">' + esc(t("card.noSteamData")) + "</span>");
    }
    return (
      '<div class="card-steam" data-est="' +
      Score.salesOf(entry) +
      '" data-reviews="' +
      Score.reviewsOf(entry) +
      '">' +
      pills.join("") +
      "</div>"
    );
  }

  function cardHtml(entry) {
    const tone = Score.scoreTone(entry);
    const score = clampScore(entry.score);
    const ring = Score.ringGeometry(score, 26);
    const game = Score.showGameName(entry.game);
    const year = entry.year && entry.year !== "unknown" ? entry.year : "";
    const stars = entry.repo && entry.repo.stars ? entry.repo.stars : 0;
    const status = Score.statusLabel(entry.status);
    const repoBadge =
      stars > 0
        ? '<span class="stars" title="GitHub stars"><svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="m12 3 2.7 5.7 6.3.9-4.6 4.4 1.1 6.2L12 17.9 6.5 20.2l1.1-6.2L3 9.6l6.3-.9z"/></svg>' +
          esc(fmtNumber(stars)) +
          "</span>"
        : "";

    return (
      '<article class="card tone-' +
      tone +
      '" role="button" tabindex="0" data-id="' +
      esc(entry.id) +
      '" aria-label="' +
      esc(game + " — " + entry.project + " · " + status + " · " + score) +
      '">' +
      '<div class="card-head">' +
      '<h3 class="card-game">' +
      esc(game) +
      "</h3>" +
      (year ? '<span class="card-year">' + esc(year) + "</span>" : "") +
      "</div>" +
      '<p class="card-project">' +
      esc(entry.project) +
      "</p>" +
      steamRowHtml(entry) +
      '<div class="card-scoreline">' +
      '<div class="ring" aria-hidden="true">' +
      '<svg viewBox="0 0 58 58">' +
      '<circle class="ring-track" cx="29" cy="29" r="' +
      ring.radius +
      '"></circle>' +
      '<circle class="ring-fill" cx="29" cy="29" r="' +
      ring.radius +
      '" stroke-dasharray="' +
      ring.circumference +
      '" stroke-dashoffset="' +
      ring.offset +
      '"></circle>' +
      "</svg>" +
      '<span class="ring-num">' +
      score +
      "</span>" +
      "</div>" +
      '<div class="score-side">' +
      '<span class="score-label">' +
      esc(t("card.score")) +
      "</span>" +
      '<div class="score-track"><span style="width:' +
      score +
      '%"></span></div>' +
      '<div class="card-badges" style="margin-top:8px">' +
      '<span class="badge tone-' +
      tone +
      '">' +
      esc(status) +
      "</span>" +
      (entry.open_source === "yes"
        ? '<span class="badge tone-stalled">' + esc(t("card.opensource")) + "</span>"
        : "") +
      "</div>" +
      "</div>" +
      "</div>" +
      '<dl class="card-facts">' +
      "<div class=\"fact\"><dt>" +
      esc(t("card.players")) +
      "</dt><dd>" +
      esc(Score.showPlayers(entry.players)) +
      "</dd></div>" +
      "<div class=\"fact\"><dt>" +
      esc(t("card.networking")) +
      "</dt><dd>" +
      esc(Score.networkingLabel(entry.networking)) +
      "</dd></div>" +
      "<div class=\"fact\"><dt>" +
      esc(t("card.engine")) +
      "</dt><dd>" +
      esc(entry.engine === "unknown" ? t("card.unknown") : entry.engine) +
      "</dd></div>" +
      "<div class=\"fact\"><dt>" +
      esc(t("card.activity")) +
      "</dt><dd>" +
      esc(Score.formatAgo(entry)) +
      "</dd></div>" +
      "</dl>" +
      '<div class="card-foot">' +
      repoBadge +
      '<span class="card-open">' +
      esc(t("card.more")) +
      ' <span aria-hidden="true">→</span></span>' +
      "</div>" +
      "</article>"
    );
  }

  /* ----------------------------------------------------------------- modal */

  function byId(id) {
    return state.entries.find(function (entry) {
      return entry.id === id;
    });
  }

  function findEntry(game, project) {
    const g = String(game || "").trim().toLowerCase();
    const p = String(project || "").trim().toLowerCase();
    return state.entries.find(function (entry) {
      return entry.game.trim().toLowerCase() === g && entry.project.trim().toLowerCase() === p;
    });
  }

  function openDetail(id) {
    const entry = byId(id);
    if (!entry || !dom.detail) return;
    if (!dom.detail.open) state.lastFocus = document.activeElement;
    state.currentId = id;
    dom.detailCard.innerHTML = detailHtml(entry);
    if (typeof dom.detail.showModal === "function") {
      if (!dom.detail.open) dom.detail.showModal();
    } else {
      dom.detail.setAttribute("open", "");
    }
    dom.detailCard.scrollTo(0, 0);
    const close = dom.detailCard.querySelector("[data-close-dialog]");
    if (close) close.focus({ preventScroll: true });
  }

  function steamDetailHtml(entry) {
    const steam = entry.steam;
    if (!steam) return "";
    const appid = safeSteamAppId(steam.appid);
    const appUrl = appid ? "https://store.steampowered.com/app/" + appid + "/" : "";
    const name = steam.name || entry.game;
    const appCell = appUrl
      ? '<a href="' +
        esc(appUrl) +
        '" target="_blank" rel="noopener">' +
        esc(name) +
        ' <span class="steam-appid">#' +
        appid +
        "</span></a>"
      : esc(name);
    const facts = [
      [t("steam.app"), appCell],
      [
        t("steam.reviews"),
        steam.reviews
          ? esc(fmtNumber(steam.reviews)) +
            (steam.positive_pct ? " · " + esc(t("steam.positive", { pct: steam.positive_pct })) : "")
          : esc(t("card.noSteamData"))
      ],
      [
        t("steam.est"),
        steam.est
          ? esc(Score.estimateLabel(entry)) + " " + esc(t("steam.copies")) + " (" + esc(Score.estimateRange(entry)) + ")"
          : esc(t("card.noSteamData"))
      ],
      [t("steam.price"), esc(Score.priceLabel(entry) || t("card.unknown"))]
    ];
    return (
      '<section class="detail-section steam-section"><h3>' +
      esc(t("steam.title")) +
      "</h3><dl class=\"facts-grid\">" +
      facts
        .map(function (pair) {
          return '<div class="fact"><dt>' + esc(pair[0]) + "</dt><dd>" + pair[1] + "</dd></div>";
        })
        .join("") +
      '</dl><p class="detail-note">' +
      esc(t("steam.note")) +
      (steam.checked ? " · " + esc(t("steam.updated", { date: Score.formatDate(steam.checked) })) : "") +
      "</p></section>"
    );
  }

  function detailHtml(entry) {
    const tone = Score.scoreTone(entry);
    const score = clampScore(entry.score);
    const ring = Score.ringGeometry(score, 42);
    const quality = Score.qualityRows(entry.quality);
    const scope = entry.scope || {};
    const links = [];
    const official = safeHref(entry.url);
    if (official) links.push({ label: official, tag: t("modal.official") });
    (entry.other_urls || []).forEach(function (url) {
      const href = safeHref(url);
      if (href && !links.some((item) => item.label === href)) links.push({ label: href, tag: t("modal.official") });
    });
    (entry.sources || []).forEach(function (url) {
      const href = safeHref(url);
      if (href && !links.some((item) => item.label === href)) links.push({ label: href, tag: t("modal.sources") });
    });

    const repo = entry.repo;
    const repoLine = repo
      ? repo.missing
        ? '<span class="badge tone-stalled">' + esc(t("modal.repoMissing")) + "</span>"
        : '<a href="' +
          esc(safeHref("https://github.com/" + repo.slug) || "#") +
          '" target="_blank" rel="noopener">' +
          esc(repo.slug) +
          "</a> " +
          '<span class="stars">★ ' +
          esc(fmtNumber(repo.stars)) +
          "</span>" +
          (repo.archived ? ' <span class="badge tone-beta">' + esc(t("modal.repoArchived")) + "</span>" : "")
      : "";

    const facts = [
      [t("modal.engine"), entry.engine === "unknown" ? t("card.unknown") : entry.engine],
      [t("modal.players"), Score.showPlayers(entry.players)],
      [t("modal.networking"), Score.networkingLabel(entry.networking)],
      [t("modal.kind"), Score.kindLabel(entry.kind)],
      [t("modal.opensource"), Score.openSourceLabel(entry.open_source)],
      [t("modal.qa"), Score.qaLabel(entry.qa)],
      [t("modal.activity"), Score.formatAgo(entry) + " · " + Score.formatActivityDate(entry)],
      [t("modal.checked"), entry.checked ? Score.formatDate(entry.checked) : t("card.unknown")]
    ];

    return (
      '<button class="modal-close" type="button" data-close-dialog aria-label="' +
      esc(t("modal.close")) +
      '">×</button>' +
      '<header class="detail-head">' +
      '<p class="detail-eyebrow">' +
      esc(t("modal.eyebrow")) +
      (entry.year && entry.year !== "unknown" ? " · " + esc(entry.year) : "") +
      "</p>" +
      '<h2 class="detail-title" id="detail-title">' +
      esc(Score.showGameName(entry.game)) +
      "</h2>" +
      '<p class="detail-project">' +
      esc(entry.project) +
      "</p>" +
      '<div class="detail-badges">' +
      '<span class="badge tone-' +
      tone +
      '">' +
      esc(Score.statusLabel(entry.status)) +
      "</span>" +
      '<span class="badge tone-stalled">' +
      esc(Score.kindLabel(entry.kind)) +
      "</span>" +
      (entry.open_source === "yes"
        ? '<span class="badge tone-stalled">' + esc(t("card.opensource")) + "</span>"
        : "") +
      "</div>" +
      "</header>" +
      '<section class="detail-score">' +
      '<div class="detail-score-main">' +
      '<div class="detail-ring" aria-hidden="true">' +
      '<svg viewBox="0 0 96 96">' +
      '<circle class="ring-track" cx="48" cy="48" r="' +
      ring.radius +
      '"></circle>' +
      '<circle class="ring-fill" cx="48" cy="48" r="' +
      ring.radius +
      '" stroke-dasharray="' +
      ring.circumference +
      '" stroke-dashoffset="' +
      ring.offset +
      '"></circle>' +
      "</svg>" +
      '<span class="ring-num">' +
      score +
      "</span>" +
      "</div>" +
      '<span class="detail-score-label">' +
      esc(t("modal.score")) +
      "</span>" +
      "</div>" +
      '<div class="quality-list">' +
      quality
        .map(function (row) {
          const pct = clampScore(row.percent);
          return (
            '<div class="quality-row"><span>' +
            esc(row.label) +
            '</span><span class="quality-bar"><span style="width:' +
            pct +
            '%"></span></span><span class="quality-value">' +
            pct +
            "</span></div>"
          );
        })
        .join("") +
      "</div>" +
      "</section>" +
      steamDetailHtml(entry) +
      '<section class="detail-section"><h3>' +
      esc(t("modal.scope")) +
      "</h3>" +
      '<dl class="scope-grid">' +
      Score.SCOPE_KEYS.map(function (key) {
        const value = scope[key] || "unknown";
        return (
          '<div class="scope-item ' +
          Score.scopeTone(value) +
          '"><dt>' +
          esc(Score.scopeLabel(key)) +
          "</dt><dd>" +
          esc(Score.scopeValueLabel(key, value)) +
          "</dd></div>"
        );
      }).join("") +
      "</dl></section>" +
      '<section class="detail-section"><h3>' +
      esc(t("modal.info")) +
      "</h3>" +
      '<dl class="facts-grid">' +
      facts
        .map(function (pair) {
          return '<div class="fact"><dt>' + esc(pair[0]) + "</dt><dd>" + esc(pair[1]) + "</dd></div>";
        })
        .join("") +
      (repoLine
        ? '<div class="fact"><dt>' + esc(t("modal.repo")) + "</dt><dd>" + repoLine + "</dd></div>"
        : "") +
      "</dl></section>" +
      (entry.notes
        ? '<section class="detail-section"><h3>' +
          esc(t("modal.notes")) +
          '</h3><p class="detail-notes">' +
          esc(entry.notes) +
          "</p></section>"
        : "") +
      (links.length
        ? '<section class="detail-section"><h3>' +
          esc(t("modal.links")) +
          '</h3><ul class="link-list">' +
          links
            .map(function (link) {
              return (
                '<li><span class="tag">' +
                esc(link.tag) +
                '</span><a href="' +
                esc(link.label) +
                '" target="_blank" rel="noopener">' +
                esc(link.label) +
                "</a></li>"
              );
            })
            .join("") +
          "</ul></section>"
        : "") +
      '<section class="install-box">' +
      "<h3>" +
      esc(t("modal.install")) +
      "</h3>" +
      "<p>" +
      esc(t("modal.installBody")) +
      "</p>" +
      '<ol class="install-steps">' +
      "<li><b>01</b><span>" +
      esc(t("modal.installStep1")) +
      "</span></li>" +
      "<li><b>02</b>" +
      "<span>" +
      esc(t("modal.installStep2")) +
      "</span></li>" +
      "<li><b>03</b><span>" +
      esc(t("modal.installStep3")) +
      "</span></li>" +
      "</ol>" +
      '<div class="install-actions">' +
      '<button class="btn btn-primary" type="button" data-open-pc>' +
      esc(t("modal.installCta")) +
      "</button>" +
      "</div>" +
      '<p class="install-savetime">' +
      esc(t("modal.installSave")) +
      "</p>" +
      "</section>"
    );
  }

  function closeDialog(dialog, options) {
    if (!dialog) return;
    if (typeof dialog.close === "function" && dialog.open) dialog.close();
    else dialog.removeAttribute("open");
    const restoreFocus = !(options && options.restoreFocus === false);
    if (restoreFocus && state.lastFocus && typeof state.lastFocus.focus === "function") {
      state.lastFocus.focus({ preventScroll: true });
      state.lastFocus = null;
    }
  }

  function openPcModal() {
    const fromDetail = Boolean(dom.detail && dom.detail.open);
    if (fromDetail) {
      closeDialog(dom.detail, { restoreFocus: false });
    } else {
      state.lastFocus = document.activeElement;
    }
    if (!dom.pc) return;
    if (typeof dom.pc.showModal === "function") {
      if (!dom.pc.open) dom.pc.showModal();
    } else {
      dom.pc.setAttribute("open", "");
    }
    const close = dom.pc.querySelector("[data-close-dialog]");
    if (close) close.focus({ preventScroll: true });
  }

  /* --------------------------------------------------------------- language */

  function setLanguage(lang) {
    i18n.setLang(lang);
    i18n.apply();
    renderAll({ animateKpi: false });
    if (state.currentId && dom.detail && dom.detail.open) {
      const entry = byId(state.currentId);
      if (entry) {
        dom.detailCard.innerHTML = detailHtml(entry);
        const close = dom.detailCard.querySelector("[data-close-dialog]");
        if (close) close.focus({ preventScroll: true });
      }
    }
  }

  /* ----------------------------------------------------------------- events */

  function wirePromo() {
    const url = safeHref(PROMO.savetimeUrl);
    const link = document.getElementById("savetime-link");
    const note = document.getElementById("savetime-note");
    if (!link) return;
    if (url) {
      link.href = url;
      link.hidden = false;
      if (note) note.hidden = true;
    } else {
      link.hidden = true;
    }
  }

  function bind() {
    wirePromo();
    dom.grid.addEventListener("click", function (event) {
      const card = event.target.closest(".card");
      if (card) openDetail(card.dataset.id);
    });

    dom.grid.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      const card = event.target.closest(".card");
      if (!card) return;
      event.preventDefault();
      openDetail(card.dataset.id);
    });

    dom.feed.addEventListener("click", function (event) {
      const item = event.target.closest(".feed-item[data-id]");
      if (item) openDetail(item.dataset.id);
    });

    dom.feed.addEventListener("keydown", function (event) {
      if (event.key !== "Enter" && event.key !== " ") return;
      const item = event.target.closest(".feed-item[data-id]");
      if (!item) return;
      event.preventDefault();
      openDetail(item.dataset.id);
    });

    const onSearch = debounce(function (value) {
      state.query = value;
      applyFilters({ resetPage: true });
    }, 120);

    dom.search.addEventListener("input", function (event) {
      const value = event.target.value;
      dom.searchClear.hidden = !value;
      onSearch(value);
    });

    dom.searchClear.addEventListener("click", function () {
      dom.search.value = "";
      dom.searchClear.hidden = true;
      state.query = "";
      applyFilters({ resetPage: true });
      dom.search.focus();
    });

    dom.bucketChips.addEventListener("click", function (event) {
      const chip = event.target.closest(".chip[data-bucket]");
      if (!chip) return;
      clearPreset();
      setBucket(chip.dataset.bucket);
    });

    dom.engine.addEventListener("change", function (event) {
      state.engine = event.target.value;
      clearPreset();
      applyFilters({ resetPage: true });
    });

    dom.os.addEventListener("change", function (event) {
      state.openSource = event.target.value;
      clearPreset();
      applyFilters({ resetPage: true });
    });

    dom.sort.addEventListener("change", function (event) {
      state.sort = event.target.value;
      if (state.sort !== "sales") clearPreset();
      applyFilters({ resetPage: true });
    });

    if (dom.presetChip) {
      dom.presetChip.addEventListener("click", function () {
        if (state.preset === "untapped") {
          clearPreset();
          resetFilters();
          return;
        }
        state.sort = "sales";
        if (dom.sort) dom.sort.value = "sales";
        state.preset = "untapped";
        dom.presetChip.setAttribute("aria-pressed", "true");
        setBucket("stalled");
      });
    }

    [dom.reset, dom.emptyReset].forEach(function (button) {
      if (button) button.addEventListener("click", resetFilters);
    });

    dom.loadMore.addEventListener("click", function () {
      state.page += 1;
      renderGrid();
    });

    document.querySelectorAll("[data-jump-playable]").forEach(function (button) {
      button.addEventListener("click", function () {
        clearPreset();
        setBucket("playable");
        document.getElementById("results").scrollIntoView({ behavior: "smooth", block: "start" });
      });
    });

    document.addEventListener("click", function (event) {
      const opener = event.target.closest("[data-open-pc]");
      if (opener) {
        event.preventDefault();
        openPcModal();
        return;
      }
      const closer = event.target.closest("[data-close-dialog]");
      if (closer) {
        const dialog = closer.closest("dialog");
        closeDialog(dialog);
      }
    });

    [dom.detail, dom.pc].forEach(function (dialog) {
      if (!dialog) return;
      dialog.addEventListener("click", function (event) {
        if (event.target === dialog) closeDialog(dialog);
      });
      dialog.addEventListener("cancel", function (event) {
        event.preventDefault();
        closeDialog(dialog);
      });
    });

    dom.langToggle.addEventListener("click", function () {
      setLanguage(i18n.getLang() === "ko" ? "en" : "ko");
    });

    dom.retry.addEventListener("click", function () {
      boot();
    });
  }

  function setBucket(bucket) {
    state.bucket = bucket;
    Array.from(dom.bucketChips.querySelectorAll(".chip[data-bucket]")).forEach(function (chip) {
      const active = chip.dataset.bucket === bucket;
      chip.classList.toggle("is-active", active);
      chip.setAttribute("aria-pressed", active ? "true" : "false");
    });
    applyFilters({ resetPage: true });
  }

  function clearPreset() {
    state.preset = "";
    if (dom.presetChip) dom.presetChip.setAttribute("aria-pressed", "false");
  }

  function resetFilters() {
    state.query = "";
    state.openSource = "all";
    state.engine = "all";
    state.sort = "score";
    clearPreset();
    if (dom.sort) dom.sort.value = "score";
    dom.search.value = "";
    dom.searchClear.hidden = true;
    dom.os.value = "all";
    dom.engine.value = "all";
    setBucket("all");
  }

  /* ------------------------------------------------------------------- boot */

  async function boot() {
    dom.error.hidden = true;
    try {
      await loadData();
      renderAll();
      dom.grid.hidden = false;
    } catch (error) {
      dom.error.hidden = false;
      dom.grid.innerHTML = "";
      dom.resultCount.textContent = t("common.error.title");
      dom.empty.hidden = true;
      dom.loadMore.hidden = true;
    }
  }

  function cacheDom() {
    dom.grid = document.getElementById("grid");
    dom.empty = document.getElementById("empty");
    dom.emptyReset = document.getElementById("empty-reset");
    dom.resultCount = document.getElementById("result-count");
    dom.sortNote = document.getElementById("result-sort-note");
    dom.loadMore = document.getElementById("load-more");
    dom.search = document.getElementById("search");
    dom.searchClear = document.getElementById("search-clear");
    dom.bucketChips = document.getElementById("bucket-chips");
    dom.engine = document.getElementById("filter-engine");
    dom.os = document.getElementById("filter-os");
    dom.sort = document.getElementById("sort");
    dom.presetChip = document.getElementById("preset-untapped");
    dom.reset = document.getElementById("reset-filters");
    dom.feed = document.getElementById("feed-list");
    dom.detail = document.getElementById("detail-modal");
    dom.detailCard = document.getElementById("detail-card");
    dom.pc = document.getElementById("pc-modal");
    dom.langToggle = document.getElementById("lang-toggle");
    dom.error = document.getElementById("error-banner");
    dom.retry = document.getElementById("retry-load");
    dom.bandRows = document.getElementById("band-rows");
    dom.kpiProjects = document.getElementById("kpi-projects");
    dom.kpiGames = document.getElementById("kpi-games");
    dom.kpiPlayable = document.getElementById("kpi-playable");
    dom.kpiActive7 = document.getElementById("kpi-active7");
    dom.kpiActive30 = document.getElementById("kpi-active30");
    dom.kpiActive30Sub = document.getElementById("kpi-active30-sub");
    dom.kpiUpdated = document.getElementById("kpi-updated");
    dom.kpiSource = document.getElementById("kpi-source");
  }

  document.addEventListener("DOMContentLoaded", function () {
    cacheDom();
    i18n.setLang(i18n.detect());
    i18n.apply();
    bind();
    boot();
  });
})();

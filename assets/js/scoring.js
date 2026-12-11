/* Co-op Hub Web Tracker - client-side scoring helpers.
   The numbers themselves are computed at build time (scripts/scoring.py);
   this file turns them into labels, colours, ordering and the breakdown bars. */
(function (global) {
  "use strict";

  const i18n = global.CoopI18n;
  const t = i18n.t;

  const BUCKETS = ["playable", "beta", "early", "stalled"];
  const SCOPE_KEYS = ["players_visible", "story", "enemies", "world_state", "items"];
  const WEIGHTS = { qa: 0.3, scope: 0.3, freshness: 0.2, open_source: 0.1, completeness: 0.1 };

  const BAND_RANGES = {
    official: [90, 100],
    playable: [70, 89],
    partial: [50, 69],
    alpha: [32, 49],
    prototype: [18, 31],
    abandoned: [8, 17],
    none: [3, 7],
    unknown: [0, 2]
  };

  const STATUS_IN_BUCKET = {
    playable: ["official", "playable"],
    beta: ["partial"],
    early: ["alpha", "prototype"],
    stalled: ["abandoned", "none", "unknown"]
  };

  const SCOPE_VALUE_LABEL = {
    yes: "scope.yes",
    shared: "scope.shared",
    partial: "scope.partial",
    "per-player": "scope.per-player",
    no: "scope.no",
    unknown: "scope.unknown"
  };

  const SCOPE_TONE = {
    yes: "good",
    shared: "good",
    partial: "mid",
    "per-player": "mid",
    no: "bad",
    unknown: "muted"
  };

  function bucketOf(status) {
    for (const bucket of BUCKETS) {
      if (STATUS_IN_BUCKET[bucket].includes(status)) return bucket;
    }
    return "stalled";
  }

  function statusLabel(status) {
    return t("status." + status);
  }

  function bucketLabel(bucket) {
    return t("bucket." + bucket);
  }

  function networkingLabel(value) {
    const key = "networking." + (value || "unknown");
    const label = t(key);
    return label === key ? value : label;
  }

  function kindLabel(value) {
    const key = "kind." + (value || "unknown");
    const label = t(key);
    return label === key ? value : label;
  }

  function openSourceLabel(value) {
    const key = "os." + (value || "unknown");
    const label = t(key);
    return label === key ? value : label;
  }

  function qaLabel(value) {
    const key = "qa." + (value || "none");
    const label = t(key);
    return label === key ? value : label;
  }

  function scopeLabel(key) {
    return t("scope." + key);
  }

  function scopeValueLabel(key, value) {
    if (key === "players_visible" && value === "yes") return t("scope.players_visible.yes");
    const key2 = SCOPE_VALUE_LABEL[value] || "scope.unknown";
    return t(key2);
  }

  function scopeTone(value) {
    return SCOPE_TONE[value] || "muted";
  }

  function scoreTone(entry) {
    return bucketOf(entry.status);
  }

  function formatAgo(entry) {
    const activity = entry.activity || {};
    if (!activity.known || activity.days_ago === null || activity.days_ago === undefined) {
      return t("time.never");
    }
    const days = Math.max(0, Math.round(activity.days_ago));
    if (days === 0) return t("time.today");
    if (days < 7) return t("time.days", { n: days });
    if (days < 60) return t("time.weeks", { n: Math.round(days / 7) });
    if (days < 730) return t("time.months", { n: Math.round(days / 30.44) });
    return t("time.years", { n: Math.round(days / 365) });
  }

  function formatActivityDate(entry) {
    const date = (entry.activity || {}).date;
    if (!date) return t("card.unknown");
    const parts = String(date).split("-");
    if (parts.length < 2) return date;
    const year = Number(parts[0]);
    const month = Number(parts[1]);
    if (!year || !month) return date;
    if (i18n.getLang() === "ko") return year + "년 " + month + "월";
    const names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    return names[month - 1] + " " + year;
  }

  function formatDate(iso) {
    if (!iso) return t("common.na");
    const date = new Date(iso.length <= 10 ? iso + "T00:00:00" : iso);
    if (Number.isNaN(date.getTime())) return iso;
    if (i18n.getLang() === "ko") {
      return date.getFullYear() + "." + String(date.getMonth() + 1).padStart(2, "0") + "." + String(date.getDate()).padStart(2, "0");
    }
    return date.toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
  }

  function showPlayers(value) {
    const text = String(value || "").trim();
    if (!text || text.toLowerCase() === "unknown") return t("card.unknown");
    if (i18n.getLang() === "ko") {
      return text
        .replace(/^up to\s+/i, "최대 ")
        .replace(/^(\d+)\s*or more$/i, "$1인 이상")
        .replace(/^(\d[\d\s\-+]*)$/, "$1인")
        .replace(/two copies on one PC/i, "PC 한 대에 두 카피");
    }
    return text;
  }

  function showGameName(game) {
    const text = String(game || "").trim();
    return text === "(multiple)" || text.toLowerCase() === "multiple" ? t("card.multiple") : text;
  }

  function normalise(text) {
    let value = String(text || "");
    try {
      value = value.normalize("NFKC");
    } catch (error) {
      /* older engine */
    }
    return value.toLowerCase().replace(/[\u2019\u2013\u2014]/g, function (ch) {
      return ch === "\u2019" ? "'" : "-";
    });
  }

  function haystack(entry) {
    if (entry.__haystack) return entry.__haystack;
    const text = normalise(
      [
        entry.game,
        entry.project,
        entry.engine,
        entry.kind,
        entry.players,
        entry.notes,
        entry.networking,
        entry.year
      ].join(" ")
    );
    entry.__haystack = text;
    return text;
  }

  function matchesQuery(entry, query) {
    const q = normalise(query).trim();
    if (!q) return true;
    const words = q.split(/\s+/).filter(Boolean);
    const hay = haystack(entry);
    return words.every(function (word) {
      return hay.indexOf(word) !== -1;
    });
  }

  function matchesFilters(entry, filters) {
    if (filters.bucket && filters.bucket !== "all" && bucketOf(entry.status) !== filters.bucket) return false;
    if (filters.engine && filters.engine !== "all") {
      if (filters.engine === "other") {
        if ((filters.engines || []).includes(entry.engine)) return false;
      } else if (entry.engine !== filters.engine) {
        return false;
      }
    }
    if (filters.openSource && filters.openSource !== "all" && entry.open_source !== filters.openSource) {
      return false;
    }
    return matchesQuery(entry, filters.query || "");
  }

  const COMPARATORS = {
    score: function (a, b) {
      return b.score - a.score || a.game.localeCompare(b.game);
    },
    recent: function (a, b) {
      const da = a.activity && a.activity.known ? a.activity.days_ago : Number.POSITIVE_INFINITY;
      const db = b.activity && b.activity.known ? b.activity.days_ago : Number.POSITIVE_INFINITY;
      return da - db || b.score - a.score;
    },
    name: function (a, b) {
      return a.game.localeCompare(b.game, i18n.getLang()) || a.project.localeCompare(b.project);
    },
    // Games without Steam data sink to the end rather than sorting as zero:
    // "unknown" and "nobody bought it" are not the same claim.
    sales: function (a, b) {
      const va = salesOf(a) || -1;
      const vb = salesOf(b) || -1;
      if (va !== vb) return vb - va;
      return (reviewsOf(b) || -1) - (reviewsOf(a) || -1) || b.score - a.score;
    },
    reviews: function (a, b) {
      const va = reviewsOf(a) || -1;
      const vb = reviewsOf(b) || -1;
      if (va !== vb) return vb - va;
      return b.score - a.score || a.game.localeCompare(b.game);
    }
  };

  function sortEntries(entries, mode) {
    const compare = COMPARATORS[mode] || COMPARATORS.score;
    const sorted = entries.slice().sort(compare);
    // A game has several projects; plain sorting would stack every one of them
    // in a row ("Red Dead Redemption 2" five times). Round-robin the rows of
    // each game so the top of the list shows distinct games - still in the
    // chosen order - and a game's other projects follow in later passes.
    if (mode === "sales" || mode === "reviews") return interleaveByGame(sorted);
    return sorted;
  }

  function interleaveByGame(sorted) {
    const groups = new Map();
    sorted.forEach(function (entry) {
      const key = entry.game || "";
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(entry);
    });
    const out = [];
    let remaining = sorted.length;
    while (remaining > 0) {
      groups.forEach(function (list) {
        if (list.length) {
          out.push(list.shift());
          remaining -= 1;
        }
      });
    }
    return out;
  }

  /* ------------------------------------------------------- steam estimates */

  function steamOf(entry) {
    return (entry && entry.steam) || null;
  }

  function salesOf(entry) {
    const steam = steamOf(entry);
    const value = steam ? Number(steam.est || 0) : 0;
    return Number.isFinite(value) ? value : 0;
  }

  function reviewsOf(entry) {
    const steam = steamOf(entry);
    const value = steam ? Number(steam.reviews || 0) : 0;
    return Number.isFinite(value) ? value : 0;
  }

  /** 12345 -> "1.2만" (ko) / "12.3K" (en): one readable unit, no long digits. */
  function formatCount(value, lang) {
    const number = Math.max(0, Math.round(Number(value) || 0));
    const ko = (lang || i18n.getLang()) === "ko";
    function trim(text) {
      return text.replace(/\.0$/, "");
    }
    if (ko) {
      if (number < 10000) return number.toLocaleString("ko-KR");
      if (number < 100000000) {
        const man = number / 10000;
        return trim(man >= 100 ? man.toFixed(0) : man.toFixed(1)) + "만";
      }
      const eok = number / 100000000;
      return trim(eok >= 100 ? eok.toFixed(0) : eok.toFixed(1)) + "억";
    }
    if (number < 1000) return String(number);
    if (number < 10000) return number.toLocaleString("en-US");
    if (number < 1000000) return trim((number / 1000).toFixed(number < 100000 ? 1 : 0)) + "K";
    if (number < 1000000000) {
      const million = number / 1000000;
      return trim(million < 100 ? million.toFixed(1) : million.toFixed(0)) + "M";
    }
    return trim((number / 1000000000).toFixed(1)) + "B";
  }

  /** "~352만" / "~3.5M" - empty when the game has no Steam data at all. */
  function estimateLabel(entry) {
    const sales = salesOf(entry);
    return sales > 0 ? "~" + formatCount(sales) : "";
  }

  function reviewsLabel(entry) {
    const reviews = reviewsOf(entry);
    return reviews > 0 ? formatCount(reviews) : "";
  }

  function estimateRange(entry) {
    const steam = steamOf(entry);
    if (!steam || !steam.est) return "";
    return formatCount(steam.est_low || 0) + " ~ " + formatCount(steam.est_high || 0);
  }

  function priceLabel(entry) {
    const steam = steamOf(entry);
    if (!steam) return "";
    if (steam.is_free) return t("steam.free");
    const price = Number(steam.price_usd);
    if (!Number.isFinite(price) || price <= 0) return "";
    return "$" + price.toFixed(2);
  }

  function qualityRows(quality) {
    const q = quality || {};
    return ["qa", "scope", "freshness", "open_source", "completeness"].map(function (key) {
      const value = Math.max(0, Math.min(1, Number(q[key] || 0)));
      return {
        key: key,
        label: t("quality." + key),
        value: value,
        percent: Math.round(value * 100),
        weight: WEIGHTS[key]
      };
    });
  }

  function ringGeometry(score, radius) {
    const r = radius || 26;
    const circumference = 2 * Math.PI * r;
    const clamped = Math.max(0, Math.min(100, Number(score) || 0));
    return {
      radius: r,
      circumference: Number(circumference.toFixed(2)),
      offset: Number((circumference * (1 - clamped / 100)).toFixed(2)),
      percent: clamped
    };
  }

  function bandRows() {
    return ["official", "playable", "partial", "alpha", "prototype", "abandoned", "none", "unknown"].map(
      function (status) {
        return {
          status: status,
          label: statusLabel(status),
          range: BAND_RANGES[status][0] + "–" + BAND_RANGES[status][1],
          tone: bucketOf(status)
        };
      }
    );
  }

  function aggregate(entries) {
    const buckets = { playable: 0, beta: 0, early: 0, stalled: 0 };
    let playable = 0;
    entries.forEach(function (entry) {
      const bucket = bucketOf(entry.status);
      buckets[bucket] += 1;
      if (bucket === "playable") playable += 1;
    });
    return { total: entries.length, playable: playable, buckets: buckets };
  }

  global.CoopScore = {
    BUCKETS: BUCKETS,
    SCOPE_KEYS: SCOPE_KEYS,
    WEIGHTS: WEIGHTS,
    BAND_RANGES: BAND_RANGES,
    bucketOf: bucketOf,
    statusLabel: statusLabel,
    bucketLabel: bucketLabel,
    networkingLabel: networkingLabel,
    kindLabel: kindLabel,
    qaLabel: qaLabel,
    openSourceLabel: openSourceLabel,
    scopeLabel: scopeLabel,
    scopeValueLabel: scopeValueLabel,
    scopeTone: scopeTone,
    scoreTone: scoreTone,
    formatAgo: formatAgo,
    formatActivityDate: formatActivityDate,
    formatDate: formatDate,
    showPlayers: showPlayers,
    showGameName: showGameName,
    normalise: normalise,
    matchesQuery: matchesQuery,
    matchesFilters: matchesFilters,
    sortEntries: sortEntries,
    interleaveByGame: interleaveByGame,
    salesOf: salesOf,
    reviewsOf: reviewsOf,
    steamOf: steamOf,
    formatCount: formatCount,
    estimateLabel: estimateLabel,
    reviewsLabel: reviewsLabel,
    estimateRange: estimateRange,
    priceLabel: priceLabel,
    qualityRows: qualityRows,
    ringGeometry: ringGeometry,
    bandRows: bandRows,
    aggregate: aggregate
  };
})(window);

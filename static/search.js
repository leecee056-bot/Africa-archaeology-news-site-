/**
 * Progressive enhancement: search, theme, sticky header, rails, mobile nav.
 * Without this script the full page remains readable and linked.
 */
(function () {
  "use strict";

  var root = document.documentElement;
  var THEME_KEY = "ana-theme";
  var DEBOUNCE_MS = 160;

  function $(sel, ctx) {
    return (ctx || document).querySelector(sel);
  }

  function $all(sel, ctx) {
    return Array.prototype.slice.call((ctx || document).querySelectorAll(sel));
  }

  /* —— Theme + reading mode —— */
  var THEME_VALUES = { light: 1, dark: 1, system: 1, "dig-lamp": 1 };
  var READING_KEY = "ana-reading";
  var READING_VALUES = { screen: 1, paper: 1, eink: 1 };
  var READING_LABELS = {
    screen: "Screen (full color)",
    paper: "Paper",
    eink: "E-ink (low distraction)",
  };
  var THEME_LABELS = {
    system: "Match device",
    light: "Light",
    dark: "Dark",
    "dig-lamp": "Dig lamp",
  };

  function announcePrefs(message) {
    var live = $("[data-prefs-status]");
    if (live) live.textContent = message || "";
  }

  function applyTheme(mode) {
    var value = THEME_VALUES[mode] ? mode : "system";
    root.setAttribute("data-theme", value);
    try {
      localStorage.setItem(THEME_KEY, value);
    } catch (e) {}
    var select = $("[data-theme-select]");
    if (select && select.value !== value) {
      select.value = value;
    }
    var meta = $('meta[name="theme-color"]');
    if (meta) {
      meta.setAttribute(
        "content",
        value === "light" ? "#E1E0DA" : "#1E1A17"
      );
    }
  }

  function applyReading(mode) {
    var value = READING_VALUES[mode] ? mode : "screen";
    root.setAttribute("data-reading", value);
    try {
      localStorage.setItem(READING_KEY, value);
    } catch (e) {}
    var select = $("[data-reading-select]");
    if (select && select.value !== value) {
      select.value = value;
    }
  }

  (function initTheme() {
    var stored = null;
    try {
      stored = localStorage.getItem(THEME_KEY);
      if (stored === "epaper") {
        localStorage.setItem(READING_KEY, "eink");
        stored = "system";
        localStorage.setItem(THEME_KEY, stored);
      }
    } catch (e) {}
    applyTheme(stored || "system");
    var select = $("[data-theme-select]");
    if (select) {
      select.value = root.getAttribute("data-theme") || "system";
      select.addEventListener("change", function () {
        applyTheme(select.value);
        announcePrefs("Theme: " + (THEME_LABELS[select.value] || select.value));
      });
    }
  })();

  (function initReading() {
    var stored = null;
    try {
      stored = localStorage.getItem(READING_KEY);
      if (stored === "newspaper") stored = "paper";
      if (stored === "auto" || stored === "standard") stored = "screen";
    } catch (e) {}
    applyReading(stored || "screen");
    var select = $("[data-reading-select]");
    if (select) {
      select.value = root.getAttribute("data-reading") || "screen";
      select.addEventListener("change", function () {
        applyReading(select.value);
        announcePrefs("Reading mode: " + (READING_LABELS[select.value] || select.value));
      });
    }
  })();

  /* —— Relative times (absolute remains in HTML for no-JS) —— */
  (function initRelativeTimes() {
    function relLabel(date) {
      var diff = Date.now() - date.getTime();
      if (isNaN(diff)) return null;
      var mins = Math.round(diff / 60000);
      if (mins < 1) return "just now";
      if (mins < 60) return mins + "m ago";
      var hours = Math.round(mins / 60);
      if (hours < 48) return hours + "h ago";
      var days = Math.round(hours / 24);
      if (days < 14) return days + "d ago";
      return null;
    }
    $all(".item-meta time[datetime], .hero-kicker time[datetime], .rail-meta time[datetime]").forEach(
      function (el) {
        var raw = el.getAttribute("datetime");
        if (!raw) return;
        var date = new Date(raw);
        var label = relLabel(date);
        if (!label) return;
        if (!el.getAttribute("title")) {
          el.setAttribute("title", el.textContent.trim());
        }
        el.textContent = label;
      }
    );
  })();

  /* —— Keyboard shortcuts: / search, ? help —— */
  (function initShortcuts() {
    var panel = $("[data-shortcuts-panel]");
    var closeBtn = $("[data-shortcuts-close]");
    function openPanel() {
      if (!panel) return;
      panel.hidden = false;
    }
    function closePanel() {
      if (!panel) return;
      panel.hidden = true;
    }
    if (closeBtn) closeBtn.addEventListener("click", closePanel);
    if (panel) {
      panel.addEventListener("click", function (event) {
        if (event.target === panel) closePanel();
      });
    }
    document.addEventListener("keydown", function (event) {
      var tag = (event.target && event.target.tagName) || "";
      var typing =
        tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || event.target.isContentEditable;
      if (event.key === "Escape") {
        closePanel();
        return;
      }
      if (typing) return;
      if (event.key === "/") {
        event.preventDefault();
        var searchToggle = $("[data-search-toggle]");
        var searchPanel = $("[data-search-panel]");
        if (searchToggle && searchPanel) {
          searchToggle.setAttribute("aria-expanded", "true");
          searchPanel.hidden = false;
        }
        var input = $("#site-search-q");
        if (input) input.focus();
      } else if (event.key === "?" || (event.shiftKey && event.key === "/")) {
        event.preventDefault();
        openPanel();
      }
    });
  })();

  /* —— Search panel + sticky compact header —— */
  var header = $("[data-site-header]");
  var searchToggle = $("[data-search-toggle]");
  var searchPanel = $("[data-search-panel]");
  var navToggle = $("[data-nav-toggle]");
  var navDrawer = $("[data-nav-drawer]");

  function setExpanded(btn, panel, open) {
    if (!btn || !panel) return;
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    if (open) {
      panel.hidden = false;
    } else {
      panel.hidden = true;
    }
  }

  if (searchToggle && searchPanel) {
    searchToggle.addEventListener("click", function () {
      var open = searchToggle.getAttribute("aria-expanded") !== "true";
      setExpanded(searchToggle, searchPanel, open);
      if (open) {
        var input = $("#site-search-q");
        if (input) input.focus();
      }
    });
  }

  if (navToggle && navDrawer) {
    navToggle.addEventListener("click", function () {
      var open = navToggle.getAttribute("aria-expanded") !== "true";
      setExpanded(navToggle, navDrawer, open);
      document.body.classList.toggle("nav-open", open);
    });
  }

  if (header) {
    var compact = false;
    var compactPending = false;
    var syncCompact = function () {
      compactPending = false;
      var next = window.scrollY > 64;
      if (next === compact) return;
      compact = next;
      header.classList.toggle("is-compact", compact);
    };
    var onScroll = function () {
      if (compactPending) return;
      compactPending = true;
      window.requestAnimationFrame(syncCompact);
    };
    syncCompact();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* —— Sticky back-to-top —— */
  (function initBackToTop() {
    var btn = $("[data-back-to-top]");
    if (!btn) return;
    var sync = function () {
      var show = window.scrollY > 480;
      btn.hidden = false;
      btn.classList.toggle("is-visible", show);
    };
    sync();
    window.addEventListener("scroll", sync, { passive: true });
  })();

  /* —— Search / filter —— */
  var form = $("[data-site-search]");
  var input = form ? form.querySelector('input[type="search"]') : null;
  var select = form ? form.querySelector("[data-section-filter]") : null;
  var status = $("[data-search-status]");
  var clearBtn = $("[data-search-clear]");
  var suggestions = $("[data-search-suggestions]");
  var cards = $all(".item-card[data-section]");
  var debounceTimer = null;
  var placePage = $("[data-place-page]");

  // Only restore filters from the URL — never from sessionStorage on place/region
  // pages, so a prior homepage search cannot hide every card and trap the reader.
  try {
    var params = new URLSearchParams(window.location.search);
    var qParam = params.get("q") || "";
    var sectionParam = params.get("section") || "";
    if (!placePage && !qParam && !sectionParam) {
      try {
        qParam = sessionStorage.getItem("ana-search-q") || "";
        sectionParam = sessionStorage.getItem("ana-search-section") || "";
      } catch (err) {}
    }
    if (placePage) {
      try {
        sessionStorage.removeItem("ana-search-q");
        sessionStorage.removeItem("ana-search-section");
      } catch (err) {}
    }
    if (input && qParam) input.value = qParam;
    if (select && sectionParam) select.value = sectionParam;
    if ((qParam || sectionParam) && searchToggle && searchPanel) {
      setExpanded(searchToggle, searchPanel, true);
    }
  } catch (e) {}

  // Section pages: default section filter to current section.
  // Archive also embeds cross-section "past stories" — leave All sections so
  // those older hub items are not hidden by an archive-only default.
  var sectionPage = $(".section-page[data-section-scope]");
  if (sectionPage && select && !select.value && !placePage) {
    var scope = sectionPage.getAttribute("data-section-scope") || "";
    if (!(scope === "archive" && $(".past-stories"))) {
      select.value = scope;
    }
  }

  if (!form || !input || !cards.length) {
    // Still wire YouTube lightbox + hero below via fall-through helpers.
    initMediaAndHero();
    return;
  }

  function normalize(value) {
    return String(value || "")
      .toLowerCase()
      .replace(/\s+/g, " ")
      .trim();
  }

  function cardMatches(card, query, section) {
    var cardSection = card.getAttribute("data-section") || "";
    if (section && cardSection !== section) {
      return false;
    }
    if (!query) {
      return true;
    }
    var haystack = normalize(card.getAttribute("data-search") || card.textContent);
    return haystack.indexOf(query) !== -1;
  }

  function updateSectionBlocks() {
    var blocks = $all(".section-block, .latest-discoveries, .section-page");
    blocks.forEach(function (block) {
      var listItems = block.querySelectorAll("li");
      if (!listItems.length) {
        return;
      }
      var anyVisible = false;
      Array.prototype.forEach.call(listItems, function (li) {
        if (!li.hidden) {
          anyVisible = true;
        }
      });
      block.classList.toggle("is-filtered-empty", !anyVisible);
      var note = block.querySelector(".empty-filter-note");
      if (note) {
        note.hidden = anyVisible;
      }
    });
  }

  function syncClear() {
    if (!clearBtn) return;
    clearBtn.hidden = !input.value;
  }

  function applyFilter(pushUrl) {
    var query = normalize(input.value);
    var section = select ? String(select.value || "") : "";
    var shown = 0;
    var matchHints = [];

    cards.forEach(function (card) {
      var match = cardMatches(card, query, section);
      var row = card.closest("li") || card;
      row.hidden = !match;
      if (match) {
        shown += 1;
        if (query) {
          var src = normalize(card.querySelector(".source-name") && card.querySelector(".source-name").textContent);
          var title = normalize(card.querySelector(".item-title") && card.querySelector(".item-title").textContent);
          if (src.indexOf(query) !== -1) matchHints.push("source");
          else if (title.indexOf(query) !== -1) matchHints.push("title");
        }
      }
    });

    updateSectionBlocks();
    syncClear();

    if (status) {
      if (!query && !section) {
        status.textContent = "";
      } else {
        var label = shown === 1 ? "1 matching item" : shown + " matching items";
        var hint = "";
        if (query && matchHints.indexOf("source") !== -1 && matchHints.indexOf("title") === -1) {
          hint = " · matched source";
        }
        status.textContent = label + hint;
      }
    }

    if (suggestions) {
      suggestions.hidden = !(query && shown === 0);
    }

    if (pushUrl) {
      try {
        var url = new URL(window.location.href);
        if (query) url.searchParams.set("q", input.value.trim());
        else url.searchParams.delete("q");
        if (section) url.searchParams.set("section", section);
        else url.searchParams.delete("section");
        history.replaceState(null, "", url.pathname + url.search + url.hash);
      } catch (e) {}
      try {
        if (query) sessionStorage.setItem("ana-search-q", input.value.trim());
        else sessionStorage.removeItem("ana-search-q");
        if (section) sessionStorage.setItem("ana-search-section", section);
        else sessionStorage.removeItem("ana-search-section");
      } catch (e) {}
    }
  }

  function scheduleFilter() {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(function () {
      applyFilter(true);
    }, DEBOUNCE_MS);
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    applyFilter(true);
  });

  input.addEventListener("input", scheduleFilter);
  if (select) {
    select.addEventListener("change", function () {
      applyFilter(true);
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", function () {
      input.value = "";
      applyFilter(true);
      input.focus();
    });
  }

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.activeElement === input) {
      input.value = "";
      applyFilter(true);
      input.blur();
    }
  });

  $all("[data-suggest]").forEach(function (chip) {
    chip.addEventListener("click", function () {
      input.value = chip.getAttribute("data-suggest") || "";
      if (searchToggle && searchPanel) setExpanded(searchToggle, searchPanel, true);
      applyFilter(true);
      input.focus();
    });
  });

  /* —— Horizontal rails: peek chevrons + keyboard —— */
  $all("[data-rail]").forEach(function (rail) {
    var scroller = rail.querySelector("[data-rail-scroller]");
    var prev = rail.querySelector("[data-rail-prev]");
    var next = rail.querySelector("[data-rail-next]");
    if (!scroller) return;

    function updatePeek() {
      var max = scroller.scrollWidth - scroller.clientWidth - 4;
      rail.classList.toggle("rail-can-prev", scroller.scrollLeft > 4);
      rail.classList.toggle("rail-can-next", scroller.scrollLeft < max);
    }

    function scrollByDir(dir) {
      scroller.scrollBy({ left: dir * Math.max(180, scroller.clientWidth * 0.8), behavior: "smooth" });
    }

    if (prev) prev.addEventListener("click", function () { scrollByDir(-1); });
    if (next) next.addEventListener("click", function () { scrollByDir(1); });
    scroller.addEventListener("scroll", updatePeek, { passive: true });
    window.addEventListener("resize", updatePeek);
    updatePeek();

    scroller.addEventListener("keydown", function (event) {
      if (event.key === "ArrowRight") {
        event.preventDefault();
        scrollByDir(1);
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        scrollByDir(-1);
      }
    });
  });

  /* —— Density toggle —— */
  $all("[data-density]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var value = btn.getAttribute("data-density") || "comfortable";
      root.setAttribute("data-density", value);
      try {
        localStorage.setItem("ana-density", value);
      } catch (e) {}
      $all("[data-density]").forEach(function (other) {
        other.setAttribute(
          "aria-pressed",
          other.getAttribute("data-density") === value ? "true" : "false"
        );
      });
    });
  });

  /* —— Media filter chips —— */
  var mediaFilters = $("[data-media-filters]");
  if (mediaFilters) {
    mediaFilters.addEventListener("click", function (event) {
      var btn = event.target.closest("[data-media-filter]");
      if (!btn) return;
      var mode = btn.getAttribute("data-media-filter") || "";
      $all("[data-media-filter]", mediaFilters).forEach(function (chip) {
        chip.classList.toggle("is-active", chip === btn);
      });
      cards.forEach(function (card) {
        var kind = (card.getAttribute("data-kind") || "").toLowerCase();
        var title = normalize(card.getAttribute("data-search") || "");
        var show = true;
        if (mode === "podcast") {
          show = kind === "podcast";
        } else if (mode === "lecture") {
          show = kind === "video" && (title.indexOf("lecture") !== -1 || title.indexOf("talk") !== -1 || title.indexOf("seminar") !== -1);
          if (kind === "video" && !show) {
            // Keep unlabeled videos visible under Lectures as a soft default.
            show = title.indexOf("excavation") === -1 && title.indexOf("dig") === -1 && title.indexOf("film") === -1;
          }
        } else if (mode === "film") {
          show = kind === "video" && (title.indexOf("excavation") !== -1 || title.indexOf("dig") !== -1 || title.indexOf("film") !== -1 || title.indexOf("field") !== -1);
        }
        var row = card.closest("li") || card;
        if (mode) {
          row.hidden = !show;
        }
      });
      if (!mode) {
        applyFilter(true);
      } else {
        updateSectionBlocks();
      }
    });
  }

  /* —— Mobile filter sheet affordance —— */
  var sheetOpen = $("[data-filter-sheet-open]");
  var sheet = $("[data-filter-sheet]");
  var sheetClose = $("[data-filter-sheet-close]");
  function syncSheetButton() {
    if (!sheetOpen) return;
    sheetOpen.hidden = window.matchMedia("(min-width: 900px)").matches;
  }
  syncSheetButton();
  window.addEventListener("resize", syncSheetButton);
  if (sheetOpen && sheet) {
    sheetOpen.addEventListener("click", function () {
      sheet.hidden = false;
      if (searchToggle && searchPanel) setExpanded(searchToggle, searchPanel, true);
    });
  }
  if (sheetClose && sheet) {
    sheetClose.addEventListener("click", function () {
      sheet.hidden = true;
    });
  }

  /* —— Hide snippets preference —— */
  var hideSnippetsBtn = $("[data-hide-snippets]");
  function applyHideSnippets(on) {
    root.classList.toggle("hide-snippets", !!on);
    if (hideSnippetsBtn) {
      hideSnippetsBtn.setAttribute("aria-pressed", on ? "true" : "false");
    }
    try {
      localStorage.setItem("ana-hide-snippets", on ? "1" : "0");
    } catch (e) {}
  }
  try {
    applyHideSnippets(localStorage.getItem("ana-hide-snippets") === "1");
  } catch (e) {}
  if (hideSnippetsBtn) {
    hideSnippetsBtn.addEventListener("click", function () {
      applyHideSnippets(!root.classList.contains("hide-snippets"));
    });
  }

  /* —— One-time rail swipe hint —— */
  try {
    if (!localStorage.getItem("ana-rail-hint") && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      var firstRail = $("[data-rail-scroller]");
      if (firstRail) {
        firstRail.classList.add("rail-hint");
        localStorage.setItem("ana-rail-hint", "1");
        window.setTimeout(function () {
          firstRail.classList.remove("rail-hint");
        }, 1600);
      }
    }
  } catch (e) {}

  /* —— Mini fuzzy index for common typos —— */
  var ALIASES = { nuba: "nubia", nubia: "nubia", axum: "aksum", aksm: "aksum" };
  fetch("search-index.json")
    .then(function (res) {
      return res.ok ? res.json() : null;
    })
    .then(function (payload) {
      if (!payload || !payload.items || !input) return;
      input.addEventListener("keydown", function (event) {
        if (event.key !== "Enter") return;
        var q = normalize(input.value);
        var alias = ALIASES[q];
        if (alias && alias !== q) {
          input.value = alias;
          applyFilter(true);
        }
      });
    })
    .catch(function () {});

  applyFilter(false);
  initMediaAndHero();

  function initMediaAndHero() {
    /* —— YouTube lightbox (no autoplay) —— */
    function youtubeId(url) {
      var match = String(url || "").match(/(?:youtu\.be\/|v=|embed\/)([A-Za-z0-9_-]{6,})/);
      return match ? match[1] : null;
    }
    if (!$(".media-lightbox")) {
      var lightbox = document.createElement("div");
      lightbox.className = "media-lightbox";
      lightbox.setAttribute("hidden", "");
      lightbox.innerHTML =
        '<div class="media-lightbox-panel" role="dialog" aria-modal="true" aria-label="Video">' +
        '<button type="button" class="icon-btn" data-lightbox-close aria-label="Close">×</button>' +
        '<div class="media-lightbox-frame" data-lightbox-frame></div>' +
        '<p><a data-lightbox-fallback href="#" rel="noopener noreferrer" target="_blank">Open on YouTube ↗</a></p>' +
        "</div>";
      document.body.appendChild(lightbox);
      var lightboxFrame = lightbox.querySelector("[data-lightbox-frame]");
      var lightboxFallback = lightbox.querySelector("[data-lightbox-fallback]");
      function closeLightbox() {
        lightbox.hidden = true;
        if (lightboxFrame) lightboxFrame.innerHTML = "";
      }
      lightbox.addEventListener("click", function (event) {
        if (event.target === lightbox || event.target.closest("[data-lightbox-close]")) {
          closeLightbox();
        }
      });
      document.addEventListener("click", function (event) {
        var link = event.target.closest('a[href*="youtube.com"], a[href*="youtu.be"]');
        if (!link) return;
        if (link.closest("[data-item-expand]")) return;
        var id = youtubeId(link.getAttribute("href"));
        if (!id) return;
        event.preventDefault();
        if (lightboxFallback) lightboxFallback.setAttribute("href", link.getAttribute("href"));
        if (lightboxFrame) {
          lightboxFrame.innerHTML =
            '<iframe title="YouTube video" src="https://www.youtube-nocookie.com/embed/' +
            id +
            '?rel=0" allowfullscreen loading="lazy"></iframe>';
        }
        lightbox.hidden = false;
      });
    }

    /* —— Hero carousel: advance every few minutes (first slide works without JS) —— */
    var hero = $("[data-hero-carousel]");
    if (!hero || !hero.classList.contains("hero-is-carousel")) return;
    if (hero.getAttribute("data-carousel-ready") === "1") return;
    hero.setAttribute("data-carousel-ready", "1");
    var inputs = $all(".hero-slide-input", hero);
    var slides = $all("[data-hero-slide]", hero);
    if (inputs.length < 2) return;
    var intervalMs = parseInt(hero.getAttribute("data-hero-interval") || "180000", 10);
    if (!intervalMs || intervalMs < 60000) intervalMs = 180000;
    var reduceMotion =
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var timer = null;
    var paused = false;

    function syncAria() {
      var active = 0;
      inputs.forEach(function (el, index) {
        if (el.checked) active = index;
      });
      slides.forEach(function (slide, index) {
        slide.setAttribute("aria-hidden", index === active ? "false" : "true");
      });
    }

    function advance() {
      if (paused || document.hidden) return;
      var current = 0;
      inputs.forEach(function (el, index) {
        if (el.checked) current = index;
      });
      var next = (current + 1) % inputs.length;
      inputs[next].checked = true;
      syncAria();
    }

    function restart() {
      if (timer) window.clearInterval(timer);
      if (reduceMotion) return;
      timer = window.setInterval(advance, intervalMs);
    }

    inputs.forEach(function (el) {
      el.addEventListener("change", function () {
        syncAria();
        restart();
      });
    });
    var nav = $(".hero-carousel-nav", hero);
    if (nav) {
      nav.addEventListener("click", function () {
        paused = false;
        restart();
      });
    }
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) restart();
    });
    syncAria();
    restart();
  }
})();

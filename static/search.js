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

  /* —— Theme (light / dark / system) —— */
  function applyTheme(mode) {
    var value = mode === "light" || mode === "dark" || mode === "system" ? mode : "system";
    root.setAttribute("data-theme", value);
    try {
      localStorage.setItem(THEME_KEY, value);
    } catch (e) {}
    var select = $("[data-theme-select]");
    if (select && select.value !== value) {
      select.value = value;
    }
  }

  (function initTheme() {
    var stored = null;
    try {
      stored = localStorage.getItem(THEME_KEY);
    } catch (e) {}
    applyTheme(stored || "system");
    var select = $("[data-theme-select]");
    if (select) {
      select.value = root.getAttribute("data-theme") || "system";
      select.addEventListener("change", function () {
        applyTheme(select.value);
      });
    }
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
    var onScroll = function () {
      header.classList.toggle("is-compact", window.scrollY > 48);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* —— Search / filter —— */
  var form = $("[data-site-search]");
  if (!form) {
    return;
  }

  var input = form.querySelector('input[type="search"]');
  var select = form.querySelector("[data-section-filter]");
  var status = $("[data-search-status]");
  var clearBtn = $("[data-search-clear]");
  var suggestions = $("[data-search-suggestions]");
  var cards = $all(".item-card[data-section]");
  var debounceTimer = null;

  if (!input || !cards.length) {
    return;
  }

  // Open search panel if URL has ?q= or focus hash.
  try {
    var params = new URLSearchParams(window.location.search);
    var qParam = params.get("q");
    var sectionParam = params.get("section");
    if (qParam) input.value = qParam;
    if (sectionParam && select) select.value = sectionParam;
    if ((qParam || sectionParam) && searchToggle && searchPanel) {
      setExpanded(searchToggle, searchPanel, true);
    }
  } catch (e) {}

  // Section pages: default section filter to current section.
  var sectionPage = $(".section-page[data-section-scope]");
  if (sectionPage && select && !select.value) {
    select.value = sectionPage.getAttribute("data-section-scope") || "";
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

  applyFilter(false);
})();

/**
 * Progressive enhancement: keyword search + section filter.
 * Without this script the full page remains readable and linked.
 */
(function () {
  "use strict";

  var form = document.querySelector("[data-site-search]");
  if (!form) {
    return;
  }

  var input = form.querySelector('input[type="search"]');
  var select = form.querySelector("[data-section-filter]");
  var status = document.querySelector("[data-search-status]");
  var cards = Array.prototype.slice.call(document.querySelectorAll(".item-card[data-section]"));

  if (!input || !cards.length) {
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
    var blocks = document.querySelectorAll(".section-block, .latest-discoveries, .section-page");
    Array.prototype.forEach.call(blocks, function (block) {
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

  function applyFilter() {
    var query = normalize(input.value);
    var section = select ? String(select.value || "") : "";
    var shown = 0;

    cards.forEach(function (card) {
      var match = cardMatches(card, query, section);
      var row = card.closest("li") || card;
      row.hidden = !match;
      if (match) {
        shown += 1;
      }
    });

    updateSectionBlocks();

    if (status) {
      if (!query && !section) {
        status.textContent = "";
      } else {
        status.textContent =
          shown === 1 ? "1 matching item" : shown + " matching items";
      }
    }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    applyFilter();
  });

  input.addEventListener("input", applyFilter);
  if (select) {
    select.addEventListener("change", applyFilter);
  }
})();

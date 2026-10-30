/* SpendScope - shared behaviour: theme, sidebar, flash dismiss, entrance motion,
   count-up figures, utilisation bars, sortable tables. */
(function () {
  "use strict";

  var root = document.documentElement;
  root.classList.replace("no-js", "js");

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Deferred scripts run once the document is parsed, so the stagger is set before first paint.
  document.querySelectorAll(".reveal").forEach(function (el, i) {
    el.style.setProperty("--reveal-i", i);
  });

  document.addEventListener("DOMContentLoaded", function () {
    initTheme();
    initSidebar();
    initFlash();
    initUtilisationBars();
    initCountUp();
    document.querySelectorAll("table[data-sortable]").forEach(initSortableTable);
  });

  /* ---------- Theme ----------
     The server renders data-theme from a cookie, so there's no flash of the wrong theme.
     With no cookie the OS preference applies via CSS. */
  function currentTheme() {
    var explicit = root.getAttribute("data-theme");
    if (explicit) return explicit;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }

  function applyTheme(theme) {
    root.setAttribute("data-theme", theme);
    document.cookie = "theme=" + theme + "; path=/; max-age=31536000; SameSite=Lax";
    document.dispatchEvent(new CustomEvent("spendscope:themechange", { detail: { theme: theme } }));
  }

  function initTheme() {
    var toggle = document.querySelector("[data-theme-toggle]");
    if (!toggle) return;

    function syncLabel() {
      var next = currentTheme() === "dark" ? "light" : "dark";
      toggle.setAttribute("aria-label", "Switch to " + next + " theme");
    }
    syncLabel();

    toggle.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";

      if (reduceMotion || !document.startViewTransition) {
        applyTheme(next);
        syncLabel();
        return;
      }

      // Circular reveal expanding from the toggle button.
      var rect = toggle.getBoundingClientRect();
      var x = rect.left + rect.width / 2;
      var y = rect.top + rect.height / 2;
      var radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));

      var transition = document.startViewTransition(function () {
        applyTheme(next);
        syncLabel();
      });
      transition.ready.then(function () {
        root.animate(
          { clipPath: ["circle(0px at " + x + "px " + y + "px)", "circle(" + radius + "px at " + x + "px " + y + "px)"] },
          { duration: 550, easing: "cubic-bezier(0.4, 0, 0.2, 1)", pseudoElement: "::view-transition-new(root)" }
        );
      });
    });

    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", function () {
      if (!root.getAttribute("data-theme")) {
        syncLabel();
        document.dispatchEvent(new CustomEvent("spendscope:themechange", { detail: { theme: currentTheme() } }));
      }
    });
  }

  /* ---------- Off-canvas navigation (tablet widths) ---------- */
  function initSidebar() {
    var sidebar = document.getElementById("sidebar");
    var toggle = document.querySelector("[data-sidebar-toggle]");
    var backdrop = document.querySelector(".sidebar-backdrop");
    if (!sidebar || !toggle) return;

    function setOpen(open, restoreFocus) {
      sidebar.classList.toggle("is-open", open);
      toggle.setAttribute("aria-expanded", String(open));
      if (backdrop) backdrop.hidden = !open;
      document.body.classList.toggle("has-sidebar-open", open);
      if (open) {
        var current = sidebar.querySelector("[aria-current='page']") || sidebar.querySelector("a");
        if (current) current.focus();
      } else if (restoreFocus) {
        toggle.focus();
      }
    }

    toggle.addEventListener("click", function () { setOpen(true); });
    document.querySelectorAll("[data-sidebar-close]").forEach(function (el) {
      el.addEventListener("click", function () { setOpen(false, true); });
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && sidebar.classList.contains("is-open")) setOpen(false, true);
    });
    window.matchMedia("(min-width: 1025px)").addEventListener("change", function (mq) {
      if (mq.matches) setOpen(false);
    });
  }

  /* ---------- Dismissible flash messages ---------- */
  function initFlash() {
    document.addEventListener("click", function (event) {
      var button = event.target.closest("[data-dismiss='flash']");
      if (!button) return;
      var flash = button.closest(".flash");
      var stack = flash.parentNode;

      function remove() {
        flash.remove();
        if (stack && stack.classList.contains("flash-stack") && !stack.children.length) stack.remove();
        document.getElementById("main").focus();
      }

      if (reduceMotion) return remove();
      flash.classList.add("is-leaving");
      flash.addEventListener("animationend", remove, { once: true });
    });
  }

  /* ---------- Bars: width via CSSOM, which the CSP allows (unlike style="" attributes) ---------- */
  function initUtilisationBars() {
    var bars = document.querySelectorAll("[data-util]");
    // Let the entrance animation start first, then grow the bars one after another.
    setTimeout(function () {
      bars.forEach(function (bar, i) {
        var pct = Math.max(0, Math.min(100, Number(bar.dataset.util) || 0));
        if (!reduceMotion) bar.style.transitionDelay = (i * 40) + "ms";
        bar.style.width = pct + "%";
      });
    }, reduceMotion ? 0 : 250);
  }

  /* ---------- Count-up figures. Server renders the final value; JS only animates towards it. ---------- */
  function initCountUp() {
    if (reduceMotion) return;
    var gbp = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
    var plain = new Intl.NumberFormat("en-GB");

    document.querySelectorAll("[data-count]").forEach(function (el) {
      var target = Number(el.dataset.count);
      if (!isFinite(target)) return;
      var format = el.dataset.format === "gbp" ? gbp.format : plain.format;
      var duration = 1400;
      var start = null;

      // Reserve the final width so surrounding layout doesn't shift while counting.
      el.style.display = "inline-block";
      el.style.minWidth = el.getBoundingClientRect().width + "px";

      function frame(now) {
        if (start === null) start = now;
        var t = Math.min(1, (now - start) / duration);
        var eased = 1 - Math.pow(1 - t, 4);
        el.textContent = format(Math.round(target * eased));
        if (t < 1) requestAnimationFrame(frame);
      }
      el.textContent = format(0);
      setTimeout(function () { requestAnimationFrame(frame); }, 200);
    });
  }

  /* ---------- Click-to-sort columns. Cells may carry data-sort-value; headers declare data-sort-type. ---------- */
  function initSortableTable(table) {
    var tbody = table.tBodies[0];
    var headers = Array.prototype.slice.call(table.querySelectorAll("th[data-sort-type]"));
    var status = table.parentNode.querySelector("[data-sort-status]");

    headers.forEach(function (th) {
      th.querySelector(".sort-btn").addEventListener("click", function () {
        var current = th.getAttribute("aria-sort");
        var direction = current === "ascending" ? "descending"
          : current === "descending" ? "ascending"
          : (th.dataset.sortFirst || "ascending");

        headers.forEach(function (h) { h.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", direction);

        var index = th.cellIndex;
        var numeric = th.dataset.sortType === "number";
        var sign = direction === "ascending" ? 1 : -1;
        var rows = Array.prototype.slice.call(tbody.rows);

        rows.sort(function (a, b) {
          var x = sortValue(a.cells[index]);
          var y = sortValue(b.cells[index]);
          return sign * (numeric ? Number(x) - Number(y) : x.localeCompare(y, "en-GB", { sensitivity: "base" }));
        });

        // Animate rows from their old to new positions (FLIP).
        var before = new Map(rows.map(function (r) { return [r, r.getBoundingClientRect().top]; }));
        rows.forEach(function (row) { tbody.appendChild(row); });
        if (!reduceMotion) {
          rows.forEach(function (row) {
            var delta = before.get(row) - row.getBoundingClientRect().top;
            if (delta) {
              row.animate(
                [{ transform: "translateY(" + delta + "px)" }, { transform: "translateY(0)" }],
                { duration: 380, easing: "cubic-bezier(0.2, 0.7, 0.2, 1)" }
              );
            }
          });
        }

        if (status) status.textContent = "Sorted by " + th.textContent.trim() + ", " + direction + ".";
      });
    });
  }

  function sortValue(cell) {
    return cell.dataset.sortValue !== undefined ? cell.dataset.sortValue : cell.textContent.trim();
  }
})();

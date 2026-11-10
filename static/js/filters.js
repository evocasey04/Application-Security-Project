/* SpendScope - filter forms on the Vendors and Renewals pages.
   Without JS the forms work with their Apply button. With JS, selects and checkboxes
   apply on change, the search box applies after a short pause, and Apply is hidden. */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("form[data-autosubmit]").forEach(function (form) {
      form.querySelectorAll("[data-autosubmit-hide]").forEach(function (el) { el.hidden = true; });

      if (form.hasAttribute("data-swap")) initSwap(form);

      form.querySelectorAll("select, input[type='checkbox']").forEach(function (el) {
        el.addEventListener("change", function () { form.requestSubmit(); });
      });

      var search = form.querySelector("input[type='search']");
      if (!search) return;
      var timer = null;
      var last = search.value;
      search.addEventListener("input", function () {
        clearTimeout(timer);
        timer = setTimeout(function () {
          if (search.value.trim() !== last.trim()) form.requestSubmit();
        }, 450);
      });

      // Keep the caret in the search box after the page reloads with results.
      if (search.value && document.referrer.split("?")[0] === location.href.split("?")[0]) {
        search.focus();
        search.setSelectionRange(search.value.length, search.value.length);
      }
    });
  });

  /* Forms marked data-swap fetch the filtered page and replace only its [data-region]
     parts, so the rest of the page (and its entrance animations) doesn't replay.
     Any failure, or a redirect such as an expired session, falls back to a normal page load. */
  function initSwap(form) {
    var pending = null;

    function load(url) {
      if (pending) pending.abort();
      pending = new AbortController();
      document.body.classList.add("is-updating");

      fetch(url, { signal: pending.signal, credentials: "same-origin" })
        .then(function (response) {
          if (!response.ok || response.redirected) throw new Error("fallback");
          return response.text();
        })
        .then(function (html) {
          var next = new DOMParser().parseFromString(html, "text/html");
          document.querySelectorAll("[data-region]").forEach(function (region) {
            var fresh = next.querySelector('[data-region="' + region.dataset.region + '"]');
            if (!fresh) return;
            fresh.querySelectorAll(".reveal").forEach(function (el) { el.classList.remove("reveal"); });
            region.innerHTML = fresh.innerHTML;
          });
          syncControls(next);
          history.replaceState(null, "", url);
          document.body.classList.remove("is-updating");
        })
        .catch(function (error) {
          if (error.name === "AbortError") return;
          location.href = url;
        });
    }

    // Clear links reset the controls, so copy their values back from the fetched form.
    function syncControls(next) {
      var fresh = next.querySelector('form[action="' + form.getAttribute("action") + '"]');
      if (!fresh) return;
      Array.prototype.forEach.call(form.elements, function (el) {
        var match = el.name && fresh.elements.namedItem(el.name);
        if (!match) return;
        if (el.type === "checkbox") el.checked = match.checked;
        else if (el !== document.activeElement) el.value = match.value;
      });
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var params = new URLSearchParams(new FormData(form));
      Array.from(params.keys()).forEach(function (key) {
        if (!params.get(key)) params.delete(key);
      });
      var query = params.toString();
      load(form.action.split("?")[0] + (query ? "?" + query : ""));
    });

    document.addEventListener("click", function (event) {
      var link = event.target.closest("a[data-swap-link]");
      if (!link || event.metaKey || event.ctrlKey || event.shiftKey) return;
      event.preventDefault();
      load(link.href);
    });
  }
})();

/* SpendScope - filter forms on the Vendors and Renewals pages.
   Without JS the forms work with their Apply button. With JS, selects and checkboxes
   apply on change, the search box applies after a short pause, and Apply is hidden. */
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("form[data-autosubmit]").forEach(function (form) {
      form.querySelectorAll("[data-autosubmit-hide]").forEach(function (el) { el.hidden = true; });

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
})();

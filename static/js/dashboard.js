/* SpendScope - dashboard charts. Data comes from each canvas's data-chart attribute (JSON). */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var money = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
  var compact = new Intl.NumberFormat("en-GB", {
    style: "currency", currency: "GBP", notation: "compact", maximumFractionDigits: 0
  });

  document.addEventListener("DOMContentLoaded", function () {
    if (typeof Chart === "undefined") return;
    // Wait for the web fonts so Chart.js measures labels with the final font.
    var fontsReady = document.fonts ? document.fonts.ready : Promise.resolve();
    fontsReady.then(function () {
      var category = renderCategoryChart();
      renderSparkline();
      document.addEventListener("spendscope:themechange", function () {
        if (category) restyleCategoryChart(category);
      });
    });
  });

  function token(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function readPayload(canvas) {
    try {
      return JSON.parse(canvas.dataset.chart);
    } catch (err) {
      return null;
    }
  }

  function horizontalGradient(chart) {
    var area = chart.chartArea;
    if (!area) return token("--accent");
    var g = chart.ctx.createLinearGradient(area.left, 0, area.right, 0);
    g.addColorStop(0, token("--accent-grad-from"));
    g.addColorStop(1, token("--accent-grad-to"));
    return g;
  }

  /* ---------- Spend by category: horizontal bars that grow in one after another ---------- */
  function renderCategoryChart() {
    var canvas = document.getElementById("category-chart");
    if (!canvas) return null;
    var payload = readPayload(canvas);
    if (!payload) return null;

    var total = payload.values.reduce(function (sum, v) { return sum + v; }, 0);
    Chart.defaults.font.family = token("--font");
    Chart.defaults.font.size = 12;

    var chart = new Chart(canvas, {
      type: "bar",
      data: {
        labels: payload.labels,
        datasets: [{
          label: "Annual spend",
          data: payload.values,
          backgroundColor: function (ctx) { return horizontalGradient(ctx.chart); },
          hoverBackgroundColor: function () { return token("--accent-hover"); },
          borderRadius: 6,
          borderSkipped: false,
          maxBarThickness: 22
        }]
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        layout: { padding: { left: 6 } },
        animation: reduceMotion ? false : {
          duration: 900,
          easing: "easeOutQuart",
          delay: function (ctx) {
            return ctx.type === "data" && ctx.mode === "default" ? 300 + ctx.dataIndex * 70 : 0;
          }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            padding: 10,
            displayColors: false,
            titleFont: { weight: "600" },
            bodyFont: { family: token("--font-mono") },
            callbacks: {
              label: function (ctx) {
                var share = total ? Math.round((ctx.parsed.x / total) * 100) : 0;
                return money.format(ctx.parsed.x) + " · " + share + "% of spend";
              }
            }
          }
        },
        scales: {
          x: {
            beginAtZero: true,
            border: { display: false },
            grid: {},
            ticks: {
              font: { family: token("--font-mono"), size: 11 },
              callback: function (value) { return compact.format(value); }
            }
          },
          y: {
            border: { display: false },
            grid: { display: false },
            ticks: {}
          }
        }
      }
    });
    restyleCategoryChart(chart);
    return chart;
  }

  // Re-read theme tokens; called on load and whenever the theme changes.
  function restyleCategoryChart(chart) {
    chart.options.scales.x.grid.color = token("--border");
    chart.options.scales.x.ticks.color = token("--text-muted");
    chart.options.scales.y.ticks.color = token("--text");
    chart.options.plugins.tooltip.backgroundColor = token("--sidebar-bg");
    chart.update("none");
  }

  /* ---------- Monthly spend sparkline in the (always dark) pulse panel ---------- */
  function renderSparkline() {
    var canvas = document.getElementById("spend-spark");
    if (!canvas) return;
    var payload = readPayload(canvas);
    if (!payload) return;

    var line = "#5eead4";
    var last = payload.values.length - 1;

    new Chart(canvas, {
      type: "line",
      data: {
        labels: payload.labels,
        datasets: [{
          data: payload.values,
          borderColor: line,
          borderWidth: 2.5,
          tension: 0.42,
          fill: true,
          backgroundColor: function (ctx) {
            var area = ctx.chart.chartArea;
            if (!area) return "transparent";
            var g = ctx.chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
            g.addColorStop(0, "rgba(94, 234, 212, 0.35)");
            g.addColorStop(1, "rgba(94, 234, 212, 0)");
            return g;
          },
          pointRadius: function (ctx) { return ctx.dataIndex === last ? 4 : 0; },
          pointBackgroundColor: line,
          pointBorderColor: "#0b1a33",
          pointBorderWidth: 2,
          pointHoverRadius: 5
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        layout: { padding: { left: 0, right: 14, top: 8, bottom: 0 } },
        interaction: { mode: "index", intersect: false },
        animation: reduceMotion ? false : {
          duration: 1200,
          easing: "easeOutCubic",
          delay: function (ctx) { return ctx.type === "data" ? 200 + ctx.dataIndex * 45 : 0; }
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "rgba(7, 13, 25, 0.92)",
            borderColor: "rgba(94, 234, 212, 0.35)",
            borderWidth: 1,
            padding: 10,
            displayColors: false,
            bodyFont: { family: token("--font-mono") },
            callbacks: {
              label: function (ctx) { return money.format(ctx.parsed.y) + " this month"; }
            }
          }
        },
        scales: {
          x: { display: false },
          y: { display: false, grace: "15%" }
        }
      }
    });
  }
})();

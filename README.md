# SpendScope (UI prototype)

Vendor cost intelligence dashboard - Flask + Jinja2, plain CSS/JS, Chart.js. All data is synthetic.

**Stage 2 (this build):** database, login, base layout, design system, dashboard. Other nav pages render a placeholder.

## Run

```
pip install -r requirements.txt
cp .env.example .env          # then set SPENDSCOPE_SECRET_KEY and SPENDSCOPE_SEED_PASSWORD
python -m scripts.seed        # builds the database; deletes any existing data
python app.py
```

Open http://127.0.0.1:5057 (port 5000 is often reserved on Windows) and sign in with an account from
[DATA.md](DATA.md), using the password you set as `SPENDSCOPE_SEED_PASSWORD`. Log in as a different account to see each role.

To run the tests: `pip install -r requirements-dev.txt`, then `python -m pytest`.

## Structure

```
app.py                 routes, login/logout, CSRF check, security headers
auth.py                password checking, account lockout, safe redirects
models.py              database tables, department-scoped vendor queries
data.py                seed + base date, roles, synthetic data, risk/recoverable-spend rules
scripts/seed.py        rebuilds the database from data.py
tests/                 auth, RBAC, IDOR and data tests
icons.py               inline SVG icon paths
templates/
  base.html            layout shell (sidebar + topbar + flash + content)
  partials/            _sidebar, _topbar, _flash
  macros/ui.html       icon, risk_badge, kpi_card, utilisation, empty_state, flash_message, field
  dashboard.html, login.html, placeholder.html, error.html
static/css/app.css     design tokens + all styles
static/js/app.js       sidebar, flash dismiss, utilisation bars, sortable tables
static/js/dashboard.js Chart.js spend-by-category chart
static/vendor, fonts   Chart.js 4.4.7 and Inter, self-hosted
```

## Design decisions

- **Strict CSP, nothing inline.** `script-src 'self'; style-src 'self'`. Chart data is passed as
  JSON in a `data-chart` attribute. Bar widths are set through the CSSOM, which CSP allows, not through `style=""`.
- **Self-hosted Chart.js and Inter.** No CDN, so the CSP needs no third-party origins and no SRI hashes.
- **Risk is never colour-only.** Each risk badge has an icon (triangle, circle or tick) plus a word,
  and screen readers hear "High risk". Traffic-light colours are used only for risk and status messages.
- **Rule-based risk** (`data.py`). Risk is **High** when the contract renews within 60 days, or its
  auto-renew notice deadline falls within 30 days, *and* utilisation is under 70%. Risk is **Medium**
  when the contract renews within 120 days *or* utilisation is under 70%. Everything else is **Low**.
  Each renewal row shows the reason for its rating.
- **Recoverable spend** = unused share of annual cost, counted only for vendors under 70% utilisation.
  The tick on each utilisation bar marks that 70% line, and under-threshold bars turn slate grey.
- **A fourth KPI** ("Renewals in 90 days") was added alongside the three requested.
- **Role-adaptive UI.** Nav items, action buttons and table columns are filtered by permission.
  Hiding them is not the access control: every route also checks the user's permission on the server.
- **Department scoping is enforced on the server**, including `/vendors/<id>`. That stops one
  department owner reading another department's vendor by changing the ID in the URL (an IDOR flaw).
- **Roles are data.** Roles and permissions are database rows and the code only checks permissions,
  so roles can be added, removed or merged without code changes. See [DATA.md](DATA.md).
- **Login.** Passwords are stored as scrypt hashes. A failed login gives the same message whether or not the
  username exists, and takes the same work. Five failures lock an account for 15 minutes.
- **Sessions.** Every route needs a login unless explicitly listed. Sessions end after 30 idle minutes,
  login issues a new session and CSRF token, and logging out invalidates old cookies on the server.
  `?next=` only accepts same-site paths, so it can't be used as an open redirect.
- **Accessibility.** Skip link, landmarks, `aria-current` nav, visible `:focus-visible` rings,
  sortable headers as buttons with `aria-sort` plus a live-region announcement,
  the chart has an `aria-label` and a "View as table" fallback, and reduced motion is respected.
- **Responsive.** The KPI grid goes from 4 to 2 to 1 columns. Below 1024px the sidebar becomes an
  off-canvas drawer, but only when JS is running, so without JS the nav stays visible.

## Assumptions

- Currency GBP, UK date format, financial year 2026/27. The year-on-year trend figure is synthetic.
- Renewal risk is calculated from a fixed date (`data.BASE_DATE`) so results are reproducible.
- Session cookies are HttpOnly + SameSite=Lax; set `SPENDSCOPE_SECURE_COOKIES=1` behind HTTPS and
  `SPENDSCOPE_SECRET_KEY` for a stable key.

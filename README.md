# SpendScope

Vendor cost intelligence dashboard - Flask + Jinja2, plain CSS/JS, Chart.js. All data is synthetic.

**v0 - AI-developed baseline.** A working app *before* any dedicated security hardening: login, four roles,
vendors (CRUD), users (CRUD), dashboard, renewals board, import and audit pages. Security controls are
added in `v1` from the documented security requirements, then tested and fixed in `v2`.

The first AI generation added security controls nobody had asked for yet (CSRF, CSP, lockout, IDOR scoping,
session revocation). To keep v0 an honest pre-hardening baseline, those were removed in the
"Strip unrequested security controls" commit. The earlier hardened code is still in this branch's history.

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
app.py                 routes, login/logout, vendor and user forms
auth.py                password checking
models.py              database tables, vendor and user queries
data.py                seed + base date, roles, synthetic data, risk/recoverable-spend rules
scripts/seed.py        rebuilds the database from data.py
tests/                 login, roles, users and data tests
icons.py               inline SVG icon paths
templates/
  base.html            layout shell (sidebar + topbar + flash + content)
  partials/            _sidebar, _topbar, _flash
  macros/ui.html       icon, risk_badge, kpi_card, utilisation, empty_state, flash_message, field
  dashboard.html, login.html, placeholder.html, error.html
  vendors, vendor_*.html, users.html, user_*.html, renewals.html, import_csv.html, audit_log.html
static/css/app.css     design tokens + all styles
static/js/app.js       sidebar, flash dismiss, utilisation bars, sortable tables
static/js/dashboard.js Chart.js spend-by-category chart
static/vendor, fonts   Chart.js 4.4.7 and Inter, self-hosted
```

## Design decisions

- **Nothing inline.** No inline scripts or styles: chart data is passed as JSON in a `data-chart` attribute
  and bar widths are set from JS, so a strict CSP can be added later without template changes.
- **Self-hosted Chart.js and Inter.** No CDN, no third-party calls at runtime.
- **Risk is never colour-only.** Each risk badge has an icon (triangle, circle or tick) plus a word,
  and screen readers hear "High risk". Traffic-light colours are used only for risk and status messages.
- **Rule-based risk** (`data.py`). Risk is **High** when the contract renews within 60 days, or its
  auto-renew notice deadline falls within 30 days, *and* utilisation is under 70%. Risk is **Medium**
  when the contract renews within 120 days *or* utilisation is under 70%. Everything else is **Low**.
  Each renewal row shows the reason for its rating.
- **Recoverable spend** = unused share of annual cost, counted only for vendors under 70% utilisation.
  The tick on each utilisation bar marks that 70% line, and under-threshold bars turn slate grey.
- **A fourth KPI** ("Renewals in 90 days") was added alongside the three requested.
- **Role-adaptive UI.** Nav items, action buttons and table columns are filtered by permission, and
  each page also checks the user's permission on the server.
- **Department view.** Department owners' vendor lists, dashboard and renewals board show only their
  own department's vendors.
- **Roles are data.** Roles and permissions are database rows and the code only checks permissions,
  so roles can be added, removed or merged without code changes. See [DATA.md](DATA.md).
- **Login.** Passwords are hashed with Werkzeug's default (scrypt). Every page needs a login, and after
  signing in `?next=` returns you to the page you asked for. Logging out clears the session cookie.
- **Users.** Admins add, edit and delete accounts and set each one's role and department.
- **Accessibility.** Skip link, landmarks, `aria-current` nav, visible `:focus-visible` rings,
  sortable headers as buttons with `aria-sort` plus a live-region announcement,
  the chart has an `aria-label` and a "View as table" fallback, and reduced motion is respected.
- **Responsive.** The KPI grid goes from 4 to 2 to 1 columns. Below 1024px the sidebar becomes an
  off-canvas drawer, but only when JS is running, so without JS the nav stays visible.

## Assumptions

- Currency GBP, UK date format, financial year 2026/27. The year-on-year trend figure is synthetic.
- Renewal risk is calculated from a fixed date (`data.BASE_DATE`) so results are reproducible.
- Set `SPENDSCOPE_SECRET_KEY` in `.env`; otherwise a development default is used.
- After pulling this version, rebuild the database (`python -m scripts.seed`): the users table changed.

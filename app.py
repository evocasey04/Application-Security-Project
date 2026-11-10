"""SpendScope - vendor cost intelligence UI prototype.

Stage 2: database + login, on top of the stage 1 layout, dashboard,
vendors (CRUD) and renewals board. Other pages render a placeholder.
All data is synthetic.

Run:  python -m scripts.seed   (once, to build the database)
      python app.py            ->  http://127.0.0.1:5057
"""
import os
import secrets
import sys
from datetime import date, datetime, timedelta

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import inspect

import auth
import data
from icons import ICONS, RISK_META
import models
from models import User, db, get_vendor_for, vendors_for

load_dotenv()

IDLE_TIMEOUT = timedelta(minutes=30)
MAX_USERNAME_LENGTH = 80

# (group, [(endpoint, label, icon, required permission)])
NAV = [
    ("Overview", [
        ("dashboard", "Dashboard", "dashboard", None),
        ("vendors", "Vendors", "building", None),
        ("renewals", "Renewals", "calendar", None),
    ]),
    ("Data", [
        ("import_csv", "Import CSV", "upload", "import_csv"),
    ]),
    ("Administration", [
        ("users", "Users", "users", "manage_users"),
        ("audit_log", "Audit log", "audit", "view_audit"),
    ]),
]

# Pages built in later stages: (rule, endpoint, title, required permission)
PLACEHOLDERS = [
    ("/reports/export", "export_report", "Export report", "export"),
]

CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


THEMES = {"light", "dark"}  # anything else (or no cookie) follows the OS setting


def can(permission):
    return permission is None or g.user.can(permission)


def require(permission):
    if not can(permission):
        abort(403)


def parse_vendor_form(form):
    """Read and check the add/edit vendor form. Returns (values to redisplay, fields for models.py, errors)."""
    values = {
        "name": form.get("name", "").strip(),
        "category": form.get("category", ""),
        "department": form.get("department", ""),
        "annual_cost": form.get("annual_cost", "").strip().replace(",", "").lstrip("£"),
        "utilisation": form.get("utilisation", "").strip().rstrip("%"),
        "renewal_date": form.get("renewal_date", "").strip(),
        "auto_renew": form.get("auto_renew") == "on",
        "notice_days": form.get("notice_days", "").strip(),
    }
    errors = {}

    if not values["name"]:
        errors["name"] = "Enter the vendor name."
    elif len(values["name"]) > 80:
        errors["name"] = "Keep the name to 80 characters or fewer."

    if values["category"] not in data.CATEGORIES:
        errors["category"] = "Choose a category."
    if values["department"] not in data.DEPARTMENTS:
        errors["department"] = "Choose the department that owns this contract."

    def whole_number(key, label, low, high):
        try:
            number = int(values[key])
        except ValueError:
            errors[key] = f"Enter {label} as a whole number."
            return None
        if not low <= number <= high:
            errors[key] = f"Enter {label} between {low:,} and {high:,}."
            return None
        return number

    annual_cost = whole_number("annual_cost", "the annual cost", 0, 10_000_000)
    utilisation = whole_number("utilisation", "utilisation", 0, 100)
    notice_days = whole_number("notice_days", "the notice period", 0, 365)

    renewal_date = None
    try:
        renewal_date = date.fromisoformat(values["renewal_date"])
    except ValueError:
        errors["renewal_date"] = "Enter the renewal date, for example 31/03/2027."

    fields = None
    if not errors:
        fields = dict(
            name=values["name"], category=values["category"], department=values["department"],
            annual_cost=annual_cost, utilisation=utilisation, renewal_date=renewal_date,
            auto_renew=values["auto_renew"], notice_days=notice_days,
        )
    return values, fields, errors


def vendor_form_values(vendor=None):
    if vendor is None:
        return {"name": "", "category": "", "department": "", "annual_cost": "", "utilisation": "",
                "renewal_date": "", "auto_renew": True, "notice_days": "30"}
    return {
        "name": vendor.name, "category": vendor.category, "department": vendor.department.name,
        "annual_cost": str(vendor.annual_cost), "utilisation": str(vendor.utilisation),
        "renewal_date": vendor.renewal_date.isoformat(), "auto_renew": vendor.auto_renew,
        "notice_days": str(vendor.notice_days),
    }


def scope_label():
    if can("view_all"):
        return "All departments"
    return f"{g.user.department.name} department" if g.user.department else "No department"


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def load_session_user():
    user_id = session.get("user_id")
    user = db.session.get(User, user_id) if user_id is not None else None
    # A cookie from before the last logout no longer matches, so it can't be replayed.
    if user is None or session.get("session_version") != user.session_version:
        session.pop("user_id", None)
        session.pop("session_version", None)
        return None
    return user


def create_app(config=None):
    app = Flask(__name__)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.update(
        SECRET_KEY=os.environ.get("SPENDSCOPE_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SPENDSCOPE_SECURE_COOKIES") == "1",
        # Flask rejects a session cookie older than this, and each request renews it.
        PERMANENT_SESSION_LIFETIME=IDLE_TIMEOUT,
        SQLALCHEMY_DATABASE_URI=os.environ.get("SPENDSCOPE_DATABASE_URL")
        or "sqlite:///" + os.path.join(app.instance_path, "spendscope.db"),
    )
    app.config.update(config or {})
    db.init_app(app)

    app.jinja_env.globals.update(
        ICONS=ICONS,
        RISK_META=RISK_META,
        ROLE_LABELS={key: role["label"] for key, role in data.ROLES.items()},
    )
    app.jinja_env.filters["gbp"] = lambda value: f"£{value:,.0f}"
    app.jinja_env.filters["dmy"] = lambda d: f"{d.day} {d:%b %Y}"

    @app.before_request
    def load_user_and_check_csrf():
        if request.endpoint == "static":
            return
        g.user = load_session_user()

        if request.method == "POST":
            expected = session.get("_csrf", "")
            sent = request.form.get("csrf_token", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                abort(400)

        # Every route needs a login unless it is explicitly listed here.
        if g.user is None and request.endpoint != "login":
            next_url = request.full_path.rstrip("?") if request.method == "GET" and request.path != "/" else None
            return redirect(url_for("login", next=next_url))

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.endpoint != "static":
            # The back button must not show private pages after logging out.
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def inject_layout():
        layout = dict(
            csrf_token=csrf_token,
            # Rendered server-side so the page never flashes the wrong theme (no inline script needed).
            theme=request.cookies.get("theme") if request.cookies.get("theme") in THEMES else None,
        )
        if g.get("user") is None:
            return layout
        nav_groups = []
        for group, items in NAV:
            visible = [dict(endpoint=e, label=l, icon=i) for e, l, i, perm in items if can(perm)]
            if visible:
                nav_groups.append((group, visible))
        return dict(
            layout,
            current_user=g.user,
            role_label=g.user.role.label,
            can=can,
            nav_groups=nav_groups,
            org_name=data.ORG_NAME,
        )

    @app.route("/login", methods=["GET", "POST"])
    def login():
        next_url = request.values.get("next")
        if not auth.is_safe_next(next_url):
            next_url = None
        if g.user is not None:
            return redirect(next_url or url_for("dashboard"))
        if request.method == "GET":
            return render_template("login.html", next_url=next_url)

        username = request.form.get("username", "").strip().lower()[:MAX_USERNAME_LENGTH]
        user = auth.authenticate(username, request.form.get("password", ""))
        if user is None:
            return render_template("login.html", next_url=next_url, username=username, login_failed=True), 401

        session.clear()  # new session and CSRF token, so nothing set before login carries over
        session.permanent = True
        session["user_id"] = user.id
        session["session_version"] = user.session_version
        return redirect(next_url or url_for("dashboard"))

    @app.get("/")
    def index():
        return redirect(url_for("dashboard"))

    @app.get("/dashboard")
    def dashboard():
        vendors = vendors_for(g.user)
        summary = data.summarise(vendors)
        chart = {
            "labels": [name for name, _ in summary["categories"]],
            "values": [value for _, value in summary["categories"]],
        }
        hour = datetime.now().hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        return render_template(
            "dashboard.html",
            s=summary,
            table_vendors=summary["by_cost"][:10],
            chart=chart,
            greeting=greeting,
            scope=scope_label(),
            fy=data.FINANCIAL_YEAR,
            threshold=data.UNDERUSED_THRESHOLD,
            renewal_window=data.RENEWAL_WINDOW_DAYS,
        )

    # ---------- Vendors ----------

    def scoped_vendor_or_404(vendor_id):
        # A department owner must not reach another department's vendor by guessing IDs (IDOR).
        vendor = get_vendor_for(g.user, vendor_id)
        if vendor is None:
            abort(404)
        return vendor

    def render_vendor_form(values, errors, vendor=None):
        return render_template(
            "vendor_form.html",
            vendor=vendor,
            values=values,
            errors=errors,
            categories=data.CATEGORIES,
            departments=data.DEPARTMENTS,
        ), 400 if errors else 200

    @app.get("/vendors")
    def vendors():
        visible = vendors_for(g.user)
        filters = {
            "q": request.args.get("q", "")[:80],
            "category": request.args.get("category", ""),
            "department": request.args.get("department", "") if can("view_all") else "",
            "risk": request.args.get("risk", "") if request.args.get("risk") in RISK_META else "",
        }
        results = sorted(data.filter_vendors(visible, **filters), key=lambda v: v.name.lower())
        return render_template(
            "vendors.html",
            vendors=results,
            total_count=len(visible),
            filters=filters,
            filtered=any(filters.values()),
            categories=sorted({v.category for v in visible}),
            departments=sorted({v.department.name for v in visible}),
            results_cost=sum(v.annual_cost for v in results),
            results_recoverable=sum(v.recoverable for v in results),
            threshold=data.UNDERUSED_THRESHOLD,
            scope=scope_label(),
        )

    @app.route("/vendors/new", methods=["GET", "POST"])
    def vendor_new():
        require("manage_vendors")
        if request.method == "GET":
            return render_vendor_form(vendor_form_values(), {})
        values, fields, errors = parse_vendor_form(request.form)
        if errors:
            flash("Check the highlighted fields and try again.", "error")
            return render_vendor_form(values, errors)
        vendor = models.create_vendor(fields)
        flash(f"{vendor.name} was added.", "success")
        return redirect(url_for("vendor_detail", vendor_id=vendor.id))

    @app.get("/vendors/<int:vendor_id>")
    def vendor_detail(vendor_id):
        vendor = scoped_vendor_or_404(vendor_id)
        return render_template(
            "vendor_detail.html",
            v=vendor,
            threshold=data.UNDERUSED_THRESHOLD,
            horizon=data.RENEWAL_HORIZON_DAYS,
        )

    @app.route("/vendors/<int:vendor_id>/edit", methods=["GET", "POST"])
    def vendor_edit(vendor_id):
        require("manage_vendors")
        vendor = scoped_vendor_or_404(vendor_id)
        if request.method == "GET":
            return render_vendor_form(vendor_form_values(vendor), {}, vendor)
        values, fields, errors = parse_vendor_form(request.form)
        if errors:
            flash("Check the highlighted fields and try again.", "error")
            return render_vendor_form(values, errors, vendor)
        models.update_vendor(vendor, fields)
        flash(f"Changes to {fields['name']} were saved.", "success")
        return redirect(url_for("vendor_detail", vendor_id=vendor.id))

    @app.route("/vendors/<int:vendor_id>/delete", methods=["GET", "POST"])
    def vendor_delete(vendor_id):
        require("delete")
        vendor = scoped_vendor_or_404(vendor_id)
        if request.method == "GET":
            return render_template("vendor_delete.html", v=vendor)
        name = vendor.name
        models.delete_vendor(vendor)
        flash(f"{name} was deleted.", "success")
        return redirect(url_for("vendors"))

    # ---------- Renewals ----------

    @app.get("/renewals")
    def renewals():
        visible = vendors_for(g.user)
        filters = {
            "risk": request.args.get("risk", "") if request.args.get("risk") in RISK_META else "",
            "auto_renew": request.args.get("auto_renew") == "1",
        }
        shown = data.filter_vendors(visible, risk=filters["risk"])
        if filters["auto_renew"]:
            shown = [v for v in shown if v.auto_renew]

        upcoming = [v for v in shown if 0 <= v.renews_in <= data.RENEWAL_HORIZON_DAYS]
        columns = [c for c in data.renewal_board(shown) if c["key"] != "overdue" or c["vendors"]]
        notices = sorted((v for v in shown if v.notice_status == "due"), key=lambda v: v.days_to_notice)
        return render_template(
            "renewals.html",
            columns=columns,
            filters=filters,
            filtered=bool(filters["risk"] or filters["auto_renew"]),
            shown_count=len(shown),
            upcoming_count=len(upcoming),
            upcoming_value=sum(v.annual_cost for v in upcoming),
            upcoming_recoverable=sum(v.recoverable for v in upcoming),
            high_count=sum(1 for v in upcoming if v.risk == "high"),
            notices=notices,
            missed_count=sum(1 for v in shown if v.notice_status == "missed"),
            horizon=data.RENEWAL_HORIZON_DAYS,
            notice_window=data.NOTICE_WARNING_DAYS,
            board_preview=data.BOARD_PREVIEW_CARDS,
            as_of=data.BASE_DATE,  # day counts are fixed to this date, not today
            scope=scope_label(),
        )

    @app.get("/import_csv")
    @app.get("/import")
    @app.post("/import_csv")
    def import_csv():
        require("import_csv")
        if request.method == "POST":
            file_name = request.form.get("file_name") or "spend_import.csv"
            flash(f"{file_name} was queued for validation and import.", "success")
            return redirect(url_for("import_csv"))

        recent_sources = [
            {"name": "vendor_master_2026-11-09.csv", "status": "Validated", "rows": 1428, "time": "Today, 09:15"},
            {"name": "finance_spend_snapshot.csv", "status": "Imported", "rows": 975, "time": "Yesterday, 14:40"},
            {"name": "renewal_changes_2026-11-08.csv", "status": "Warnings", "rows": 312, "time": "Fri, 14:00"},
        ]
        return render_template(
            "import_csv.html",
            recent_sources=recent_sources,
            preview_rows=vendors_for(g.user)[:5],
        )

    @app.get("/users")
    def users():
        require("manage_users")
        return render_template("users.html", users=data.USER_DIRECTORY)

    @app.get("/audit_log")
    @app.get("/audit")
    def audit_log():
        require("view_audit")
        return render_template("audit_log.html", events=data.AUDIT_LOG)

    def make_placeholder(title, permission):
        def view():
            require(permission)
            return render_template("placeholder.html", page_title=title)
        return view

    for rule, endpoint, title, permission in PLACEHOLDERS:
        app.add_url_rule(rule, endpoint, make_placeholder(title, permission))

    @app.post("/logout")
    def logout():
        g.user.session_version += 1
        db.session.commit()
        session.clear()
        flash("You have been signed out.", "success")
        return redirect(url_for("login"))

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def error_page(error):
        messages = {
            400: ("Request could not be processed", "The form may have expired. Go back, refresh the page and try again."),
            403: ("You don't have access to this page", "Your role doesn't include this area. Ask an admin if you need access."),
            404: ("Page not found", "The page doesn't exist, or you don't have access to it."),
        }
        title, message = messages[error.code]
        return render_template("error.html", title=title, message=message, code=error.code), error.code

    return app


app = create_app()

if __name__ == "__main__":
    with app.app_context():
        if not inspect(db.engine).has_table("users"):
            sys.exit("The database hasn't been built yet. Run: python -m scripts.seed")
    app.run(debug=True, port=5057)  # 5000 is often reserved on Windows

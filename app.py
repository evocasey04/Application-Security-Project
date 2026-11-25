"""SpendScope - vendor cost intelligence app (v0 baseline).

Database + login, dashboard, vendors (CRUD), users (CRUD), renewals board,
import and audit pages. All data is synthetic.

Run:  python -m scripts.seed   (once, to build the database)
      python app.py            ->  http://127.0.0.1:5057
"""
import hmac
import os
import re
import secrets
import sys
import unicodedata
from datetime import date, datetime
from urllib.parse import urlsplit

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import inspect

import auth
import data
from icons import ICONS, RISK_META
import models
from models import User, db, get_user, get_vendor_for, vendors_for

load_dotenv()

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

THEMES = {"light", "dark"}  # anything else (or no cookie) follows the OS setting


def can(permission):
    return permission is None or g.user.can(permission)


def require(permission):
    if not can(permission):
        abort(403)


# ---------- Vendor input handling (SEC-05) ----------

VENDOR_NAME_MAX = 200  # under the 255-character column, and long enough for every seeded name
SEARCH_MAX = 80
WHOLE_NUMBER = re.compile(r"[0-9]{1,9}")  # ASCII digits only: no signs, spaces, underscores or other scripts
EARLIEST_RENEWAL = date(2000, 1, 1)
LATEST_RENEWAL = date(2099, 12, 31)


def has_control_characters(text):
    return any(unicodedata.category(ch) in ("Cc", "Cf") for ch in text)


def allowed_vendor_departments():
    """Departments the current user may put a vendor in: all with view_all, otherwise only their own."""
    if can("view_all"):
        return list(data.DEPARTMENTS)
    return [g.user.department.name] if g.user.department else []


def parse_vendor_form(form, departments):
    """Read and check the add/edit vendor form on the server (SEC-05).

    Only the fields listed here are read, so extra form fields are ignored.
    Returns (values to redisplay, fields for models.py, errors).
    """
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
    elif len(values["name"]) > VENDOR_NAME_MAX:
        errors["name"] = f"Keep the name to {VENDOR_NAME_MAX} characters or fewer."
    elif has_control_characters(values["name"]):
        errors["name"] = "Remove hidden or control characters from the name."
    elif "<" in values["name"] or ">" in values["name"]:
        errors["name"] = "Vendor names can't contain < or >."

    if values["category"] not in data.CATEGORIES:
        errors["category"] = "Choose a category."
    if values["department"] not in data.DEPARTMENTS:
        errors["department"] = "Choose the department that owns this contract."
    elif values["department"] not in departments:
        # The form only offers the user's own department; anything else was tampered with.
        errors["department"] = "You can only assign vendors to your own department."

    def whole_number(key, label, low, high):
        if not WHOLE_NUMBER.fullmatch(values[key]):
            errors[key] = f"Enter {label} as a whole number."
            return None
        number = int(values[key])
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
    else:
        if not EARLIEST_RENEWAL <= renewal_date <= LATEST_RENEWAL:
            errors["renewal_date"] = "Enter a renewal date between 2000 and 2099."
            renewal_date = None

    fields = None
    if not errors:
        fields = dict(
            name=values["name"], category=values["category"], department=values["department"],
            annual_cost=annual_cost, utilisation=utilisation, renewal_date=renewal_date,
            auto_renew=values["auto_renew"], notice_days=notice_days,
        )
    return values, fields, errors


def clean_search(text):
    """Search box: trimmed, length-limited, control characters removed."""
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf"))
    return text.strip()[:SEARCH_MAX]


def allowed_value(value, allowed):
    """A filter value is used only if it is one of the allowed options; anything else is ignored."""
    return value if value in allowed else ""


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


def parse_user_form(form, editing=None):
    """Read and check the add/edit user form. Returns (values to redisplay, fields for models.py, errors)."""
    values = {
        "username": form.get("username", "").strip().lower(),
        "name": form.get("name", "").strip(),
        "role": form.get("role", ""),
        "department": form.get("department", ""),
        "password": form.get("password", ""),
    }
    errors = {}

    if not values["username"]:
        errors["username"] = "Enter a username."
    elif len(values["username"]) > 80:
        errors["username"] = "Keep the username to 80 characters or fewer."
    else:
        existing = models.get_user_by_username(values["username"])
        if existing is not None and existing is not editing:
            errors["username"] = "That username is already taken."

    if not values["name"]:
        errors["name"] = "Enter the person's name."
    elif len(values["name"]) > 120:
        errors["name"] = "Keep the name to 120 characters or fewer."

    role_keys = {role["label"]: key for key, role in data.ROLES.items()}
    if values["role"] not in role_keys:
        errors["role"] = "Choose a role."
    if values["department"] and values["department"] not in data.DEPARTMENTS:
        errors["department"] = "Choose a department."
    if editing is None and not values["password"]:
        errors["password"] = "Enter a password."

    fields = None
    if not errors:
        fields = dict(
            username=values["username"], name=values["name"], role=role_keys[values["role"]],
            department=values["department"] or None, password=values["password"] or None,
        )
    return values, fields, errors


def user_form_values(user=None):
    if user is None:
        return {"username": "", "name": "", "role": "", "department": "", "password": ""}
    return {
        "username": user.username, "name": user.name, "role": user.role.label,
        "department": user.department.name if user.department else "", "password": "",
    }


MIN_SECRET_KEY_LENGTH = 32
PLACEHOLDER_SECRET_KEYS = {"change-me", "dev-secret-key"}


def safe_next(url):
    """Return url only if it is a path on this site, otherwise None (SEC-02: no open redirects).

    Rejects absolute URLs, scheme-relative //host and /\\host (browsers treat \\ as /), and
    anything with control characters or spaces that a browser might strip or reinterpret.
    """
    if not url or not url.startswith("/") or url.startswith(("//", "/\\")):
        return None
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Zs") for ch in url):
        return None
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        return None
    return url


def check_secret_key(key):
    """Refuse to start with a missing, placeholder or short secret key, since it signs every session cookie."""
    if not key or key in PLACEHOLDER_SECRET_KEYS or len(key) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            f"Set SPENDSCOPE_SECRET_KEY in .env to a random value of at least {MIN_SECRET_KEY_LENGTH} characters. "
            'Generate one: python -c "import secrets; print(secrets.token_hex(32))"'
        )


# ---------- CSRF and security headers (SEC-03) ----------

CSRF_FIELD = "csrf_token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# Everything is served from this site: no inline scripts or styles, no CDNs, no framing.
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self'",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",  # for browsers that ignore frame-ancestors
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def csrf_token():
    """The CSRF token for this session, created on first use. Login and logout clear it, so it changes with each sign-in."""
    if CSRF_FIELD not in session:
        session[CSRF_FIELD] = secrets.token_urlsafe(32)
    return session[CSRF_FIELD]


def csrf_ok():
    expected = session.get(CSRF_FIELD)
    sent = request.form.get(CSRF_FIELD, "")
    return bool(expected) and hmac.compare_digest(expected.encode(), sent.encode())


def create_app(config=None):
    app = Flask(__name__)
    os.makedirs(app.instance_path, exist_ok=True)
    app.config.update(
        SECRET_KEY=os.environ.get("SPENDSCOPE_SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.environ.get("SPENDSCOPE_DATABASE_URL")
        or "sqlite:///" + os.path.join(app.instance_path, "spendscope.db"),
        # SEC-02 cookie flags. Secure is on by default; browsers still accept it on http://127.0.0.1.
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SPENDSCOPE_INSECURE_COOKIES") != "1",
    )
    app.config.update(config or {})
    if not app.config.get("TESTING"):
        check_secret_key(app.config["SECRET_KEY"])
    db.init_app(app)

    app.jinja_env.globals.update(
        ICONS=ICONS,
        RISK_META=RISK_META,
        ROLE_LABELS={key: role["label"] for key, role in data.ROLES.items()},
    )
    app.jinja_env.filters["gbp"] = lambda value: f"£{value:,.0f}"
    app.jinja_env.filters["dmy"] = lambda d: f"{d.day} {d:%b %Y}"

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        # Runs before anything else, so a forged request changes nothing, the login and logout forms included.
        if request.method not in SAFE_METHODS and not csrf_ok():
            abort(400)

    @app.after_request
    def add_security_headers(response):
        response.headers.update(SECURITY_HEADERS)
        if request.endpoint != "static":
            # Pages hold department spend data, so don't let the browser or a proxy keep copies.
            response.headers["Cache-Control"] = "no-store"
        if request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.before_request
    def load_user():
        if request.endpoint == "static":
            return
        g.user, expired = auth.resume_session(session.get("sid"))
        if g.user is None and "sid" in session:
            # The server no longer knows this session (logged out, timed out or user deleted).
            session.clear()
            if expired:
                flash("You were signed out after 30 minutes of inactivity. Sign in again to continue.", "info")

        # Every route needs a login unless it is explicitly listed here.
        if g.user is None and request.endpoint != "login":
            next_url = request.full_path.rstrip("?") if request.method == "GET" and request.path != "/" else None
            return redirect(url_for("login", next=next_url))

    @app.context_processor
    def inject_layout():
        layout = dict(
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
        next_url = safe_next(request.values.get("next"))
        if g.user is not None:
            return redirect(next_url or url_for("dashboard"))
        if request.method == "GET":
            return render_template("login.html", next_url=next_url)

        username = request.form.get("username", "").strip().lower()
        user = auth.authenticate(username, request.form.get("password", ""))
        if user is None:
            return render_template("login.html", next_url=next_url, username=username, login_failed=True), 401

        # A fresh session at login: nothing from before sign-in carries over (no session fixation).
        session.clear()
        session["sid"] = auth.start_session(user)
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

    def vendor_or_404(vendor_id):
        # SEC-04: every single-vendor route (view, edit, delete) loads the vendor through the
        # same department scope as the lists. Out-of-scope vendors get a 404, not a 403,
        # so the response doesn't confirm that the vendor exists.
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
            departments=allowed_vendor_departments(),
            name_max=VENDOR_NAME_MAX,
        ), 400 if errors else 200

    @app.get("/vendors")
    def vendors():
        visible = vendors_for(g.user)
        filters = {
            "q": clean_search(request.args.get("q", "")),
            "category": allowed_value(request.args.get("category", ""), data.CATEGORIES),
            "department": allowed_value(request.args.get("department", ""), data.DEPARTMENTS) if can("view_all") else "",
            "risk": allowed_value(request.args.get("risk", ""), RISK_META),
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
        values, fields, errors = parse_vendor_form(request.form, allowed_vendor_departments())
        if errors:
            flash("Check the highlighted fields and try again.", "error")
            return render_vendor_form(values, errors)
        vendor = models.create_vendor(fields)
        flash(f"{vendor.name} was added.", "success")
        return redirect(url_for("vendor_detail", vendor_id=vendor.id))

    @app.get("/vendors/<int:vendor_id>")
    def vendor_detail(vendor_id):
        vendor = vendor_or_404(vendor_id)
        return render_template(
            "vendor_detail.html",
            v=vendor,
            threshold=data.UNDERUSED_THRESHOLD,
            horizon=data.RENEWAL_HORIZON_DAYS,
        )

    @app.route("/vendors/<int:vendor_id>/edit", methods=["GET", "POST"])
    def vendor_edit(vendor_id):
        require("manage_vendors")
        vendor = vendor_or_404(vendor_id)
        if request.method == "GET":
            return render_vendor_form(vendor_form_values(vendor), {}, vendor)
        values, fields, errors = parse_vendor_form(request.form, allowed_vendor_departments())
        if errors:
            flash("Check the highlighted fields and try again.", "error")
            return render_vendor_form(values, errors, vendor)
        models.update_vendor(vendor, fields)
        flash(f"Changes to {fields['name']} were saved.", "success")
        return redirect(url_for("vendor_detail", vendor_id=vendor.id))

    @app.route("/vendors/<int:vendor_id>/delete", methods=["GET", "POST"])
    def vendor_delete(vendor_id):
        require("delete")
        vendor = vendor_or_404(vendor_id)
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
            "risk": allowed_value(request.args.get("risk", ""), RISK_META),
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

    # ---------- Users ----------

    def user_or_404(user_id):
        user = get_user(user_id)
        if user is None:
            abort(404)
        return user

    def render_user_form(values, errors, user=None):
        return render_template(
            "user_form.html",
            user=user,
            values=values,
            errors=errors,
            roles=[role["label"] for role in data.ROLES.values()],
            departments=data.DEPARTMENTS,
        ), 400 if errors else 200

    @app.get("/users")
    def users():
        require("manage_users")
        return render_template("users.html", users=models.all_users())

    @app.route("/users/new", methods=["GET", "POST"])
    def user_new():
        require("manage_users")
        if request.method == "GET":
            return render_user_form(user_form_values(), {})
        values, fields, errors = parse_user_form(request.form)
        if errors:
            flash("Check the highlighted fields and try again.", "error")
            return render_user_form(values, errors)
        user = models.create_user(fields)
        flash(f"{user.name} was added.", "success")
        return redirect(url_for("users"))

    @app.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
    def user_edit(user_id):
        require("manage_users")
        user = user_or_404(user_id)
        if request.method == "GET":
            return render_user_form(user_form_values(user), {}, user)
        values, fields, errors = parse_user_form(request.form, editing=user)
        if errors:
            flash("Check the highlighted fields and try again.", "error")
            return render_user_form(values, errors, user)
        models.update_user(user, fields)
        flash(f"Changes to {user.name} were saved.", "success")
        return redirect(url_for("users"))

    @app.route("/users/<int:user_id>/delete", methods=["GET", "POST"])
    def user_delete(user_id):
        require("manage_users")
        user = user_or_404(user_id)
        if user.id == g.user.id:
            flash("You can't delete your own account.", "error")
            return redirect(url_for("users"))
        if request.method == "GET":
            return render_template("user_delete.html", u=user)
        name = user.name
        models.delete_user(user)
        flash(f"{name} was deleted.", "success")
        return redirect(url_for("users"))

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
        auth.end_session(session.get("sid"))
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


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        if not inspect(db.engine).has_table("users"):
            sys.exit("The database hasn't been built yet. Run: python -m scripts.seed")
    app.run(debug=True, port=5057)  # 5000 is often reserved on Windows

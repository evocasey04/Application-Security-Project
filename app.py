"""SpendScope - vendor cost intelligence UI prototype.

Stage 2: database + login, on top of the stage 1 layout and dashboard.
Other pages render a placeholder. All data is synthetic.

Run:  python -m scripts.seed   (once, to build the database)
      python app.py            ->  http://127.0.0.1:5057
"""
import os
import secrets
import sys
from datetime import datetime, timedelta

from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import inspect

import auth
import data
from icons import ICONS, RISK_META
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
    ("/vendors", "vendors", "Vendors", None),
    ("/vendors/new", "vendor_new", "Add vendor", "manage_vendors"),
    ("/renewals", "renewals", "Renewal timeline", None),
    ("/import", "import_csv", "Import CSV", "import_csv"),
    ("/users", "users", "User management", "manage_users"),
    ("/audit", "audit_log", "Audit log", "view_audit"),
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

    app.jinja_env.globals.update(ICONS=ICONS, RISK_META=RISK_META)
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
        if can("view_all"):
            scope = "All departments"
        else:
            scope = f"{g.user.department.name} department" if g.user.department else "No department"
        return render_template(
            "dashboard.html",
            s=summary,
            table_vendors=summary["by_cost"][:10],
            chart=chart,
            greeting=greeting,
            scope=scope,
            fy=data.FINANCIAL_YEAR,
            threshold=data.UNDERUSED_THRESHOLD,
            renewal_window=data.RENEWAL_WINDOW_DAYS,
        )

    @app.get("/vendors/<int:vendor_id>")
    def vendor_detail(vendor_id):
        # Scope check even on the placeholder: a department owner must not reach
        # another department's vendor by guessing IDs (IDOR).
        vendor = get_vendor_for(g.user, vendor_id)
        if vendor is None:
            abort(404)
        return render_template("placeholder.html", page_title=vendor.name)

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

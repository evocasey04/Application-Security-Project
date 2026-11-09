"""SpendScope - vendor cost intelligence UI prototype.

Stage 1: base layout + dashboard. Other pages render a placeholder.
All data is synthetic. Authentication is stubbed (a demo user is put in the
session) until the login page is built in stage 2.

Run:  python app.py   ->  http://127.0.0.1:5057
"""
import os
import secrets
from datetime import datetime

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for

import data
from icons import ICONS, RISK_META

ROLE_LABELS = {
    "admin": "Admin",
    "finance": "Finance analyst",
    "dept_owner": "Department owner",
    "auditor": "Auditor",
}

PERMISSIONS = {
    "admin": {"view_all", "manage_vendors", "import_csv", "export", "manage_users", "view_audit", "delete"},
    "finance": {"view_all", "import_csv", "export"},
    "dept_owner": set(),
    "auditor": {"view_all", "export", "view_audit"},
}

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
    return permission is None or permission in PERMISSIONS[g.user["role"]]


def require(permission):
    if not can(permission):
        abort(403)


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def create_app():
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SPENDSCOPE_SECRET_KEY") or secrets.token_hex(32),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SPENDSCOPE_SECURE_COOKIES") == "1",
        # Topbar "Preview as" control for reviewing role-based UI. Disable outside demos.
        DEMO_ROLE_SWITCHER=os.environ.get("SPENDSCOPE_DEMO", "1") == "1",
    )

    app.jinja_env.globals.update(ICONS=ICONS, RISK_META=RISK_META, ROLE_LABELS=ROLE_LABELS)
    app.jinja_env.filters["gbp"] = lambda value: f"£{value:,.0f}"
    app.jinja_env.filters["dmy"] = lambda d: f"{d.day} {d:%b %Y}"

    @app.before_request
    def load_user_and_check_csrf():
        if request.endpoint == "static":
            return
        role = session.get("role")
        if role not in data.DEMO_USERS:
            session["role"] = role = "admin"  # stand-in for login until stage 2
        g.user = data.DEMO_USERS[role]

        if request.method == "POST":
            expected = session.get("_csrf", "")
            sent = request.form.get("csrf_token", "")
            if not expected or not secrets.compare_digest(sent.encode(), expected.encode()):
                abort(400)

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    @app.context_processor
    def inject_layout():
        if "user" not in g:
            return {}
        nav_groups = []
        for group, items in NAV:
            visible = [dict(endpoint=e, label=l, icon=i) for e, l, i, perm in items if can(perm)]
            if visible:
                nav_groups.append((group, visible))
        return dict(
            current_user=g.user,
            role_label=ROLE_LABELS[g.user["role"]],
            can=can,
            nav_groups=nav_groups,
            csrf_token=csrf_token,
            demo_users=data.DEMO_USERS,
            org_name=data.ORG_NAME,
            # Rendered server-side so the page never flashes the wrong theme (no inline script needed).
            theme=request.cookies.get("theme") if request.cookies.get("theme") in THEMES else None,
        )

    @app.get("/")
    def index():
        return redirect(url_for("dashboard"))

    @app.get("/dashboard")
    def dashboard():
        vendors = data.vendors_for(g.user)
        summary = data.summarise(vendors)
        chart = {
            "labels": [name for name, _ in summary["categories"]],
            "values": [value for _, value in summary["categories"]],
        }
        hour = datetime.now().hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        scope = "All departments" if can("view_all") else f"{g.user['department']} department"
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
        vendor = data.get_vendor_for(g.user, vendor_id)
        if vendor is None:
            abort(404)
        return render_template("placeholder.html", page_title=vendor.name)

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
            preview_rows=data.VENDORS[:5],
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

    @app.post("/demo/role")
    def demo_switch_role():
        if not app.config["DEMO_ROLE_SWITCHER"]:
            abort(404)
        role = request.form.get("role", "")
        if role not in data.DEMO_USERS:
            abort(400)
        session["role"] = role
        flash(f"Now previewing as {data.DEMO_USERS[role]['name']} ({ROLE_LABELS[role]}).", "info")
        return redirect(url_for("dashboard"))

    @app.post("/logout")
    def logout():
        session.clear()
        flash("You have been signed out. The login page arrives in stage 2, so you are back in as the demo admin.",
              "success")
        return redirect(url_for("dashboard"))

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
    app.run(debug=True, port=5057)  # 5000 is often reserved on Windows

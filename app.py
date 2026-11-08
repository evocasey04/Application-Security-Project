"""SpendScope - vendor cost intelligence UI prototype.

Stage 1: base layout, dashboard, vendors (CRUD) and renewals board.
Other pages render a placeholder.
All data is synthetic. Authentication is stubbed (a demo user is put in the
session) until the login page is built in stage 2.

Run:  python app.py   ->  http://127.0.0.1:5057
"""
import os
import secrets
from datetime import date, datetime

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
    return permission is None or permission in PERMISSIONS[g.user["role"]]


def require(permission):
    if not can(permission):
        abort(403)


def parse_vendor_form(form):
    """Read and check the add/edit vendor form. Returns (values to redisplay, fields for data.py, errors)."""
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

    renews_in = None
    try:
        renews_in = (date.fromisoformat(values["renewal_date"]) - date.today()).days
    except ValueError:
        errors["renewal_date"] = "Enter the renewal date, for example 31/03/2027."

    fields = None
    if not errors:
        fields = dict(
            name=values["name"], category=values["category"], department=values["department"],
            annual_cost=annual_cost, utilisation=utilisation, renews_in=renews_in,
            auto_renew=values["auto_renew"], notice_days=notice_days,
        )
    return values, fields, errors


def vendor_form_values(vendor=None):
    if vendor is None:
        return {"name": "", "category": "", "department": "", "annual_cost": "", "utilisation": "",
                "renewal_date": "", "auto_renew": True, "notice_days": "30"}
    return {
        "name": vendor.name, "category": vendor.category, "department": vendor.department,
        "annual_cost": str(vendor.annual_cost), "utilisation": str(vendor.utilisation),
        "renewal_date": vendor.renewal_date.isoformat(), "auto_renew": vendor.auto_renew,
        "notice_days": str(vendor.notice_days),
    }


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

    # ---------- Vendors ----------

    def scoped_vendor_or_404(vendor_id):
        # Department owners only reach their own department's vendors, even by guessing IDs (IDOR).
        vendor = data.get_vendor_for(g.user, vendor_id)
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
        visible = data.vendors_for(g.user)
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
            departments=sorted({v.department for v in visible}),
            results_cost=sum(v.annual_cost for v in results),
            results_recoverable=sum(v.recoverable for v in results),
            threshold=data.UNDERUSED_THRESHOLD,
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
        vendor = data.create_vendor(fields)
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
        data.update_vendor(vendor.id, fields)
        flash(f"Changes to {fields['name']} were saved.", "success")
        return redirect(url_for("vendor_detail", vendor_id=vendor.id))

    @app.route("/vendors/<int:vendor_id>/delete", methods=["GET", "POST"])
    def vendor_delete(vendor_id):
        require("delete")
        vendor = scoped_vendor_or_404(vendor_id)
        if request.method == "GET":
            return render_template("vendor_delete.html", v=vendor)
        data.delete_vendor(vendor.id)
        flash(f"{vendor.name} was deleted.", "success")
        return redirect(url_for("vendors"))

    # ---------- Renewals ----------

    @app.get("/renewals")
    def renewals():
        visible = data.vendors_for(g.user)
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
            scope="All departments" if can("view_all") else f"{g.user['department']} department",
        )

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

"""Erin's verification checks for SEC-06, SEC-07 and SEC-08."""
import io
import pytest
from sqlalchemy import func, select
from conftest import login
from models import AuditEvent, User, Vendor, db

HEADER = "name,category,department,annual_cost,utilisation,renewal_date,auto_renew,notice_days\r\n"
GOOD = HEADER + "Imported One Ltd,Collaboration,Finance,12000,75,2027-03-31,yes,30\r\n" + "Imported Two Ltd,Security,IT,5000,40,2027-06-01,no,60\r\n"


def upload(client, text, name="vendors.csv"):
    body = text.encode("utf-8") if isinstance(text, str) else text
    return client.post("/import_csv", data={"file": (io.BytesIO(body), name)}, content_type="multipart/form-data")


def vendor_count(app):
    with app.app_context():
        return db.session.scalar(select(func.count(Vendor.id)))


def uid(app, username):
    with app.app_context():
        return db.session.scalar(select(User).where(User.username == username)).id


def events(app, action=None):
    with app.app_context():
        query = select(AuditEvent).order_by(AuditEvent.id)
        if action:
            query = query.where(AuditEvent.action == action)
        return [(e.username, e.action, e.target, e.outcome, e.details) for e in db.session.scalars(query)]


# SEC-06

def test_valid_csv_is_imported(app, client):
    before = vendor_count(app)
    login(client, "analyst")
    assert upload(client, GOOD).status_code == 302
    assert vendor_count(app) == before + 2


def test_template_downloads(client):
    login(client, "admin")
    response = client.get("/import_csv/template")
    assert response.status_code == 200 and response.mimetype == "text/csv"


def test_wrong_extension_rejected(app, client):
    before = vendor_count(app)
    login(client, "admin")
    assert upload(client, GOOD, "vendors.xlsx").status_code == 400
    assert vendor_count(app) == before


def test_disguised_executable_rejected(app, client):
    before = vendor_count(app)
    login(client, "admin")
    assert upload(client, GOOD, "vendors.exe").status_code == 400
    assert upload(client, GOOD, "vendors.csv.exe").status_code == 400
    assert vendor_count(app) == before


def test_oversize_rejected(app, client):
    login(client, "admin")
    assert upload(client, HEADER + "x" * (1024 * 1024 + 10)).status_code == 400
    before = vendor_count(app)
    response = client.post("/import_csv", data={"file": (io.BytesIO(b"x" * (3 * 1024 * 1024)), "a.csv")}, content_type="multipart/form-data")
    assert response.status_code == 413
    assert vendor_count(app) == before


def test_bad_header_rejected(app, client):
    before = vendor_count(app)
    login(client, "admin")
    assert upload(client, "vendor_name,department\r\nA,Finance\r\n").status_code == 400
    assert vendor_count(app) == before


def test_formula_injection_rejected(app, client):
    before = vendor_count(app)
    login(client, "admin")
    for payload in ("=SUM(A1)", "+1", "-2", "@SUM(A1)", "\t=1"):
        text = GOOD + payload + ",Collaboration,Finance,100,50,2027-01-01,no,30\r\n"
        assert upload(client, text).status_code == 400
    assert vendor_count(app) == before


def test_import_needs_permission(client):
    for username in ("owner_fin", "viewer"):
        login(client, username)
        assert upload(client, GOOD).status_code == 403
        client.post("/logout")


# SEC-07

def test_login_and_vendor_events_recorded(app, client):
    login(client, "admin", "wrong-password-xx")
    login(client, "nobody", "whatever-xxxxx")
    login(client, "admin")
    failed = events(app, "Failed sign-in")
    assert ("admin", "Failed sign-in", None, "failure", "Wrong password") in failed
    assert ("nobody", "Failed sign-in", None, "failure", "Unknown username") in failed


def test_vendor_and_role_changes_recorded(app, client):
    login(client, "admin")
    upload(client, GOOD)
    with app.app_context():
        vendor = db.session.scalar(select(Vendor).where(Vendor.name == "Imported One Ltd"))
        vendor_id = vendor.id
    client.post(f"/vendors/{vendor_id}/edit", data={"name":"Imported One Ltd","category":"Collaboration","department":"Finance","annual_cost":"13000","utilisation":"75","renewal_date":"2027-03-31","auto_renew":"on","notice_days":"30"})
    client.post(f"/vendors/{vendor_id}/delete")
    target = uid(app, "owner_mkt")
    client.post(f"/users/{target}/edit", data={"username":"owner_mkt","name":"Dana Kowalski","role":"Auditor","department":"","password":""})
    actions = [event[1] for event in events(app)]
    assert "Imported CSV" in actions and "Updated vendor" in actions and "Deleted vendor" in actions
    assert "Changed role" in actions


def test_audit_rows_are_append_only(app, client):
    login(client, "admin")
    with app.app_context():
        row = db.session.scalar(select(AuditEvent))
        row.action = "tampered"
        with pytest.raises(PermissionError):
            db.session.commit()
        db.session.rollback()


@pytest.mark.parametrize("username,status", [("admin",200),("viewer",200),("analyst",403),("owner_fin",403)])
def test_audit_permission(client, username, status):
    login(client, username)
    assert client.get("/audit_log").status_code == status


# SEC-08
NEW = {"username":"new_hr","name":"Casey Byrne","role":"Department owner","department":"HR"}


@pytest.mark.parametrize("password,message", [("short","at least 12"),("password1234","less common"),("my-new_hr-password","username"),("x"*129,"128 characters or fewer")])
def test_weak_password_create(app, client, password, message):
    login(client, "admin")
    response = client.post("/users/new", data={**NEW,"password":password})
    assert response.status_code == 400 and message in response.get_data(as_text=True)


def test_non_admin_cannot_manage_users(app, client):
    for username in ("analyst","owner_fin","viewer"):
        login(client, username)
        target = uid(app, "owner_mkt")
        assert client.post(f"/users/{target}/edit", data={**NEW,"password":""}).status_code == 403
        assert client.post(f"/users/{target}/delete").status_code == 403
        client.post("/logout")


def test_admin_cannot_change_own_role(app, client):
    login(client, "admin")
    target = uid(app, "admin")
    response = client.post(f"/users/{target}/edit", data={"username":"admin","name":"Alex Morgan","role":"Auditor","department":"","password":""})
    assert response.status_code == 400 and "own role" in response.get_data(as_text=True)


def test_last_admin_rules_directly(app):
    import app as app_module
    with app.test_request_context():
        from flask import g
        admin = db.session.scalar(select(User).where(User.username == "admin"))
        g.user = db.session.scalar(select(User).where(User.username == "viewer"))
        _, _, errors = app_module.parse_user_form({"username":"admin","name":"Alex","role":"Auditor","department":"","password":""}, editing=admin)
        assert "last admin" in errors["role"]


# Erin cross-check for Evan

def test_csrf_and_security_headers(client):
    login(client, "admin")
    assert 'name="csrf_token"' in client.get("/import_csv").get_data(as_text=True)
    response = client.get("/audit_log")
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]

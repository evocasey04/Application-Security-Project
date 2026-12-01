"""Erin's independent cross-tests for Evan's SEC-02, SEC-03 and SEC-05 claims."""
import pytest

from conftest import login
from models import Vendor, db


@pytest.mark.parametrize("next_url", ["//evil.example", "/\\evil.example", "https:evil.example"])
def test_sec02_next_bypass_patterns_are_not_followed(client, next_url):
    response = login(client, "admin", next=next_url)
    assert response.headers["Location"] == "/dashboard"


def test_sec02_logout_replay_is_refused(client):
    login(client, "admin")
    stolen = client.get_cookie("session").value
    logout = client.post("/logout")
    replay = client.application.test_client()
    replay.set_cookie("session", stolen)
    assert replay.get("/dashboard").status_code == 302
    assert "HttpOnly" in logout.headers["Set-Cookie"]


def test_sec03_forged_logout_and_delete_are_refused(app, client):
    login(client, "admin")
    assert client.post("/logout", csrf=False).status_code == 400
    assert client.get("/dashboard").status_code == 200

    with app.app_context():
        vendor = db.session.scalar(db.select(Vendor).where(Vendor.name != ""))
        vendor_id = vendor.id
    assert client.post(f"/vendors/{vendor_id}/delete", csrf=False).status_code == 400


@pytest.mark.parametrize("path", ["/dashboard", "/vendors", "/users", "/audit_log"])
def test_sec03_security_headers_and_csp(client, path):
    login(client, "admin")
    response = client.get(path)
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Frame-Options"] == "DENY"


def test_sec05_xss_names_and_control_characters_are_rejected(client):
    login(client, "admin")
    for name in ("<script>alert(1)</script>", '"><img src=x onerror=alert(1)>', "Bad\nName"):
        response = client.post("/vendors/new", data={
            "name": name,
            "category": "Collaboration",
            "department": "Finance",
            "annual_cost": "1000",
            "utilisation": "50",
            "renewal_date": "2027-03-31",
            "notice_days": "30",
        })
        assert response.status_code == 400


@pytest.mark.parametrize("field,value,message", [
    ("annual_cost", "-1", "whole number"),
    ("annual_cost", "10000001", "between 0 and 10,000,000"),
    ("annual_cost", "", "whole number"),
    ("utilisation", "101", "between 0 and 100"),
    ("renewal_date", "1999-12-31", "between 2000 and 2099"),
    ("renewal_date", "2100-01-01", "between 2000 and 2099"),
])
def test_sec05_number_and_date_boundaries(client, field, value, message):
    login(client, "admin")
    data = {
        "name": "Boundary Check Ltd",
        "category": "Collaboration",
        "department": "Finance",
        "annual_cost": "1000",
        "utilisation": "50",
        "renewal_date": "2027-03-31",
        "notice_days": "30",
    }
    data[field] = value
    response = client.post("/vendors/new", data=data)
    assert response.status_code == 400
    assert message in response.get_data(as_text=True)


def test_sec05_owner_cannot_manage_or_tamper_department(client):
    login(client, "owner_fin")
    response = client.post("/vendors/new", data={
        "name": "Department Tamper Ltd",
        "category": "Collaboration",
        "department": "Marketing",
        "annual_cost": "1000",
        "utilisation": "50",
        "renewal_date": "2027-03-31",
        "notice_days": "30",
    })
    assert response.status_code == 403


def test_sec05_long_and_control_character_search_is_sanitized(client):
    login(client, "admin")
    response = client.get("/vendors?q=" + ("A" * 500) + "%0A%0D%00")
    assert response.status_code == 200

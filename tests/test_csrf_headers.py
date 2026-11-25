"""SEC-03: CSRF tokens on every form and on logout; CSP and security headers on every response."""
import re

import pytest

from app import SECURITY_HEADERS
from conftest import login
from models import Vendor, db

POST_ROUTES = [
    "/logout", "/vendors/new", "/vendors/1/edit", "/vendors/1/delete",
    "/users/new", "/users/2/edit", "/users/2/delete", "/import_csv",
]

# Pages with a POST form, for an admin.
FORM_PAGES = ["/dashboard", "/vendors/new", "/vendors/1/edit", "/vendors/1/delete",
              "/users/new", "/users/2/edit", "/users/2/delete", "/import_csv"]


@pytest.mark.parametrize("path", POST_ROUTES)
def test_post_without_a_token_is_refused(client, path):
    login(client, "admin")
    assert client.post(path, csrf=False).status_code == 400


@pytest.mark.parametrize("path", POST_ROUTES)
def test_post_with_a_wrong_token_is_refused(client, path):
    login(client, "admin")
    assert client.post(path, csrf=False, data={"csrf_token": "guessed"}).status_code == 400


def test_forged_delete_changes_nothing(app, client):
    login(client, "admin")
    client.post("/vendors/1/delete", csrf=False)
    with app.app_context():
        assert db.session.get(Vendor, 1) is not None


def test_forged_logout_keeps_the_user_signed_in(client):
    login(client, "admin")
    assert client.post("/logout", csrf=False).status_code == 400
    assert client.get("/dashboard").status_code == 200


def test_login_form_needs_a_token(client):
    # Stops login CSRF: a site signing the victim in to the attacker's account.
    response = client.post("/login", csrf=False, data={"username": "admin", "password": "x"})
    assert response.status_code == 400


def test_token_from_another_session_is_refused(app, client):
    attacker = app.test_client()
    attacker.get("/login")
    with attacker.session_transaction() as sess:
        attackers_token = sess["csrf_token"]
    login(client, "admin")
    assert client.post("/vendors/1/delete", csrf=False, data={"csrf_token": attackers_token}).status_code == 400


def test_token_changes_at_login(client):
    client.get("/login")
    with client.session_transaction() as sess:
        before = sess["csrf_token"]
    login(client, "admin")
    client.get("/dashboard")
    with client.session_transaction() as sess:
        assert sess["csrf_token"] != before


def test_token_from_the_page_is_accepted(client):
    login(client, "admin")
    html = client.get("/vendors/1/delete").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)
    assert client.post("/vendors/1/delete", csrf=False, data={"csrf_token": token}).status_code == 302


@pytest.mark.parametrize("path", FORM_PAGES)
def test_every_post_form_carries_the_token(client, path):
    login(client, "admin")
    html = client.get(path).get_data(as_text=True)
    forms = re.findall(r'<form\b[^>]*method="post".*?</form>', html, re.S)
    assert forms
    for form in forms:
        assert 'name="csrf_token"' in form


def test_login_form_carries_the_token(client):
    assert 'name="csrf_token"' in client.get("/login").get_data(as_text=True)


@pytest.mark.parametrize("path, signed_in", [
    ("/login", False), ("/dashboard", True), ("/vendors", True), ("/does-not-exist", True),
    ("/static/css/app.css", False), ("/dashboard", False),
])
def test_security_headers_on_every_response(client, path, signed_in):
    if signed_in:
        login(client, "admin")
    response = client.get(path)
    for header, value in SECURITY_HEADERS.items():
        assert response.headers.get(header) == value


def test_csp_blocks_inline_code_and_framing():
    csp = SECURITY_HEADERS["Content-Security-Policy"]
    assert "'unsafe-inline'" not in csp and "'unsafe-eval'" not in csp
    assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp


def test_pages_are_not_cached(client):
    login(client, "admin")
    assert client.get("/dashboard").headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("path", ["/dashboard", "/vendors", "/vendors/1", "/renewals", "/users", "/import_csv",
                                  "/audit_log"])
def test_pages_have_nothing_inline_that_the_csp_would_block(client, path):
    login(client, "admin")
    html = client.get(path).get_data(as_text=True)
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html)
    assert not re.search(r"<style\b|\sstyle=|\son[a-z]+=", html)

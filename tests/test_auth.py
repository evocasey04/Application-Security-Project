from datetime import timedelta

import pytest
from sqlalchemy import select

import auth
from conftest import PASSWORD, csrf_from, login
from models import User, db


def get_user(username):
    return db.session.scalar(select(User).where(User.username == username))


@pytest.mark.parametrize("path", ["/", "/dashboard", "/vendors", "/users", "/vendors/1", "/does-not-exist"])
def test_every_page_needs_a_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_login_page_renders_without_inline_code(client):
    response = client.get("/login")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "<style" not in html and ' style="' not in html
    assert "script-src 'self'" in response.headers["Content-Security-Policy"]
    assert 'autocomplete="current-password"' in html


def test_valid_login_reaches_dashboard(client):
    response = login(client, "admin")
    assert response.status_code == 302 and response.headers["Location"] == "/dashboard"
    assert "Alex Morgan" in client.get("/dashboard").get_data(as_text=True)


def test_username_ignores_case_and_spaces(client):
    assert login(client, "  ADMIN ").status_code == 302


def test_wrong_password_and_unknown_user_look_the_same(client):
    wrong = login(client, "admin", "not-the-password")
    unknown = login(client, "nobody", "not-the-password")
    assert wrong.status_code == unknown.status_code == 401
    message = "We couldn&#39;t sign you in"
    assert message in wrong.get_data(as_text=True) and message in unknown.get_data(as_text=True)


def test_failed_login_never_echoes_the_password(client):
    assert "s3cret-guess" not in login(client, "admin", "s3cret-guess").get_data(as_text=True)


def test_username_is_escaped_when_redisplayed(client):
    html = login(client, "<script>alert(1)</script>", "x").get_data(as_text=True)
    assert "<script>alert(1)" not in html


def test_sql_injection_does_not_log_in(client):
    assert login(client, "' OR 1=1 --", "' OR 1=1 --").status_code == 401


def test_login_without_csrf_token_is_refused(client):
    client.get("/login")
    response = client.post("/login", data={"username": "admin", "password": PASSWORD})
    assert response.status_code == 400
    assert client.get("/dashboard").status_code == 302


def test_passwords_are_stored_hashed(app):
    with app.app_context():
        stored = get_user("admin").password_hash
    assert stored.startswith("scrypt:") and PASSWORD not in stored


def test_seeded_locked_account_cannot_log_in(client):
    assert login(client, "locked").status_code == 401


def test_repeated_failures_lock_the_account(app, client):
    for _ in range(auth.MAX_FAILED_LOGINS):
        assert login(client, "owner_fin", "wrong").status_code == 401
    assert login(client, "owner_fin").status_code == 401  # right password, but locked

    with app.app_context():
        user = get_user("owner_fin")
        user.locked_until = auth.utcnow() - timedelta(seconds=1)
        db.session.commit()
    assert login(client, "owner_fin").status_code == 302  # lock has expired


def test_success_resets_the_failure_count(app, client):
    for _ in range(auth.MAX_FAILED_LOGINS - 1):
        login(client, "owner_fin", "wrong")
    assert login(client, "owner_fin").status_code == 302
    with app.app_context():
        assert get_user("owner_fin").failed_logins == 0


def test_login_replaces_the_csrf_token(client):
    before = csrf_from(client)
    login(client, "admin")
    assert csrf_from(client, "/dashboard") != before


def test_logout_needs_csrf_and_ends_the_session(client):
    login(client, "admin")
    assert client.post("/logout").status_code == 400
    assert client.get("/dashboard").status_code == 200

    response = client.post("/logout", data={"csrf_token": csrf_from(client, "/dashboard")})
    assert response.headers["Location"] == "/login"
    assert "You have been signed out" in client.get("/login").get_data(as_text=True)
    assert client.get("/dashboard").status_code == 302


def test_old_cookie_cannot_be_replayed_after_logout(app, client):
    login(client, "admin")
    stolen = client.get_cookie("session").value
    client.post("/logout", data={"csrf_token": csrf_from(client, "/dashboard")})

    attacker = app.test_client()
    attacker.set_cookie("session", stolen)
    assert attacker.get("/dashboard").status_code == 302


def test_session_cookie_flags_and_idle_timeout(app, client):
    response = login(client, "admin")
    cookie = response.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    assert "Expires=" in cookie  # cookie is time-limited
    assert app.permanent_session_lifetime == timedelta(minutes=30)


def test_private_pages_are_not_cached(client):
    login(client, "admin")
    assert client.get("/dashboard").headers["Cache-Control"] == "no-store"


def test_next_returns_to_the_requested_page(client):
    assert client.get("/vendors").headers["Location"] == "/login?next=/vendors"
    assert login(client, "admin", next="/vendors").headers["Location"] == "/vendors"


@pytest.mark.parametrize("target", [
    "https://evil.test", "//evil.test", "/\\evil.test", "\\\\evil.test", "/\t/evil.test", "javascript:alert(1)", "",
])
def test_next_cannot_redirect_off_site(client, target):
    assert login(client, "admin", next=target).headers["Location"] == "/dashboard"


def test_expired_form_error_renders_when_signed_out(client):
    client.get("/login")
    response = client.post("/login", data={"csrf_token": "stale"})
    assert response.status_code == 400
    assert "Request could not be processed" in response.get_data(as_text=True)

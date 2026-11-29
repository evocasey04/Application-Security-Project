import pytest

from conftest import login


@pytest.mark.parametrize("path", ["/", "/dashboard", "/vendors", "/users", "/vendors/1", "/does-not-exist"])
def test_every_page_needs_a_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_login_page_renders(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert "Sign in" in response.get_data(as_text=True)


def test_valid_login_reaches_dashboard(client):
    response = login(client, "admin")
    assert response.status_code == 302 and response.headers["Location"] == "/dashboard"
    assert "Alex Morgan" in client.get("/dashboard").get_data(as_text=True)


def test_username_ignores_case_and_spaces(client):
    assert login(client, "  ADMIN ").status_code == 302


def test_wrong_password_is_refused(client):
    response = login(client, "admin", "not-the-password")
    assert response.status_code == 401
    assert "We couldn&#39;t sign you in" in response.get_data(as_text=True)


def test_unknown_user_is_refused(client):
    assert login(client, "nobody", "not-the-password").status_code == 401


def test_logout_ends_the_session(client):
    login(client, "admin")
    assert client.get("/dashboard").status_code == 200

    response = client.post("/logout")
    assert response.headers["Location"] == "/login"
    assert "You have been signed out" in client.get("/login").get_data(as_text=True)
    assert client.get("/dashboard").status_code == 302


def test_next_returns_to_the_requested_page(client):
    assert client.get("/vendors").headers["Location"] == "/login?next=/vendors"
    assert login(client, "admin", next="/vendors").headers["Location"] == "/vendors"


# ---------- SEC-01: lockout, no username enumeration, password policy ----------

from datetime import timedelta

import auth
from models import User, db


def fail_logins(client, username, times):
    return [login(client, username, "wrong-password-123") for _ in range(times)]


def test_account_locks_after_repeated_failures(client):
    fail_logins(client, "admin", auth.MAX_FAILED_LOGINS)
    # The right password is refused while the account is locked.
    assert login(client, "admin").status_code == 401


def test_lockout_expires(app, client):
    fail_logins(client, "admin", auth.MAX_FAILED_LOGINS)
    with app.app_context():
        user = db.session.scalar(db.select(User).where(User.username == "admin"))
        user.locked_until = auth._now() - timedelta(seconds=1)
        db.session.commit()
    assert login(client, "admin").status_code == 302


def test_success_resets_the_failure_count(client):
    fail_logins(client, "admin", auth.MAX_FAILED_LOGINS - 1)
    assert login(client, "admin").status_code == 302
    client.post("/logout")
    fail_logins(client, "admin", auth.MAX_FAILED_LOGINS - 1)
    assert login(client, "admin").status_code == 302


def test_failures_look_the_same_for_every_reason(client):
    unknown = login(client, "nobody", "wrong-password-123")
    wrong = login(client, "admin", "wrong-password-123")
    fail_logins(client, "admin", auth.MAX_FAILED_LOGINS)
    locked = login(client, "admin")
    bodies = {r.get_data(as_text=True).replace("nobody", "admin") for r in (unknown, wrong, locked)}
    assert {r.status_code for r in (unknown, wrong, locked)} == {401}
    assert len(bodies) == 1


@pytest.mark.parametrize("password, username, ok", [
    ("short-pw", "", False),
    ("x" * 129, "", False),
    ("Password12345", "", False),
    ("admin-is-my-password", "admin", False),
    ("correct horse battery", "admin", True),
])
def test_password_policy(password, username, ok):
    assert (auth.password_problems(password, username) == []) is ok


# ---------- SEC-02: server-side sessions, idle timeout, cookie flags, secret key, safe ?next= ----------

from app import check_secret_key, create_app
from models import UserSession


def session_cookie(client):
    return client.get_cookie("session").value


def test_login_starts_a_fresh_session(client):
    with client.session_transaction() as sess:
        sess["planted"] = "set before sign-in"
    login(client, "admin")
    with client.session_transaction() as sess:
        assert "planted" not in sess and "sid" in sess


def test_each_login_gets_a_new_session_token(client):
    login(client, "admin")
    first = session_cookie(client)
    client.post("/logout")
    login(client, "admin")
    assert session_cookie(client) != first


def test_logout_ends_the_session_on_the_server(app, client):
    login(client, "admin")
    stolen = session_cookie(client)
    client.post("/logout")
    with app.app_context():
        assert db.session.query(UserSession).count() == 0

    replay = app.test_client()
    replay.set_cookie("session", stolen)
    assert replay.get("/dashboard").status_code == 302


def test_idle_session_times_out(app, client):
    login(client, "admin")
    with app.app_context():
        record = db.session.scalar(db.select(UserSession))
        record.last_seen = auth._now() - auth.IDLE_TIMEOUT - timedelta(seconds=1)
        db.session.commit()
    response = client.get("/dashboard")
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    assert "signed out after 30 minutes of inactivity" in client.get("/login").get_data(as_text=True)


def test_activity_keeps_the_session_alive(app, client):
    login(client, "admin")
    with app.app_context():
        record = db.session.scalar(db.select(UserSession))
        record.last_seen = auth._now() - auth.IDLE_TIMEOUT + timedelta(minutes=1)
        db.session.commit()
    assert client.get("/dashboard").status_code == 200
    assert client.get("/dashboard").status_code == 200


def test_old_session_ends_however_active(app, client):
    # SEC-02 (v2): absolute session lifetime (ASVS 7.3.2), independent of the idle timeout.
    login(client, "admin")
    with app.app_context():
        record = db.session.scalar(db.select(UserSession))
        record.created_at = auth._now() - auth.MAX_SESSION_AGE - timedelta(seconds=1)
        db.session.commit()
    response = client.get("/dashboard")
    assert response.status_code == 302 and "/login" in response.headers["Location"]
    assert "sessions last at most 8 hours" in client.get("/login").get_data(as_text=True)
    with app.app_context():
        assert db.session.query(UserSession).count() == 0


def test_session_just_under_the_maximum_age_still_works(app, client):
    login(client, "admin")
    with app.app_context():
        record = db.session.scalar(db.select(UserSession))
        record.created_at = auth._now() - auth.MAX_SESSION_AGE + timedelta(minutes=1)
        db.session.commit()
    assert client.get("/dashboard").status_code == 200


def test_session_cookie_flags(client):
    cookie = login(client, "admin").headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Lax" in cookie


@pytest.mark.parametrize("key", [None, "", "change-me", "dev-secret-key", "too-short"])
def test_weak_secret_key_is_refused(key):
    with pytest.raises(RuntimeError):
        check_secret_key(key)


def test_app_will_not_start_without_a_secret_key(tmp_path):
    with pytest.raises(RuntimeError):
        create_app({"SECRET_KEY": None, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'x.db'}"})


@pytest.mark.parametrize("next_url", [
    "https://evil.example", "//evil.example", "/\\evil.example", "\\\\evil.example",
    "javascript:alert(1)", "/\r\nevil", "/\t/evil.example", " /vendors", "vendors",
])
def test_next_only_allows_paths_on_this_site(client, next_url):
    assert login(client, "admin", next=next_url).headers["Location"] == "/dashboard"


def test_next_is_checked_when_already_signed_in(client):
    login(client, "admin")
    assert client.get("/login?next=//evil.example").headers["Location"] == "/dashboard"

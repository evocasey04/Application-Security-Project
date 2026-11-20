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

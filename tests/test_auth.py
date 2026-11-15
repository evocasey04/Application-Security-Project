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

from sqlalchemy import select

from conftest import PASSWORD, login
from models import User, db


def user(username):
    return db.session.scalar(select(User).where(User.username == username))


NEW_USER = {
    "username": "new_hr",
    "name": "Casey Byrne",
    "role": "Department owner",
    "department": "HR",
    "password": "a-new-password-123",
}


def test_admin_can_add_a_user_who_can_then_log_in(app, client):
    login(client, "admin")
    response = client.post("/users/new", data=NEW_USER)
    assert response.status_code == 302 and response.headers["Location"] == "/users"

    with app.app_context():
        created = user("new_hr")
        assert created.role.key == "dept_owner" and created.department.name == "HR"
        assert created.password_hash != NEW_USER["password"]

    client.post("/logout")
    assert login(client, "new_hr", NEW_USER["password"]).status_code == 302


def test_add_user_form_reports_missing_and_duplicate_fields(client):
    login(client, "admin")
    response = client.post("/users/new", data={**NEW_USER, "username": "analyst", "name": "", "password": ""})
    html = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "That username is already taken." in html
    assert "Enter the person&#39;s name." in html
    assert "Enter a password." in html


def test_admin_can_edit_a_user_and_keep_their_password(app, client):
    with app.app_context():
        user_id = user("owner_mkt").id
    login(client, "admin")
    response = client.post(f"/users/{user_id}/edit", data={
        "username": "owner_mkt", "name": "Dana Kowalski", "role": "Finance analyst", "department": "", "password": "",
    })
    assert response.status_code == 302

    with app.app_context():
        edited = user("owner_mkt")
        assert edited.role.key == "finance" and edited.department is None
    client.post("/logout")
    assert login(client, "owner_mkt", PASSWORD).status_code == 302


def test_password_change_signs_the_user_out_everywhere(app, client):
    # SEC-02 (v2): a session opened with the old password must not outlive it (ASVS 7.4.3).
    with app.app_context():
        user_id = user("analyst").id
    victim = app.test_client()
    login(victim, "analyst")
    assert victim.get("/dashboard").status_code == 200

    login(client, "admin")
    client.post(f"/users/{user_id}/edit", data={
        "username": "analyst", "name": "Priya Shah", "role": "Finance analyst", "department": "",
        "password": "a-brand-new-password-1",
    })
    assert victim.get("/dashboard").status_code == 302
    assert client.get("/dashboard").status_code == 200  # the admin who made the change stays signed in


def test_changing_your_own_password_keeps_this_session_only(app, client):
    with app.app_context():
        user_id = user("admin").id
    other_device = app.test_client()
    login(other_device, "admin")
    login(client, "admin")
    client.post(f"/users/{user_id}/edit", data={
        "username": "admin", "name": "Alex Morgan", "role": "Admin", "department": "",
        "password": "a-brand-new-password-1",
    })
    assert client.get("/dashboard").status_code == 200
    assert other_device.get("/dashboard").status_code == 302


def test_edit_without_a_new_password_keeps_sessions(app, client):
    with app.app_context():
        user_id = user("analyst").id
    victim = app.test_client()
    login(victim, "analyst")
    login(client, "admin")
    client.post(f"/users/{user_id}/edit", data={
        "username": "analyst", "name": "Priya S", "role": "Finance analyst", "department": "", "password": "",
    })
    assert victim.get("/dashboard").status_code == 200


def test_admin_can_delete_a_user(app, client):
    with app.app_context():
        user_id = user("viewer").id
    login(client, "admin")
    assert client.get(f"/users/{user_id}/delete").status_code == 200
    assert client.post(f"/users/{user_id}/delete").status_code == 302
    with app.app_context():
        assert user("viewer") is None


def test_admin_cannot_delete_their_own_account(app, client):
    with app.app_context():
        user_id = user("admin").id
    login(client, "admin")
    client.post(f"/users/{user_id}/delete")
    with app.app_context():
        assert user("admin") is not None


def test_users_without_manage_users_cannot_change_accounts(client):
    login(client, "analyst")
    assert client.get("/users/new").status_code == 403
    assert client.post("/users/new", data=NEW_USER).status_code == 403

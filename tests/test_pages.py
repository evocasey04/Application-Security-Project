import pytest

from conftest import login


def test_import_csv_page_renders(client):
    login(client, "admin")
    response = client.get('/import_csv')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Import CSV' in html
    assert 'Daily raw spend upload' in html


def test_users_page_renders(client):
    login(client, "admin")
    response = client.get('/users')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Users' in html
    assert 'Account access' in html
    assert 'owner_mkt' in html  # listed from the database


def test_audit_log_page_renders(client):
    login(client, "admin")
    response = client.get('/audit_log')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Audit log' in html
    assert 'Recent activity' in html


@pytest.mark.parametrize("username, path", [
    ("owner_fin", "/import_csv"),
    ("viewer", "/import_csv"),
    ("analyst", "/users"),
    ("owner_fin", "/audit_log"),
])
def test_pages_need_their_permission(client, username, path):
    login(client, username)
    assert client.get(path).status_code == 403

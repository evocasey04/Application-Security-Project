from app import app


def test_import_csv_page_renders():
    client = app.test_client()
    response = client.get('/import_csv')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Import CSV' in html
    assert 'Daily raw spend upload' in html


def test_users_page_renders():
    client = app.test_client()
    response = client.get('/users')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Users' in html
    assert 'Account access' in html


def test_audit_log_page_renders():
    client = app.test_client()
    response = client.get('/audit_log')
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert 'Audit log' in html
    assert 'Recent activity' in html

import re
import shutil

import pytest

from app import create_app
from models import db
from scripts.seed import seed_database

PASSWORD = "test-only-password-4013"


def make_app(path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}",
    })


@pytest.fixture(scope="session")
def seeded_db(tmp_path_factory):
    """Seed once and copy per test, since hashing the seed passwords is deliberately slow."""
    path = tmp_path_factory.mktemp("seed") / "seeded.db"
    app = make_app(path)
    with app.app_context():
        seed_database(PASSWORD)
        db.session.remove()
        db.engine.dispose()
    return path


@pytest.fixture
def app(tmp_path, seeded_db):
    path = tmp_path / "test.db"
    shutil.copy(seeded_db, path)
    app = make_app(path)
    yield app
    with app.app_context():
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def csrf_from(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def login(client, username, password=PASSWORD, **extra):
    return client.post("/login", data={
        "csrf_token": csrf_from(client),
        "username": username,
        "password": password,
        **extra,
    })

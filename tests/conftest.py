import shutil

import pytest
from flask.testing import FlaskClient

from app import create_app
from models import db
from scripts.seed import seed_database

PASSWORD = "test-only-password-4013"


class CsrfClient(FlaskClient):
    """Sends the session's CSRF token with every POST, as the real forms do (SEC-03).

    Pass csrf=False to post without it, as a forged cross-site request would.
    """

    def post(self, *args, csrf=True, **kwargs):
        if csrf:
            with self.session_transaction() as sess:
                token = sess.setdefault("csrf_token", "test-csrf-token")
            kwargs["data"] = {"csrf_token": token, **(kwargs.get("data") or {})}
        return super().post(*args, **kwargs)


def make_app(path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-only-key",
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{path}",
    })
    app.test_client_class = CsrfClient
    return app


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


def login(client, username, password=PASSWORD, **extra):
    return client.post("/login", data={
        "username": username,
        "password": password,
        **extra,
    })

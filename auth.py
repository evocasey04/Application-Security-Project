"""Password checking."""
from sqlalchemy import select
from werkzeug.security import check_password_hash

from models import User, db


def authenticate(username: str, password: str) -> User | None:
    """Return the user if the username and password match."""
    user = db.session.scalar(select(User).where(User.username == username))
    if user is None or not check_password_hash(user.password_hash, password):
        return None
    return user

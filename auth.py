"""Password checking and account lockout."""
import re
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from models import User, db

MAX_FAILED_LOGINS = 5
LOCKOUT = timedelta(minutes=15)

# Checked when the username doesn't exist, so that case takes as long as a real one
# and response time doesn't reveal which usernames are valid.
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(32))

# A same-site path only. Whitespace and backslashes are refused because browsers
# clean them up, which can turn "/\evil.test" into "//evil.test".
_SAFE_NEXT = re.compile(r"/(?!/)[^\\\s]*")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def authenticate(username: str, password: str) -> User | None:
    """Return the user if the login is valid. Callers get no hint about why it wasn't."""
    user = db.session.scalar(select(User).where(User.username == username))
    password_ok = check_password_hash(user.password_hash if user else _DUMMY_HASH, password)
    if user is None:
        return None

    if user.locked_until and user.locked_until > utcnow():
        return None

    if password_ok:
        user.failed_logins = 0
        user.locked_until = None
        db.session.commit()
        return user

    # Incremented in SQL so parallel guesses can't overwrite each other's count.
    user.failed_logins = User.failed_logins + 1
    db.session.commit()
    if user.failed_logins >= MAX_FAILED_LOGINS:
        user.failed_logins = 0
        user.locked_until = utcnow() + LOCKOUT
        db.session.commit()
    return None


def is_safe_next(target: str | None) -> bool:
    """Stops ?next= from sending someone to another site after they log in."""
    return bool(target) and _SAFE_NEXT.fullmatch(target) is not None

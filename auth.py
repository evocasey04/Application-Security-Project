"""Password checking, login lockout and the password policy (SEC-01)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from models import User, db

MAX_FAILED_LOGINS = 5
LOCKOUT = timedelta(minutes=15)

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128  # long enough for passphrases, short enough to keep hashing cheap
COMMON_PASSWORDS = {
    "password1234", "password12345", "password123456", "123456789012", "qwertyuiop12",
    "letmein12345", "welcome12345", "spendscope123", "administrator", "changeme1234",
}

# Checked against when the username doesn't exist, so a wrong username takes as long as a wrong password.
_DUMMY_HASH = generate_password_hash("not-a-real-password")


def _now() -> datetime:
    # SQLite stores naive datetimes, so lockout times are kept as naive UTC.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def is_locked(user: User) -> bool:
    return user.locked_until is not None and user.locked_until > _now()


def authenticate(username: str, password: str) -> User | None:
    """Return the user if the username and password match and the account isn't locked.

    Every failure returns None, so the caller can't tell an unknown user from a wrong
    password or a locked account. The password hash is checked in every case so the
    response time doesn't give it away either.
    """
    user = db.session.scalar(select(User).where(User.username == username))
    if user is None:
        check_password_hash(_DUMMY_HASH, password)
        return None

    password_ok = check_password_hash(user.password_hash, password)
    if is_locked(user):
        return None
    if not password_ok:
        _record_failure(user)
        return None

    user.failed_logins = 0
    user.locked_until = None
    db.session.commit()
    return user


def _record_failure(user: User) -> None:
    user.failed_logins += 1
    if user.failed_logins >= MAX_FAILED_LOGINS:
        user.locked_until = _now() + LOCKOUT
        user.failed_logins = 0
    db.session.commit()


def password_problems(password: str, username: str = "") -> list[str]:
    """Return what's wrong with a new password, or an empty list if it meets the policy."""
    problems = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Use {MAX_PASSWORD_LENGTH} characters or fewer.")
    if password.lower() in COMMON_PASSWORDS:
        problems.append("Choose a less common password.")
    if username and username.lower() in password.lower():
        problems.append("Don't include your username in the password.")
    return problems

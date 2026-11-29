"""Password checking, login lockout and the password policy (SEC-01); server-side sessions (SEC-02)."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from werkzeug.security import check_password_hash, generate_password_hash

from models import User, UserSession, db

IDLE_TIMEOUT = timedelta(minutes=30)
MAX_SESSION_AGE = timedelta(hours=8)  # a working day; then sign in again however active (ASVS 7.3.2)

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
    # SEC-01 (T-BF-5 fix): increment the counter with an atomic DB-side UPDATE instead of a
    # read-modify-write in Python. Concurrent failed logins were losing updates, so the
    # counter never reached the threshold and the lockout could be raced. The atomic
    # increment accumulates correctly under concurrency; the account is then locked once
    # the stored count crosses the limit.
    db.session.execute(
        update(User).where(User.id == user.id).values(failed_logins=User.failed_logins + 1)
    )
    db.session.commit()
    db.session.refresh(user)
    if user.failed_logins >= MAX_FAILED_LOGINS:
        db.session.execute(
            update(User).where(User.id == user.id).values(
                locked_until=_now() + LOCKOUT, failed_logins=0
            )
        )
        db.session.commit()
        db.session.refresh(user)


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


# ---------- Sessions (SEC-02) ----------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(user: User) -> str:
    """Record a new session for the user and return the random token to put in the cookie."""
    token = secrets.token_urlsafe(32)
    now = _now()
    db.session.add(UserSession(token_hash=_hash_token(token), user=user, created_at=now, last_seen=now))
    db.session.commit()
    return token


def resume_session(token: str | None) -> tuple[User | None, str | None]:
    """Return (user, expired) for a session token, where expired says why a session ended.

    An unknown token gives (None, None). A session idle for longer than IDLE_TIMEOUT gives
    (None, "idle"); one older than MAX_SESSION_AGE, however active, gives (None, "max_age").
    Both are deleted. Otherwise its last-seen time is moved on.
    """
    if not token:
        return None, None
    record = db.session.scalar(select(UserSession).where(UserSession.token_hash == _hash_token(token)))
    if record is None:
        return None, None
    now = _now()
    expired = ("idle" if now - record.last_seen > IDLE_TIMEOUT
               else "max_age" if now - record.created_at > MAX_SESSION_AGE else None)
    if expired:
        db.session.delete(record)
        db.session.commit()
        return None, expired
    record.last_seen = now
    db.session.commit()
    return record.user, None


def end_session(token: str | None) -> None:
    """Delete the session on the server, so the old cookie stops working even if it was copied."""
    if token:
        db.session.execute(delete(UserSession).where(UserSession.token_hash == _hash_token(token)))
        db.session.commit()


def end_user_sessions(user: User, keep_token: str | None = None) -> None:
    """Sign the user out everywhere, e.g. after a password change (ASVS 7.4.3).

    keep_token is left alone, so someone changing their own password stays signed in on this device.
    """
    query = delete(UserSession).where(UserSession.user_id == user.id)
    if keep_token:
        query = query.where(UserSession.token_hash != _hash_token(keep_token))
    db.session.execute(query)
    db.session.commit()

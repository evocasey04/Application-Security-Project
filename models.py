"""Database tables and scoped vendor queries.

Roles are rows, linked to permissions through role_permissions, so roles can be
added, removed or merged by changing data. Code only ever asks about permissions.
"""
import sqlite3
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import DDL, CheckConstraint, Column, ForeignKey, Table, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import joinedload
from werkzeug.security import generate_password_hash

from data import VendorRules

db = SQLAlchemy()


@event.listens_for(Engine, "connect")
def enforce_sqlite_foreign_keys(connection, _record):
    # SQLite ignores foreign keys unless asked, which would let a role in use be deleted.
    if isinstance(connection, sqlite3.Connection):
        connection.execute("PRAGMA foreign_keys=ON")


role_permissions = Table(
    "role_permissions",
    db.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)


class Permission(db.Model):
    __tablename__ = "permissions"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(40), unique=True, nullable=False)


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(40), unique=True, nullable=False)
    label = db.Column(db.String(80), nullable=False)
    permissions = db.relationship(Permission, secondary=role_permissions)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False)
    department_id = db.Column(db.ForeignKey("departments.id", ondelete="RESTRICT"))
    failed_logins = db.Column(db.Integer, nullable=False, default=0)  # since the last success or lockout
    locked_until = db.Column(db.DateTime)  # naive UTC; sign-in refused until then

    role = db.relationship(Role)
    department = db.relationship(Department)

    @property
    def initials(self) -> str:
        return "".join(part[0] for part in self.name.split()[:2]).upper()

    def can(self, permission: str) -> bool:
        return any(p.key == permission for p in self.role.permissions)


class UserSession(db.Model):
    """A signed-in session, kept on the server so logout and the idle timeout really end it (SEC-02).

    The cookie only holds a random token; the table stores its SHA-256 hash, so a copy of the
    database can't be used to sign in.
    """
    __tablename__ = "user_sessions"

    id = db.Column(db.Integer, primary_key=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False)
    user_id = db.Column(db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False)  # naive UTC
    last_seen = db.Column(db.DateTime, nullable=False)  # naive UTC; the idle timeout counts from here

    user = db.relationship(User)


class Vendor(VendorRules, db.Model):
    __tablename__ = "vendors"
    __table_args__ = (
        CheckConstraint("annual_cost >= 0", name="ck_vendor_cost"),
        CheckConstraint("utilisation BETWEEN 0 AND 100", name="ck_vendor_utilisation"),
        CheckConstraint("notice_days >= 0", name="ck_vendor_notice"),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    department_id = db.Column(db.ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False)
    annual_cost = db.Column(db.Integer, nullable=False)
    utilisation = db.Column(db.Integer, nullable=False)  # % of purchased capacity in use
    renewal_date = db.Column(db.Date, nullable=False)
    auto_renew = db.Column(db.Boolean, nullable=False)
    notice_days = db.Column(db.Integer, nullable=False)

    department = db.relationship(Department)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # SQLite stores naive datetimes; kept as UTC


class AuditEvent(db.Model):
    """One row per security-relevant action (SEC-07). Append-only: rows are never updated or deleted.

    The user's id, username and department are copied in rather than linked, so the record
    stays complete after the account is renamed or deleted.
    """
    __tablename__ = "audit_events"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    user_id = db.Column(db.Integer)  # no foreign key on purpose, see above
    username = db.Column(db.String(80))
    action = db.Column(db.String(40), nullable=False)
    target = db.Column(db.String(255))
    department = db.Column(db.String(80))
    outcome = db.Column(db.String(20), nullable=False, default="success")  # success | failure
    details = db.Column(db.String(500))
    ip_address = db.Column(db.String(45))


# The database itself refuses changes to audit rows, whatever code path tries it.
for _operation in ("UPDATE", "DELETE"):
    event.listen(AuditEvent.__table__, "after_create", DDL(
        f"CREATE TRIGGER audit_events_no_{_operation.lower()} BEFORE {_operation} ON audit_events "
        "BEGIN SELECT RAISE(ABORT, 'audit events are append-only'); END"
    ).execute_if(dialect="sqlite"))


@event.listens_for(AuditEvent, "before_update")
@event.listens_for(AuditEvent, "before_delete")
def _audit_events_are_append_only(_mapper, _connection, _target):
    raise PermissionError("Audit events can't be changed or deleted.")


def record_event(**fields) -> AuditEvent:
    event_row = AuditEvent(**fields)
    db.session.add(event_row)
    db.session.commit()
    return event_row


def recent_events(limit: int) -> list[AuditEvent]:
    return list(db.session.scalars(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)))


def count_events(actions=None, outcome=None, since=None) -> int:
    query = select(func.count(AuditEvent.id))
    if actions:
        query = query.where(AuditEvent.action.in_(actions))
    if outcome:
        query = query.where(AuditEvent.outcome == outcome)
    if since:
        query = query.where(AuditEvent.created_at >= since)
    return db.session.scalar(query)


def _vendors_visible_to(user: User):
    """Vendors the user may see: without view_all, only their own department's."""
    query = select(Vendor).options(joinedload(Vendor.department)).order_by(Vendor.id)
    if not user.can("view_all"):
        query = query.where(Vendor.department_id == user.department_id)
    return query


def vendors_for(user: User) -> list[Vendor]:
    return list(db.session.scalars(_vendors_visible_to(user)))


def get_vendor(vendor_id: int) -> Vendor | None:
    return db.session.get(Vendor, vendor_id)


def get_vendor_for(user: User, vendor_id: int) -> Vendor | None:
    """One vendor, but only if the user may see it (SEC-04).

    Uses the same department rule as the lists, so a user without view_all
    gets None for another department's vendor, exactly as if it didn't exist.
    """
    return db.session.scalar(_vendors_visible_to(user).where(Vendor.id == vendor_id))


def _vendor_columns(fields: dict) -> dict:
    """Form fields use the department's name; the table stores its id."""
    fields = dict(fields)
    fields["department"] = db.session.scalar(select(Department).where(Department.name == fields["department"]))
    return fields


def create_vendor(fields: dict) -> Vendor:
    vendor = Vendor(**_vendor_columns(fields))
    db.session.add(vendor)
    db.session.commit()
    return vendor


def create_vendors(rows: list[dict]) -> list[Vendor]:
    """Add several vendors in one transaction, so a CSV import is all-or-nothing (SEC-06)."""
    vendors = [Vendor(**_vendor_columns(fields)) for fields in rows]
    db.session.add_all(vendors)
    db.session.commit()
    return vendors


def update_vendor(vendor: Vendor, fields: dict) -> Vendor:
    for key, value in _vendor_columns(fields).items():
        setattr(vendor, key, value)
    db.session.commit()
    return vendor


def delete_vendor(vendor: Vendor) -> None:
    db.session.delete(vendor)
    db.session.commit()


def all_users() -> list[User]:
    return list(db.session.scalars(select(User).options(joinedload(User.role), joinedload(User.department))
                                   .order_by(User.name)))


def get_user(user_id: int) -> User | None:
    return db.session.get(User, user_id)


def count_users_with_permission(permission: str) -> int:
    """How many accounts hold a permission, e.g. how many can still manage users (SEC-08)."""
    return db.session.scalar(
        select(func.count(User.id.distinct()))
        .join(Role, User.role_id == Role.id)
        .join(role_permissions, role_permissions.c.role_id == Role.id)
        .join(Permission, Permission.id == role_permissions.c.permission_id)
        .where(Permission.key == permission)
    )


def get_user_by_username(username: str) -> User | None:
    return db.session.scalar(select(User).where(User.username == username))


def _user_columns(fields: dict) -> dict:
    """Form fields use the role key and department name; the table stores ids. A blank password is left unchanged."""
    columns = {
        "username": fields["username"],
        "name": fields["name"],
        "role": db.session.scalar(select(Role).where(Role.key == fields["role"])),
        "department": db.session.scalar(select(Department).where(Department.name == fields["department"]))
        if fields["department"] else None,
    }
    if fields["password"]:
        columns["password_hash"] = generate_password_hash(fields["password"])
    return columns


def create_user(fields: dict) -> User:
    user = User(**_user_columns(fields))
    db.session.add(user)
    db.session.commit()
    return user


def update_user(user: User, fields: dict) -> User:
    for key, value in _user_columns(fields).items():
        setattr(user, key, value)
    db.session.commit()
    return user


def delete_user(user: User) -> None:
    db.session.delete(user)
    db.session.commit()

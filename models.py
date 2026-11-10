"""Database tables and scoped vendor queries.

Roles are rows, linked to permissions through role_permissions, so roles can be
added, removed or merged by changing data. Code only ever asks about permissions.
"""
import sqlite3

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, Column, ForeignKey, Table, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import joinedload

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
    failed_logins = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime)  # naive UTC
    session_version = db.Column(db.Integer, nullable=False, default=1)  # bumping it ends every session

    role = db.relationship(Role)
    department = db.relationship(Department)

    @property
    def initials(self) -> str:
        return "".join(part[0] for part in self.name.split()[:2]).upper()

    def can(self, permission: str) -> bool:
        return any(p.key == permission for p in self.role.permissions)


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


def _vendors_visible_to(user: User):
    """Vendors the user may see: without view_all, only their own department's."""
    query = select(Vendor).options(joinedload(Vendor.department)).order_by(Vendor.id)
    if not user.can("view_all"):
        query = query.where(Vendor.department_id == user.department_id)
    return query


def vendors_for(user: User) -> list[Vendor]:
    return list(db.session.scalars(_vendors_visible_to(user)))


def get_vendor_for(user: User, vendor_id: int) -> Vendor | None:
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


def update_vendor(vendor: Vendor, fields: dict) -> Vendor:
    for key, value in _vendor_columns(fields).items():
        setattr(vendor, key, value)
    db.session.commit()
    return vendor


def delete_vendor(vendor: Vendor) -> None:
    db.session.delete(vendor)
    db.session.commit()

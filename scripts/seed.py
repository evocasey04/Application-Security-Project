"""Rebuild the local database from the synthetic definitions in data.py.

Run from the project root:  python -m scripts.seed
This deletes and recreates every table, so anything changed in the app is lost.
"""
import os
import sys
from datetime import datetime

from werkzeug.security import generate_password_hash

import data
from app import create_app
from models import Department, Permission, Role, User, Vendor, db

MIN_SEED_PASSWORD_LENGTH = 12
LOCKED_UNTIL = datetime(2099, 1, 1)


def seed_database(password: str) -> None:
    """Replace all tables with the seed data. Needs an app context."""
    db.drop_all()
    db.create_all()

    departments = {name: Department(name=name) for name in data.DEPARTMENTS}
    permissions = {key: Permission(key=key) for key in data.PERMISSIONS}
    roles = {
        key: Role(key=key, label=role["label"], permissions=[permissions[p] for p in sorted(role["permissions"])])
        for key, role in data.ROLES.items()
    }
    db.session.add_all([*departments.values(), *permissions.values(), *roles.values()])

    for account in data.SEED_USERS:
        db.session.add(User(
            username=account["username"],
            name=account["name"],
            password_hash=generate_password_hash(password),
            role=roles[account["role"]],
            department=departments.get(account["department"]),
            locked_until=LOCKED_UNTIL if account.get("locked") else None,
        ))

    for row in data.generate_vendors():
        db.session.add(Vendor(**{**row, "department": departments[row["department"]]}))

    db.session.commit()


def main() -> int:
    password = os.environ.get("SPENDSCOPE_SEED_PASSWORD", "")
    if len(password) < MIN_SEED_PASSWORD_LENGTH:
        print(f"Set SPENDSCOPE_SEED_PASSWORD in .env (at least {MIN_SEED_PASSWORD_LENGTH} characters). "
              "See .env.example.", file=sys.stderr)
        return 1

    with create_app().app_context():
        seed_database(password)
        print(f"Seeded {db.session.query(Vendor).count()} vendors and {db.session.query(User).count()} users "
              f"(seed {data.SEED}, base date {data.BASE_DATE}) into {db.engine.url.database}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

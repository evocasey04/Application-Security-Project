import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import data
from conftest import login
from models import Permission, Role, User, Vendor, db, get_vendor_for, vendors_for


def user(username):
    return db.session.scalar(select(User).where(User.username == username))


def vendor_id(department):
    return db.session.scalar(select(Vendor.id).join(Vendor.department).where(Vendor.department.has(name=department)))


def test_generator_is_reproducible():
    assert data.generate_vendors() == data.generate_vendors()


def test_seed_is_within_planned_volumes_and_covers_every_case(app):
    with app.app_context():
        vendors = list(db.session.scalars(select(Vendor)))
        assert 40 <= len(vendors) <= 80
        assert {v.risk for v in vendors} == {"high", "medium", "low"}
        assert {v.department.name for v in vendors} == set(data.DEPARTMENTS)
        assert any(v.underused for v in vendors)
        assert {0, 100} <= {v.utilisation for v in vendors}
        assert 0 in {v.renews_in for v in vendors}


def test_risk_uses_the_fixed_date_not_the_real_clock(app):
    with app.app_context():
        vendor = db.session.scalar(select(Vendor).where(Vendor.name == "DataPipe Analytics"))
        assert vendor.renews_in == 41 and vendor.risk == "high"


def test_owner_only_sees_their_own_department(app):
    with app.app_context():
        owner = user("owner_fin")
        assert {v.department.name for v in vendors_for(owner)} == {"Finance"}
        assert get_vendor_for(owner, vendor_id("Marketing")) is None
        assert get_vendor_for(owner, vendor_id("Finance")) is not None


def test_idor_returns_404_over_http(app, client):
    with app.app_context():
        finance, marketing = vendor_id("Finance"), vendor_id("Marketing")
    login(client, "owner_fin")
    assert client.get(f"/vendors/{finance}").status_code == 200
    assert client.get(f"/vendors/{marketing}").status_code == 404


@pytest.mark.parametrize("username, path, expected", [
    ("owner_fin", "/users", 403),
    ("owner_fin", "/audit", 403),
    ("owner_fin", "/import", 403),
    ("analyst", "/users", 403),
    ("analyst", "/import", 200),
    ("viewer", "/vendors/new", 403),
    ("viewer", "/import", 403),
    ("viewer", "/audit", 200),
    ("admin", "/users", 200),
])
def test_permissions_are_enforced_on_the_server(client, username, path, expected):
    login(client, username)
    assert client.get(path).status_code == expected


@pytest.mark.parametrize("username", ["admin", "analyst", "owner_fin", "owner_mkt", "viewer"])
def test_dashboard_renders_for_every_role(client, username):
    login(client, username)
    assert client.get("/dashboard").status_code == 200


def test_a_new_role_works_without_code_changes(app, client):
    with app.app_context():
        export = db.session.scalar(select(Permission).where(Permission.key == "export"))
        contractor = Role(key="contractor", label="Contractor", permissions=[export])
        db.session.add(contractor)
        user("analyst").role = contractor
        db.session.commit()

    login(client, "analyst")
    html = client.get("/dashboard").get_data(as_text=True)
    assert "Contractor" in html
    assert "isn't assigned to a department" in html
    assert client.get("/reports/export").status_code == 200
    assert client.get("/import").status_code == 403


def test_merging_roles_moves_users_then_removes_the_old_role(app, client):
    with app.app_context():
        finance = db.session.scalar(select(Role).where(Role.key == "finance"))
        auditor = db.session.scalar(select(Role).where(Role.key == "auditor"))
        for member in db.session.scalars(select(User).where(User.role == finance)):
            member.role = auditor
        db.session.delete(finance)
        db.session.commit()

    login(client, "analyst")
    assert client.get("/audit").status_code == 200
    assert client.get("/import").status_code == 403


def test_a_role_still_in_use_cannot_be_deleted(app):
    with app.app_context():
        finance = db.session.scalar(select(Role).where(Role.key == "finance"))
        with pytest.raises(IntegrityError):
            db.session.execute(Role.__table__.delete().where(Role.id == finance.id))
        db.session.rollback()

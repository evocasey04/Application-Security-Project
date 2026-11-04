# Synthetic data

All data is invented and the app runs locally only (`127.0.0.1`, no third-party calls at runtime).
Nothing real, including personal data, belongs in this repo or the database.

## Rebuilding

```
python -m scripts.seed
```

This **deletes and recreates every table** in `instance/spendscope.db`, which is git-ignored.

- **Seed:** `data.SEED = 4013`, so the same vendors come back in the same order.
- **Date:** `data.BASE_DATE = 2 Nov 2026` is the app's "today" for renewal and risk calculations, so
  evidence doesn't drift from day to day. Login lockouts and session expiry use the real clock.
- **Passwords:** every seeded account gets `SPENDSCOPE_SEED_PASSWORD` from `.env`, stored as a scrypt hash.
  Record credentials in the test plan, not in this repo.

## Volumes

| Entity | Count | Notes |
|---|---|---|
| Departments | 5 | Finance, Marketing, IT, Operations, HR |
| Roles | 4 | See below |
| Permissions | 7 | Linked to roles through `role_permissions` |
| Users | 6 | See below |
| Vendors | 66 | 14 curated, 6 edge cases, 46 generated |

Edge cases cover a very long name, a unicode name, 0% and 100% utilisation, a renewal today and a renewal
10 years out. An empty name isn't seeded because it's invalid: test it against the create-vendor validation.

## Accounts

| Username | Role | Department | Used to test |
|---|---|---|---|
| `admin` | Admin | All | Authorised full access, the RBAC baseline |
| `analyst` | Finance analyst | All | Import and export, but no admin pages |
| `owner_fin` | Department owner | Finance | "User A" in the IDOR test |
| `owner_mkt` | Department owner | Marketing | "User B", whose records A must not reach |
| `viewer` | Auditor | All | Read-only: write routes must be refused on the server |
| `locked` | Department owner | Finance | Refused login, even with the right password |

## Changing roles

Code and templates only check permissions, never role names, so roles are just data.
Edit `ROLES` and `SEED_USERS` in `data.py`, then rebuild:

- **Add a role:** add an entry to `ROLES`.
- **Remove a role:** delete it from `ROLES` and move its accounts in `SEED_USERS`.
- **Merge roles:** move the accounts to the role you're keeping, give that role any permissions it needs,
  and delete the other.
- **New permission:** add it to `PERMISSIONS`, grant it in `ROLES`, then check it in a route with `require()`.

The database refuses to delete a role that users still hold. Scoping follows the `view_all` permission:
a role without it only sees vendors in the user's own department.

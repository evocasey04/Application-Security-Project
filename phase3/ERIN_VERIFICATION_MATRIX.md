# Erin — Verification Matrix and Evidence Index

**Owner:** Erin  
**Branch at baseline:** `erin/sec-06-08`  
**Baseline commit:** `d5dacb2`  
**Baseline date:** 1 December 2026  
**Environment:** Windows, local app at `127.0.0.1:5057`, synthetic data only

## Verification matrix

| Story | AI claim | T-ID | Expected result | Actual result | Verdict | EV-ID |
|---|---|---|---|---|---|---|
| SEC-06 | CSV uploads must be validated before import: 1000-row limit, size/type/encoding/header/field/value checks, formula-injection rejection, and permission enforcement. | T-06-P1 | Valid CSV imports exactly the supplied rows and adds the correct vendor count. | Automated/manual check passes; 36 Erin checks pass overall. | Verifying | EV-E06-01 |
| SEC-06 | Unsupported, oversized, binary, malformed, formula-bearing or too-large imports are rejected and import is all-or-nothing. | T-06-N1 | HTTP 400/413 is returned, no partial rows are added, and the user sees a clear error. | Erin's test file confirms wrong extension, disguised executable names, size, binary/UTF-8, bad header, formula, row and row-count rejection. | Verifying | EV-E06-02 |
| SEC-06 | Users without `import_csv` cannot use import or template routes. | T-06-P2 | `owner_fin` and `viewer` receive 403 for upload and template routes. | Automated check passes. | Verified | EV-E06-03 |
| SEC-07 | Security-relevant sign-in, vendor, and user actions are written to the audit trail. | T-07-P1 | Login success/failure and vendor/user changes appear with the action, actor, target, outcome and details. | Automated test passes for the expected events; password text is absent. | Verified | EV-E07-01 |
| SEC-07 | Audit rows are append-only and only admin/auditor accounts may view the audit page. | T-07-N1 | Database update/delete attempts are refused; analyst/owner receive 403 and admin/viewer receive 200. | Automated test passes. | Verified | EV-E07-02 |
| SEC-07 | Audit input and output cannot forge or inject log lines. | T-07-N2 | Control and format characters are removed and content is length-capped. | Audit sanitization is implemented and needs screenshot/API evidence. | Inconclusive | EV-E07-03 |
| SEC-08 | Non-admin accounts cannot create, edit or delete users. | T-08-N1 | Analyst, owner and viewer POST attempts receive 403 and make no change. | Automated test passes. | Verified | EV-E08-01 |
| SEC-08 | An admin cannot change their own role; the last admin cannot be demoted or deleted. | T-08-N2 | Requests return a clear 400/403 and account/role state remains unchanged. | Automated test passes. | Verified | EV-E08-02 |
| SEC-08 | Weak passwords are rejected on create and edit. | T-08-P1 | Short, common, username-containing and over-length passwords are rejected. | Automated test passes. | Verified | EV-E08-03 |

## Evidence index

| EV-ID | Evidence file/output | Test(s) supported | Branch / commit | Runner | Status |
|---|---|---|---|---|---|
| EV-E06-01 | `phase3/evidence/EV-E06-01-valid-import.png` | T-06-P1 | `erin/sec-06-08` / browser v1 | Erin | Screenshot captured |
| EV-E06-02 | `phase3/evidence/EV-E06-02-formula-rejection.png` | T-06-N1 | `erin/sec-06-08` / browser v1 | Erin | Screenshot captured |
| EV-E06-03 | `tests/test_erin_checks.py::test_import_needs_permission` | T-06-P2 | `erin/sec-06-08` / `d5dacb2` | Erin | Captured by pytest |
| EV-E07-01 | `phase3/evidence/EV-E07-01-audit-log.png` | T-07-P1 | `erin/sec-06-08` / browser v1 | Erin | Screenshot captured |
| EV-E07-02 | `tests/test_erin_checks.py::test_audit_rows_cannot_be_edited_or_deleted`, permission tests | T-07-N1 | `erin/sec-06-08` / `d5dacb2` | Erin | Captured by pytest |
| EV-E07-03 | **To capture:** log-injection request plus audit-log screenshot/API result | T-07-N2 | v1 commit tested: `d5dacb2`; v2: pending | Erin | Pending |
| EV-E08-01 | `phase3/evidence/EV-E08-01-users-admin.png` | T-08-P1 | `erin/sec-06-08` / browser v1 | Erin | Screenshot captured |
| EV-E08-02 | `phase3/evidence/EV-E08-02-owner-fin-denied.png` | T-08-N1 | `erin/sec-06-08` / browser v1 | Erin | Screenshot captured |
| EV-E08-03 | `tests/test_erin_checks.py::test_weak_passwords_rejected_on_create`, edit test | T-08-P1 | `erin/sec-06-08` / `d5dacb2` | Erin | Captured by pytest |

## SEC-06 to SEC-08 manual evidence checklist

- [ ] Positive: valid CSV imported and vendor count audited.
- [ ] Negative: renamed `.exe`, `.csv.exe`, wrong MIME, oversized file, malformed rows and formula prefixes.
- [ ] Downloaded template re-opened in Excel for formula-injection behavior.
- [ ] `POST /import_csv` attempted as `owner_fin` and `viewer`.
- [ ] Confirmed login success/failure, vendor changes/deletes and role/user changes generate audit rows.
- [ ] Captured newline/HTML log-injection attempt and audited stored value.
- [ ] Confirmed no audit edit/delete route exists and only admin/auditor view it.
- [ ] Non-admin create/edit/delete attempts captured.
- [ ] Last-admin and self-role-change attacks captured.
- [ ] Weak-password create/edit attempts captured.

## Cross-test placeholders

Darren and Evan evidence will be inserted here only after they supply EV-IDs and the branch/commit tested:

| T-ID | Story | Independent Erin test | EV-ID | Evidence | Verdict |
|---|---|---|---|---|---|
| T-C06 | SEC-02 | Erin cross-test: logout replay/cookie flags and open-redirect bypass patterns | EV-E02-X01 | 4 cross-test cases; 18-file suite passing includes SEC-02 checks | Verified by automated test |
| T-C07 | SEC-03 | Forged logout/delete CSRF rejection plus headers/CSP/framing | EV-E03-X01 | Cross-test cases pass | Verified by automated test |
| T-C08 | SEC-05 | XSS/control characters, number/date boundaries, hidden department, search sanitization | EV-E05-X01 | Cross-test cases pass | Verified by automated test |

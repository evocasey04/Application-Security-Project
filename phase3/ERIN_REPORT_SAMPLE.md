# Erin — Fill-In-Ready Report Samples

The passages below are based on work actually completed during Phase 3. Replace every `[FILL...]` marker and insert the evidence filename or screenshot exactly once in the matrix. Do not write “the app is secure”; use bounded assurance language.

## 1.1 Responsibility Matrix — Erin row

| Team member | Phase 2 implementation | Phase 3 own verification | Cross-verification | Phase 3 deliverables |
|---|---|---|---|---|
| Paritchamon Barnwell (Erin) | SEC-06 CSV import, SEC-07 audit trail, SEC-08 user and role management | SEC-06, SEC-07 and SEC-08 on v1; independent automated and browser checks | Evan’s SEC-02, SEC-03 and SEC-05 | Verification matrix, evidence index, Erin evidence/screenshots, cross-test evidence, demo run sheet support, v2 regression record |

## 6. Independent Security Verification

### 6.1 Erin Verification Approach

On the v1 baseline, Erin tested SEC-06 (secure CSV import), SEC-07 (audit logging), and SEC-08 (user and role management) against the application claims recorded in the Phase 2 work plan. Testing was carried out against the local instance at `http://127.0.0.1:5057` using synthetic accounts and data. Automated pytest checks were used for reproducible state and permission checks; browser screenshots were used to show the positive import, rejected formula-bearing import, audit events, and permission-denied screens.

Manual and automated checks were marked Positive (P) or Negative (N). Positive tests demonstrated permitted behaviour, while negative tests demonstrated that malformed input or unauthorised actions were blocked. The tests were linked to EV-IDs in the evidence index and were executed only against the team’s local environment.

Erin also cross-tested Evan’s SEC-02, SEC-03 and SEC-05 implementations. These were independent checks with different test paths and did not copy Evan’s evidence. [FILL: State the final EV-ID and screenshot or automated-output evidence supplied by Evan/Erin here.] 

### 6.2 SEC-06–SEC-08 Manual and Automated Tests

| T-ID | Story | Test | Expected result | Actual result | Verdict | Evidence |
|---|---|---|---|---|---|---|
| T-06-P1 | SEC-06 | Upload a valid UTF-8 CSV containing one or more correctly formatted vendor rows. | The import succeeds and the vendor count increases by the number of valid rows. | The browser import succeeded and the audit log recorded a successful import. | Verified | EV-E06-01 |
| T-06-N1 | SEC-06 | Upload a formula-bearing CSV and a disguised executable name. | Formula cells and non-`.csv` filenames are rejected and no vendor is imported. | Browser formula rejection showed “Nothing was imported” and the automated checks rejected `.exe` and `.csv.exe` names. | Verified | EV-E06-02 |
| T-06-P2 | SEC-06 | Attempt import and template access as `owner_fin` and `viewer`. | Users without `import_csv` receive 403. | Automated tests returned 403 for both users and both routes. | Verified | EV-E06-03 |
| T-07-P1 | SEC-07 | Sign in, add/change/delete a vendor, and change/delete a user. | Security-relevant events appear in the audit log with actor and outcome. | Automated checks and the browser audit page showed sign-in and import events. [FILL: Add vendor/user event screenshot or pytest output.] | Verified | EV-E07-01 |
| T-07-N1 | SEC-07 | Attempt direct database UPDATE/DELETE and open audit routes as different roles. | Audit rows cannot be edited/deleted and only admin/auditor roles can view the log. | Append-only ORM/database checks passed; role checks passed. | Verified | EV-E07-02 |
| T-07-N2 | SEC-07 | Submit newline, HTML and control-character text as an attempted username. | Control/format characters are removed and HTML is rendered safely. | Automated log-sanitization coverage was added and passed. [FILL: Insert captured rendered audit-log result.] | [FILL: Verified / Inconclusive] | EV-E07-03 |
| T-08-N1 | SEC-08 | POST create/edit/delete routes as analyst, owner and viewer. | Non-admin requests receive 403 and make no change. | Automated checks passed. Browser evidence showed `owner_fin` receiving 403 on `/users`. | Verified | EV-E08-01 |
| T-08-N2 | SEC-08 | Attempt to change the admin's own role and remove/demote the last admin. | Requests are refused and the account state is unchanged. | Automated checks passed. [FILL: Add manual screenshot if required.] | Verified | EV-E08-02 |
| T-08-P1 | SEC-08 | Enter weak passwords on user create and edit. | Short, common, username-containing or over-length passwords are rejected. | Automated create/edit checks passed. | Verified | EV-E08-03 |

### 6.3 Erin Cross-Tests

A separate independent suite was created for Erin’s cross-tests of Evan’s implementation:

- **SEC-02:** logout replay/cookie flags and `?next=` bypass patterns.
- **SEC-03:** forged logout and vendor-delete requests, security headers and framing policy.
- **SEC-05:** vendor-name XSS/control-character rejection, number/date boundaries, hidden department tampering and search sanitization.

The cross-test suite was run on v2 and produced **18 passing tests**. [FILL: Add the exact EV-ID and screenshot or terminal evidence reference for each cross-test, for example EV-E02-X01, EV-E03-X01 and EV-E05-X01.] 

## 6.5 Security Verification Matrix — Erin stories

| Story | Claim | Evidence | Verdict |
|---|---|---|---|
| SEC-06 | Only permitted users can import a size/type/encoding/header/field constrained CSV; formula cells are rejected; no partial import occurs. | Automated pytest coverage plus browser screenshots EV-E06-01 and EV-E06-02. | Verified in scope; browser/manual edge cases [FILL: complete if additional capture is required]. |
| SEC-07 | Security-relevant actions are logged, audit rows are append-only, and only admin/auditor users can view them. | EV-E07-01 and EV-E07-02, plus pytest output. | Verified, with EV-E07-03 [FILL: finalised as Verified or Inconclusive]. |
| SEC-08 | User management is admin-only; self-role changes and last-admin removal/demotion are prevented; weak passwords are refused. | EV-E08-01, EV-E08-02 and pytest coverage. | Verified |

## 7. AI Security Evaluation and Remediation

### 7.1 Erin Finding: CSV Import `/import` Route Alias

During browser testing, submitting the CSV form reached `/import` instead of `/import_csv` and received HTTP 405 Method Not Allowed. The route therefore exposed an inconsistent form submission path that prevented the import from reaching the SEC-06 validation code.

The automated SEC-06 tests alone did not reveal this browser-facing route mismatch. [FILL: State whether this claim was classified as a Failed security claim or a regression/route defect.] 

### 7.2 Root Cause

The CSV form and route aliases were not using the same method coverage. `/import_csv` accepted both GET and POST, while `/import` accepted GET only. A submission through `/import` therefore bypassed the import handler and returned 405 before any vendor data was processed.

### 7.3 Remediation

On local `v2`, the route was corrected by accepting POST through `/import` as well as `/import_csv`:

```text
@app.post("/import_csv")
@app.post("/import")
```

This change is committed locally as:

- Commit `634a6a8` — `FIX SEC-06: accept CSV uploads through import alias`

The Erin test and independent cross-test coverage is committed locally as:

- Commit `ea34580` — `TEST Erin: SEC-06-08 and Evan cross-tests`

### 7.4 Regression Testing

After the route fix, Erin reran the SEC-06/07/08 module and the independent cross-test module on `v2`. The combined focused run passed **41 tests**. [FILL: Insert final full-suite v2 count and exact test command/output EV-ID.] 

Browser retests should include:

- [ ] Valid CSV import redirects to `/vendors` and records a successful audit event.
- [ ] Formula-bearing CSV returns HTTP 400, lists the formula problem and imports no rows.
- [ ] `owner_fin` and `viewer` receive 403 for import routes.
- [ ] The `/import` and `/import_csv` browser submissions both reach the SEC-06 handler.
- [ ] The audit log contains success/rejection events and no password or raw secret value.
- [ ] The final screenshot set is named with EV-IDs and the tested v2 commit.

## 8. Conclusion — Erin Component

Erin’s contribution tested and documented SEC-06, SEC-07 and SEC-08, and cross-tested Evan’s SEC-02, SEC-03 and SEC-05 implementations. The browser and automated checks supported the positive and negative claims for file validation, append-only auditing, role protection and password policy, subject to the remaining evidence items marked above.

One browser-facing route defect was found and fixed on local `v2`, with separate test coverage committed. [FILL: State Darren’s SEC-01 fix and Evan/Darren SEC-03 finding collectively, if they are included in the final group conclusion.] 

Overall assurance should be stated as: “The v1 and v2 implementations passed the listed tests for the covered scope, while the remaining SAST/DAST, session-lifetime, password-spray and rescan limitations are documented as residual risk.”

## Appendix A.3 — Erin AI Usage Record Sample

| Field | Erin value |
|---|---|
| Date | 25–30 November 2026, plus Phase 3 verification 1 December 2026 |
| Tool/model | Claude Code / Claude Opus 5.5 for implementation and verification assistance |
| Purpose | Implement SEC-06, SEC-07 and SEC-08; later produce Phase 3 test, matrix and evidence material |
| Independently checked | Valid/invalid CSV uploads, audit append-only behavior, role/last-admin rules, browser route submission, independent cross-tests |
| Commit(s) | SEC-06 `f7e7b08`, SEC-07 `be01523`, SEC-08 `d5dacb2`; local v2 fix `634a6a8`; local v2 test commit `ea34580` |

**Prompt summary:** Erin supplied the Phase 2 work-plan requirements and asked for SEC-06, SEC-07 and SEC-08 implementation on a feature branch. In Phase 3, Erin asked for independent checks, a verification matrix, evidence index, browser evidence, and v2 regression records.

**AI claim to verify:** The AI claimed that SEC-06 rejected formula input, SEC-07 enforced append-only audit records, and SEC-08 protected self-role changes and the last administrator. Erin independently checked these claims with pytest and browser evidence.

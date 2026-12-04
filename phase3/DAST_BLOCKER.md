# DAST Execution Status

> **Superseded 1 Dec 2026:** ZAP 2.17.1 was installed and the v2 scan completed. See `DAST_RESULTS.md`.

**Requested date:** 1 December 2026  
**Target:** `http://127.0.0.1:5057`  
**Required versions:** v1 and v2  
**Status:** Not executed because OWASP ZAP is unavailable in the current environment

## Environment check

- Java runtime is installed.
- Docker Desktop client is installed, but the Linux Docker engine is not running.
- A native ZAP executable was not found under `C:\Program Files` or `C:\Program Files (x86)`.
- `winget` could not locate an OWASP ZAP package from its configured sources.
- Therefore, no ZAP baseline, active scan, authenticated session or report could be produced without downloading and installing ZAP or starting Docker Desktop with Linux containers.

## Required scans once ZAP is available

### v1

- [ ] Start v1 in an isolated worktree.
- [ ] Record ZAP version and Docker/native installation method.
- [ ] Scope ZAP to `127.0.0.1` only.
- [ ] Run passive/baseline scan.
- [ ] Authenticate ZAP as `admin` or another seeded account.
- [ ] Run authenticated active scan.
- [ ] Export HTML/XML/JSON report.
- [ ] Record alert IDs, risk, confidence, URL, evidence and triage.
- [ ] Record tool limitations for CSRF-protected POST routes.

### v2

- [ ] Start v2 in an isolated worktree.
- [ ] Repeat the same ZAP settings and scope.
- [ ] Repeat passive/baseline scan.
- [ ] Repeat authenticated active scan.
- [ ] Compare v1 and v2 alert counts and locations.
- [ ] Confirm the SEC-01 remediation does not introduce new findings.

## Authentication and scope

- Target host: `127.0.0.1`
- Target port: `5057`
- Seeded account: `admin` only if the team records test credentials outside the report
- Exclude external hosts and third-party URLs
- Browser-attacker host must remain local if cross-origin testing is included
- Record any ZAP limitation on CSRF-protected forms

## Triaged report table template

| ZAP alert | Risk | URL/parameter | v1 result | v2 result | Triage | Reason |
|---|---|---|---|---|---|---|
| [alert] | [risk] | [location] | [count] | [count] | Confirmed / False positive / Inconclusive | [one-line reason] |

## Report-ready wording

“OWASP ZAP DAST could not be executed in the provided environment because ZAP was not installed, winget did not expose a ZAP package, and Docker Desktop's Linux engine was unavailable. No DAST findings are claimed. The required v1 and v2 scans remain pending and must be completed before submission.”

Do not describe this as a completed scan or invent 0 high/0 medium findings. Until ZAP is installed and both scans are run, the DAST result is unknown.

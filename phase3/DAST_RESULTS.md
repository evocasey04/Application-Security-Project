# DAST Results — v2 re-scan (Erin)

**Date:** 1 December 2026  
**Tool:** OWASP ZAP 2.17.1 (cross-platform build, SHA-256 checked against the GitHub release), headless daemon, Java 23  
**Target:** v2 worktree at `ea34580`, Flask debug server on `127.0.0.1:5062` (5057 was already in use; same code and `debug=True`)  
**Data:** fresh synthetic seed in a throwaway database; scans scoped to `127.0.0.1:5062`, `/logout` excluded  
**Complements:** Darren's v1 and v2 (`b8dd438`) ZAP scans in report 6.4

## Scans

| Stage | What ran | Requests | Result |
|---|---|---:|---|
| Baseline | Unauthenticated spider + passive rules, `/console` seeded | — | 0 high, 2 medium (both `/console`) |
| Authenticated spider | Admin session cookie injected via ZAP replacer | — | 236 URLs, every route reached |
| Active scan 1 | Default policy, admin session | 41,300 | 40,215 of 40,221 POSTs rejected with 400 by the CSRF check; GET routes only effectively tested |
| Active scan 2 | Session cookie now carries the CSRF token | 19,460 | POSTs still 400: ZAP replayed stale tokens from spider history |
| Active scan 3 | Replacer rewrites `csrf_token` in every body to the live token | 9,546 | POSTs accepted (246 vendors created, 227 user updates); stopped at the 25-minute limit |

Rules completed in active scan 3: SQL injection (generic, MySQL, Hypersonic, Oracle, PostgreSQL time-based), XSS (reflected, persistent, DOM), path traversal, remote file inclusion, server-side include, external redirect, Shellshock, CVE-2012-1823.  
Skipped at the time limit: MsSQL time-based SQLi, OS command injection, SSTI, CRLF injection, XXE, XPath, parameter tampering and the remaining rules.

## Alerts (final)

| Alert | Risk | Location | Triage |
|---|---|---|---|
| Content Security Policy header not set (10038) | Medium | `/console` only | Confirmed: Werkzeug debugger bypasses `after_request` (`debug=True`, SEC-03 T-03-6) |
| Missing anti-clickjacking header (10020) | Medium | `/console` only | Confirmed: same cause (SEC-03 T-03-7) |
| X-Content-Type-Options missing (10021) | Low | `/console` and its resources | Confirmed: same cause |
| Server leaks version (10036) | Low | All responses | Confirmed: `Werkzeug/3.1.9 Python/3.14.0`, dev server only |
| Suspicious comments, user-controllable attribute, session/auth identified, modern web app | Info | Various | Informational; `next` reflection is validated by SEC-02 |

No high alerts. No SQL injection or XSS alerts. Stored data checked afterwards: 0 control characters and 0 `<`/`>` in 309 vendors, 2 users and 820 audit rows.

## Other finding

One `POST /vendors/1/edit` returned HTTP 500 (`StaleDataError`) when a concurrent request had just deleted vendor 1. Unhandled race; under `debug=True` the 500 shows the Werkzeug traceback. Low risk. See `dast/v2-500-stale-vendor.txt`.

## Limitations

- Active scan 3 hit the 25-minute limit; command injection, SSTI, CRLF and XXE rules did not run.
- Vendors 4 and above were excluded from active scan 2 and 3 to keep the scan within time (same code path as vendors 1–3).
- A default ZAP active scan cannot test this app's form inputs: the CSRF token is held in the signed session cookie, so the token replay had to be handled with a replacer rule.

## Evidence (`phase3/dast/`)

`v2-zap-report.html`, `final-alerts.json`, `baseline-alerts.json`, `v2-500-stale-vendor.txt`, scan driver `zapscan.py` and launcher `run_v2.py`.

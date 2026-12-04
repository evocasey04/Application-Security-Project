# Erin Browser Evidence Capture Log

**Date:** 1 December 2026  
**Branch:** `erin/sec-06-08`  
**Environment:** local `http://127.0.0.1:5057`  
**Data:** synthetic only  
**Browser:** Chromium-compatible browser via Playwright  
**Note:** seeded with test-only credentials; no real credentials stored in evidence

## Captured screenshots

| EV-ID | File | Story / test | Result shown |
|---|---|---|---|
| EV-E06-01 | `EV-E06-01-valid-import.png` | T-06-P1 valid import | Vendor count succeeds and success flash redirects to vendors |
| EV-E06-02 | `EV-E06-02-formula-rejection.png` | T-06-N1 formula injection | 400 rejection, nothing imported, formula error identified |
| EV-E07-01 | `EV-E07-01-audit-log.png` | T-07-P1 audit trail | Sign-in, successful import and rejected import events |
| EV-E08-01 | `EV-E08-01-users-admin.png` | T-08-P1 admin view | Admin sees five synthetic accounts and management actions |
| EV-E08-02 | `EV-E08-02-owner-fin-denied.png` | T-08-N1 non-admin denial | `owner_fin` receives the application 403 page |

## Browser checks also captured

- Import CSV page and validation rules: `EV-E06-01-import-csv.png`
- Import page state: `EV-E06-01-import-page.png`
- Earlier malformed negative upload attempt: `EV-E06-02-negative-upload.png`
- Admin dashboard context: `EV-E07-01-dashboard-admin.png`

## Notable finding

The browser submission initially reached `/import` and received 405 because POST was registered only on `/import_csv`. POST support was added for `/import` and the browser positive/rejection states were recaptured.

## Follow-up

- Keep screenshots in `phase3/evidence/` with EV IDs.
- On v2, recapture only changed screens and mark the branch/commit in the evidence index.

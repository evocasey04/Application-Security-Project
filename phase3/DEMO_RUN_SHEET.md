# 15-Minute Demo Run Sheet

**Branch/versions:** v0, v1, v2  
**Target URL:** `http://127.0.0.1:5057`  
**Accounts:** `admin`, `analyst`, `owner_fin`, `owner_mkt`, `viewer`  
**Evidence rule:** show selected screenshots/request/response or pytest output, not raw scanner logs

| Minute | Owner | Action | Evidence to show | Stop/backup |
|---|---|---|---|---|
| 0:00–1:00 | Evan | Introduce SpendScope and scope, then open v0/v1/v2 in GitHub. | Three branches/commits and report architecture context. | Use branch log screenshot if live GitHub is unavailable. |
| 1:00–3:00 | Darren | Demonstrate SEC-01 normal login and a failed lockout/timing claim. | T-BF-1, T-BF-2 and T-BF-4 request/response evidence. | Skip race test if environment is unstable. |
| 3:00–5:00 | Darren | Show SEC-01 v1 failure and v2 constant-time/lockout fix. | EV-BF timing result, fix commit, passing retest. | If timing claim was inconclusive, show SEC-04 IDOR evidence instead. |
| 5:00–7:30 | Erin | Demonstrate SEC-06: valid CSV and a formula-injection/oversize rejection. | T-06-P1, T-06-N1, vendor count before/after and EV-E06-02. | Reuse pytest terminal output. |
| 7:30–9:30 | Erin | Demonstrate SEC-07: sign-in/vendor/user events and append-only restriction. | T-07-P1/T-07-N1 and EV-E07-01/02. | Show audit-page screenshot and database protection test. |
| 9:30–11:30 | Erin | Demonstrate SEC-08: non-admin denial, self-role protection and last-admin rule. | T-08-N1/T-08-N2 and EV-E08-01/02. | Use pytest screenshot or live POST. |
| 11:30–13:00 | Evan | Summarise SAST/DAST v1→v2 and independent cross-tests. | Triage table, ZAP/Bandit summaries and commits. | State limitations where tools could not reach CSRF pages. |
| 13:00–14:30 | Darren/Evan/Erin | Show verification matrix, evidence index and bounded assurance judgement. | Matrix verdict summary and evidence index. | Never say “the app is secure”; say which claims were verified, failed or inconclusive. |
| 14:30–15:00 | All | Finish with residual risks and questions. | Lockout DoS/residual-risk row; v2 regression summary. | Hold the report and GitHub URLs open. |

## Rehearsal checks

- [ ] Test credentials and `.env` prepared; no real credentials shown.
- [ ] Database seeded immediately before rehearsal.
- [ ] v0, v1 and v2 commits checked out and available.
- [ ] Screenshots and EV-ID filenames use the tested branch and commit.
- [ ] Screenshots have no secrets or personal data.
- [ ] Every failed claim has a v2 fix or explicit residual-risk statement.
- [ ] Everyone answers for their own stories; cross-test evidence is independent.
- [ ] Final clocked run completes in 15 minutes or less.

# v2 Regression Record

**Tester:** Erin  
**Branch:** `v2`  
**Commit:** _fill before run_  
**Date/time:** _fill before run_  
**Database:** rebuilt from synthetic seed before run

## Commands

```powershell
python -m scripts.seed
python -m pytest
python -m pytest tests/test_erin_checks.py -q
```

## Result summary

| Suite | Command | Tests | Passed | Failed | Notes |
|---|---|---:|---:|---:|---|
| Full automated suite | `python -m pytest` | Pending | Pending | Pending | Original tests plus fix retests |
| Erin SEC-06–08 | `python -m pytest tests/test_erin_checks.py -q` | Pending | Pending | Pending | Erin-owned verification |

## Fix retests

| Failed T-ID | v2 fix commit | Retest T-ID | Before | After | EV-ID |
|---|---|---|---|---|---|
| Pending | Pending | Pending | Pending | Pending | Pending |

## SEC-06 to SEC-08 rerun

- [ ] Full pytest suite passes with no unexpected failures.
- [ ] SEC-06 positive and negative CSV tests pass.
- [ ] SEC-07 audit coverage passes and log-injection evidence is captured.
- [ ] SEC-08 user-management and last-admin tests pass.
- [ ] Regression result and exact commit are copied into the report evidence index.

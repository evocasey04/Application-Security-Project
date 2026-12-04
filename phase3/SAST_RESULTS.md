# SAST and Dependency Scan Results

**Scope:** v1 and v2  
**Scan date:** 1 December 2026  
**Host:** Windows, project root  
**Environment:** isolated Git worktrees for comparable source  
**Worktrees:** `phase3-v1` and `phase3-v2`

## Tool versions

| Tool | Version | Purpose |
|---|---:|---|
| Bandit | 1.9.4 | Python source security findings |
| Semgrep OSS | 1.187.0 | Python/Flask pattern analysis |
| pip-audit | 2.10.1 | Known vulnerabilities in declared Python dependencies |

## Commands

Bandit was run on v1 and v2 with tests, cache and virtual environments excluded:

```powershell
bandit -r . -x './tests,./venv,./.venv,./.pytest_cache'
bandit -r . -x './tests,./venv,./.venv,./.pytest_cache' -f json -o <output.json>
```

Semgrep:

```powershell
semgrep --config p/python --config p/flask .
semgrep --config p/python --config p/flask . --json --output <output.json>
```

Dependency audit:

```powershell
pip-audit -r requirements.txt
pip-audit -r requirements.txt --format json --output <output.json>
```

## Summary

| Tool | v1 | v2 | Change |
|---|---:|---:|---|
| Bandit | 6 findings | 6 findings | No change |
| Semgrep | 1 finding | 1 finding | No change |
| pip-audit | 0 known vulnerabilities | 0 known vulnerabilities | No change |

The v2 Bandit rerun excluded `.venv` and `.venv` from source scanning. This was required because an initial v2 worktree scan included 410 findings from installed pip packages; those findings were tool-environment noise and not application source.

## Bandit findings and triage

| Test ID | Location | Severity / Confidence | v1 | v2 | Classification | Reason |
|---|---|---|---|---|---|---|
| B201 | `app.py` debug entry point | High / Medium | Present | Present | Confirmed | `app.run(debug=True, port=5057)` enables the Werkzeug debugger. Live testing found `/console` bypassed normal Flask response headers and could render inside a frame. This is the real SEC-03 finding. |
| B105 | `app.py:300` form validation | Low / Medium | Present | Present | False positive | `"Enter a password."` is a validation message, not a password or credential. |
| B105 | `app.py:327` form defaults | Low / Medium | Present | Present | False positive | The password field is initialized to an empty string. It is not a credential. |
| B105 | `app.py:330` form values | Low / Medium | Present | Present | False positive | The password field is initialized/returned as an empty value. It is not a credential. |
| B311 | `data.py:107` synthetic vendor generation | Low / High | Present | Present | False positive | `random.Random(SEED)` generates reproducible synthetic vendor names, not cryptographic tokens or passwords. |
| B704 | `icons.py:4` Markup icon paths | Medium / High | Present | Present | False positive / review required | The Markup values are developer-controlled SVG path constants. No request or database value is inserted into `ICONS`; Jinja templates receive trusted SVG markup. |

Bandit therefore reported one confirmed application finding and five low/medium false-positive or design-specific findings. The confirmed finding remained unchanged in v1 and v2 because the project used the Flask development server in both branches.

## Semgrep findings and triage

| Check | Location | v1 | v2 | Classification | Reason |
|---|---|---|---|---|---|
| `python.flask.security.audit.debug-enabled.debug-enabled` | `app.py` entry point | Present at line 900 | Present at line 901 | Confirmed | Matches the live development-server debugger finding. |

Semgrep reported no additional application source findings.

## Dependency audit

pip-audit reported no known vulnerabilities in `requirements.txt` for v1 or v2.

## Evidence files

| Artifact | Path |
|---|---|
| v1 Bandit JSON | `phase3/sast/v1-bandit.json` |
| v1 Semgrep JSON | `phase3/sast/v1-semgrep.json` |
| v1 pip-audit JSON | `phase3/sast/v1-pip-audit.json` |
| v2 Bandit JSON | `phase3/sast/v2-bandit.json` |
| v2 Semgrep JSON | `phase3/sast/v2-semgrep.json` |
| v2 pip-audit JSON | `phase3/sast/v2-pip-audit.json` |

## Limitations

- SAST could not confirm race conditions, timing differences, account lockout behavior, CSRF browser behavior or session replay. These required manual tests.
- Semgrep OSS ran 151 source rules and explicitly reported that 1,125 Pro rules were unavailable without a paid/login-enabled scan.
- Bandit only analyzed Python source and did not inspect database configuration, browser behavior, or HTTP middleware behavior beyond static patterns.
- pip-audit covered declared packages, not runtime plugins or OS-level components.
- A virtual environment remained in one v2 worktree; the clean v2 Bandit rerun excluded virtual environments and test/cache directories consistently with the v1 plan.

## Report-ready conclusion

Bandit and Semgrep both confirmed one remaining development-server issue: `debug=True` in `app.run()`. This finding was present on v1 and v2 and was verified independently through live browser testing of the Werkzeug `/console` endpoint. The remaining Bandit findings were triaged as validation-message false positives, reproducible synthetic-data randomness, or trusted developer-controlled SVG markup. pip-audit found no known vulnerable packages in either version. No dependency finding changed between v1 and v2.

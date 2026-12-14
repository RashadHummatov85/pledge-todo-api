# Dependency scan

Tool: [`pip-audit`](https://github.com/pypa/pip-audit) 2.10.1, which checks the resolved
dependency tree (including transitive packages) against the PyPI/OSV vulnerability database.
It runs in the `dependency-scan` job of `.github/workflows/ci.yml` on every push and pull request,
and the pipeline fails if it finds anything.

Run it locally:

```bash
pip-audit -r requirements.txt --desc
pip-audit -r requirements-dev.txt --desc
```

## Results

| Date | Scope | Findings | Action |
|---|---|---|---|
| 2026-12-14 | `requirements.txt` (fastapi 0.168.0, uvicorn 0.56.0 and their dependencies) | No known vulnerabilities | None needed |
| 2026-12-14 | `requirements-dev.txt` (pytest, pytest-cov, httpx, ruff, pip-audit, PyYAML) | No known vulnerabilities | None needed |

<!-- Add a row each time the scan runs before a release, or when CI reports a finding.
     For a finding, write the package, the advisory ID (e.g. GHSA-xxxx / PYSEC-xxxx),
     and what you did: upgraded to version X, or why it does not affect Pledge. -->

## Policy

- **Runtime dependency with a fix available:** upgrade in a pull request before the next release.
- **No fix yet:** check whether Pledge uses the affected code path. If not, write down why
  here and ignore that one advisory with `pip-audit --ignore-vuln <ID>` in CI. Look at it again
  at every release.
- **Dev-only dependency** (test or lint tools): upgrade soon, but it does not block a release,
  because it is not inside the container image.

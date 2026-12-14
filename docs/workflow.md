# How we work

## Branches and pull requests

- `main` is protected (GitHub → Settings → Branches → Add rule for `main`):
  - Require a pull request before merging (0 approvals: this is an individual project and
    GitHub does not let authors approve their own pull requests)
  - Require status checks to pass: `lint`, `test`, `dependency-scan`, `docker`
  - Do not allow bypassing the above settings
- Work on short branches: `feat/...`, `fix/...`, `docs/...`, `ci/...`.
- Open a pull request using the template. Because there is no partner, the author reviews the
  diff against the template checklist and posts the review as a pull request comment
  (what was checked, what was changed). Merge only when CI is green.
- Each PR adds a line under `## [Unreleased]` in `docs/CHANGELOG.md`.

## Releases

1. Move the `Unreleased` entries under a new version heading with today's date.
2. Bump `__version__` in `src/pledge/__init__.py` and `version` in `pyproject.toml`, then run
   `python scripts/export_openapi.py` (the spec carries the version).
3. Merge that PR, then tag the merge commit on `main`:

   ```bash
   git checkout main && git pull
   git tag -a v1.0.0 -m "v1.0.0"
   git push origin v1.0.0
   ```

Version rules: **patch** for fixes, **minor** for new backwards-compatible features,
**major** for breaking API changes (these also need a new `/v2` prefix).

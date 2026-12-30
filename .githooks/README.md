# Local git hooks (`.githooks/`)

Version-controlled git hooks for Resume-Matcher. We **do not** run a
PR-triggered GitHub Actions test workflow (the repo gets a high volume of
external contributor PRs, and CI would run on every one of them). Instead, the
maintainer's local clone gates pushes with a `pre-push` hook — a "local CI" that
keeps `main`/`dev` green without touching contributor PRs.

## What runs

`pre-push` runs before every `git push` and **blocks the push if anything is red**:

1. **Backend checks** — `uv run ruff check`, `uv run ruff format --check`
   and `uv run pytest` in `apps/backend`. Pytest uses up to 4 workers when
   pytest-xdist is installed (about 40s; about 2 minutes serially). LLM-as-judge
   evals are excluded by default (`addopts -m "not eval"`). If `uv` is missing,
   the hook fails.
2. **Frontend locale parity** — `scripts/check_locale_parity.py` verifies every
   `apps/frontend/messages/*.json` has the same key structure as `en.json`.
   Pure Python (no Node/npm/nvm). This guards the exact i18n mismatch that once
   broke `next build` and only surfaced post-merge in the Docker job. Skipped
   with a warning when `python3` is unavailable.
3. **Frontend test suite** — `vitest run` in `apps/frontend`, but only when Node
   and the local vitest binary are present (git hooks may run without nvm's
   `node` on `PATH`); otherwise skipped with a warning.
4. **Frontend typecheck** — `tsc --noEmit` runs when Node and the local
   TypeScript binary are available; otherwise it is skipped with a warning.
   The hook does not run `next build`.
5. **Actions lockfile** — `gh actions-lock --verify-local` checks that every
   action in `.github/workflows/` is pinned in `.github/workflows/actions.lock`.
   Offline, no token. Skipped with a warning when the `gh` extension isn't
   installed (`gh extension install github/gh-actions-lock`). After editing a
   workflow, run `gh actions-lock` and commit the updated lockfile.

The hook continues to later checks after a failure and reports skipped checks.

## Activate (once per clone)

```bash
git config core.hooksPath .githooks
```

That's it — hooks are now active for this clone. (It's a local git setting; it
does not affect anyone else who clones the repo, by design.)

## Everyday use

- Commit freely — the gate runs at **push**, not on every commit.
- If the gate fails, the push is aborted and the failures are printed. Fix them and push again.

## Escape hatches

```bash
git push --no-verify          # bypass the gate once (docs-only / WIP branches)
git config --unset core.hooksPath   # disable the hooks entirely
```

## Run the checks manually

From the repository root:

```bash
(cd apps/backend && uv run ruff check)
(cd apps/backend && uv run ruff format --check)
(cd apps/backend && uv run pytest)        # backend suite
python3 scripts/check_locale_parity.py    # locale parity (from repo root)
gh actions-lock --verify-local            # actions lockfile (from repo root)
(cd apps/frontend && npm run test)        # frontend suite (vitest)
(cd apps/frontend && npm run typecheck)    # frontend typecheck
```

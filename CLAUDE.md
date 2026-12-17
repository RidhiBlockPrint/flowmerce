# Flowmerce: notes for Claude

Flowmerce is the owner's ERP for two home-textile brands (Ridhi and Cotton Print Club). The general rules in `~\.claude\CLAUDE.md` apply; the project rules below win where they differ.

@Flowmerce/PROJECT_RULES.md

## Where things are
- Python backend: `Flowmerce/src/flowmerce/` (modules under `modules/`). Tests: `Flowmerce/tests/`.
- Frontend: `Flowmerce/frontend/` (Next.js, JavaScript/JSX only, no TypeScript). Pages in `src/views/`, routes in `src/app/`.
- Database SQL waiting to be run: `new-database-sql/`. Plans: `Flowmerce/docs/plans/`.

## Commands (run from `Flowmerce/`)
- Python checks: `pytest` · `ruff check .` · `mypy`
- Frontend tests: `node --test tests/` (from `frontend/`) · build: `npm run build`
- Run the app: `python scripts\run_flowmerce.py --dev`
- Browser checks: use the `.claude/launch.json` entries; the `backend-quiet-*` / `-check-*` ones run with no background jobs. Frontend previews are only `frontend-demo`, `frontend-live-api` and `frontend-quiet-8788`: reuse them, don't add more.

## Things that bite
- **Live = the DigitalOcean Droplet** (erp.ridhiblockprint.info/flowmerce), deployed by PR into ravikumar7357/ridhi-apps
  and Ravi's approval. Commit and push only with the owner's yes for that change, as `adikum59`. **Render is suspended
  and out of the project** (owner, 16 Dec 2026): ignore `render.yaml` and Render notes.
- **Shopify stores and blogs are read-only.** Shipping never writes back without the approved write-back plan.
- **The Droplet runs all jobs** (SCHEDULER=true, 1 GB cap for Flowmerce); the local app runs none. Keep caches and warm-ups small.
- **Shipping is committed as one piece** when the owner says the module is finished (rule of 4 Dec), not fix by fix.
- **One release train (owner, 14 Dec 2026).** Finished, tested work is committed at once to the local branch `next`
  (cut from GitHub main, one commit per module, as `adikum59`); this is the owner's standing yes for local commits to
  `next` only, and nothing waits uncommitted. Push only when the owner says "release": first update `next` onto the
  latest main and run all checks, then open ONE PR to RidhiBlockPrint/flowmerce main and ONE to ridhi-apps. No PR per
  fix. Two sessions never change the same module at once; worktrees merge into `next` locally. Only an urgent live fix
  gets its own PR, and `next` is then updated onto it. **At most one deployment or merge call a day** (owner,
  16 Dec 2026): work is built up on `next` and released together, never in several PRs or restarts the same day.
- **Keep the folder lean** (owner, 7 Dec 2026). Each frontend preview leaves a 100-450 MB `.next-<name>` build folder, so the three above are the only ones. One-off data dumps and exports (order rows, check results) go in the session scratchpad or `Flowmerce/data/`, never loose in the project: a 24 MB order dump once sat untracked beside the code.
- Several owner rules live in memory notes (layout, navigation, notices, shipping closing rules). Check memory before changing a screen.

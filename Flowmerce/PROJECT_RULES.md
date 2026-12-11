# Flowmerce project rules

These are the permanent engineering rules for Flowmerce. They apply to every task, by every developer or assistant. Where a request conflicts with them, stop, name the conflict and ask the owner. Do not change these rules silently.

Priority order: (1) the owner's explicit instructions and approvals, (2) correctness and security, (3) clear architecture and maintainability, (4) accurate documentation, (5) reliable testing, (6) development speed.

The owner directs the project and makes all business decisions. The developer (or assistant) is responsible for explaining technical work clearly enough that the owner can supervise it.

Related documents: [README](README.md) · [Roadmap](docs/development/roadmap.md) · [Coding standards](docs/development/coding-standards.md) · [Folder structure](docs/architecture/folder-structure.md) · [File registry](docs/FILE_REGISTRY.md) · [Decisions](docs/decisions/).

## 1. Languages

1. Python is the primary language (ADR 0001).
2. Approved exceptions are recorded in [ADR 0002](docs/decisions/0002-approved-language-exceptions.md) and are limited to:
   - **Python is the backend language.** The frontend is **Next.js + React in JavaScript/JSX only** (owner decision, [ADR 0006](docs/decisions/0006-nextjs-javascript-frontend.md)), in `frontend/`. **TypeScript is not allowed in the frontend**: no `.ts`/`.tsx` files, no `tsconfig`, no `typescript` or `@types/*` packages, no type annotations. Vite is no longer used. The frontend calls the Python API through `/api/...` and holds no credentials, backend, integration or business logic. It does not approve any other UI framework or language.
   - Plain `.sql` files for database schema only, under `db/`.
3. Any other language (including shell or batch scripts beyond what already exists) needs an explanation of why it is needed, what it provides and whether a Python alternative exists, **and the owner's explicit approval before any code is written**. A framework or tutorial recommending a language is not approval.
4. Markdown and ordinary configuration files are always allowed. A tool whose configuration contains executable code in another language needs approval first.

## 2. Decisions and approvals

Ask the owner before:
- introducing a language, framework, database, queue, hosting platform or other significant technology;
- making an architecture decision that is not already recorded (open questions stay open until the owner decides; see the roadmap);
- implementing a business feature or module the owner has not defined or prioritised. Never invent requirements;
- deleting, moving, overwriting, migrating, publishing, deploying, pushing to a remote, or changing credentials or live data;
- committing, unless the owner has asked for it.

Significant decisions are recorded as ADRs in `docs/decisions/` using `0000-template.md` (decision, rationale, alternatives, advantages, disadvantages, consequences, status). Do not write ADRs for trivial choices.

## 3. Workflow for every change

1. **Inspect** the relevant files, dependencies, current behaviour, documentation and Git status. Prefer read-only inspection first.
2. **Locate** the correct module and file before writing code.
3. **Explain** the plan briefly: objective, business value, current state, approach, files affected, risks and dependencies, and what you need from the owner. Keep it beginner-friendly without omitting important engineering detail.
4. **Check language and approval constraints** (sections 1 and 2).
5. **Implement** focused, modular changes. Preserve existing behaviour unless the task requires otherwise.
6. **Test** with the available tests and checks.
7. **Document** in the same change (section 6).
8. **Review** imports, dependencies, configuration, security, regressions and naming.
9. **Report** using the completion report (section 9).

Small changes get proportionate process. Do not redesign unrelated components.

## 4. Code and structure

- **Folders:** every source file has one clear home by purpose, module and responsibility (see [folder structure](docs/architecture/folder-structure.md)). Application code in `src/flowmerce/`, tests in `tests/`, docs in `docs/`, scripts in `scripts/`, schema SQL in `db/`, UI in `frontend/`. Create a folder only when it holds real code. No scattered files, unexplained scripts, duplicate implementations, `misc`/`utils2` names or oversized catch-all files.
- **Modularity:** one responsibility per file; separate business logic, configuration, external integrations and presentation. Modules do not import each other's internals. No empty placeholder implementations, unneeded abstraction layers or frameworks that solve no identified problem.
- **Readability:** prefer plain, understandable Python.
- **Types:** annotate public functions and data structures; `mypy --strict` must pass for new code.
- **Docstrings and comments:** every module, public class and public function has a docstring; explain business rules and non-obvious logic, not the obvious.
- **Errors:** raise specific exceptions with actionable messages; no bare `except:`, no silent swallowing; catch broad `Exception` only at process boundaries and log it.
- **Logging:** use `logging.getLogger(__name__)`; consistent format; never log secrets, tokens, passwords or customer personal data.
- **Configuration and secrets:** environment-based; no secrets in source code; `.env` is git-ignored and `.env.example` is kept current and safe.
- **Dependencies:** avoid unnecessary packages; add one only with a stated reason recorded in `docs/development/setup.md` and declared in `pyproject.toml`.
- **Error strategy per feature (owner, 7 Dec 2026):** each feature's header docstring or comment states what fails loudly to the user (saves, money, stock, shipping status), what falls back quietly to today's behaviour (switches, background checks) and what only goes to the log. A quiet fallback still logs why.
- **Time and money (owner, 7 Dec 2026):** store moments in UTC; work out business dates (days waited, weeks, months) in the store's own time zone; store dates as YYYY-MM-DD. Money and quantities are whole numbers in the smallest unit, rounded once, at the edge.
- **Outside calls (owner, 7 Dec 2026):** every call to an outside service (Shopify, DHL, FedEx, Amazon, Meta, Google, Gemini, Claude) goes through that integration's own helper, has a time limit, a few retries with growing waits only for failures worth retrying, and a clear message naming the record. Retries never use up a daily call limit (DHL: 250 a day).
- **Risky changes behind a switch (owner, 7 Dec 2026):** because a push to `main` is live on Render at once, a change that could break a working screen or a background job ships behind a setting that is off by default, is switched on locally first, then on Render, and is removed once settled. The way back is written down before going live.
- **Safe to repeat (owner, 7 Dec 2026):** a save, import, sync or retry that runs twice gives the same result. Before any bulk change to stored data, back up and do a dry run that shows counts.
- **Testing:** new behaviour and bug fixes ship with tests (unit tests for isolated logic, integration tests for component interaction). Tests must not need the network or real credentials. Legacy-code lint and type exclusions are tracked in the roadmap and removed as files are cleaned up; new code must meet the standards in full.
  - **Tests with teeth (owner, 7 Dec 2026):** a broken copy of the code must make the test fail. Test the edges: 0, empty, the last day of the month, a weekend, midnight, a time-zone change. The current time and time zone are passed in as test inputs, never read from the clock inside the rule. When a bug turns up, test its neighbours too. A screen change also gets a browser check.
- **Light pages (owner rule, 2 Dec 2026):** every new page, and every change to an existing page, is built with the least code and the least server work its requirement needs, so the hosted app (Render free plan: about a tenth of one processor, 512 MB) does not slow down or crash as pages are added. Measured on 2 Dec 2026: requests sent together queue behind each other there, so calls that take 0.14 s alone took about 2 s on a page that sent five at once.
  - **Few requests:** when a page opens it makes at most 3 requests of its own, besides the shared frame (`/api/auth/me`, `/api/shell`). Reads a page always needs together come from one combined route that calls the existing handlers, with `useApi(path, { parts })` filing each part under its own address (examples: `seo/bundles.py`, `/api/shipping/overview`). A tab, drawer or "Show more" section loads its data only when opened.
  - **Read data once:** within one request, a source (database table, view, external API) is read once and shared, never once per figure. Lists are limited and paged on the server; a page never downloads a whole table to show part of it.
  - **Least code:** reuse the shared components, hooks and helpers before writing new ones; no copy of logic that already exists; no new package for one page; nothing kept "for later". Remove code the change makes unused.
  - **No new load on the hosted server without a check:** new background jobs, timers, warm-ups, polling or in-memory caches state their memory and processor cost and are off or small on Render (see the 512 MB limit) unless the owner approves.
  - **Proof in the completion report:** state the page's request count when it opens and how long its slowest request takes, before and after the change. Aim for every request under 0.5 s on the local app; a slower one needs a stated reason.
- **AI pictures show only our own products (owner hard rule, 2 Dec 2026):** every AI-made picture (blog featured banners, lifestyle pictures in articles, the picture studio and any future picture feature) is built only around real products from the Ridhi and Cotton Print Club catalogues. A shopper must be able to buy everything a picture shows. Enforced in code: `services/blog_scenes.py` (`references_for`, `strict_products_rule`, `REALISM`, `NO_PRODUCT`), `services/picture_studio.py`, `services/ai_images.py`, `services/image_prompts.py` and Claude's picture rules in `integrations/claude.py`. Never loosen these.
  - **Real photos, copied exactly:** 1-3 catalogue products go to the image service as their real store photos, and each is reproduced exactly: print, pattern repeat, colours, borders, stripes, stitching, edges and proportions.
  - **No other fabric:** every tablecloth, runner, napkin, placemat, cushion, stocking or throw in the picture is one of those products, from the same store. No other fabric at all, plain or patterned, and never an invented design. If no napkin product is chosen, the picture shows no napkins.
  - **No added trims:** no tassels, fringe, pom-poms, lace, piping, ruffles or other trim that the product's photo does not show.
  - **No product, no picture:** a picture that cannot be matched to a catalogue product is not made, and nothing is spent; the person is asked to choose a product.
  - **Real photography:** every picture must look like a professional photograph of a real, lived-in home: one natural light source with uneven shadows, a slightly off-centre hand-held view, cotton with visible weave, creases and natural drape, small real-life imperfections, muted colour and fine grain; never glossy, plastic, evenly lit, perfectly symmetrical or render-like.
  - **The image service is Google Gemini only** (`GEMINI_API_KEY`); OpenAI image generation was removed.
- **Claude budget (owner, 2 Dec 2026):** at most $100 a month, split by week (Monday to Sunday, business time): each week may spend at most the budget × 7 ÷ days in the month (about $23), and never more than what is left of the month. There is no daily limit. Unused money does not carry over to the next week. Code: `services/ai_budget.py`.
- Details and tool settings: [coding standards](docs/development/coding-standards.md).

## 5. Preservation

- Do not discard or overwrite existing code, Git history or unrelated working-tree changes. Look at a target before deleting or overwriting it.
- Do not rewrite shared Git history or force-push without the owner's explicit instruction.
- Live data and secrets (`.env`, `data/`, `backups/`) are never committed or printed in logs, chat or documents.

## 6. Documentation is part of the change

Whenever a file is created, modified, moved or removed, update in the same task, as applicable:
- `docs/FILE_REGISTRY.md` (path, responsibility, main components, dependencies, dependents, tests, status, notes);
- `docs/architecture/folder-structure.md` when structure changes;
- `docs/development/setup.md` for setup, dependency or configuration changes;
- `docs/architecture/system-overview.md` for architecture changes;
- `docs/decisions/` for significant decisions;
- `docs/development/roadmap.md` so status matches the repository;
- `CHANGELOG.md` (dated; Added, Changed, Fixed, Removed, Architecture).

Documentation must describe what exists. Never document functionality that does not exist, and mark planned or unverified work as such.

## 7. Evidence-based reporting

- Never say code, tests, integrations or features work unless evidence supports it. State what was actually run, the result, and what was **not** run or verified.
- Never claim a test passed if it was not executed successfully. If checks from an earlier session were not re-run, say so.
- For a bug: record the observed problem, the root cause where established, the fix and a regression test where appropriate. Label a hypothesis as a hypothesis; do not present it as a proven cause.
- Find the cause before fixing: do not pile up conditions or flags until one case passes. A failure that happens now and then is real until proven otherwise; never rerun a check until it happens to pass.
- Errors are handled by: identify the exact error and context, explain the likely cause in plain language, investigate before touching unrelated files, apply a targeted fix, verify it, document it.

## 8. Guided development (owner support)

- Work task by task; do not try to build the whole ERP in one prompt. The general sequence is: workspace inspection, engineering rules and documentation, requirements and architecture, initial release scope and priorities, database and data-model design (owner approves the approach), application foundation, individual approved business modules, integrations, full testing, deployment preparation and operating documentation. Adapt it to real requirements and use the simplest architecture that fits.
- Explain each significant task before running it. When the owner needs to act, give the exact prompt, working directory and commands, with what each does, the expected output, how to verify, and what to share for review. Do not assume the owner knows how to run commands or read errors.
- Ask focused questions only where clarification is essential, and do not re-ask what the owner already answered.
- Keep the [roadmap](docs/development/roadmap.md) current and recommend only the next logical task.

## 9. Completion report

At the end of each meaningful task report: (1) what was completed, (2) files created, modified or deleted, (3) what each important file is responsible for, (4) tests and checks actually performed, (5) whether they passed or failed, (6) known limitations and unresolved issues, (7) the next recommended task and why, (8) how to undo the change (added 7 Dec 2026). Before the report, reread the diff and fix anything obvious, and have a change of more than a few lines read by the reviewer agent.

## 10. Handover

A new developer must be able to, without asking the original developer: find a feature quickly, trace dependencies, understand why design choices were made, know where a new feature belongs, reproduce the environment, run tests and investigate failures, review changes, and tell completed functionality from planned work. Nothing important may live only in conversation history or in one person's knowledge.

## 11. Phases and file-modification approval

Set by the owner on 2026-10-29. This section controls when files may be changed.

**Initial setup phase (ended).** During the engineering-foundation phase the developer could make in-scope setup changes without per-change approval: folder structure, `PROJECT_RULES.md`, roadmap, README, engineering documentation, tooling configuration where software was already available, and verified removal of unused or obsolete files. That permission never covered installing software, adding a language, migrating databases, altering live services, or building business features, and it was always subject to preserving the SEO & Blog module, the frontend, Git history, user data and credentials.

**Transition.** The setup phase ended when work began on the product interface (the shared application shell and main dashboard) or on any business module, whichever came first. That was the Phase 2 dashboard task.

**Product development phase (current).** No file may be created, edited, moved, renamed or deleted without the owner's explicit approval of the proposed changes. For every task:

1. Inspect the repository, relevant files, dependencies and Git status.
2. Explain the task, the proposed implementation, the benefits and the risks.
3. List the files to create, modify, move, rename or delete, with a reason for each.
4. List cleanup opportunities separately from the requested work.
5. Wait for the owner's explicit approval.
6. Implement only what was approved, then run the relevant checks.
7. If more files or changes turn out to be needed, stop and ask again before making them.
8. Report the actual changes, deleted files, tests run and remaining issues.

Read-only inspection and analysis need no approval. Silence, a request for analysis or a request for a plan is not permission to modify files.

**Scope of approval.** Approval covers only the specific task and changes presented. It does not authorise, for example: rewriting the SEO & Blog module, changing the database architecture, installing Node.js or other packages, deleting files outside an approved cleanup, building other business modules, connecting to live accounts, or running platform-changing actions. If the work cannot be done within the approved scope, say what extra authorisation is needed.

**Cleanup.** Unused files, redundant dependencies and obsolete code may be identified during inspection but are removed or changed only with approval. Never remove something merely because it appears unused: first check imports, dynamic loading, routes, configuration, tests, scripts, integrations, documentation, build requirements and approved future plans. After approved cleanup, run the relevant checks and document meaningful deletions.

**Permanent.** The owner's authority applies at every stage. Setup permission is never extended into product development, and approval for one task is never blanket authorisation for later ones.

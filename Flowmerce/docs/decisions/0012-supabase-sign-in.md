# ADR 0012: People sign in through Supabase Auth; access comes from the `flowmerce` schema

- Status: superseded by ADR 0014 (Flowmerce's own sign-in table). The Supabase Auth sign-in described here was
  removed on 2026-12-14 at the owner's request ("remove the old supabase sign-in code now"); its files
  (`identity.py`, `team_supabase.py` and their tests) are gone. Sections, levels, the gate, the session cookie and the
  account menu described here stay. Accepted earlier (owner, 2026-11-25: "start sign-in").
- Date: 2026-11-25
- Replaces, when configured: the local accounts and owner-key sign-in of ADR 0011. ADR 0011's gate, session cookie,
  account menu and guard stay.
- Source: the handover of 2026-11-25 (`FLOWMERCE_ACCESS.md`, `README.md`, `sql/01…17`) for the ERP's Supabase project.

## Context

The Flowmerce data is moving into the ERP's Supabase project, schema `flowmerce`. That database enforces access per
person with row-level security, and its people list is `flowmerce.member`. Flowmerce is given the project address and a
publishable key only: no service role key, no database password, no dashboard login. The handover asks that Flowmerce
keeps no second people list, keeps each person's tokens on the server, and makes every request as the person.

ADR 0011 (the day before) put accounts in Flowmerce's own SQLite file. That is a second people list.

## Decision

When `FLOWMERCE_SUPABASE_URL` and `FLOWMERCE_SUPABASE_KEY` are both set on the hosted copy:

1. **Supabase Auth checks the password.** `POST /api/auth/login` (still called only by the frontend gate) passes the
   email and password to Supabase. Flowmerce stores no password and compares none.
2. **The database says what the person may open.** Right after sign-in, and again at most once a minute, Flowmerce
   reads `flowmerce.my_access` with the person's own token: role, stores, sections, whether they see costs. No row
   means no access (not a member, or switched off), and the person is refused or signed out.
3. **Tokens stay on the server, encrypted.** Table `identity_sessions` holds one row per Flowmerce session with the
   Supabase tokens sealed with a key derived from `FLOWMERCE_LOGIN_PASSWORD`. They never appear in a response or a
   cookie. The token is renewed shortly before it runs out.
4. **Roles.** Supabase's role decides the Flowmerce permissions: owner and admin act as Admin; manager and editor as
   SEO Manager; viewer gets a new role that can only look. On top of the per-route permission checks, a viewer's
   changing request is refused everywhere, because Shipping and CRO routes only ask for "view".
5. **Sections.** The menu shows only the modules a person was given. The Shipping and CRO APIs refuse a person
   without that section.
6. **Stores.** The brand switch offers only the person's stores.
7. **People are managed in Supabase.** Settings → Team shows the list as the database shows it to the signed-in
   administrator, read-only. `POST` and `PATCH /api/users` answer 409.
8. **The owner key signs nobody in.** `FLOWMERCE_LOGIN_PASSWORD` remains required: it signs the session cookies and
   seals the stored tokens, so changing it still signs everyone out.
9. **A local record per person stays**, in `users`, because articles, tasks and the audit log point at it. It is
   written at sign-in from Supabase, holds no password, and its role column is not used for permissions.

Without the two settings the hosted copy behaves as in ADR 0011, and the owner's computer as in ADR 0005.

## Addition, 2026-12-11: named roles with a level per section (owner)

Status: approved and built; live on the Droplet since 2026-12-12 (ravikumar7357/ridhi-apps #309, switched on by the
owner the same day); it comes to Flowmerce's main through a pull request. `access_roles.sql` was run on the ERP project on 2026-12-11
(owner); `access_roles_named_role_wins.sql` was run there the same day (owner). Built: points 3, 4 and 5
(step 4, Settings → Team, `modules/seo/team.py`); point 6: the menu and Settings show only what a person may open, and Shipping leaves out its change buttons at View
only (step 6); Ads, CRO and Creative Strategist still show theirs (see the limits below).

The owner asked for access that is "very customisable", for example the Meta Ads team with Ads in full and
Shipping view only, and the Shipping team with Shipping in full and nothing else shown. Owner's answers that day:
keep this branch and the shared ERP project; owners and admins see and change everything; people and passwords are
managed inside Flowmerce (Settings → Team), which replaces point 7 above (built 2026-12-11).

1. **Named roles hold the levels.** `flowmerce.access_role` (file `new-database-sql/access_roles.sql`): a name and a
   level per section, each `hidden`, `view` or `full`; a section left out is hidden. Sections, listed once in
   `flowmerce.access_sections()`: home, seo, shipping, cro, ads, creative. Settings is owners and admins only.
2. **A person may have one named role** (`member.access_role_id`, optional). `my_access.section_levels` gives the
   levels that apply: owners and admins every section in full; with a named role, its levels as they are
   (`access_roles_named_role_wins.sql`; the first file capped a viewer at view, which choice A rules out); without
   one, today's `member.sections` at full (view for a viewer), Creative with Ads.
3. **Choice A (owner, 2026-12-11): team members are "viewer" in the database.** When Flowmerce gives someone a named
   role it sets `member.role` = viewer (owners and admins kept) and `member.sections` = the sections not hidden. So
   the database's own rules (`can_edit`) let only owners and admins change data directly in Supabase, even though the
   publishable key is public; Flowmerce's server checks the levels and makes the changes with its own key. Rejected:
   choice B, making every shared ERP table check the section level as well (stronger if screens later save as the
   person, but many changes to the shared project). The Flowmerce role follows the SEO & Blog level, because only
   SEO & Blog routes ask for more than "view": full there is SEO Manager, anything less Viewer (`section_access.py`).
   Since 2026-12-31 (owner) Creative's weekly agent (`PATCH /api/creative/agent`) follows Creative at full; before, it
   asked for SEO & Blog at full.
4. **The server is the lock** (built, `modules/seo/section_access.py`). Every `/api/...` address belongs to one
   section in one table, SEO & Blog included; hidden refuses reads, view refuses every change, Settings is owners and
   admins only (the audit log's workbook export too, though the other exports are SEO & Blog's), and an address in no
   section is refused to everyone else (fail closed). Home leaves out the SEO &
   Blog figures and the Shipping summary for a person who cannot open those sections.
5. **Settings → Team** (built, `team.py`, `team_supabase.py`, `components/teamAccess.jsx`) edits the roles' grid and
   each person's role, stores and on/off switch with the signed-in admin's own token (the database lets owners and
   admins write `member`, `member_store` and `access_role`). Creating a sign-in and resetting a password need the
   project's secret key (`FLOWMERCE_SUPABASE_SECRET_KEY`), held only by the server; without it the page still edits
   roles and access. Rules: the owner's row is changed in Supabase only; nobody changes their own access or switches
   themself off; one active owner or admin always remains; a role still given to someone cannot be deleted. A change
   applies at the person's next request; a password reset signs them out. Because the ERP project's sign-ins are
   shared with other apps, Flowmerce never takes over a sign-in it did not make: adding an email that already has a
   sign-in is refused, and a password is reset only for sign-ins Flowmerce made (marked `app_metadata.made_by =
   flowmerce` when made); others are reset in Supabase. Only the owner resets an admin's password. A reset password
   is still that person's password for every app on the shared project. Every read asks for the admin's own
   workspace only.
6. **Home shows only the sections a person may see**; the menu, the brand switch and the tagging reminder follow the
   same levels.

Undo, after switching Supabase sign-in off: first `new-database-sql/access_roles_named_role_wins_rollback.sql` (if that
file was run), then `new-database-sql/access_roles_rollback.sql`.

## Not done here (known limits)

- **Screens still read the old sources.** Shipping and CRO still use the earlier Supabase project with its service
  role key, and SEO & Blog its SQLite file. So the per-person rules of the new database (only their stores, costs
  hidden) are not yet applied to that data; only the menu and the per-section levels on every address are. Moving
  each screen to the new schema, read as the person, is the next piece of work.
- **CRO's sales chart reads the content calendar** (`/api/calendar`, an SEO & Blog address). A person with CRO but
  without SEO & Blog sees the chart without the calendar shading. Open: whether calendar events belong to both.
- **Buttons still show in View only Ads, CRO and Creative Strategist**; the server refuses the change with a
  message. Shipping leaves them out (`useChangeable` in `lib/app.jsx`) and SEO & Blog hides its own through its
  permission checks. The other three wait until the unsaved work on their screens in the main folder is committed.
- **Three links still lead non-admins to Settings pages they cannot open** (Home's "Data as of", and "set it up
  under Integrations" on SEO & Blog's figures and Automation); the page then says it is not part of their access.
- **No "Reviewer / Approver".** Nobody maps to it. Since 2026-12-31 (owner) SEO & Blog at full approves and publishes,
  their own blogs included; until then only owners and admins could.
- **A viewer's local record** carries the role "reviewer" in `users.role`, because that column only allows the three
  local roles. Nothing reads it for permissions in this mode, but lists that pick people by that column would
  include viewers.
- **`identity_sessions` is created at start-up**, not by a numbered migration, so that it cannot collide with
  migration numbers on branches that are not merged yet. Fold it into the migrations once those have landed.
- **More than one workspace**: the first one is used.

## Alternatives considered

- **Keep ADR 0011's local accounts.** A second people list, against the handover, and nothing would link a person to
  the rows the database lets them see.
- **A direct database login for the server** (file 17 of the handover). Switched off by its author: such a login can
  read two Supabase-owned system tables.
- **Tokens in an encrypted cookie.** The handover asks that tokens do not go to the browser, and a renewed token
  could not be written back from a proxied API call.
- **Tokens in memory only.** The free Render plan restarts the app after 15 idle minutes; everyone would be signed
  out each time.

## Consequences and dependencies

- Files: `modules/seo/identity.py` (new), `auth.py`, `app.py`, `api.py`, `config.py`, `permissions.py`;
  `frontend/src/views/Team.jsx`, `components/Shell.jsx`, `lib/routes.mjs`, `middleware.js`, `app/login/page.jsx`.
- New dependency: `cryptography` (Fernet), declared in the `seo` extra.
- Tests: `tests/integration/seo/test_supabase_identity.py` (a stand-in for Supabase; no network).
- Checked against the real project on 2026-11-25 with the login the owner supplied: sign-in, `my_access`, `member`,
  token renewal and sign-out behave as the stand-in does. That login has the role admin, not viewer.
- Supabase being unreachable: signing in answers "not answering right now"; people already signed in keep their last
  known access for 15 minutes.

## Review date

When the Shipping screens move to the `flowmerce` schema.

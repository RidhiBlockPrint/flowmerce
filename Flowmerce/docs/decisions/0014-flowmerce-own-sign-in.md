# ADR 0014: Flowmerce keeps its own sign-in table, apart from the other apps

- Status: approved (owner, 2026-12-12: "Yes, build step 2"); built behind `FLOWMERCE_SIGN_IN`, off until people are
  moved across (step 4)
- Date: 2026-12-12
- Replaces, when switched on: ADR 0012's password check through Supabase Auth. ADR 0012's sections, levels, gate,
  session cookie and account menu stay.

## Decision

Flowmerce's logins move out of Supabase's shared sign-in store (`auth.users`, which Sellora, the ERP and Setu use too)
into one locked table, `flowmerce.auth`, in the same project (`new-database-sql/flowmerce_auth.sql`, run 2026-12-12).
Flowmerce's own server checks passwords and keeps people and roles. The owner's answers that day:

1. Passwords are kept, scrambled (scrypt), in Flowmerce's table and checked by Flowmerce's server.
2. A forgotten password is reset by an owner or admin on Settings → Team; no emails.
3. The owner and the admin are moved across, then each sets a new password once.

With `FLOWMERCE_SIGN_IN=flowmerce`, `FLOWMERCE_SUPABASE_URL` and `FLOWMERCE_SUPABASE_SECRET_KEY` on the hosted copy
(`accounts.py`, `accounts_store.py`):

- The table is read and written only with the project's full-access key, from the server. Row rules are on and the
  public key and signed-in Supabase users have no right at all (checked 2026-12-12: both refused).
- Eight wrong passwords in a row pause the account for 15 minutes, kept in the table.
- The password an owner or admin gives works straight away; a person changes it only if they want to (owner,
  12 Dec 2026, replacing a first version that forced a new password at the first sign-in).
- The owner key signs in only while no owner has a password, as the oldest owner, who can then set one.
- A session reads its person again at most once a minute: switched off, no access, or a changed password ends it.
- The database writes the history of every change itself, naming the person sent as `X-Flowmerce-Actor`.

## Rationale

One shared sign-in store means a change made for one app (a password policy, a person removed, a key leaked) touches
every app. Flowmerce's own table keeps its people apart, and Flowmerce can set its own rules (the pause, the owner rule) without asking the other apps.

## Alternatives considered

- **Keep Supabase Auth (ADR 0012).** Shared with the other apps; the reason for this change.
- **A separate Supabase project for Flowmerce.** Full separation, but a second project to pay for and look after, and
  Flowmerce's data lives in this one.
- **Accounts in Flowmerce's own SQLite file (ADR 0011).** Lost on a rebuild of the server unless backed up, and a
  second copy of the people list beside the database.

## Advantages

- Flowmerce's people are no longer in a store other apps can change.
- Sign-in no longer depends on Supabase Auth's own rules and limits, only on the table being reachable.
- Every change to a person leaves a history line that no one can change or delete.

## Disadvantages

- Flowmerce now keeps passwords itself (scrambled), so the server's code is responsible for checking them well.
- Any server holding the project's full-access key can still reach every table, this one included. Once Flowmerce
  connects as its own database login (`flowmerce_server`), the full-access key's rights on these tables can go.
- No "forgot password" email: an owner or admin must reset it.

## Consequences and dependencies

- Step 3 (built 12 Dec 2026, switch off): Settings → Team keeps people, stores and roles in the new table
  (`team_accounts.py`, chosen in `team.backend()`). A person and their sign-in are one row, added in one step; a new
  or reset person's password works straight away; every change names the owner or admin in the table's history.
- Step 4: `new-database-sql/flowmerce_auth_move_people.sql` (dry run, move, check). Its rows are not undone one by
  one (the table never deletes a person); before the switch is on they are harmless, and the full undo is
  `flowmerce_auth_rollback.sql` then `flowmerce_auth.sql` again.
- Steps still to do (each with the owner's approval): move the owner and admin across (4); switch on, on the Droplet
  (6); later, remove Flowmerce's people from `auth.users`, `team_supabase.py` and the Supabase sign-in code (7).
- `accounts.py` repeats the session handling of `identity.py` (the per-session lock, the once-a-minute read). That
  copy is meant to go at step 7, when the Supabase sign-in code is removed; it must not outlive it.
- While the switch is off nothing changes. Way back after switching on: remove `FLOWMERCE_SIGN_IN` from the
  Droplet's settings and recreate the container; Supabase sign-in comes back as it was.

# ADR 0014: Flowmerce keeps its own sign-in table, apart from the other apps

- Status: accepted and in use (owner, 2026-12-12: "Yes, build step 2"; switched on 12 Dec 2026). Step 7 done
  2026-12-14: the Supabase Auth sign-in was removed, so this is the only per-person sign-in.
- Date: 2026-12-12
- Replaces: ADR 0012's password check through Supabase Auth. ADR 0012's sections, levels, gate,
  session cookie and account menu stay.

## Decision

Flowmerce's logins move out of Supabase's shared sign-in store (`auth.users`, which Sellora, the ERP and Setu use too)
into one locked table, `flowmerce.auth`, in the same project (`new-database-sql/flowmerce_auth.sql`, run 2026-12-12).
Flowmerce's own server checks passwords and keeps people and roles. The owner's answers that day:

1. Passwords are kept, scrambled (scrypt), in Flowmerce's table and checked by Flowmerce's server.
2. A forgotten password is reset by an owner or admin on Settings → Team; no emails.
3. The owner and the admin are moved across, then each sets a new password once.

With `FLOWMERCE_SUPABASE_URL` and `FLOWMERCE_SUPABASE_SECRET_KEY` on the hosted copy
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
  (`team_accounts.py`). A person and their sign-in are one row, added in one step; a new
  or reset person's password works straight away; every change names the owner or admin in the table's history.
- Step 4: `new-database-sql/flowmerce_auth_move_people.sql` (dry run, move, check). Its rows are not undone one by
  one (the table never deletes a person); before the switch is on they are harmless, and the full undo is
  `flowmerce_auth_rollback.sql` then `flowmerce_auth.sql` again.
- Steps 4 (move, 12 Dec) and 6 (switched on, 12 Dec) are done.
- Step 7 (14 Dec 2026, owner: "remove the old supabase sign-in code now"): `identity.py`, `team_supabase.py`, their
  tests and the `FLOWMERCE_SIGN_IN` / `FLOWMERCE_SUPABASE_KEY` settings are removed; the pieces the own sign-in
  borrowed (the HTTP client, the local record each person mirrors) moved into `accounts_store.py` and
  `accounts.py`, so no session handling is duplicated any more. The tests of what each section allows moved to
  `tests/integration/seo/test_accounts_access.py`, the Team rules to `test_team_accounts.py`.
- Delete person (31 Dec 2026, owner): Settings → Team deletes people, by owners and admins. The table's rule that a row
  is never dropped stays, because dropping it would also take the person's "Made by" credits
  (`creative_ad_maker` deletes with it). `team_accounts.remove_person` instead empties the row in one change: switched
  off, no password, no role, address `deleted+<id>@deleted.invalid`, which frees the email. The name stays for past
  work, and `auth_history` keeps the old email. Rejected: a real delete (loses credits, needs the lock removed) and a
  `removed_at` column (needs SQL run before release, or sign-in breaks).
- Not done, each needs its own yes: deleting the owner's and admin's old logins from Supabase's shared `auth.users`
  (they no longer open Flowmerce), and the two unused lines in the Droplet's `.env`.
- Way back since step 7: revert that change and deploy again (no settings switch any more).
- Without the URL or the secret key the hosted copy falls back to ADR 0011's sign-in: the owner key
  (`FLOWMERCE_LOGIN_PASSWORD`) signs in again as a full admin, even after an owner has a password. Losing the key
  line on the Droplet therefore re-opens the owner key; the server only prints a line at start.

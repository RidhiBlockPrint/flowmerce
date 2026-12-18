# Ads: Mark fixed and Read again now on Checks

Status: **built 17 Dec 2026 behind `ADS_CHECK_FIX` (off), unit-tested and checked in the demo; committed to the local
`next` branch only, not released.** No SQL to run.

Owner, 17 Dec 2026, about Ads › Checks: "there is no option after fixing that check". Asked what the team should be able
to do on a row after fixing it, the owner chose "Both": mark it fixed at once, and read the ad again from Meta. The plan
below was approved with "Build it".

## Goal

Before this change a row on Checks left the list only on the next hourly Meta read, and the team had no way to say "done"
on the row. After it, a person with Full access to Ads can mark a problem fixed (it leaves To fix at once), take the mark
back, and read one ad from Meta straight away. Flowmerce still never changes Meta.

## What was built

| Part | What it does | Where |
|---|---|---|
| Mark fixed | Moves the problem from To fix (or To look at) to Clear, under "Marked fixed, waiting for Meta to confirm", with who marked it and when | `ads/check_fix_service.py` (`mark_fixed`), `POST /api/ads/checks/fixed` |
| Comes back if still found | Once a Meta read that **started after** the mark has finished, a problem it still finds is back on To fix with "Still found after … marked it fixed on …". Only reads that worked count (a failed read gave no fresh ads). A **vertical version** mark is the exception: the hourly read never reads an ad's pictures again once saved, so only Read again can confirm it; until then it waits | `ads/check_fixes.py` (`outlived`, `sort_marked`), `ads/data.py` (`last_read_from` on the account, `_read_from`) |
| Not fixed | Takes a mark back: the problem is on the list again | `check_fix_service.mark_not_fixed`, same route with `fixed: false` |
| Read again now | Reads one ad from Meta (status, words, link, creative) and its pictures, and only then saves them over the saved copy (new pictures saved first, then the ones no longer used removed), and checks it again. Problems still found lose their "fixed" mark. 1-2 Meta calls, not the whole account | `check_fix_service.read_again`, `ads/sync.py` (`read_one_ad`), `data.replace_ad_media`, `POST /api/ads/checks/read-again` |
| Which problems Read again can settle | Problems on one ad's own set-up: landing page, offer or code, claim, vertical version. Page loads and rules for specific ads are judged on spend and clicks, and the video-and-still mix, ads per ad set, fresh creative and budget checks look at a whole ad set, campaign or product line: those get Mark fixed only | `check_fixes.REREAD_CHECKS` |
| Limits | One Read again per ad every 5 minutes (the check and the claim are one step, so two clicks make one read), so Meta's call allowance is not used up. Only the copy of Flowmerce that reads Meta (the Droplet: `NEW_DB_FLOWMERCE_FILLS` lists `ads`) reads again; elsewhere the route says it works on the live Flowmerce only, so one copy writes the ads | `check_fix_service._claim_turn`, `service.reads_meta_here` |
| Steady problem ids | A mark hangs on the problem's id, so ids no longer shift when another problem on the same ad goes: an offer or claim problem is named by its own words, any other is counted within its own check (`page:<ad>:0`, `vertical:<ad>:0`). Before, the number counted every problem on the ad | `ads/service.py` (`_problem_keys`) |
| Today | The mark is Today's mark for the same card (`setup:<problem id>`, done), so marking on either page marks both and the history of marks is shared. A done Checks card that a later Meta read still found is open again on Today too (before, a Done held 7 days) | `ads/today_service.py` (`_marks`) |
| The screen | A "Fixed it?" column with Mark fixed and Read again on To fix and To look at; the waiting list (with Not fixed and Read again) at the top of Clear. Buttons only for Full access to Ads; the server refuses the change for anyone else | `frontend/src/components/adsChecks.jsx` |
| Audit | Every mark and read again is in the audit log (`ads.check_marked`, `ads.check_read_again`) | `ads/api.py` |

Light pages: no new request when Checks opens (the marks come inside `/api/ads/checks`); each button sends one request,
only when pressed.

## Errors

- Loud, in a toast that names the ad: switch off; problem or ad no longer on the list ("reload the page"); Read again
  asked again within 5 minutes ("try again in N min"); Read again on a copy that does not read Meta; Meta refusing or
  not answering (nothing is saved); Meta no longer having the ad; a mark the database could not save.
- Quiet, with a note on the page and a log line: the marks cannot be read, so every problem shows as before.
- Logged: every Meta failure of a Read again (without secrets).

## Known limits

- The new ids changed some existing Today card ids (offer and claim cards, and a card that followed another problem on
  the same ad): a Done or Dismiss made on such a card before this change shows it again once.
- Rule problems on one ad are counted in the rules' order: switching one rule off can move a mark to the next rule's
  problem on the same ad.
- The hourly read reads an ad's pictures only once (`sync.ads_to_size`), so a vertical problem the team fixed in Meta
  leaves Checks only through Read again. This was already so before this change.
- A failed Read again still uses the ad's 5-minute turn (Meta counted the call); the message says when to try again.
- On the old database the account has no `last_read_from`, so a mark there waits until taken back (the old database is
  no longer used).
- The 5-minute wait is kept in memory: a restart forgets it (at most one extra read).
- In the demo there are no Meta reads: a marked problem waits until Read again, which always still finds it.

## Switching on

1. Local: `ADS_CHECK_FIX=on` in `Flowmerce/.env`, restart. The buttons show; Read again says it works on the live
   Flowmerce only (this computer does not read Meta).
2. After the release: `ADS_CHECK_FIX=on` in `/opt/flowmerce/.env` on the Droplet, restart.

## Undo

Remove `ADS_CHECK_FIX` (or set it empty) and restart: the buttons go, Checks shows every problem found again whatever its
mark, and Today's Done holds 7 days as before. The marks stay in `flowmerce.ads_action_status` and its history; nothing
to roll back in the database. To remove the code, revert its commit on `next`.

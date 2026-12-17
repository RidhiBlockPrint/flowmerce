# Meta Ads phase 3: the offer and claims guard

Status: **built 17 Dec 2026 behind `ADS_CLAIMS_GUARD` (off), unit-tested and checked in the demo; committed to the
local `next` branch only, not released.** `new-database-sql/ads_claims.sql` was run by the owner on 17 Dec 2026.

Owner, 17 Dec 2026: "yes build it but keep it into the local folder", approving the plan below with the three
recommended answers (a Rules card the owner ticks; a list per brand; block approval, not only warn).

## Goal

No ad text, ad brief or Claude draft goes out from Flowmerce saying something the owner has not confirmed, or naming an
offer that is not live. Flowmerce stays read-only towards Meta, so "stops" means: a draft with a problem cannot be
marked Approved, and a live ad that already says it is a fix on Ads › Checks and Today.

## What already existed (before 17 Dec 2026)

- The offer check on live ads: Today and Checks flag a sale that is over, a discount the live offer does not give and a
  code that is not live in the store (`ads/setup_checks.py`, `offer_problems`).
- A claims check on Creative's Video and Static brief words only (`creative/version_words.py`): shown as warnings, and
  the words could still be approved.
- The confirmed product facts were fixed in code; CRO's homepage ideas kept their own copy of the no-date rule.

## What was built

| Part | What it does | Where |
|---|---|---|
| A. One shared guard | The list of claims from the owner's notes (hand-quilted, a customer count, free shipping, no customs fees, 46% / 45% off, reviews and ratings, a delivery-date promise), how each is found in words, and one check every writer uses. A discount the live offer itself gives is the offer, not a claim | `ads/claims_guard.py` |
| B. Claims list on Ads › Rules | One row per claim, ticked per brand. A delivery-date promise cannot be ticked (until a date is set from the shipping times, owner 9 Dec 2026). Each save goes to the audit log (`ads.claims_changed`) | `ads/service.py` (`claims_list`, `save_claims`, `confirmed_claims`), `ads/data.py` (`claim_marks`), `PATCH /api/ads/rules/claims`, `components/adsClaims.jsx` |
| C. Live ads | A live or not-yet-live ad whose text makes an unconfirmed claim is a "Claim" fix on Checks, and a Set-up check card on Today, ranked by its spend | `setup_checks.claim_problems`, `service._ad_problems`, `today.TODAY_CHECKS` |
| D. Approval blocked | Brief words with an unconfirmed claim or a sale that is over cannot be approved (a price to check stays a warning). A Creative agent idea that makes one shows the problem and can only be skipped | `creative/versions.py` (`_check_claims`), `version_words.stopping`, `creative/agent.py` (`claimProblems`, `decide`) |
| E. Claude is told | The briefs' Claude instructions list the brand's allowed and forbidden claims from the same list | `version_words.system` |
| F. CRO | CRO's homepage ideas use the guard's date-promise words (same pattern, moved, no change in behaviour) | `cro/homepage_claude.py` |

## Errors

- Loudly: a claims save that fails (before `ads_claims.sql` is run the message names the file), an approval refused
  (the message names each problem and says to change the words or confirm the claim).
- Quietly, logged: the confirmed claims cannot be read. Then **nothing counts as confirmed**, the strictest answer, so
  a failed read never lets a claim through.

## Cost and load

No Claude spend and no Meta reads: the ads' text is already stored. One small database read per page answer (kept like
every Ads answer).

## Switching it on, and the way back

1. Run `new-database-sql/ads_claims.sql` in Supabase (adds `ads_offer_facts.claims`).
2. Set `ADS_CLAIMS_GUARD=on` in the local `.env`, restart, tick the confirmed claims on Ads › Rules for each brand.
3. After checking locally, the same on the Droplet at the next release.

Undo: remove `ADS_CLAIMS_GUARD` (today's behaviour returns: briefs warn about claims but can be approved, no claim
checks on live ads), then run `ads_claims_rollback.sql` if the column should go.

## Decided by the owner

- **Who may tick a claim** (owner, 17 Dec 2026): only people whose role has **Full** access to Ads. The server
  already enforces this (`seo/section_access.py`: a View-only or Hidden Ads section refuses every change under
  `/api/ads`), and the card shows no Save button without Full access. No code change was needed.
- **SQL run** (owner, 17 Dec 2026): `ads_claims.sql` run in the ERP database; `ads_offer_facts.claims` (jsonb,
  default `'{}'`) confirmed.

## Not done

- The Creative agent's Claude instructions are unchanged; its ideas are checked after they are written.
- Back-filling ThruPlays for days before 17 Dec 2026 (separate; uses Meta's read allowance).

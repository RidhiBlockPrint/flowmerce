# Ads: rules for specific ads

Status: **built 17 Dec 2026 behind `ADS_AD_RULES` (off), unit-tested and checked in the demo; committed to the local
`next` branch only, not released.** `new-database-sql/ads_ad_rules.sql` has **not** been run yet.

Owner, 17 Dec 2026: "make the rule section editable so that i can edit a already existing rule and can also change or
make a new one for specific ads". Answers to the follow-up questions: the brand Rules grid is already editable and stays
as it is; a rule may be for one ad, an ad set or campaign, or a product line; a rule may hold its own numbers and new
conditions. The owner approved the plan below with "Build both steps".

## Goal

Some ads need different numbers from the rest of the brand (a slow-selling quilt test that needs more spend before it is
judged, a campaign that may hold more ads). Today every ad follows the brand rules on Ads › Rules. After this change a
person with Full access to Ads can give one ad, an ad set, a campaign or a product line its own numbers, or add a
condition that puts a card on Today and Checks. Flowmerce still never changes Meta.

## What was built

| Part | What it does | Where |
|---|---|---|
| Storage | One row per rule, per brand: name, what it is for (ad, ad set, campaign or product line, with the label shown when it was chosen), its own numbers, up to 3 conditions, an action, a note, on/off, who changed it last | `new-database-sql/ads_ad_rules.sql` (`flowmerce.ads_ad_rule`, RLS on, service role only), `ads/data.py` (`ad_rules`, `save_ad_rule`, `delete_ad_rule`) |
| Step 1. Own numbers | The verdict of every ad (Testing, Stop, Scale, Proven, Move to CBO…), the fair-test cards, the proven bench, offer and page-load checks use the ad's own numbers. A campaign's health (fewest and most ads, budget up or down) uses the campaign's or the product line's numbers. The most specific rule wins: ad › ad set › campaign › product line › brand, number by number. An ad judged by its own rule says so in its reason ("Own rule: “…”.") | `ads/ad_rules.py` (`numbers_for_ad`, `numbers_for_campaign`), `ads/service.py` (`_ads`, `_campaign_rows`, `_ad_problems`) |
| Step 2. Conditions | Up to 3 conditions (spend, purchases, ROAS, cost per purchase over 3 days, 7 days or since it started; CTR, cost per click and hook rate over 3 or 7 days; days live), all of which must hold. An ad with no purchase (or click) yet is above a cost per purchase (or click) limit once its spend passes it, and never below one, and an action: Stop the ad, Lower the budget, Raise the budget, Fix the ad, Look at the ad. An ad they hold for is a "Rule" check on Ads › Checks and a Set-up check card on Today | `ads/ad_rules.py` (`condition_hits`), `ads/service.py` (`_ad_problems`), `ads/today.py` (`TODAY_CHECKS`) |
| The card | Ads › Rules › "Rules for specific ads": the list, Add rule, Edit, Switch off / on, Delete (with a confirm). The campaigns, ad sets and ads to pick from are read only when the form opens. Only roles with Full access to Ads see the buttons; the server refuses the change for anyone else | `frontend/src/components/adsAdRules.jsx`, `views/Ads.jsx` (`RulesTab`), `GET /api/ads/rules/ad-choices`, `POST /api/ads/rules/ad-rules`, `PATCH` / `DELETE /api/ads/rules/ad-rules/{id}` |
| Checks on save | A rule needs a name, what it is for, and at least one number or condition; conditions need an action. Numbers stay within the brand rules' limits and combinations (stop ROAS below scale ROAS, more days ROAS at most win ROAS, test spend and its extra days below proven spend). Budget and CBO size numbers judge a whole campaign, so only campaign and product line rules may hold them. Two switched-on rules for the same ads may not set the same number: the save is refused and names the other rule | `ad_rules.checked` |
| Audit | Every add, change and delete is in the audit log (`ads.ad_rule_added`, `ads.ad_rule_changed`, `ads.ad_rule_deleted`) | `ads/api.py` |

No Claude spend and no Meta reads: rules are applied to the ad figures Flowmerce already holds.

## Errors

- **Fails loudly:** the form will not save with a blank number or condition (a blank is never taken as 0); a save, switch or delete that cannot be done says why (a clash names the other rule; before the SQL
  is run it names `ads_ad_rules.sql`); the form keeps what was typed.
- **Falls back quietly:** if the rules cannot be read, every ad follows the brand rules and the card says the rules could
  not be read; the reason goes to the log.
- **Switch off:** nothing changes from before; the card is not shown.

## Known limits

- Frequency and hold rate cannot be conditions yet: reach is not stored and the hold rate exists only for the chosen
  dates.
- The ROAS target stays brand-wide; ads are judged by the stop and scale ROAS, which a rule may change.
- Copy and audience tests, the losing-ads list and the Google cards still use the brand numbers.
- A rule's numbers are checked against the brand rules only, not against a broader rule that also covers those ads. So
  a product line rule with "most ads in a CBO" 3 and a campaign rule with "fewest ads" 5 are both accepted, and that
  campaign ends up asking for at least 5 and at most 3; a test spend on one level and a proven spend on another can
  likewise call an ad proven before its test is over. Set paired numbers (fewest and most ads; test and proven spend;
  win and more-days ROAS) in the same rule (reviewer, 17 Dec 2026).
- Rules saved on another copy of Flowmerce show within 5 minutes (answers are kept for 5 minutes; a save on the same
  copy shows at once).
- The demo keeps rules but does not apply them to its sample verdicts.

## Switching on

1. Run `new-database-sql/ads_ad_rules.sql` in Supabase (SQL editor).
2. Add `ADS_AD_RULES=on` to the local `.env` (back it up first) and restart the local app.
3. Check Ads › Rules › "Rules for specific ads", add a rule, and see the ad's reason on Creatives.

## Undo

Remove `ADS_AD_RULES` (every ad follows the brand rules again), run `new-database-sql/ads_ad_rules_rollback.sql` to drop
the table, and `git revert` the commit.

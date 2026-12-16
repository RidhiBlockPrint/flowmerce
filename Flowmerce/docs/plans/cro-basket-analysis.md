# CRO > Products basket analysis, deeper: plan (written 14 Dec 2026; all three phases built)

**Status (14 Dec 2026):** phase 1 (trust check) approved by the owner with 5 orders and 5%, and built
behind `CRO_BASKET_RULES` (on in the local `.env` only, off on the Droplet), committed to `next` (not released), with the stricter rule below. Phases 2 and 3
are not approved yet. The owner asked for "market basket analysis (support, confidence, lift) for both
stores"; each phase is built only after the owner approves it.

Phase 1 as built: `cro/basket_stats.py` (test and correction), `baskets.trusted_analysis`, the switch in
`cro/config.py`, chosen in `cro/service.product_insights`; Trust and Extra orders columns and a count line on
`components/croBundles.jsx`. Measured on real orders 14 Dec: 116 ms instead of 66 ms for Ridhi's whole copy
(10,138 orders). With the check, Ridhi's 60 days keep 68 of 92 ideas and CPC's whole copy 49 of 81.

**Changed 14 Dec 2026 (owner: "few but highly accurate ideas"):** the correction is Bonferroni (each chance
times the number of pairs bought together at least once: 95% sure not even one listed real link is luck),
not Benjamini-Hochberg (about 5 in 100 might be luck). Measured that day, Ridhi 60 days / whole copy, CPC
60 days / whole copy: today's card 92 / 206 / 21 / 81 ideas; Benjamini-Hochberg 84 / 202 / 20 / 56;
Benjamini-Hochberg over pairs in 5+ orders only 86 / 203 / 21 / 61 (gentler, not stricter: most small pairs
sit at chance, so leaving them out shrinks the allowance); Benjamini-Hochberg at 1% 77 / 183 / 20 / 54;
**Bonferroni 68 / 152 / 19 / 49 (built)**. Sections 3-5 below describe the plan as first approved.

## 1. What is already there

`cro/baskets.py` and `components/croBundles.jsx` (managers' request 10 Dec 2026, behind `CRO_BUNDLES`,
**on locally and on the Droplet since 14 Dec 2026**: the managers use the Bundles card live) already do
textbook market basket analysis for each store:

- one basket = one Shopify order (cancelled orders left out; two variants of one product = one product);
- for each pair: support, confidence both ways, lift, and the revenue the pair brought in;
- pairs of products and pairs of product families;
- bundle ideas: at least 5 orders together (`MIN_BUNDLE_ORDERS`) and lift above 1, ranked by lift or
  by revenue.

So this plan **extends the Bundles card**; it adds no page and no request. Because the card is live,
every change in this plan sits behind a **new switch, `CRO_BASKET_RULES`, off by default**: with it
off the card is exactly as today.

## 2. What the order copy shows (read-only check, 14 Dec 2026)

Counted through Flowmerce's own CRO order reader (`cro/data.load_snapshot`); counts only.

| | Ridhi, 60 days | Ridhi, whole copy¹ | CPC, 60 days | CPC, whole copy¹ |
|---|---|---|---|---|
| Orders | 4,063 | 10,161 | 1,783 | 7,652 |
| Orders with 2+ products | 36% | 37% | 28% | 27% |
| Orders with 3+ products | 408 (10%) | 1,165 (11%) | 93 (5%) | 416 (5%) |
| Pairs in 5+ orders | 92 | 208 | 21 | 126 |
| ...of those with lift above 1 | 92 | 206 | 21 | 80 |

¹ The copy starts 28 Dec 2025 (Ridhi) and 9 Nov 2025 (CPC).

What this tells us:
- **Lift above 1 filters almost nothing** (every one of Ridhi's 92 frequent pairs passes). With 540
  products and many small pairs, some pairs look strong by chance. The card needs a real "is this more
  than chance?" check.
- **Sets of three** have enough orders at Ridhi (about 400 in 60 days); CPC has enough only over long
  date ranges.
- **Product titles carry the design name** (the print and colour a shopper matches), for example
  CPC "Cotton Block Print Tablecloth – Autumn Vine" and "Cotton Embroidery Napkins - Autumn Vine",
  Ridhi "Dark Salmon Pink Quilt" and "Dark Salmon Pink Bed Pillow Cover". Tags are empty in the order
  copy, and Creative's `print` tag is a style group (floral, stripe...), not a design name, so it
  cannot be used.

## 3. The three phases

### Phase 1: a trust check on every pair (smallest, most needed)

For each pair, Flowmerce asks: "if shoppers picked these two independently, how likely is it to see
them together this often?"

How it is worked out:
- **The table per pair** (N = every kept order in the days, single-product orders included):
  orders with both; with A only; with B only; with neither.
- **The test:** Fisher's exact test, one-sided ("together more often than chance"). A pair bought
  together no more often than chance (orders together at or below what chance gives) is not tested:
  its chance is set to 1 (it still counts in the correction below).
- **Many pairs at once:** the chances are corrected with Benjamini-Hochberg over **every pair bought
  together at least once** (not only those in the table, untested ones included with chance 1),
  before the 15-row cut. Products, product
  types and (phase 3) sets of three are each corrected on their own.
- **Cost limit:** the test adds up a falling series and stops once the next term no longer changes
  the answer (usually a few dozen steps; up to a few hundred for two best-sellers just above chance). Target: the Products request stays
  under 0.5 s on the local app for Ridhi on the whole copy; it is measured before and after.

New figures per pair:
- **Trust**, in plain words:
  - "Real link": 5 or more orders together **and** under 5% chance after the correction;
  - "Looks linked, could be luck": 5 or more orders, under 5% chance before the correction
    only (with this many pairs, some of these are luck);
  - "Could be chance": the rest with 5 or more orders;
  - "Too few orders": under 5 orders together. This label wins over the others. Without this rule, two one-off products bought once
    together twice would test as "Real link"; a link the team acts on needs repeat orders.
  The limits (5 orders, 5%) are named constants in one place.
- **Extra orders**: orders together minus the orders chance would give (`n_AB − n_A × n_B ÷ N`;
  the textbook "leverage" counted in orders). Easier to act on than lift: lift ×8 on 6 orders is
  smaller news than ×1.5 on 120 orders.

Bundle ideas need a "Real link" (today: lift above 1). The two rankings stay (strongest link, most
revenue).

Reuse: the counts come from the existing `_tally` in `baskets.py`; no new pair counter.

Not adopted, with reason: conviction and Zhang's metric (more columns, same answer as the test plus
extra orders); a lift confidence range (the trust label says it more simply).

### Phase 2: matching designs (sets in one print)

**Built 16 Dec 2026** (owner: "Haan, banao"), behind the same `CRO_BASKET_RULES` switch, committed to `next`. The gate
was checked first on the whole order copies (read-only): 97.5% of Ridhi's and 99.2% of CPC's sold lines get a design
(names given; the list was also read through by hand).
As built (`cro/designs.py`): the first part after a dash that still names something, else the title up to " With ";
"Striped" counts as "Stripe"; plain napkins and tissue box covers match their colour; mixed sets, plain pillow inserts
and custom or personalised orders have no design: any title with "custom", "personalised", "for" or "listing", because
such titles carry a shopper's name in any spelling ("COSTOM LISTING FOR ..." was in Ridhi's copy). Sizes ("60x90") are
never a design, and "Floral" stays in the name. The figures
are added in `service.product_insights` (not `baskets.py`, which `products.py` imports, so it cannot import
`products.FAMILIES` back). Real figures, last 60 days: Ridhi 58% of 2+-product orders had a matching design, CPC 62%. Needs `CRO_BUNDLES` on too.

A small reader takes the design name from a product title: the text after " - " or " – " when there
is one, otherwise the title without its product words. The product words come from the existing
family list (`FAMILIES` in `cro/products.py`: quilt, tablecloth, napkin, pillow cover...) plus a short
list of extra shape and finish words (round, square & rectangle, embroidery, piping, bed, cotton,
block print). One list of product kinds, so a new product kind is added in one place. It is tested on
a table of real catalogue titles from both stores.

New on the card:
- one figure: of the orders with 2+ products, the share where two products share a design;
- a "Matching designs" table (15 rows): design, orders with 2+ products of that design, the usual
  combination (for example quilt + pillow cover), revenue.

Gate: before the card shows it, the plan measures how many sold order lines get a design name. If
fewer than 8 in 10 do, phase 2 stops and the owner decides (the team could add a design tag in
Shopify themselves; Flowmerce never changes the stores).

### Phase 3: sets of three

For a set of A, B and C, the rule "orders with A and B also had C" (A + B → C):
- support = orders with all three ÷ N;
- confidence = orders with all three ÷ orders with A and B;
- lift = orders with all three × N ÷ (orders with A and B × orders with C);
- trust: the phase 1 test on the table "A and B in the order: yes/no" × "C in the order: yes/no",
  with its own correction over every set counted (each of its three pairs in 5+ orders, see below).

Each set shows one row: the rule of its three with the highest confidence (the item most likely to be
added). Only that rule is tested, so each set counts once in the correction. Rules:
- a set needs 5 or more orders together; counted the standard Apriori way, so only sets whose three
  pairs are each in 5 or more orders are counted (valid because a set can never be in more orders than
  its pairs);
- orders with more than 12 products are left out of the whole sets-of-three count, N and the
  single-product counts included, so every figure in this table has the same base; how many were left
  out is shown;
- 15 rows, most orders together first;
- shown only when the days hold at least 300 orders with 3+ products (a figure of data, not of a
  brand): Ridhi on 60 days today, CPC only on long ranges; otherwise one line says there are too few
  orders.

The set counts are added to the same pass over the orders as `_tally`.

**Built 16 Dec 2026** (owner: "Haan, banao"), behind `CRO_BASKET_RULES`, committed to `next`, as written above with
one change: the sets are counted in their own pass (`baskets.sets_of_three`), not inside `_tally`, because the
12-product cap changes N and the single counts for this table only. Real figures that day (read-only): Ridhi, last 60
days, 409 orders with 3+ products and 16 sets, all real links, mostly a quilt with its two pillow covers in one design;
CPC 92 in 60 days (too few), 446 and 6 sets over the whole copy. The Bundles figures then take 55 ms for Ridhi's 60
days and 142 ms for the whole copy.

## 4. Files (each phase lists its own again before it is built)

| File | Change | Phase |
|---|---|---|
| `src/flowmerce/modules/cro/basket_stats.py` | New, pure: Fisher's exact test (log-space, Python's `math` only, early stop) and the Benjamini-Hochberg correction | 1 |
| `src/flowmerce/modules/cro/baskets.py` | Trust and extra orders per pair; ideas need a real link; sets of three in `_tally` | 1, 3 |
| `src/flowmerce/modules/cro/config.py` | The `CRO_BASKET_RULES` switch | 1 |
| `src/flowmerce/modules/cro/service.py` | Passes the switch to `baskets.analysis` | 1 |
| `src/flowmerce/modules/cro/designs.py` | New, pure: design name from a title (uses `FAMILIES`); matching-design figures | 2 |
| `frontend/src/components/croBundles.jsx` | Trust and extra-orders columns; Matching designs and Sets of three sections, each only when its figures are sent | 1-3 |
| `frontend/src/demo/modules/cro.js` | Demo answer gets the new fields | 1-3 |
| `tests/unit/cro/test_basket_stats.py`, `test_designs.py` | New | 1, 2 |
| `tests/unit/cro/test_baskets.py`, `frontend/tests/cro-batch4.test.mjs` | More tests | 1-3 |
| `.env.example`, `docs/development/setup.md` | The new switch | 1 |
| `docs/FILE_REGISTRY.md`, `CHANGELOG.md`, this plan | Updated with each phase | 1-3 |

No new library (no scipy), no new request, no database change.

**Clean-up opportunity (separate, not part of this plan):** with `CRO_BUNDLES` on, the Products tab
still also builds the older "Bought together" list (`products.bought_together`, its own pair count)
from the same orders, although the Bundles card replaces it on screen. Ads (`ads/store_fit.py`) and
the CRO advice (`cro/ai_advice.py`) read that older list, so removing it needs its own check and the
owner's OK.

## 5. Tests with teeth

- Fisher's test against known answers (the classic 2×2 tea-tasting table, one-sided p = 17/70 =
  0.2429) and edges: no orders, a product in every order, a pair in every order, one order only; the
  early stop gives the same answer as the full sum.
- Benjamini-Hochberg against a worked example; the order of input does not change the answer.
- A pair that is frequent only because both products are best-sellers is "Could be chance"; two
  one-off products bought together in 2 orders are "Too few orders", never "Real link"; 4 vs 5 orders.
- The correction counts every pair seen at least once, not only the 15 shown, untested pairs with
  chance 1: checked on the corrected values themselves, not only on the number of pairs.
- A 3-order pair at or below chance is "Too few orders".
- Switch off: the card's answer is exactly today's (pinned before any change).
- Design names from real titles of both stores, including the en dash, no dash, and "With ... Piping";
  two products sharing one title stay two products.
- Sets of three: the formulas, pruning, the 12-product cap (same base for every figure), 4 vs 5
  orders, the 300-order gate (299 vs 300).
- Browser check of the card on demo and live data, desktop and 390 px.

## 6. Proof in the completion report (light pages rule)

The Products tab's request count is unchanged (the figures come from the order copy it already
reads). The report gives the Products request time before and after each phase on the local app, for
Ridhi on 60 days and on the whole copy; target under 0.5 s.

## 7. Not in this plan

- **Bought later** ("bought A, came back for B within 90 days"): CRO's order copy holds no customer
  field by design. It would need the customer id from the new order sync (`modules/sync`) and its own
  privacy decision.
- Storefront widgets or paid recommendation apps: Shopify stays read-only; the card's lists are for
  the team to enter in Shopify Search & Discovery (complementary products) themselves.

## 8. Questions for the owner

1. Trust limits: a "Real link" needs 5+ orders together and under 5% chance after correcting for the
   number of pairs. Stricter limits (say 1%) mean fewer, surer bundle ideas; looser ones more ideas
   and more luck among them. Keep 5 orders and 5%?
2. May the design name be read from product titles (phase 2), with the 8-in-10 gate?
3. Is 300 orders with 3+ products the right minimum for showing sets of three? (Kept at 300, owner, 16 Dec 2026.)
4. Build one phase at a time (recommended), each checked and reported before the next?

## 9. Way back

Each phase is one commit behind `CRO_BASKET_RULES` (off by default). Rollout: on in the local `.env`
first, then on the Droplet with the owner's yes. Way back on the Droplet: set `CRO_BASKET_RULES` off
(or remove the line) and restart; the Bundles card returns to exactly today's card while
`CRO_BUNDLES` stays on. Reverting a phase's commit removes the code. The switch is removed once the
owner says the new card is settled.

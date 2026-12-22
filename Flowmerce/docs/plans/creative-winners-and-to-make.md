# Creative Strategist: Winners and To make (redesign step 3)

Owner, 22 Dec 2026: "Approve as listed". Two pages, each behind its own switch, off by default. Nothing is changed in Meta.

| Part | Page | Switch | State |
|---|---|---|---|
| A | Winners: what sold and why, as picture cards | `CREATIVE_WINNERS` | Built 22 Dec 2026, on locally only |
| B | To make: a board from idea to live ad, with a one-page brief | `CREATIVE_TO_MAKE` | Built 22 Dec 2026, SQL run, on locally only |

## The five decisions (owner, 22 Dec 2026)
1. To make is open to everyone who has My creatives, and shows no money.
2. Making starts only with an owner, a due date and approved words.
3. A card is Live when its new ad is found in Meta, or when a person links it.
4. The board never suggests Christmas versions, nor a new version of an ad whose name says XMAS or Christmas.
5. The old Creative pages stay in the menu during the trial. Hiding or deleting them needs its own yes.

## Part A: Winners
- One card per creative. Copies are added up and judged together by the store's one rule (Ads > Rules, and 10 or more
  purchases). Without `CREATIVE_TAG_DETAILS` copies are found the same way, but do not share
  tags: a card shows the tags of the copy most was spent on, and a saved tag changes that copy only.
- What sold: purchases, spend, ROAS and cost per purchase in the picked dates. Why: the tags, and whether a person checked
  them. Videos: the share of viewers who stay through each quarter, compared with the store's usual video.
- Creatives with too little spend or too few views to judge are counted in one line, not shown.
- One request when the page opens. The tag lists are read only when Edit tags is pressed.
- What fails loudly: figures that cannot be read (with Retry) and a tag that cannot be saved. What falls back quietly: a
  picture Meta no longer serves reads "No picture from Meta".

### Speed
The cause was 18 database reads, one after another. They now run at the same time, the list of ads is read once instead of
twice, and the finished page is kept for 5 minutes (cleared by every Ads sync, and by any save of tags, products, seasons or the rule).
Measured on this computer, 22 Dec 2026: Ridhi 12.6 s before, about 3 s now on the first open, at once after that. The first
open after a restart or an Ads sync is still over the 0.5 s aim, because each database read takes 0.3 to 1.6 s.

## Part B: To make
- **Idea** is only suggested, 15 at a time: new ads of the weekly plan, saved ideas, and one next version of each winner
  (its brief's first file not in Meta, not begun and not on the board). Nothing is stored until somebody presses Start.
  Winners here are the ones of the brief pages, judged over the ad's whole life; the Winners page judges the picked dates.
- **Brief**: one page. It is kept as it was when started, so later changes to the ad, its tags or the old brief pages do not
  change it. Words typed on the old brief pages come along when the card is started, not afterwards.
- **Making** needs an owner, a due date and approved words. Changed words are approved again before Review.
- **Live**: an ad in Meta whose name carries the version's code, or an ad a person links. A card leaves Live, or Dropped, 60
  days after its last change.
- The weekly plan's other jobs (stop an ad, check a page) stay on This week; the board only says how many there are.
- No money is sent: a sentence of Claude's that names spend, sales or ROAS is left out. A price in the ad's own words stays.
- What fails loudly: every save, with the reason (not ready, changed by somebody else, an unconfirmed claim, an unknown ad).
  What falls back quietly, logged: pictures, the history lines, an approved weekly idea whose card could not be made.
- Tables `creative_card` and `creative_card_history`: `new-database-sql/creative_cards.sql`. run on the live database 22 Dec 2026. Without
  them the ideas show and nothing can be started.

### Speed
Measured on this computer, 22 Dec 2026: the board 0.3 s (1 s the first time), its suggestions 0.7 s once kept and about 9 s on
the first open after a restart or an Ads sync. The suggestions are a second request, so the board does not wait for them.

## Way back
To make: remove `CREATIVE_TO_MAKE` from `.env` and restart. The cards stay stored; `new-database-sql/creative_cards_rollback.sql`
removes the two tables with every card in them. Ideas approved while it was on are in Concepts; those a new weekly plan has
already moved to its history do not come back to This week.

Winners: remove `CREATIVE_WINNERS` from `.env` and restart: the page leaves the menu. It stores nothing. The faster reading is not
behind the switch, because the figures are the same; undo it by reverting the commit.

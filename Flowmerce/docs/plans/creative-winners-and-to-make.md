# Creative Strategist: Winners and To make (redesign step 3)

Owner, 22 Dec 2026: "Approve as listed". Two pages, each behind its own switch, off by default. Nothing is changed in Meta.

| Part | Page | Switch | State |
|---|---|---|---|
| A | Winners: what sold and why, as picture cards | `CREATIVE_WINNERS` | Built 22 Dec 2026 |
| B | To make: a board from idea to live ad, with a one-page brief | `CREATIVE_TO_MAKE` | Not built yet |

## The five decisions (owner, 22 Dec 2026)
1. To make is open to everyone who has My creatives, and shows no money.
2. Making starts only with an owner, a due date and approved words.
3. A card is Live when its new ad is found in Meta, or when a person links it.
4. The board never suggests Christmas versions.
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

## Way back
Remove `CREATIVE_WINNERS` from `.env` and restart: the page leaves the menu. It stores nothing. The faster reading is not
behind the switch, because the figures are the same; undo it by reverting the commit.

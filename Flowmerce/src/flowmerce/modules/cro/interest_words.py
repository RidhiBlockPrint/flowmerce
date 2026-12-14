"""CRO > Customer interest (owner, 14 Dec 2026; docs/plans/cro-customer-interest.md): the word rules
that sort a product, or a search, into groups. Pure functions only, no outside calls.

A product is placed by the words in its title and its category (GA4's item category or Shopify's
product type):
* category: the first rule that matches (a "tablecloth napkin set" is a tablecloth);
* tablecloth shape: tablecloths only;
* edge, colour and print: every rule that matches (an "indigo and red stripe" counts for blue and
  for red).
Ridhi's product titles name the colour in 94% of views but the print in only 29% (measured 14 Dec
2026; the Shopify tags are empty), so the page says how much of the store's views the print rules
could place (interest.summary's `print_known`).

A search (our site's search box, or Google) becomes its meaningful words (`search_words`): common
words ("block", "print", "cotton", "for") and numbers are dropped, plurals are made singular,
questions ("how to ...") and searches for our own name are left out. `in_catalogue` says whether
every remaining word is in some product title we have, allowing for a small typo ("tabelcloth")
and a few other words for the same thing ("rectangular" for "rectangle", SYNONYMS), so
"round blue stripe tablecloth" is ours and "duvet cover" is not.

Error strategy: nothing here fails; an unknown text simply places in no group.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from difflib import SequenceMatcher
from functools import lru_cache

Rule = tuple[str, str]  # (group name shown on the page, regular expression on the lower-case text)

CATEGORY: tuple[Rule, ...] = (
    ("Tablecloth", r"table ?cloth"),
    ("Quilt", r"quilt"),
    ("Napkin", r"napkin"),
    ("Table runner", r"runner"),
    ("Placemat", r"placemat|place mat"),
    ("Pillow cover", r"pillow|cushion|\bsham"),
    ("Curtain", r"curtain"),
    ("Kitchen towel", r"kitchen towel|tea towel|dish ?cloth"),
    ("Tissue box cover", r"tissue"),
    ("Bag", r"\bbags?\b|\btote|pouch|handbag"),
    ("Coaster", r"coaster"),
    ("Tree skirt", r"tree skirt"),
    ("Stocking", r"stocking"),
    ("Lampshade", r"lamp ?shade"),
    ("Ornament", r"ornament"),
    ("Bedspread / throw", r"bedspread|\bthrow\b|bed cover|duvet|comforter"),
    ("Apron", r"\bapron"),
)
SHAPE: tuple[Rule, ...] = (
    ("Round", r"\bround\b|circular"),
    ("Oval", r"\boval\b"),
    ("Square & rectangle", r"square|rectang|oblong"),
)
EDGE: tuple[Rule, ...] = (
    ("Scallop edge", r"scallop"),
    ("Ruffle", r"ruffle"),
    ("Piping", r"piping"),
    ("Embroidered", r"embroider"),
    ("Tassel / fringe", r"tassel|fringe"),
)
COLOUR: tuple[Rule, ...] = (
    (
        "Blue",
        r"blue|indigo|navy|\baqua|teal|slate|cobalt|denim|columbia|steel|coastal|pigeon|\bsky|turquoise",
    ),
    ("Green", r"green|\bsage|olive|emerald|basil|asparagus|forest|\bmint|\bmoss|\bjade|pistachio"),
    ("Red", r"\bred\b|garnet|ruby|prune|cherry|crimson|maroon|burgundy|\bwine|scarlet|cranberry"),
    ("Pink", r"pink|blush|\brose\b|salmon|flamingo|coral|fuchsia|magenta|peach"),
    ("Yellow / gold", r"yellow|mustard|goldenrod|ochre|\bgold|lemon|saffron|marigold|turmeric"),
    (
        "Brown / neutral",
        r"brown|\boak\b|taupe|chocolate|oatmeal|beige|\btan\b|camel|cocoa|coffee|khaki|\bsand|natural|linen",
    ),
    ("White / ivory", r"white|ivory|cream"),
    ("Grey / black", r"grey|gray|black|charcoal"),
    ("Orange / rust", r"orange|terracotta|\brust\b|tangerine|pumpkin|copper"),
    ("Purple", r"purple|lavender|lilac|\bplum|mauve|violet"),
)
PRINT: tuple[Rule, ...] = (
    ("Floral", r"floral|flower|blossom|bloom|\brose\b|daisy|pansy|poppy|lotus"),
    ("Stripe", r"stripe"),
    ("Check / gingham", r"\bchecks?\b|checkered|gingham|plaid|tartan|buffalo"),
    ("Paisley", r"paisley"),
    ("Ikat", r"\bikat"),
    ("Mughal / buta", r"mughal|\bbuta|butti|booti"),
    ("Vine / leaf", r"\bvine|\bleaf|leaves|botanical|\bfern|meadow|tree of life"),
    ("Bird / animal", r"\bbird|peacock|elephant|parrot|animal"),
    ("Geometric", r"geometric|diamond|lattice|trellis|mosaic|\btile"),
    ("Dots", r"\bdots?\b|polka"),
    ("Fruit", r"pomegranate|lemon|cherry|fruit"),
    ("Patchwork / kantha", r"patchwork|kantha"),
)
# The page's five ways of looking at the products, in its order.
DIMENSIONS: tuple[tuple[str, str, tuple[Rule, ...]], ...] = (
    ("category", "Category", CATEGORY),
    ("shape", "Tablecloth shape", SHAPE),
    ("edge", "Edge", EDGE),
    ("colour", "Colour", COLOUR),
    ("print", "Print", PRINT),
)
_RULES = {key: rules for key, _label, rules in DIMENSIONS}

# Words that say nothing about what a shopper wants (every product is block-printed cotton),
# and sizes.
COMMON = frozenset(
    "a an and the for with of in on to by from at our my your set sets size sizes inch inches cm "
    "x block blocks print prints printed printing hand handmade made cotton indian india online "
    "buy shop store sale cheap best new".split()
)
# A search that starts with or holds one of these is a question or a how-to, not a wish to buy.
QUESTIONS = frozenset("how what why when which where who diy tutorial near meaning ideas".split())
# Our own names, by brand id: a search for these is someone looking for us, not for a kind of
# product.
BRAND_NAMES: dict[str, tuple[str, ...]] = {
    "ridhi": ("ridhi",),
    "cpc": ("cotton print club", "cottonprintclub", "cpc"),
}
# Search words our titles say another way ("holiday" products are titled "Christmas").
SYNONYMS: dict[str, str] = {
    "holiday": "christmas",
    "xmas": "christmas",
    "circle": "round",
    "circular": "round",
    "rectangular": "rectangle",
    "oblong": "rectangle",
    "cushion": "pillow",
}
TYPO = 0.85  # how alike two words must be to count as the same word (difflib ratio)
BRAND_TYPO = 0.75  # looser for our own name: "riddhi", "rhidi"


def groups_of(dimension: str, text: str) -> list[str]:
    """The groups `text` (a product title and category) belongs to in one dimension (pure)."""
    t = text.lower()
    if dimension == "shape" and not re.search(r"table ?cloth", t):
        return []
    hits = [name for name, rx in _RULES[dimension] if re.search(rx, t)]
    return hits[:1] if dimension == "category" else hits


@lru_cache(maxsize=4096)
def placed(text: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """Every dimension's groups for `text`, kept for the next call: the same product comes back in
    each of the eight weeks the page reads (pure)."""
    return tuple((key, tuple(groups_of(key, text))) for key, _label, _rules in DIMENSIONS)


def singular(word: str) -> str:
    """'tablecloths' -> 'tablecloth', 'runners' -> 'runner'; short words and '-ss' words are kept
    (pure)."""
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


# SYNONYMS as the words arrive (singular): "xmas" is "xma", "christmas" is "christma"
_SYNONYMS = {singular(k): singular(v) for k, v in SYNONYMS.items()}


def tokens(text: str) -> list[str]:
    """The lower-case words of `text`, singular, without numbers or punctuation (pure)."""
    return [singular(w) for w in re.findall(r"[a-z]+", text.lower())]


def _brand_search(text: str, brand: str) -> bool:
    t = text.lower()
    names = BRAND_NAMES.get(brand, ())
    if any(n in t for n in names if " " in n or len(n) > 3):
        return True
    words = re.findall(r"[a-z]+", t)
    for n in names:
        if " " in n:
            continue
        for w in words:
            if w == n:
                return True
            # a misspelling starts with the same letter and is about as long: "riddhi", "rhidi"
            if len(n) <= 3 or w[0] != n[0] or abs(len(w) - len(n)) > 2:
                continue
            if sorted(w) == sorted(n) or SequenceMatcher(None, w, n).ratio() >= BRAND_TYPO:
                return True
    return False


@lru_cache(maxsize=8192)
def search_words(term: str, brand: str) -> tuple[str, ...] | None:
    """A search's meaningful words, or None when it is a question, a search for our own name or has
    no meaningful word left (pure)."""
    raw = re.findall(r"[a-z]+", term.lower())
    if not raw or any(w in QUESTIONS for w in raw) or _brand_search(term, brand):
        return None
    words = tuple(dict.fromkeys(singular(w) for w in raw if w not in COMMON and len(w) > 2))
    return words or None


def vocabulary(titles: Iterable[str]) -> frozenset[str]:
    """Every word of our product titles, singular (pure)."""
    out: set[str] = set()
    for t in titles:
        out.update(tokens(t))
    return frozenset(out)


def _known(word: str, vocab: frozenset[str]) -> bool:
    word = _SYNONYMS.get(word, word)
    if word in vocab:
        return True
    # "tabelcloth", "tablevloth": a small typo of a word we use; joined words ("tablecloth" for
    # "table cloth") too
    return any(
        abs(len(v) - len(word)) <= 2 and SequenceMatcher(None, word, v).ratio() >= TYPO
        for v in vocab
    )


def in_catalogue(words: Iterable[str], vocab: frozenset[str]) -> bool:
    """Whether every word of a search is a word of our product titles, allowing a small typo (pure).
    "table cloth" counts as "tablecloth"."""
    ws = list(words)
    joined = "".join(ws)
    if joined and joined in vocab:
        return True
    rest = list(ws)
    for i in range(len(ws) - 1):  # two words written apart that our titles write as one
        pair = ws[i] + ws[i + 1]
        if pair in vocab:
            rest = [w for j, w in enumerate(ws) if j not in (i, i + 1)]
            break
    return all(_known(w, vocab) for w in rest)

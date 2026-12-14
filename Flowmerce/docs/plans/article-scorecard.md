# Article scorecard (SEO & Blog)

Asked for by the owner at the managers' meeting on 10 Dec 2026: every published article shows what it is made of and
what it earns. Planned and built on 10 Dec 2026 (uncommitted).

## Decisions (owner, 10 Dec 2026, "Yes, build it" on the recommended answers)
1. The old "Traffic by article" page is renamed **Article scorecard** and moved into the everyday SEO & Blog list, under
   Articles. Its address stays `/analytics?tab=articles`, so links from the Overview keep working.
2. Sales show only while `SEO_BLOG_ORDERS` is on. Refunds don't count. No "$1 on Claude" line.
3. Pictures uploaded in Shopify show **"Not recorded"**. That covers most of the 33 articles imported from Shopify,
   whose pictures Flowmerce never made. There is no guessing and no stored picture field.
4. Lifestyle scenes keep no products, so their products are not counted. Recording them would be a change to the picture
   code and the database, which is a separate approval.

## Where each figure comes from
| Figure | Source |
|---|---|
| GA4 visits, Search Console clicks and position | `analytics.article_rows` (reused, unchanged rules: "—" means no data, not 0) |
| Sales | `blog_orders.by_article`, only while the switch is on |
| Published date | `articles.published_at` |
| Words, headings (h2-h4) | counted from `articles.body_html` |
| Links out (articles, products, other store pages, outside) | `body_html` links; the store's own domain, `www.`, its myshopify address and market prefixes count as internal |
| Links in | the brand's other live articles whose text links here |
| Picture type | AI banner: `image_prompts`, `picture_studio` slot `featured`; AI lifestyle: `article_scenes`, `picture_studio` text slots; catalogue photo: `products.image_url`; otherwise "Not recorded" |
| Products featured | products linked in the text, catalogue photos it shows, and the products stored with the AI pictures it shows |

Nothing new is saved: every figure is worked out on each request from stored rows. Each request reads the brand's live
articles, products and AI picture records once.

## Screen
- **List:** SEO & Blog > Article scorecard (`views/Analytics.jsx`, tab `articles`). Columns: Article, Picture, Products,
  Links out, Links in, Words, GA4 visits, Search clicks, Position, Sales. On a phone: Article, Search clicks, Sales.
  It makes 1 request (`GET /analytics/scorecards`).
- **Drawer:** clicking an article opens its scorecard (`components/articleScorecard.jsx`). It loads only when opened
  (`GET /articles/{id}/scorecard`).
- The top bar's brand and dates drive both. There is no tab strip and no second brand switch.

## Measured on the local app (10 Dec 2026)
- Old traffic list: about 0.02 s.
- Scorecard list (both brands): about 0.08 s.
- Drawer: about 0.05 s.
- Request count when the page opens: 1 of its own, as before.

## Way back
Delete the new files:
- `services/scorecard.py`
- `components/articleScorecard.jsx`
- `lib/scorecard.js`
- `tests/unit/seo/test_scorecard.py`
- `frontend/tests/article-scorecard.test.mjs`

Revert the scorecard lines in these files:
- `api.py`
- `analytics.py` (the `articles` argument)
- `views/Analytics.jsx`
- `routes.mjs` and `routes.test.mjs`
- `globals.css` (`.sc-*`)
- the demo's `content.js`
- `test_http.py`

No stored data changes.

## Not done
- Picture type for pictures uploaded in Shopify.
- Products of lifestyle scenes.
- Counting links to articles that no longer exist.
- Not verified: whether an AI banner still shows as "AI banner" after a Shopify sync. The sync copies back Shopify's
  own picture address, which may not match Flowmerce's record. No published article with a Flowmerce-made AI banner
  existed locally on 10 Dec to check this against.

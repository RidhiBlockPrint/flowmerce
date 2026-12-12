-- =====================================================================================
-- Flowmerce · new database · Competitors (CRO > Competitors, Creative Strategist > Competitor ads)
-- Run in Supabase → SQL Editor: paste the WHOLE file, press Run. Safe to run more than once.
--
-- Owner approved 10 Dec 2026 (Flowmerce/docs/plans/competitors.md). Adds:
--   * flowmerce.competitor: the brands the team follows, one list for both screens. Loaded with the 90 brands of the
--     "Competitor creative playbook V2" (Dec 2026) in its 5 groups; the block print & table linen group is marked
--     "direct", the rest "inspiration". Every brand starts as "competes with both", speed comparison off and no website:
--     the team fills those in on CRO > Competitors > Edit list.
--   * flowmerce.competitor_speed_weekly: Google's Chrome UX Report (CrUX) figures per website, phone and desktop, one
--     row per weekly period (75th percentile LCP, INP, CLS). Our stores and competitors in one table, keyed by website.
--   * flowmerce.competitor_speed_check: the last time each website was asked and what Google answered, so a website
--     Google has no figures for says so on the page, and a restart does not ask Google again.
--   * flowmerce.creative_competitor_ad: the Competitor ads log (manual entry, no scraping): link, screenshot, the
--     playbook's handoff fields and tags from the same word lists as our own ad tags.
--   * A PRIVATE storage bucket `competitor-ads` for the screenshots (only the server reads and writes it).
--   * Widens flowmerce.creative_ad_tag's hook types with the playbook's three directions that had no word yet:
--     price_and_value, table_hosting, mix_and_match. RUN THIS FILE BEFORE the matching code goes live: Claude's tagger
--     may then choose them for our own ads.
-- Nothing is read until CRO_COMPETITORS=on and GOOGLE_SPEED_API_KEY is set; the ads log shows once CREATIVE_COMPETITOR_ADS=on.
-- Changes no existing data. The last statement prints a short report.
-- Written 2026-12-10. Undo: competitors_rollback.sql
-- =====================================================================================

begin;

-- ---------------------------------------------------------------- the competitor list
create table if not exists flowmerce.competitor (
  id             uuid primary key default gen_random_uuid(),
  workspace_id   uuid not null references flowmerce.workspace (id),
  name           text not null check (length(name) between 1 and 100),
  playbook_group text not null check (playbook_group in ('performance_d2c', 'home_textile', 'home_lifestyle',
                                                         'premium_retail', 'block_print')),
  kind           text not null default 'inspiration' check (kind in ('direct', 'inspiration')),
  competes_with  text not null default 'both' check (competes_with in ('ridhi', 'cpc', 'both')),
  website        text check (website is null or website ~ '^https://[a-z0-9.-]+$'),  -- origin only, no path
  specialty      text not null default '' check (length(specialty) <= 200),
  compare_speed  boolean not null default false,
  active         boolean not null default true,                       -- "Stop tracking" = false; never deleted
  updated_by     text not null default '',
  updated_at     timestamptz not null default now(),
  unique (workspace_id, name)
);
comment on table flowmerce.competitor is
  'Flowmerce Competitors: the brands the team follows (CRO speed comparison, Creative competitor ads).';

-- ---------------------------------------------------------------- CrUX speed, per website and week
-- A website's public speed is not one store's data, so these rows carry no store or workspace.
create table if not exists flowmerce.competitor_speed_weekly (
  origin        text not null check (origin ~ '^https://[a-z0-9.-]+$'),
  device        text not null check (device in ('phone', 'desktop')),
  period_start  date not null,
  period_end    date not null,                                       -- CrUX's 28-day window ending this day
  lcp_p75_ms    integer check (lcp_p75_ms >= 0),
  inp_p75_ms    integer check (inp_p75_ms >= 0),
  cls_p75       numeric(6,3) check (cls_p75 >= 0),
  read_at       timestamptz not null default now(),
  primary key (origin, device, period_end),
  check (period_start <= period_end)
);
comment on table flowmerce.competitor_speed_weekly is
  'Flowmerce Competitors: Chrome UX Report 75th-percentile LCP / INP / CLS per website, device and weekly period.';

create table if not exists flowmerce.competitor_speed_check (
  origin      text not null check (origin ~ '^https://[a-z0-9.-]+$'),
  device      text not null check (device in ('phone', 'desktop')),
  checked_at  timestamptz not null default now(),
  status      text not null check (status in ('ok', 'no_data', 'error')),
  message     text not null default '' check (length(message) <= 300),
  primary key (origin, device)
);
comment on table flowmerce.competitor_speed_check is
  'Flowmerce Competitors: when each website was last asked from CrUX and the answer (no_data = too few Chrome visitors).';

-- ---------------------------------------------------------------- the competitor ads log
create table if not exists flowmerce.creative_competitor_ad (
  id               uuid primary key default gen_random_uuid(),
  workspace_id     uuid not null references flowmerce.workspace (id),
  store_id         uuid not null references flowmerce.store (id),  -- the brand of ours it is compared with
  competitor_id    uuid not null references flowmerce.competitor (id),
  ad_link          text not null check (ad_link ~ '^https://' and length(ad_link) <= 1000),
  screenshot_path  text check (screenshot_path is null or screenshot_path ~ '^[a-z0-9-]+/[a-z0-9-]+\.(jpg|png|webp)$'),
  first_seen       date,                                             -- "Started running on" in the Ad Library
  hook_type        text check (hook_type is null or hook_type in ('problem_solution','craft_story','social_proof',
                     'offer_discount','gift_idea','seasonal_moment','question','before_after','product_feature',
                     'aesthetic_mood','price_and_value','table_hosting','mix_and_match','other')),
  hook_text        text not null default '' check (length(hook_text) <= 300),   -- the 3-second hook as said or written
  angle            text not null default '' check (length(angle) <= 300),
  proof            text not null default '' check (length(proof) <= 300),
  offer            text check (offer is null or offer in ('percent_off','money_off','free_shipping','gift_or_bundle',
                     'buy_one_get_one','no_offer','other')),
  cta              text not null default '' check (length(cta) <= 100),
  format           text check (format is null or format in ('static_image','carousel','video','other')),
  category         text check (category is null or category in ('bedding','quilts','table_linen','kitchen_linen',
                     'cushion_covers','curtains','bath','apparel','accessories','other')),
  landing_page     text check (landing_page is null or (landing_page ~ '^https://' and length(landing_page) <= 1000)),
  note             text not null default '' check (length(note) <= 1000),
  added_by         text not null default '',
  added_at         timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  unique (store_id, ad_link)                                         -- the same ad saved twice stays one row
);
create index if not exists creative_competitor_ad_recent
  on flowmerce.creative_competitor_ad (store_id, added_at desc);
comment on table flowmerce.creative_competitor_ad is
  'Flowmerce Creative Strategist: competitor ads the team logged by hand, tagged like our own ads.';

-- ---------------------------------------------------------------- our own ad tags: the playbook's hook directions
alter table flowmerce.creative_ad_tag drop constraint if exists creative_ad_tag_hook_type_check;
alter table flowmerce.creative_ad_tag add constraint creative_ad_tag_hook_type_check
  check (hook_type in ('problem_solution','craft_story','social_proof','offer_discount','gift_idea','seasonal_moment',
                       'question','before_after','product_feature','aesthetic_mood','price_and_value','table_hosting',
                       'mix_and_match','other'));

-- ---------------------------------------------------------------- access: the server only
alter table flowmerce.competitor enable row level security;
alter table flowmerce.competitor_speed_weekly enable row level security;
alter table flowmerce.competitor_speed_check enable row level security;
alter table flowmerce.creative_competitor_ad enable row level security;
revoke all on flowmerce.competitor, flowmerce.competitor_speed_weekly, flowmerce.competitor_speed_check,
  flowmerce.creative_competitor_ad from public, anon, authenticated;
grant select, insert, update, delete on flowmerce.competitor, flowmerce.competitor_speed_weekly,
  flowmerce.competitor_speed_check, flowmerce.creative_competitor_ad to service_role;

-- ---------------------------------------------------------------- screenshots: a private bucket, 2 MB a picture
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('competitor-ads', 'competitor-ads', false, 2097152, array['image/jpeg', 'image/png', 'image/webp'])
on conflict (id) do nothing;

-- ---------------------------------------------------------------- the playbook's 90 brands (Dec 2026)
insert into flowmerce.competitor (workspace_id, name, playbook_group, kind, specialty, updated_by)
select s.workspace_id, b.name, b.grp, case when b.grp = 'block_print' then 'direct' else 'inspiration' end,
       b.specialty, 'competitor playbook V2'
from flowmerce.store s
cross join (values
  -- 01 D2C performance brands
  ('TryRavine', 'performance_d2c', 'Hook variants; benefit demonstrations'),
  ('Uproot Clean', 'performance_d2c', 'Problem → visible proof → solution'),
  ('Plateful Kitchen', 'performance_d2c', 'Story hooks; education; comparisons'),
  ('Chef Preserve', 'performance_d2c', 'High-volume product demonstrations'),
  ('Comfrt', 'performance_d2c', 'Emotional UGC; creator variations'),
  ('Laura Geller Beauty', 'performance_d2c', 'Mature female creators; tutorials'),
  ('Jones Road Beauty', 'performance_d2c', 'Founder-led education; authentic UGC'),
  ('Loop Earplugs', 'performance_d2c', 'One product, multiple use cases'),
  ('The Ridge', 'performance_d2c', 'Product comparisons; iterations'),
  ('AG1', 'performance_d2c', 'Creator authority; long-form scripts'),
  ('Huel', 'performance_d2c', 'Educational product storytelling'),
  ('Dr. Squatch', 'performance_d2c', 'Pattern interrupts; humor'),
  ('True Classic', 'performance_d2c', 'Pain-point hooks; bundles'),
  ('MERIT Beauty', 'performance_d2c', 'Minimal premium design; mature looks'),
  ('BÉIS', 'performance_d2c', 'Relatable product use cases'),
  ('SKIMS', 'performance_d2c', 'Collection drops; aspirational visuals'),
  ('Vuori', 'performance_d2c', 'Premium lifestyle and comfort'),
  ('Gymshark', 'performance_d2c', 'Creator-led community marketing'),
  ('Owala', 'performance_d2c', 'Color launches; product distinction'),
  ('The Farmer''s Dog', 'performance_d2c', 'Emotional customer stories'),
  -- 02 Home textile & bedding
  ('Quince', 'home_textile', 'Premium value; price comparison'),
  ('Cozy Earth', 'home_textile', 'Luxury comfort; sensory benefits'),
  ('Brooklinen', 'home_textile', 'Comfort choices; bundles'),
  ('Boll & Branch', 'home_textile', 'Material quality; craftsmanship'),
  ('Garnet Hill', 'home_textile', 'Classic prints; mature audience'),
  ('Piglet in Bed', 'home_textile', 'Pattern mixing; craft origins'),
  ('Bed Threads', 'home_textile', 'Color palettes; mix-and-match'),
  ('Parachute', 'home_textile', 'Minimal lifestyle; texture'),
  ('The Company Store', 'home_textile', 'Practical comfort; assortment'),
  ('Lola Blankets', 'home_textile', 'Softness; gifting; emotional comfort'),
  ('Annie Selke / Pine Cone Hill', 'home_textile', 'Luxury patterns; designer styling'),
  ('Levtex Home', 'home_textile', 'Reversible quilts; print collections'),
  ('Coyuchi', 'home_textile', 'Natural fibers; craft positioning'),
  ('Buffy', 'home_textile', 'Material innovation; softness'),
  ('Sunday Citizen', 'home_textile', 'Cozy sensory lifestyle'),
  ('Bearaby', 'home_textile', 'Emotional comfort; tactile visuals'),
  ('Lush Décor', 'home_textile', 'Coordinated room collections'),
  ('Matouk', 'home_textile', 'Premium finishing; monograms'),
  ('Sferra', 'home_textile', 'Heritage; fabric details'),
  ('CULTIVER', 'home_textile', 'Quiet luxury; texture'),
  -- 03 Home & lifestyle D2C
  ('Ruggable', 'home_lifestyle', 'Before/after room transformations'),
  ('Caraway', 'home_lifestyle', 'Premium colors; practical benefits'),
  ('HexClad', 'home_lifestyle', 'Authority; product proof'),
  ('Our Place', 'home_lifestyle', 'Beautiful demonstrations; bundles'),
  ('Made In', 'home_lifestyle', 'Expertise; material education'),
  ('Article', 'home_lifestyle', 'Accessible design; room styling'),
  ('Lulu and Georgia', 'home_lifestyle', 'Editorial interiors; design taste'),
  ('Jolie Skin Co.', 'home_lifestyle', 'Lifestyle benefits; creator demos'),
  ('Tumble', 'home_lifestyle', 'Functionality with style'),
  ('Blissy', 'home_lifestyle', 'Benefit-led UGC; gifting'),
  ('Sand Cloud', 'home_lifestyle', 'Lifestyle; fabric demonstrations'),
  ('Thuma', 'home_lifestyle', 'Simplicity; assembly demonstrations'),
  ('Transformer Table', 'home_lifestyle', 'Satisfying visual transformation'),
  ('Castlery', 'home_lifestyle', 'Room reveal; product styling'),
  ('The Citizenry', 'home_lifestyle', 'Maker stories; origin; details'),
  ('Onsen', 'home_lifestyle', 'Material and texture education'),
  -- 04 Premium home retailers
  ('Pottery Barn', 'premium_retail', 'Seasonal stories; whole-room styling'),
  ('Anthropologie', 'premium_retail', 'Artistic lifestyle; distinct prints'),
  ('Serena & Lily', 'premium_retail', 'Coastal interiors; affluent audience'),
  ('West Elm', 'premium_retail', 'Collection carousels; room styling'),
  ('Crate & Barrel', 'premium_retail', 'Tablescapes; hosting collections'),
  ('Williams Sonoma', 'premium_retail', 'Premium entertaining; gifting'),
  ('McGee & Co.', 'premium_retail', 'Curated rooms; designer authority'),
  ('Ballard Designs', 'premium_retail', 'Classic American layered interiors'),
  ('Frontgate', 'premium_retail', 'Outdoor entertaining; seasonal luxury'),
  ('RH', 'premium_retail', 'Editorial scale; restrained typography'),
  ('Arhaus', 'premium_retail', 'Material quality; craftsmanship'),
  ('CB2', 'premium_retail', 'Contemporary styling; graphic layout'),
  ('Ralph Lauren Home', 'premium_retail', 'Heritage; timeless interiors'),
  ('Rifle Paper Co.', 'premium_retail', 'Signature florals; color stories'),
  ('MacKenzie-Childs', 'premium_retail', 'Distinctive patterns; gifting'),
  ('Magnolia', 'premium_retail', 'Warm American farmhouse styling'),
  ('Schoolhouse', 'premium_retail', 'Color and timeless design'),
  ('Perigold', 'premium_retail', 'Premium designer assortment'),
  -- 05 Direct block print & table linen
  ('John Robshaw', 'block_print', 'Luxury block print; artisan stories'),
  ('Pomegranate', 'block_print', 'Hosting; coordinated block prints'),
  ('Marigold Living', 'block_print', 'Indian craft; layered bedding'),
  ('Heather Taylor Home', 'block_print', 'Stripes; checks; collection styling'),
  ('India Amory', 'block_print', 'Luxury entertaining; scallops'),
  ('August Table', 'block_print', 'Printed cotton; table settings'),
  ('Saffron Marigold', 'block_print', 'Hand block printing; curtains'),
  ('Ya Living', 'block_print', 'Ruffles; artisan prints'),
  ('Les Indiennes', 'block_print', 'Heritage motifs; simple styling'),
  ('D''Ascoli', 'block_print', 'Indian craftsmanship; design'),
  ('Furbish Studio', 'block_print', 'Playful color; hosting'),
  ('Maison d''Hermine', 'block_print', 'Seasonal prints; coordinating sets'),
  ('Juliska', 'block_print', 'Premium tablescapes'),
  ('Kim Seybert', 'block_print', 'Luxury placemats; event styling'),
  ('Le Jacquard Français', 'block_print', 'Premium fabric; design detail'),
  ('Amanda Lindroth', 'block_print', 'Tropical hosting aesthetics')
) as b (name, grp, specialty)
where s.code = 'RBP'
on conflict (workspace_id, name) do nothing;

notify pgrst, 'reload schema';

commit;

-- ---------------------------------------------------------------- report: what is there now
select 'competitor brands' as "what", count(*)::text as "count" from flowmerce.competitor
union all
select 'speed rows', count(*)::text from flowmerce.competitor_speed_weekly
union all
select 'competitor ads', count(*)::text from flowmerce.creative_competitor_ad
union all
select 'screenshot bucket (private)', count(*)::text from storage.buckets where id = 'competitor-ads' and not public
union all
-- should say 1: a second hook-type check under another name would still refuse the three new hook types
select 'hook-type checks on creative_ad_tag', count(*)::text
from pg_constraint
where conrelid = 'flowmerce.creative_ad_tag'::regclass and contype = 'c'
  and pg_get_constraintdef(oid) like '%hook_type%';

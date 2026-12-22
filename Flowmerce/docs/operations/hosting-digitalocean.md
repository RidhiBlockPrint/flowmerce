# Hosting the live app on DigitalOcean (paid)

Written 1 Dec 2026. Not set up yet. This replaces the free Render copy (`hosting-render.md`), and goes with the move
to the paid Supabase project (`PAID_DATABASE_PLAN.md`, `SWITCH_DAY.md` in the test folder).

**What runs where:**
- The app runs on **DigitalOcean App Platform**: one container built from `Flowmerce/Dockerfile`, the same image
  Render runs today.
- The data is in the **paid Supabase project** ("ERP", `xkpktnsdmpkwaingvdbd`, Mumbai), schema `flowmerce`.
- The SEO & Blog database is backed up to that project's Storage.

**Why App Platform and not a Droplet:** App Platform builds from GitHub on every push, gives HTTPS, restarts the app
if it fails, and needs no server upkeep. A Droplet (a plain server) is cheaper but needs someone to look after the
operating system, HTTPS and deploys.

**Cost:** one container, 1 shared vCPU and 2 GB memory (`apps-s-1vcpu-2gb`): **$25 a month**, with 200 GiB of
outbound data included. The 1 GB size ($12) is likely too small: the free 512 MB ran out of memory twice.

**What stays the same as on Render:**
- Sign-in on every page.
- The Python API is reachable only inside the container.
- Keys never go into GitHub.
- The SEO database is restored from the bucket on every start and copied back within seconds (Litestream).
- App Platform has no permanent disk, just like Render's free plan: every deploy starts with an empty disk.

The app's settings are recorded in `.do/app.yaml` at the repository root (without keys).

## Before you start

- The DigitalOcean account, with the right to create apps.
- The GitHub login that owns `RidhiBlockPrint/flowmerce`. App Platform needs the Owner or Maintainer role on the
  repository. A DigitalOcean user can link only one GitHub account, so link the one that owns the repository.
- The Supabase dashboard for the paid project.
- This PC: `D:\Flowmerce Main\Flowmerce\.env` and `secrets\google-key.json` (the keys come from there).

**Keys never go into chat**, and never into a file in the repository. They go straight into DigitalOcean's settings.

## Step 1: Supabase, the SEO backup bucket (paid project)

1. Supabase dashboard → project **ERP** → **Storage** → **New bucket**. Name `flowmerce-data`, **Public bucket OFF**.
2. Storage → **S3 Configuration**. Check that it shows:
   - endpoint `https://xkpktnsdmpkwaingvdbd.storage.supabase.co/storage/v1/s3`;
   - region `ap-south-1`.
3. Same page → **S3 Access Keys** → **New access key**. Keep the access key ID and the secret for step 3. The secret
   is shown only once.
4. **A rehearsal copy of the SEO database.** The real SEO & Blog database is the one the app on this PC uses
   (`run_seo.bat`, owner's answer 1 Dec 2026). Render's copy is not used, and nothing is taken from it.
   - This step uploads a snapshot of this PC's copy as the seed the hosted app loads on its first start. It is safe
     while the local app runs: the file is only read.
   - The rehearsal runs with no jobs and no publishing, so the copy cannot change anything in Shopify.
   - Switch day sends a fresh snapshot.

   From the test folder's `Flowmerce` folder (its `.env` points at the paid project):

   ```powershell
   .venv\Scripts\python.exe scripts\upload_seo_seed.py --bucket flowmerce-data --db "D:\Flowmerce Main\Flowmerce\data\blog-ops.sqlite"
   ```

   It first prints where the copy goes. The address must be `xkpktnsdmpkwaingvdbd`.

## Step 2: create the app

DigitalOcean control panel → **Create** → **App Platform**:

1. **Source:** GitHub. Authorise with the GitHub login that owns the repository.
   - Repository `RidhiBlockPrint/flowmerce`, branch `main`.
   - **Source directory `Flowmerce`**.
   - **Autodeploy on**. Every push to `main` then redeploys, as Render does today.
2. App Platform finds the Dockerfile. Edit the component:
   - type **Web Service**;
   - **HTTP port 10000**;
   - size **1 vCPU, 2 GB** (`apps-s-1vcpu-2gb`);
   - **containers: 1**. Never more than one: two containers would run the scheduler twice and fight over the SEO
     backup.
3. **Environment variables:** step 3. Enter them here, before the first start: without a sign-in password the app
   refuses to start.
4. **Region: Bangalore (BLR)**, next to the database in Mumbai. **App name:** `flowmerce`.
5. **Create.** The first build takes about 10 minutes.

## Step 3: settings (environment variables)

Claude builds a ready-to-paste list from Main's `.env` with the changes below. The list goes into a file on this PC
only, and no value is shown in chat. Then:
1. Paste it into the component's **Environment Variables** (Bulk Editor).
2. Tick **Encrypt** on every row whose name contains `KEY`, `TOKEN`, `SECRET` or `PASSWORD`, and on
   `GOOGLE_SERVICE_ACCOUNT_JSON`.
3. Save, then delete the file.

| Setting | On DigitalOcean | Why |
|---|---|---|
| `HOST`, `PORT` | **Leave out** | DigitalOcean sets `PORT` (10000) itself. The local `PORT=8787` would make the app listen on the wrong port and fail its health check |
| `GOOGLE_SERVICE_ACCOUNT_FILE` | Leave out | Replaced by `GOOGLE_SERVICE_ACCOUNT_JSON` |
| `ADMIN_PASSWORD`, `FLOWMERCE_TEST_EMAIL`, `FLOWMERCE_TEST_PASSWORD` | Leave out | Local and test only |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | The contents of `secrets\google-key.json` on one line | App Platform has no secret files. `run_hosted.py` writes it back to a file inside the container |
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | The paid project's (the same as the test folder's `.env`) | The paid database |
| `SHIPPING_SCHEMA` | `flowmerce` | The paid database's schema |
| `SHIPPING_REFRESH_MINUTES` | `0` | Flowmerce's old Shopify poll stays off: the shared sync fills orders there |
| `APP_ENV`, `FLOWMERCE_ENV` | `production` | |
| `FLOWMERCE_LOGIN_USER` | `admin` | The sign-in name |
| `FLOWMERCE_LOGIN_PASSWORD` | A new random password, 24+ characters | The sign-in password. Not the Render one |
| `CLIENT_IP_HEADER` | `do-connecting-ip` | DigitalOcean puts the visitor's real address in this header. Without it, one person's 5 wrong passwords could lock everyone out for 15 minutes |
| `FLOWMERCE_SUPABASE_URL`, `FLOWMERCE_SUPABASE_SECRET_KEY` | Set on the Droplet since 12 Dec 2026 | Per-person sign-in against Flowmerce's own table `flowmerce.auth` (`docs/decisions/0014-flowmerce-own-sign-in.md`; in use since 12 Dec 2026). The secret key goes in the Droplet's `.env` only, never in code or chat. Without both, only the owner key and the server's local accounts sign in, and the owner key (`FLOWMERCE_LOGIN_PASSWORD`) works again as a full admin even though the owner has a password: keep both lines exactly as they are |
| `FLOWMERCE_SIGN_IN`, `FLOWMERCE_SUPABASE_KEY` | Still in the Droplet's `.env`, no longer read | Chose between the own sign-in and the Supabase Auth sign-in until 14 Dec 2026, when the Supabase one was removed. Harmless; the owner may delete both lines. There is no quick switch back any more: going back means reverting that change and deploying again |
| `LITESTREAM_BUCKET` | `flowmerce-data` | SEO backup (step 1) |
| `LITESTREAM_ENDPOINT` | `https://xkpktnsdmpkwaingvdbd.storage.supabase.co/storage/v1/s3` | |
| `LITESTREAM_REGION` | `ap-south-1` | |
| `LITESTREAM_ACCESS_KEY_ID`, `LITESTREAM_SECRET_ACCESS_KEY` | The key from step 1.3 | |
| `LITESTREAM_PATH` | `rehearsal/blog-ops` | Rehearsal only (the 2 Dec rehearsal app actually used `flowmerce/seo-live`). Switch day sets `flowmerce/seo-main`, a folder nothing has written to. The app restores any backup it finds before it looks at the seed, so never reuse a used folder: `flowmerce/blog-ops` holds Render's (unused) SEO copy since 1 Dec, `flowmerce/seo-live` the rehearsal's |
| `SCHEDULER` | `false` | Rehearsal: no jobs. The SEO job writes drafts into the live Shopify stores |
| `ALLOW_LIVE_PUBLISH` | `false` | Rehearsal: nothing is published |
| `SEO_AUTO_PUBLISH` | `false` | When `true` (with `ALLOW_LIVE_PUBLISH=true` and `SCHEDULER=true`), checked calendar blogs go to Shopify with no person authorizing them (owner, 9 Dec 2026). Switch on here only after it has run locally |
| `SEO_FRESH_PICTURES` | `false` | When `true`, a store photo another blog already shows is replaced by a new AI picture of the same product, at most 3 a blog (about $0.13 each, within the AI picture limits). Off until the owner has approved real samples |
| `FEDEX_CHECK_MINUTES` | `0` | Rehearsal |
| `CRO_COMPETITORS`, `CREATIVE_COMPETITOR_ADS` | `false` | Competitors pages (owner, 10 Dec 2026; `docs/plans/competitors.md`). `new-database-sql/competitors.sql` was run in Supabase on 10 Dec 2026; switch each on locally first, then here. `CREATIVE_COMPETITOR_ADS` does nothing until the Creative work is in |
| `GOOGLE_SPEED_API_KEY` | The free Google Cloud key, restricted to PageSpeed Insights and the Chrome UX Report API (Encrypt) | CRO Site health's lab tests and visitor report, and the weekly speed read for CRO > Competitors; without it nothing is read and the pages say so |
| Everything else in Main's `.env` (Shopify, Meta, Google Ads, Anthropic, Dropbox, Gemini, …) | As it is | |

**Encrypt** hides a value from logs. Anyone on the DigitalOcean team who can open the app's console or change its
settings can still see it, so keep that team small.

## Step 4: health check and alerts

1. Component **web** → Settings → **Health Checks**:
   - HTTP, path `/healthz`;
   - initial delay 60 s, timeout 5 s, failure threshold 12.

   A start restores the SEO database and waits for the API, so the first answer can take a minute.
2. App → Settings → **Alerts**, sent to your email:
   - deployment failed;
   - more than 3 restarts in an hour;
   - memory above 90% for 10 minutes.

## Step 5: check the rehearsal

1. Open the app's link (`https://flowmerce-….ondigitalocean.app`) and sign in.
2. **Runtime Logs** should show these `[flowmerce-hosted]` lines:
   - "loaded the seed copy of the SEO database";
   - "continuous backup of the SEO database is running";
   - "frontend is up".
3. **The page checks.** You sign in in Claude's browser pane, then Claude checks every page there on the paid
   database: Shipping, CRO, Ads and Creative, for both brands.
4. **Insights → Memory** after a day of use. If it stays well under 1 GB, the Dockerfile's memory-saving settings
   can be relaxed (`CRO_WARM_VIEWS=true`, `CRO_READ_WORKERS=8`).

## Switch day

These steps replace steps 3 and 6 of `SWITCH_DAY.md`. Its go/no-go list still applies, as do the jobs and webhooks in
`PAID_DATABASE_PLAN.md`.

| # | Who | Step |
|---|---|---|
| 1 | You | Tell the team to stop typing into Flowmerce for about 15 minutes |
| 2 | You | **Render → Settings → Suspend** (do not delete it). Close the local `run_seo.bat` app, so nobody edits SEO & Blog on this PC from here on |
| 3 | Claude | Send this PC's SEO database to the paid bucket as `seed/blog-ops.sqlite` (the command in step 1.4). This is the last copy from this PC: from now on SEO & Blog work happens on the hosted app only |
| 4 | Claude | `copy_team_data.py`: rehearsal, then `--write` |
| 5 | You | DigitalOcean settings: `LITESTREAM_PATH=flowmerce/seo-main` (an empty folder, so the app loads the fresh seed; `flowmerce/blog-ops` holds Render's copy and `flowmerce/seo-live` the rehearsal's), `SCHEDULER=true`, `ALLOW_LIVE_PUBLISH` as it is today, and the job settings from `PAID_DATABASE_PLAN.md`. Save; the app redeploys |
| 6 | Both | The checks in `SWITCH_DAY.md`. The logs must show the seed being loaded |
| 7 | You | Give the team the new link |

**Going back in the first days:**
1. DigitalOcean: `SCHEDULER=false`.
2. Render: **Resume**. It still has the old settings and runs the code that works on both databases.
3. Team entries made on DigitalOcean in the meantime have to be carried back by hand.
4. SEO & Blog goes back to the app on this PC (`run_seo.bat`, with `SCHEDULER=true` again). SEO edits made on
   DigitalOcean in the meantime are not on this PC.

## After the switch

- **Render:** keep it suspended for 1–2 weeks, then delete the service. Its settings hold a copy of every key.
- **Your own address:** app → Settings → **Domains**, add for example `flowmerce.<your domain>`, then add the CNAME it
  shows at your domain's DNS. The link then stays the same if the host ever changes again.
- **The old free project:** back it up, keep the backup 30 days, then retire it (`PAID_DATABASE_PLAN.md`, phase 5).
  Its `flowmerce-data` bucket holds only Render's SEO copy, which is not used, so nothing needs copying from it.

## Operating notes

- **One container, one scheduler.** Keep `containers: 1`. Only one copy anywhere may have `SCHEDULER=true`:
  DigitalOcean, Render or the local `run_seo.bat` app. Until switch day that is the local app. From switch day on
  it is DigitalOcean, and the local app is only for checking code (jobs off).
- **One SEO & Blog database.** After the switch, the hosted copy is the real one. Changes made in the local app
  never reach it, and the other way round.
- **A deploy overlaps for about a minute.** App Platform starts the new container before stopping the old one. Avoid
  pushing to `main` while someone is editing in SEO & Blog: edits made in that minute can be lost.
- **Webhooks:** `PAID_DATABASE_PLAN.md` recommends Supabase Edge Functions, which needs nothing here. If webhooks are
  to land on this app instead, the sign-in gate needs a signed exception for their path, like the one
  `/api/hooks/workflow` has.
- **Change the password:** edit `FLOWMERCE_LOGIN_PASSWORD` and save. The app redeploys and everyone is signed out.
- **Logs:** app → **Runtime Logs** (lines start with `[flowmerce-hosted]`). Build problems: **Activity** → the deploy.
- **The settings record:** `.do/app.yaml`. Never paste it over the app spec in the dashboard: the keys entered there
  would be wiped. Change single lines instead.

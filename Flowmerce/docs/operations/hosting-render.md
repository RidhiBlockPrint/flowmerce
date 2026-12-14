# Hosting the live app on Render (free plan)

Status (2026-11-18): set up and tested in CI (job `Hosted container`). Not live until the owner completes the steps below.

This runs the **real** Flowmerce (live Shopify, Supabase and Google data) on the internet, so it is protected:

- **Sign-in on every page and API call, one account per person.** A Flowmerce sign-in page (`/login`) over HTTPS. Each person signs in with their own email and password and gets the role an administrator gave them (ADR 0011). A signed, HttpOnly session cookie lasts 12 hours, or 30 days with *Keep me signed in*. Repeated wrong passwords pause sign-in for that person for 15 minutes. *Change password* and *Sign out* are in the account menu at the bottom of the sidebar. Gate: `frontend/src/middleware.js` and `frontend/src/lib/session.mjs`; accounts and sessions: `src/flowmerce/modules/seo/auth.py`; page: `frontend/src/app/login/page.jsx`. Without `FLOWMERCE_LOGIN_PASSWORD` set, the container refuses to start.
- **The owner key.** `admin` with the `FLOWMERCE_LOGIN_PASSWORD` value from Render signs in as the first administrator. Use it the first time, and as the way back in if you lose your own password. Keep it to yourself.
- **The Python API is not reachable from outside.** It listens only inside the container (`127.0.0.1:18787`); the Next.js frontend on Render's public port is the one way in.
- **Keys stay out of GitHub.** You enter them in Render's dashboard. The image build ignores `.env`, `secrets/` and `data/` (`.dockerignore`).
- **The SEO database survives restarts.** Render's free disk is wiped on every restart and deploy, so `scripts/run_hosted.py` restores `data/blog-ops.sqlite` from a private Supabase Storage bucket on start and Litestream copies every change back within seconds.

Files: `Dockerfile`, `.dockerignore`, `deploy/litestream.yml`, `scripts/run_hosted.py`, `scripts/upload_seo_seed.py`, `scripts/hosted_probe.py`, and `render.yaml` at the repository root.

## Free-plan limits

- The app **sleeps after about 15 minutes without visits**; the next visit waits about a minute while it wakes.
- Background jobs (scheduler, shipping refresh) only run while it is awake.
- 512 MB memory, shared CPU. Enough for one person; heavy imports may be slow. Separate accounts do not change this: two or three people at once is a realistic limit on this plan.
- Ads (2026-11-24; Google 2026-11-27): the Meta keys (`RIDHI_/CPC_META_AD_ACCOUNT_ID`, `RIDHI_/CPC_META_ACCESS_TOKEN`) and the Google keys (`GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`, `GOOGLE_ADS_REFRESH_TOKEN`, `RIDHI_/CPC_GOOGLE_ADS_CUSTOMER_ID`, optional `GOOGLE_ADS_DEVELOPER_TOKEN` / `GOOGLE_ADS_LOGIN_CUSTOMER_ID`) come over with "Add from .env"; add them by hand if the Environment tab was filled earlier. Ads keeps little in memory (totals are added up in Supabase, and a sync holds 7 days of rows at a time). It keeps at most 24 page answers for 5 minutes (a few MB, about 30 MB at most; `ads/data.py ANSWER_MAX`), cleared by every change and every Meta read. If both the hosted copy and this computer run the job, the database lock lets only one read an account at a time.
- To fit in 512 MB the image sets `CRO_WARM_VIEWS=false`, `CRO_CACHE_MAX=500`, `MALLOC_ARENA_MAX=2` and `CRO_READ_WORKERS=3` (each CRO report runs 3 Shopify queries at a time instead of 8; the deep recommendations and the landing page deep dive read many reports), so CRO tabs read Shopify when opened instead of being pre-read and a little more slowly. If Render's Events show "Ran out of memory" again, lower `CRO_CACHE_MAX` or `CRO_READ_WORKERS`, or move to a plan with more memory.

## One-time setup

### 1. Supabase: a private bucket and S3 keys (in your existing project)

1. Supabase dashboard → **Storage** → **New bucket**, name `flowmerce-data`, leave **Public bucket OFF**.
2. Storage → **S3 Configuration** (Settings): note the **Endpoint** (`https://<project-ref>.storage.supabase.co/storage/v1/s3`) and **Region**.
3. Same page → **S3 Access Keys** → **New access key**. Copy the access key ID and secret (the secret is shown once).

### 2. Copy this computer's SEO data up (once)

From the `Flowmerce` folder (PowerShell). Safe while Flowmerce is running; it uses the Supabase keys already in `.env`:

```powershell
.venv\Scripts\python.exe scripts\upload_seo_seed.py --bucket flowmerce-data
```

The hosted app loads this copy on its **first** start only. After that the hosted copy is the one that counts: changes made on this computer are not sent up, and vice versa. Use one copy for SEO work, not both.

### 3. Render: create the service from the blueprint

1. Sign up at render.com (sign in with GitHub) and allow it to see the `RidhiBlockPrint/flowmerce` repository.
2. **New → Blueprint**, pick the repository. Render reads `render.yaml` and asks for:
   - `LITESTREAM_BUCKET` = `flowmerce-data`
   - `LITESTREAM_ENDPOINT` = the endpoint from step 1.2
   - `LITESTREAM_REGION` = the region from step 1.2
   - `LITESTREAM_ACCESS_KEY_ID`, `LITESTREAM_SECRET_ACCESS_KEY` = the key from step 1.3
3. Apply. Then open the **flowmerce** service → **Environment** → **Add from .env**, and paste the contents of your local `Flowmerce/.env`. Before saving, remove the lines `FLOWMERCE_LOGIN_PASSWORD`, `APP_ENV`, `ADMIN_PASSWORD` and `GOOGLE_SERVICE_ACCOUNT_FILE` if present.
4. Google key: **Environment → Secret Files → Add**, filename `google-key.json`, paste the contents of `Flowmerce/secrets/google-key.json`.
5. **Manual Deploy → Deploy latest commit** (the first build takes several minutes).
6. Your link is shown at the top of the service page (yours: `https://flowmerce-vzuz.onrender.com`). Sign in on the Flowmerce sign-in page with `admin` and the `FLOWMERCE_LOGIN_PASSWORD` value from the Environment tab (click the eye icon). This is the owner key.

## Sign-in through Supabase (the ERP project)

Set these two in Render → Environment and people sign in with their Supabase account instead (ADR 0012):

- `FLOWMERCE_SUPABASE_URL` = the project address
- `FLOWMERCE_SUPABASE_KEY` = the `flowmerce` publishable key (`sb_publishable_…`). Never the service role key.
  (Render is retired; since 14 Dec 2026 this setting is no longer read: see ADR 0014.)

Then:

- People, roles, stores and sections are set in Supabase (`flowmerce.member`). **Settings → Team** only shows the list.
- Switching someone off in Supabase signs them out of Flowmerce within a minute.
- `admin` with the Render password no longer signs anyone in. Keep `FLOWMERCE_LOGIN_PASSWORD` set all the same: it protects the session cookies and the stored tokens, and changing it signs everyone out once.
- "Your team" below does not apply.
- Not yet covered: Shipping, CRO and SEO & Blog still read their earlier data, so the new database's per-person rules (only their stores, costs hidden) do not apply to those screens yet.

## Your team

(Only without the two Supabase settings above.)

1. Sign in with the owner key (step 6 above). Open **Settings → Team** and check the list: deactivate any record you do not recognise (an old record with a password would be able to sign in).
2. Give yourself a normal account: account menu (bottom left) → **Change password** (leave "Current password" empty the first time), then **Settings → Team → Edit** on the "Administrator" row to put in your own name and email. From then on you sign in with your email.
3. **Settings → Team → Add person** for each team member: name, email and role. Flowmerce shows a generated password once; copy it and pass it on yourself (no email is sent). They can change it after signing in.
4. Once everyone has an account, change `FLOWMERCE_LOGIN_PASSWORD` in Render if anyone else ever had it. That signs everyone out once; they sign in again with their own accounts.

Roles: **Admin** can do everything, including Team and settings. **SEO Manager** writes articles, runs automation and requests publishing. **Reviewer** reviews articles and approves publishing. Everyone can open every section, including Shipping and CRO.

To remove someone: **Deactivate** on their row. They are signed out at once and their history stays. **Reset password** gives you a new generated password for them and signs them out everywhere.

## Deploys (CD)

Every push to `main` that touches `Flowmerce/` (except docs and tests) redeploys automatically. CI separately builds the same image and checks the sign-in gate and API (`Hosted container` job). On shutdown Litestream writes its final changes before the container stops.

## Operating notes

- **Change the owner key:** edit `FLOWMERCE_LOGIN_PASSWORD` in Render (16+ characters) and save; Render restarts the app and everyone is signed out once. Team members' own passwords are not affected.
- **Lost your own password:** sign in with the owner key and reset it on Settings → Team.
- **Team records need the backup:** accounts live in the SEO database, so without `LITESTREAM_BUCKET` they are lost on every restart.
- **Checking a live workspace:** `python scripts/hosted_probe.py <address> <owner key> --gate-only` checks the sign-in gate without adding the probe's test person.
- **Two schedulers:** if the hosted copy and this computer both run with `SCHEDULER=true`, both run scheduled SEO work against their own databases. Set `SCHEDULER=false` on whichever copy you are not using. Shipping refreshes write to the same Supabase tables from both; that is safe but redundant.
- **Live publishing** still needs `ALLOW_LIVE_PUBLISH` and the typed `PUBLISH` confirmation, exactly as locally.
- **Logs:** Render service → Logs. Lines start with `[flowmerce-hosted]`. A warning that `LITESTREAM_BUCKET is not set` means data will not survive a restart.
- **Restore an older state:** Litestream keeps history in the bucket under `flowmerce/blog-ops`; see the Litestream docs for `litestream restore -timestamp`.
- **Turn it off:** Render service → Settings → Suspend (or delete the service). Data stays in the bucket.

"""Sync module: the background jobs that fill the shared database (schema `flowmerce`) from Shopify
and Amazon, moved here from the Flowmerce-Sync Firebase backend before it closes
(docs/plans/sync-backend-move.md, owner 14 Dec 2026).

* Each job is a stream in `flowmerce.sync_job` and runs only on the new database, when its name
  is listed in NEW_DB_FLOWMERCE_FILLS (set on the Droplet only; empty on this computer).
* Every write goes through the database's own functions (`job_start`, `ingest_shopify_orders`,
  `job_finish`), which hold the table logic and a lock, so a second copy of a job (Firebase, while
  both still run) is refused instead of saving twice.
* Reads only from Shopify and Amazon. No customer names, emails, phones, street addresses or note
  text are passed on.

Built so far: Shopify orders (`orders.py`), Shopify catalog with stock and refunds with returns
(`catalog.py`), Amazon MCF orders and FBA stock (`amazon.py`, with `amazon_sp.py` for the Amazon
login and calls), Shopify's own reports into the sq_* tables (`analytics.py`, questions and
row shapes in `analytics_map.py`). Shared: `job_runs.py` (run log, lock, background thread) and
`shopify_store.py` (sync-app login, waits and retries). Not moved: the instant updates
(webhooks), owner to decide.
"""

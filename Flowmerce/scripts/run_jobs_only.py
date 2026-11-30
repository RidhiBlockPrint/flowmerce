"""Run Flowmerce's database jobs on their own: no web pages, and NOT the SEO & Blog jobs.

Made for the trial run of the new database (27 Nov 2026): the jobs that read and write the database run in this
process, next to a quiet web app (SCHEDULER=false) that only shows the pages.

    Shipping   FedEx check (FEDEX_CHECK_MINUTES) and the daily Amazon MCF sheet copy (AMAZON_MCF_SYNC);
               the board reload is the web app's own business, so SHIPPING_REFRESH_MINUTES may be 0 here
    CRO        order snapshot and alarms every CRO_SYNC_MINUTES (set CRO_WARM_VIEWS=false: warming page caches in
               this process would only spend Shopify report calls)
    Ads        Meta and Google every ADS_SYNC_MINUTES

Deliberately NOT started: the SEO & Blog scheduler (blog planning, Claude drafting, hidden Shopify drafts, search
reports) and the AI job runner. A copy of the app must never repeat the live app's blog work on the live stores.

The jobs only start when SCHEDULER=true is set for this process (the launch entry sets it). A small status page,
http://127.0.0.1:<port>/ (default 8790, only this computer), shows what started and each job's last round.
Stop the process to end the trial.

    .venv\\Scripts\\python.exe scripts\\run_jobs_only.py [port]
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.ads import scheduler as ads_jobs  # noqa: E402
from flowmerce.modules.cro import scheduler as cro_jobs  # noqa: E402
from flowmerce.modules.seo.config import config  # noqa: E402 - loads .env (real environment variables win)
from flowmerce.modules.shipping import mcf_sync  # noqa: E402
from flowmerce.modules.shipping import scheduler as shipping_jobs  # noqa: E402
from flowmerce.modules.shipping.config import shipping_config  # noqa: E402

STARTED_AT = datetime.now(UTC).isoformat(timespec="seconds")
started: dict[str, bool] = {}


def status() -> dict[str, Any]:
    """What this process runs and the last round of each job (no keys, no customer data)."""
    return {
        "process": "Flowmerce database jobs only (no SEO & Blog jobs)",
        "since": STARTED_AT,
        "database_schema": shipping_config().schema,
        "started": started,
        "cro_last_round": cro_jobs.last_run,
        "ads_last_round": ads_jobs.last_run,
    }


class Status(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - the http.server name
        body = json.dumps(status(), indent=2, default=str).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: Any) -> None:  # quiet: the jobs' own log lines are what matter
        return


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8790
    if not config.scheduler:
        print("SCHEDULER is not true for this process, so no job would start. Nothing was started.")
        return 1
    # FedEx check (and the board reload when SHIPPING_REFRESH_MINUTES > 0) / Amazon sheet copy / CRO / Ads
    started["shipping_board_reload"] = shipping_jobs.start_refresher()
    started["amazon_mcf_sheet_copy"] = mcf_sync.start()
    started["cro"] = cro_jobs.start()
    started["ads"] = ads_jobs.start()
    print(f"Database jobs started: {started} (schema {shipping_config().schema}). "
          f"FedEx check: see the 'flowmerce.shipping' log lines. Status: http://127.0.0.1:{port}/", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Status).serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

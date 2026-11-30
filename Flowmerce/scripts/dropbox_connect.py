"""Connect Flowmerce to Dropbox, once: get the refresh token for the Dropbox app.

Before running this, create the app (about 5 minutes, free):
  1. dropbox.com/developers/apps -> Create app -> Scoped access -> Full Dropbox -> name it (for example Flowmerce).
  2. Permissions tab: tick files.content.write, files.content.read, files.metadata.read and account_info.read, then Submit.
  3. Settings tab: copy the App key and App secret into the server's .env file as DROPBOX_APP_KEY and DROPBOX_APP_SECRET.

Then run, from the Flowmerce folder:

    .venv\\Scripts\\python.exe scripts\\dropbox_connect.py

It prints a Dropbox address. Open it, sign in with the Dropbox account that owns the folders, click Allow, and paste the code
Dropbox shows back here. It prints DROPBOX_REFRESH_TOKEN=...: put that line in .env (and in the hosted app's environment
settings), then restart Flowmerce. The token is printed in this window only; nothing is saved by this script.
Run it again whenever the app's permissions change: a new token carries the new permissions."""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlencode

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.seo.config import config  # noqa: E402 - loads .env

SCOPES = "files.content.write files.content.read files.metadata.read account_info.read"


def main() -> int:
    key, secret = config.dropbox_app_key, config.dropbox_app_secret
    if not key or not secret:
        print("Set DROPBOX_APP_KEY and DROPBOX_APP_SECRET in .env first (see the top of this file).")
        return 1
    url = "https://www.dropbox.com/oauth2/authorize?" + urlencode(
        {"client_id": key, "response_type": "code", "token_access_type": "offline", "scope": SCOPES})
    print("1. Open this address and sign in to the Dropbox account that owns the folders, then click Allow:\n\n   " + url + "\n")
    code = input("2. Paste the code Dropbox shows here: ").strip()
    if not code:
        print("No code entered.")
        return 1
    r = httpx.post("https://api.dropboxapi.com/oauth2/token", data={"code": code, "grant_type": "authorization_code"},
                   auth=(key, secret), timeout=60)
    if r.status_code != 200:
        print(f"Dropbox refused the code ({r.status_code}): {r.text[:300]}")
        return 1
    d = r.json()
    if not d.get("refresh_token"):
        print("Dropbox gave no refresh token. Check the address above contains token_access_type=offline and try again.")
        return 1
    print("\nGranted:", d.get("scope", ""))
    print("\nPut this line in .env (and in the hosted app's environment settings), then restart Flowmerce:\n")
    print("DROPBOX_REFRESH_TOKEN=" + d["refresh_token"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Turn a short-lived User token into a long-lived Page token, once.

    python get_page_token.py --app-id ID --app-secret SECRET --user-token SHORT_TOKEN

Prints each Page you manage with its id and a Page token. A Page token made
from a long-lived User token does not expire on a timer (it stops working if
you change your password, remove the app, or lose your role on the Page).
Paste the id and token into .env (FB_PAGE_ID, FB_PAGE_TOKEN). Keep them private.
"""
import argparse

import requests

V = "v26.0"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-id", required=True)
    ap.add_argument("--app-secret", required=True)
    ap.add_argument("--user-token", required=True)
    a = ap.parse_args()
    r = requests.get(f"https://graph.facebook.com/{V}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": a.app_id,
        "client_secret": a.app_secret, "fb_exchange_token": a.user_token}, timeout=30).json()
    if "access_token" not in r:
        raise SystemExit(f"Exchange failed: {r}")
    long_user = r["access_token"]
    pages = requests.get(f"https://graph.facebook.com/{V}/me/accounts",
                         params={"access_token": long_user}, timeout=30).json()
    for p in pages.get("data", []):
        print(f"\nPage: {p['name']}\nFB_PAGE_ID={p['id']}\nFB_PAGE_TOKEN={p['access_token']}")
    if not pages.get("data"):
        print(f"No Pages found: {pages}")


if __name__ == "__main__":
    main()

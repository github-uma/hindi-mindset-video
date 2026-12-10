"""Publish an MP4 to a Facebook Page with the official Graph API.

Needs FB_PAGE_ID and FB_PAGE_TOKEN (a Page access token with
pages_manage_posts, pages_read_engagement and pages_show_list).

    python post_facebook.py output/habit-66-days.mp4 --description-file output/habit-66-days.txt
    python post_facebook.py video.mp4 --unpublished      # upload hidden, for a safe first test
"""
import argparse
import os
import sys
from pathlib import Path

import requests

from make_video import load_env

TIMEOUT = 600


def api_version():
    return os.environ.get("FB_API_VERSION", "v26.0")


def check(resp):
    try:
        data = resp.json()
    except ValueError:
        resp.raise_for_status()
        raise
    if resp.status_code >= 400 or "error" in data:
        err = data.get("error", {})
        raise RuntimeError(f"Facebook API error {resp.status_code}: {err.get('message', data)}")
    return data


def post_simple(page_id, token, video, title, description, published=True):
    """Single-request upload (fine for short daily clips, well under 1 GB)."""
    url = f"https://graph-video.facebook.com/{api_version()}/{page_id}/videos"
    with open(video, "rb") as f:
        resp = requests.post(url, data={
            "access_token": token,
            "title": title,
            "description": description,
            "published": "true" if published else "false",
        }, files={"source": (Path(video).name, f, "video/mp4")}, timeout=TIMEOUT)
    return check(resp)


def post_resumable(page_id, page_token, app_id, user_token, video, title, description, published=True):
    """Meta's documented resumable flow: upload session -> file handle -> publish."""
    v = api_version()
    size = os.path.getsize(video)
    sess = check(requests.post(f"https://graph.facebook.com/{v}/{app_id}/uploads", params={
        "file_name": Path(video).name, "file_length": size, "file_type": "video/mp4",
        "access_token": user_token}, timeout=60))
    session_id = sess["id"]  # "upload:..."
    with open(video, "rb") as f:
        up = check(requests.post(f"https://graph.facebook.com/{v}/{session_id}", headers={
            "Authorization": f"OAuth {user_token}", "file_offset": "0"}, data=f, timeout=TIMEOUT))
    return check(requests.post(f"https://graph-video.facebook.com/{v}/{page_id}/videos", data={
        "access_token": page_token, "title": title, "description": description,
        "fbuploader_video_file_chunk": up["h"],
        "published": "true" if published else "false"}, timeout=TIMEOUT))


def publish(video, title, description, published=True):
    page_id = os.environ.get("FB_PAGE_ID")
    token = os.environ.get("FB_PAGE_TOKEN")
    if not page_id or not token:
        sys.exit("Set FB_PAGE_ID and FB_PAGE_TOKEN in .env or as secrets.")
    method = os.environ.get("FB_UPLOAD_METHOD", "simple")
    if method == "resumable":
        return post_resumable(page_id, token, os.environ["FB_APP_ID"], os.environ["FB_USER_TOKEN"],
                              video, title, description, published)
    return post_simple(page_id, token, video, title, description, published)


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--title", default="")
    ap.add_argument("--description-file")
    ap.add_argument("--unpublished", action="store_true", help="upload without showing on the Page")
    a = ap.parse_args()
    desc = Path(a.description_file).read_text(encoding="utf-8") if a.description_file else ""
    title = a.title or (desc.splitlines()[0] if desc else Path(a.video).stem)
    print(publish(a.video, title, desc, published=not a.unpublished))


if __name__ == "__main__":
    main()

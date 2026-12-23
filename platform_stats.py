"""Instagram + YouTube numbers for the daily report (free, read-only).

Called from analyze.py. Each part fails softly: if a permission is missing,
the report says which one, and the rest still works.

Instagram (FB_PAGE_TOKEN, Graph API):
  - followers, posts, likes + comments per post: need only instagram_basic
  - views / reach / shares / saves per post and per day: need instagram_manage_insights
YouTube (YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN):
  - subscribers, total views, views per Short: need the youtube.readonly scope
    on the refresh token (youtube.upload alone can't read anything).
"""
import os
from datetime import datetime, timedelta, timezone

import requests

V = os.environ.get("FB_API_VERSION", "v26.0")
IG_MEDIA_METRICS = ["views", "reach", "shares", "saved"]
RECENT = 30  # posts / Shorts to look at


def _short(exc):
    return str(exc).replace("\n", " ")[:110]


# ---------------- Instagram ----------------

def _ig_get(path, **params):
    params["access_token"] = os.environ["FB_PAGE_TOKEN"]
    r = requests.get(f"https://graph.facebook.com/{V}/{path}", params=params, timeout=60)
    data = r.json()
    if "error" in data:
        e = data["error"]
        raise RuntimeError(f"#{e.get('code')} {e.get('message', 'API error')}")
    return data


def instagram(now):
    """Returns (stats dict, list of warnings)."""
    out, notes = {}, []
    if not os.environ.get("FB_PAGE_TOKEN"):
        return out, ["instagram: FB_PAGE_TOKEN not set"]
    try:
        ig = (_ig_get(os.environ.get("FB_PAGE_ID") or "me", fields="instagram_business_account")
              .get("instagram_business_account") or {}).get("id")
        if not ig:
            return out, ["instagram: no Instagram account linked to the Page"]
        acc = _ig_get(ig, fields="username,followers_count,media_count")
        out.update(username=acc.get("username"), followers=acc.get("followers_count"),
                   media_count=acc.get("media_count"))
    except Exception as exc:
        return out, [f"instagram: {_short(exc)}"]

    since = int((now - timedelta(days=8)).timestamp())
    until = int(now.timestamp())
    daily = {}
    for metric in ("reach", "follower_count"):  # per-day values
        try:
            d = _ig_get(f"{ig}/insights", metric=metric, period="day", since=since, until=until)
            for v in ((d.get("data") or [{}])[0].get("values") or []):
                daily.setdefault(v["end_time"][:10], {})[metric] = v.get("value", 0)
        except Exception as exc:
            notes.append(f"instagram {metric}: {_short(exc)}")
    try:  # views over the last 7 days (total, not per day)
        d = _ig_get(f"{ig}/insights", metric="views", period="day", metric_type="total_value",
                    since=int((now - timedelta(days=7)).timestamp()), until=until)
        out["views_7d"] = ((d.get("data") or [{}])[0].get("total_value") or {}).get("value")
    except Exception as exc:
        notes.append(f"instagram views: {_short(exc)}")
    out["daily"] = dict(sorted(daily.items()))

    posts = []
    try:
        media = _ig_get(f"{ig}/media", limit=RECENT,
                        fields="id,caption,timestamp,media_product_type,like_count,comments_count,permalink")
        for m in media.get("data", []):
            p = {"id": m["id"], "at": m.get("timestamp"), "type": m.get("media_product_type"),
                 "title": (m.get("caption") or "").split("\n")[0][:60], "link": m.get("permalink"),
                 "likes": m.get("like_count", 0), "comments": m.get("comments_count", 0)}
            for metric in IG_MEDIA_METRICS:  # one by one: a card has no "views" on old posts, etc.
                try:
                    d = _ig_get(f"{m['id']}/insights", metric=metric)
                    p[metric] = ((d.get("data") or [{}])[0].get("values") or [{}])[0].get("value", 0)
                except Exception as exc:
                    msg = _short(exc)
                    if "#10" in msg or "permission" in msg.lower():
                        notes.append("instagram post insights: needs instagram_manage_insights")
                        break
                    if "#100" not in msg:  # metric not available for this media type: skip quietly
                        notes.append(f"instagram {metric}: {msg}")
            posts.append(p)
    except Exception as exc:
        notes.append(f"instagram posts: {_short(exc)}")
    out["posts"] = posts
    return out, sorted(set(notes))


# ---------------- YouTube ----------------

def _yt_token():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token"}, timeout=60)
    data = r.json()
    if "access_token" not in data:
        raise RuntimeError(data.get("error_description") or data.get("error") or "token error")
    return data["access_token"], data.get("scope", "")


def _yt_get(token, path, **params):
    r = requests.get(f"https://www.googleapis.com/youtube/v3/{path}", params=params,
                     headers={"Authorization": f"Bearer {token}"}, timeout=60)
    data = r.json()
    if "error" in data:
        e = data["error"]
        raise RuntimeError(f"{e.get('code')} {e.get('message', 'API error')}")
    return data


def youtube(now):
    out, notes = {}, []
    if not all(os.environ.get(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")):
        return out, ["youtube: YT secrets not set"]
    try:
        token, scope = _yt_token()
    except Exception as exc:
        return out, [f"youtube token: {_short(exc)}"]
    if "youtube.readonly" not in scope and "auth/youtube " not in scope + " ":
        return out, ["youtube: refresh token has no youtube.readonly scope (stats can't be read)"]
    try:
        ch = (_yt_get(token, "channels", part="snippet,statistics,contentDetails", mine="true")
              .get("items") or [None])[0]
        if not ch:
            return out, ["youtube: no channel found for this account"]
        st = ch.get("statistics", {})
        out.update(channel=ch["snippet"].get("title"),
                   subscribers=None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
                   views=int(st.get("viewCount", 0)), videos=int(st.get("videoCount", 0)))
        uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        items = _yt_get(token, "playlistItems", part="contentDetails", playlistId=uploads,
                        maxResults=RECENT).get("items", [])
        ids = [i["contentDetails"]["videoId"] for i in items]
        vids = []
        if ids:
            for v in _yt_get(token, "videos", part="snippet,statistics,status", id=",".join(ids)).get("items", []):
                s = v.get("statistics", {})
                vids.append({"id": v["id"], "title": v["snippet"]["title"][:60],
                             "at": v["snippet"].get("publishedAt"),
                             "privacy": v.get("status", {}).get("privacyStatus"),
                             "views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                             "comments": int(s.get("commentCount", 0))})
        out["videos_recent"] = vids
    except Exception as exc:
        notes.append(f"youtube: {_short(exc)}")
    return out, notes


# ---------------- learning.json + report ----------------

def collect(learn, now=None):
    """Adds learn['instagram'] / learn['youtube'] and daily history. Returns warnings."""
    now = now or datetime.now(timezone.utc)
    day = now.date().isoformat()
    warnings = []
    for name, fn, keys in (("instagram", instagram, ("followers", "views_7d")),
                           ("youtube", youtube, ("subscribers", "views"))):
        try:
            data, notes = fn(now)
        except Exception as exc:  # never break the analyser
            data, notes = {}, [f"{name}: {_short(exc)}"]
        warnings += notes
        if not data:
            continue
        old_hist = (learn.get(name) or {}).get("history", {})
        snap = {k: data.get(k) for k in keys if data.get(k) is not None}
        if snap:
            old_hist[day] = snap
        data["history"] = dict(sorted(old_hist.items())[-60:])
        data["updated"] = now.isoformat()
        learn[name] = data
    return warnings


def _change(hist, key, today, days=7):
    """'+3 in 7 days' from the daily history, if there is an older value."""
    cut = (datetime.fromisoformat(today) - timedelta(days=days)).date().isoformat()
    old = [v[key] for d, v in sorted(hist.items()) if d <= cut and v.get(key) is not None]
    now = (hist.get(today) or {}).get(key)
    if not old or now is None:
        return ""
    return f" ({now - old[-1]:+d} in {days} days)"


def report_lines(learn):
    out = []
    today = (learn.get("updated") or datetime.now(timezone.utc).isoformat())[:10]
    ig = learn.get("instagram")
    if ig:
        hist = ig.get("history", {})
        line = f"**Instagram followers: {ig.get('followers')}**{_change(hist, 'followers', today)}"
        if ig.get("views_7d") is not None:
            line += f" · views in last 7 days: {ig['views_7d']}"
        out += ["## Instagram" + (f" (@{ig['username']})" if ig.get("username") else ""), "", line, ""]
        daily = ig.get("daily") or {}
        if daily:
            out += [" · ".join(f"{d[5:]}: reach {v.get('reach', '?')}, +{v.get('follower_count', 0)} followers"
                               for d, v in list(daily.items())[-7:]), ""]
        posts = ig.get("posts") or []
        if posts:
            has_views = any("views" in p for p in posts)
            key = (lambda p: (p.get("views") or 0, p["likes"])) if has_views else (lambda p: (p["likes"], p["comments"]))
            out += ["Top recent Instagram posts:", "",
                    "| Views | Reach | Likes | Comments | Shares | Saves | Post |", "|---|---|---|---|---|---|---|"]
            for p in sorted(posts, key=key, reverse=True)[:5]:
                out.append(f"| {p.get('views', '-')} | {p.get('reach', '-')} | {p['likes']} | {p['comments']} | "
                           f"{p.get('shares', '-')} | {p.get('saved', '-')} | {p['title'] or p['type']} |")
            out.append("")
    yt = learn.get("youtube")
    if yt:
        hist = yt.get("history", {})
        subs = yt.get("subscribers")
        out += ["## YouTube" + (f" ({yt['channel']})" if yt.get("channel") else ""), "",
                f"**YouTube subscribers: {subs if subs is not None else 'hidden'}**"
                f"{_change(hist, 'subscribers', today) if subs is not None else ''} · "
                f"total views {yt.get('views')}{_change(hist, 'views', today)} · videos {yt.get('videos')}", ""]
        vids = yt.get("videos_recent") or []
        if vids:
            out += ["Top recent Shorts:", "", "| Views | Likes | Comments | Status | Short |", "|---|---|---|---|---|"]
            for v in sorted(vids, key=lambda v: (v["views"], v["likes"]), reverse=True)[:5]:
                out.append(f"| {v['views']} | {v['likes']} | {v['comments']} | {v['privacy']} | {v['title']} |")
            out.append("")
    return out


def main():
    """Quick check by hand: python platform_stats.py"""
    learn = {"updated": datetime.now(timezone.utc).isoformat()}
    for w in collect(learn):
        print("warning:", w)
    print("\n".join(report_lines(learn)))


if __name__ == "__main__":
    main()

"""One-off Page diagnosis: dumps raw numbers to reports/diagnosis.json."""
import json, os, time
from pathlib import Path
import requests
V = "v26.0"; T = os.environ["FB_PAGE_TOKEN"]; P = os.environ["FB_PAGE_ID"]
out = {}
def g(path, **p):
    p["access_token"] = T
    try:
        return requests.get(f"https://graph.facebook.com/{V}/{path}", params=p, timeout=60).json()
    except Exception as e:
        return {"error": {"message": str(e)}}
def err(d):
    return (d.get("error") or {}).get("message", d) if isinstance(d, dict) else d
out["page"] = g(P, fields="name,fan_count,followers_count,is_published,category,link,verification_status,talking_about_count")
since = int(time.time()) - 8 * 86400
pm = {}
for m in ["page_follows", "page_daily_follows", "page_daily_follows_unique", "page_daily_unfollows_unique",
          "page_impressions", "page_impressions_unique", "page_impressions_organic_unique", "page_impressions_viral_unique",
          "page_impressions_nonviral_unique", "page_post_engagements", "page_media_view", "page_total_media_view_unique",
          "page_views_total", "page_video_views", "page_video_views_unique", "page_fans", "page_fan_adds", "page_fan_adds_unique",
          "page_posts_impressions_unique", "page_posts_impressions_organic_unique", "page_actions_post_reactions_total"]:
    d = g(f"{P}/insights", metric=m, period="day", since=since)
    pm[m] = d["data"][0].get("values") if d.get("data") else err(d)
out["page_insights"] = pm
posts = g(f"{P}/published_posts", fields="id,created_time,status_type,is_published,is_hidden,permalink_url,message", limit=100)
out["published_posts"] = []
for p in posts.get("data", []):
    ins = {}
    for m in ["post_impressions_unique", "post_impressions_organic_unique", "post_impressions_fan_unique", "post_media_view",
              "post_total_media_view_unique", "post_clicks", "post_reactions_by_type_total"]:
        d = g(f"{p['id']}/insights", metric=m)
        ins[m] = d["data"][0]["values"][-1]["value"] if d.get("data") else err(d)
    p["message"] = (p.get("message") or "")[:80]
    p["insights"] = ins
    out["published_posts"].append(p)
if "error" in posts: out["published_posts_error"] = err(posts)
reels = g(f"{P}/video_reels", fields="id,created_time,description,status,permalink_url,length", limit=100)
out["reels"] = []
for r in reels.get("data", []):
    d = g(f"{r['id']}/video_insights")
    ins = {i["name"]: i.get("values", [{}])[-1].get("value") for i in d.get("data", [])}
    if "error" in d: ins["_error"] = err(d)
    r["description"] = (r.get("description") or "")[:80]
    r["insights"] = ins
    out["reels"].append(r)
if "error" in reels: out["reels_error"] = err(reels)
vids = g(f"{P}/videos", fields="id,created_time,published,status,permalink_url,length,title", limit=100)
out["videos"] = vids.get("data", vids)
sch = g(f"{P}/scheduled_posts", fields="id,scheduled_publish_time,message", limit=100)
out["scheduled_posts"] = [{"id": s["id"], "at": s.get("scheduled_publish_time"), "msg": (s.get("message") or "")[:50]} for s in sch["data"]] if "data" in sch else err(sch)
out["stories"] = g(f"{P}/stories", limit=50)
Path("reports").mkdir(exist_ok=True)
Path("reports/diagnosis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
print(json.dumps(out["page"]), len(out["published_posts"]), len(out["reels"]))

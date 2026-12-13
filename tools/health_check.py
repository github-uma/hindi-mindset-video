"""End-to-end health check. Posts nothing publicly.
Checks token, Facebook queue, Instagram link, and that Instagram accepts a Reel
(creates a container but never publishes it; unused containers expire)."""
import json, os, sys, time
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests
import instagram as ig
import schedule_ahead as sa
G = ig.G
tok, page = os.environ["FB_PAGE_TOKEN"], os.environ["FB_PAGE_ID"]
ok = True
def res(name, good, info=""):
    global ok
    ok &= bool(good)
    print(f"{'PASS' if good else 'FAIL'}  {name}  {info}")
d = requests.get(f"{G}/debug_token", params={"input_token": tok, "access_token": tok}).json().get("data", {})
need = {"pages_manage_posts", "pages_read_engagement", "pages_show_list", "read_insights", "instagram_basic", "instagram_content_publish"}
res("token valid, never expires", d.get("is_valid") and d.get("expires_at") == 0, f"expires_at={d.get('expires_at')}")
res("token permissions", need <= set(d.get("scopes", [])), f"missing={need - set(d.get('scopes', []))}")
now = datetime.now(timezone.utc)
v, p = sa.todo(now, 48)
res("posts prepared for next 24h", not [x for x in v+p if x < now + timedelta(hours=24)], f"unprepared videos={len(v)} cards={len(p)}")
st = json.load(open("state.json"))
future = [x for x in st["posted"] if x.get("slot_time") and datetime.fromisoformat(x["slot_time"]) > now]
bad = 0
for x in future:
    r = requests.get(f"{G}/{x['reel_id']}", params={"fields": "status", "access_token": tok}).json()
    s = r.get("status", {})
    good = "error" not in r and s.get("video_status") in ("ready", "upcoming", "processing", None)
    print(f"      reel {x['slot_time']} {x['id']}: {s.get('video_status')} publish={s.get('publishing_phase',{}).get('status')}" + (f" ERR {r.get('error',{}).get('message')}" if "error" in r else ""))
    bad += not good
res("scheduled Reels exist on Facebook", future and not bad, f"{len(future)} queued, {bad} bad")
sp = requests.get(f"{G}/{page}/scheduled_posts", params={"fields": "id,scheduled_publish_time,message,created_time", "access_token": tok}).json()
times = sorted(datetime.fromtimestamp(int(i["scheduled_publish_time"]), timezone.utc).astimezone(sa.IST).strftime("%d %b %H:%M") for i in sp.get("data", []))
for i in sp.get("data", []):
    print("      ", i["id"], datetime.fromtimestamp(int(i["scheduled_publish_time"]), timezone.utc).astimezone(sa.IST).strftime("%d %b %H:%M"), i.get("created_time"), (i.get("message") or "")[:60].replace("\n", " "))
from collections import Counter
dup = [t for t, n in Counter(times).items() if n > 1]
res("no duplicate scheduled posts", not dup, dup)
res("scheduled cards on Facebook", "error" not in sp and times, f"{times} {sp.get('error',{}).get('message','')}")
try:
    igid = ig.ig_user_id()
    res("Instagram linked", True, igid)
    lim = requests.get(f"{G}/{igid}/content_publishing_limit", params={"access_token": tok}).json()
    res("Instagram daily limit OK", "error" not in lim, json.dumps(lim)[:120])
    past = [x for x in st["posted"] if x.get("reel_id") and x.get("slot_time") and datetime.fromisoformat(x["slot_time"]) < now]
    m = ig.media_for("reel", past[-1]["reel_id"]) if past else None
    res("Facebook Reel video URL readable", m, past[-1]["id"] if past else "no past reel")
    if m:
        import subprocess, urllib.request
        urllib.request.urlretrieve(m[0], "/tmp/r.mp4")
        if __import__("shutil").which("ffprobe"): print(subprocess.run(["ffprobe","-v","error","-show_entries","stream=codec_name,width,height,r_frame_rate,sample_rate:format=duration,size","/tmp/r.mp4"],capture_output=True,text=True).stdout)
        c = ig.upload_reel(igid, m[0], "test (not published)")
        try:
            ig._wait_ready(c["id"], "reel")
            res("Instagram accepts the Reel (NOT published)", True, c["id"])
        except Exception as e:
            res("Instagram accepts the Reel (NOT published)", False, str(e))
except Exception as e:
    res("Instagram check", False, str(e))
print("\nALL PASS" if ok else "\nSOME CHECKS FAILED")

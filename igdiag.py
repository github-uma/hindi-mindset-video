import os, subprocess, requests, instagram
subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=1080x1920:r=30:d=6","-f","lavfi","-i","sine=d=6",
  "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","48000","-shortest","-movflags","+faststart","t.mp4"],check=True)
ig = instagram.ig_user_id(); tok=os.environ["FB_PAGE_TOKEN"]; size=os.path.getsize("t.mp4")
for mt, extra in (("STORIES",{}),("REELS",{}),):
    try:
        c = instagram._post(f"{ig}/media", media_type=mt, upload_type="resumable", **extra)
    except Exception as e:
        print(mt,"container error",e); continue
    print(mt,"container",{k:v for k,v in c.items() if k!='uri'}, "uri" in c, (c.get('uri') or '')[:60])
    for url in filter(None,[c.get("uri"), f"https://rupload.facebook.com/ig-api-upload/{c['id']}"]):
        r = requests.post(url, headers={"Authorization": f"OAuth {tok}","offset":"0","file_size":str(size)}, data=open("t.mp4","rb"), timeout=120)
        print(mt, url[:60], r.status_code, r.text[:300])
        if r.ok: break

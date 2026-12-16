import os, subprocess, requests, instagram, story_daily
from pathlib import Path
def mk(name, d):
    subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",f"testsrc2=s=1080x1920:r=30:d={d}","-f","lavfi","-i",f"sine=d={d}",
      "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-ar","48000","-shortest","-movflags","+faststart",name],check=True)
    return name
subprocess.run("git fetch -q origin samples-stories && git show origin/samples-stories:kahani-manjhi.mp4 > real.mp4", shell=True, check=True)
files = [mk("t30.mp4",30), mk("t56.mp4",56), str(story_daily.ig_copy("real.mp4"))]
subprocess.run(["ffmpeg","-v","error","-y","-i","real.mp4","-t","20","-c","copy","real20.mp4"],check=True); files.append(str(story_daily.ig_copy("real20.mp4")))
ig = instagram.ig_user_id(); tok=os.environ["FB_PAGE_TOKEN"]
for f in files:
    size=os.path.getsize(f)
    c = instagram._post(f"{ig}/media", media_type="STORIES", upload_type="resumable")
    with open(f,"rb") as fh:
        r = requests.post(c["uri"], headers={"Authorization": f"OAuth {tok}","offset":"0","file_size":str(size)}, data=fh, timeout=600)
    print("RESULT", f, size, r.status_code, r.text[:200])
# r2

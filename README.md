# Daily Hindi mindset video → Facebook Page

Every day this pipeline picks the next research-backed topic, makes a vertical
1080×1920 MP4 with a Hindi voiceover and Hindi captions, and posts it to your
Facebook Page through Meta's official Graph API.

## What's inside

| File | What it does |
|---|---|
| `content/topics.json` | Hindi scripts. Each has a title, 6–7 lines, a research source and hashtags. Add more here. |
| `make_video.py` | Script → MP4 (Hindi TTS voice + caption slides + progress bar + source on the last slide). |
| `post_facebook.py` | Uploads an MP4 to your Page (`/{page-id}/videos`). |
| `run_daily.py` | Picks the next unposted topic, makes it, posts it, records it in `state.json`. |
| `get_page_token.py` | One-time helper to get a long-lived Page token. |
| `.github/workflows/daily.yml` | Runs it twice a day, 1:30 PM and 8:30 PM India time, on GitHub (free). |

Content rules: every script names a real study or a proven business practice in
its source line, and the topics are family-friendly (habits, decisions, teams,
negotiation, learning).

## 1. One-time Facebook setup (about 15 minutes)

You need to be an admin of the Page. Never paste tokens or passwords into chat.

1. Go to <https://developers.facebook.com> → **My Apps** → **Create App**.
   Choose the use case for managing your Page (named like
   *"Manage everything on your Page"*). Any app name is fine.
2. In the app's **Settings → Basic**, copy the **App ID** and **App Secret**.
   Add a privacy policy URL (any simple page you own, e.g. a Google Doc made
   public) so the app can be switched to **Live** later.
3. Open the **Graph API Explorer** (Tools menu). Pick your app, then
   **Get Token → Get User Access Token** with these permissions:
   `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`.
   Approve the pop-up and select your Page.
4. On your computer, run:
   ```
   python get_page_token.py --app-id APP_ID --app-secret APP_SECRET --user-token TOKEN_FROM_EXPLORER
   ```
   It prints `FB_PAGE_ID=...` and `FB_PAGE_TOKEN=...` for each Page. This Page
   token doesn't expire on a timer; it stops if you change your Facebook
   password or remove the app.
5. Switch the app from **Development** to **Live** (top of the app dashboard).
   Posts made by an app in Development mode may be visible only to you, so check
   this before going public. As the Page admin posting to your own Page, you
   should not need Meta's App Review (verify on the first test).

## 2. Run it on your own computer (Windows / Mac / Linux)

Install Python 3.10+, FFmpeg, then:
```
pip install -r requirements.txt
copy .env.example .env      (Mac/Linux: cp .env.example .env)
```
Fill `FB_PAGE_ID` and `FB_PAGE_TOKEN` in `.env`.

```
python run_daily.py --dry-run        # only makes output/<topic>.mp4, check it
python run_daily.py --unpublished    # uploads hidden to the Page, safe test
python run_daily.py                  # real public post
```
Daily on Windows: Task Scheduler → Create Basic Task → Daily 20:00 →
Program `python`, arguments `run_daily.py`, "Start in" = this folder.
Daily on Mac/Linux: `crontab -e` → `0 20 * * * cd /path/to/pipeline && python3 run_daily.py`.

## 3. Or run it on GitHub automatically (no computer needed)

1. Put this folder in a **private** GitHub repository.
2. Repo **Settings → Secrets and variables → Actions**: add secrets
   `FB_PAGE_ID` and `FB_PAGE_TOKEN`. Optional variable `PAGE_NAME`
   (shown on each slide).
3. **Actions → Daily Hindi video → Run workflow** with mode `unpublished` to
   test. After that it posts every day at 1:30 PM and 8:30 PM IST.

## Video footage backgrounds (optional)

With a free Pixabay API key, each line plays over a matching stock video clip
(e.g. "morning routine", "business handshake") instead of a plain colour.
Pixabay footage is free for commercial use; the post description credits it.

1. Sign up / log in at <https://pixabay.com>, then open
   <https://pixabay.com/api/docs/>. Your key is shown in the "Parameters"
   section (green text next to `key`).
2. Add it as repo secret `PIXABAY_API_KEY`. (A Pexels key also works as
   `PEXELS_API_KEY`.)
3. Run the workflow in `dry-run` mode and download the sample from the run page.
4. To use footage in real posts, add repo variable `BACKGROUND` = `video`.

Search terms live in `video_queries` for each topic in `content/topics.json`.
If the footage site fails for a line, that line falls back to the colour slide.

## Reach: Reels + Stories

Real posts go out as a **Facebook Reel** (shown to non-followers too) and a
**Page Story**. Set `FB_FORMATS` (comma list of `reel`, `story`, `video`) to
change this; default `reel,story`. Same token permissions as before
(`pages_manage_posts`, `pages_read_engagement`, `pages_show_list`).
Stories must be 60 s or less; slightly longer videos are sped up (max 1.2x),
longer ones skip the Story. `--unpublished` test runs still use a hidden normal
video, because Reels have no hidden mode.

Each video opens with "क्या आप जानते हैं?" + the title as a hook, and ends with a
comment question and a follow request. Add `"question": "..."` to a topic to
customise the question.

## Voice options

`TTS_ENGINE=edge` (default) uses Microsoft's free neural Hindi voices:
`hi-IN-MadhurNeural` (male) or `hi-IN-SwaraNeural` (female). `gtts` uses
Google's voice. `espeak` works offline but sounds robotic.

## Adding topics

Copy an entry in `content/topics.json`, give it a new `id`, write 5–8 short
Hindi lines, and fill `source` with the study or practice it is based on. When
all topics are used, the pipeline starts again from the first one.

## Growth rules (growth.py)

- **Weekday themes:** each day has an afternoon and an evening theme (psychology, money, habits, people, business, wellbeing). The next unposted topic in that theme is used, else the next unposted topic.
- **Hooks:** 8 opening lines rotate, one per post. A topic can set its own `"hook"`.
- **Series:** the caption starts with a numbered series title, such as "Psychology Facts | भाग 7".
- **Hashtags:** 5 per post: #motivation, #psychology, #hindimotivation and 2 from the topic.
- **Story style:** set the repo variable `STORY_STYLE=animation` to use the cartoon style on evening and weekend-afternoon posts (about 60% of posts).
- **Share text:** after each public post, `share/latest.txt` holds the Reel link and a WhatsApp message to copy.

## Video length and look (Dec 2026)
- Each video ends with a recap slide ("याद रखिए: ..."), so Reels run about 50-75 s. Anything over 89 s is sped up slightly to fit Facebook's 90 s Reel limit.
- Stories: videos over 60 s are sped up a little (max 1.15x) and the first 60 s is kept, with a short fade.
- Scheduled posts alternate looks: afternoon = real Pixabay footage, evening = cartoon animation. Set repo variable `MIX=off` to go back to the old `STYLE`/`BACKGROUND`/`STORY_STYLE` settings (the workflow must pass `MIX` through for that).

## YouTube Shorts

`youtube.py` copies each Reel to YouTube as a Short a few minutes after it goes
live on Facebook (same workflow as Instagram, plus the 11:10 PM IST catch-up).
Free YouTube Data API v3 quota. Shorts are marked as altered/synthetic (AI label).
Secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` (scope
`youtube.upload`; Google Cloud OAuth consent screen must be "In production",
or the refresh token dies after 7 days). Until Google's free API audit is
approved, YouTube keeps API uploads private. Repo variables: `YT_POST=off`
stops it, `YT_PRIVACY` (public/unlisted/private).

## Voice: clear, steady, everyday Hinglish
- The edge voice speaks at `VOICE_RATE` (default `+10%`) by itself; the audio is not stretched afterwards.
- `content/hinglish.json`: formal words are swapped for the everyday words people in India use (प्रतिशत → परसेंट, ग्राहक → कस्टमर, निर्णय → फैसला) in the audio and on-screen text of every video, at render time. Scripts stay as written. `HINGLISH=off` turns it off. Add a word there when you write new scripts.
- `content/pronounce.json`: words the voice says wrongly, mapped to a spelling it says right (audio only).

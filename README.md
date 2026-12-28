# Daily Hindi videos → Facebook, Instagram, YouTube

Fully automatic and free. **Read [RULES.md](RULES.md) first**: the standing
rules every post follows, and how the code enforces them.

## How it runs (all times IST)

| When | What | Where |
|---|---|---|
| 6:05 AM | Bhakti verse Reel | FB, IG, YT |
| 6:35 AM | पैसे की समझ (money story) Reel | FB, IG, YT |
| 7:35 AM | बिज़नेस की रणनीति (business case) Reel | FB, IG, YT |
| 9:05 AM and 7:05 PM | One-thought poster video with a song | FB, IG, YT |
| 1:35 PM | Mindset Reel (real footage) | FB, IG, YT |
| 6:35 PM | बदलता समाज (how society changed, why and how: 30 real-history episodes, fire to UPI) Reel | FB, IG, YT |
| 7:30 PM | Daily kahani Story + Reel | FB, IG, YT |
| 8:35 PM | Story serial, one part a day (The Count of Monte Cristo; also as a Story), then the mindset Reel again | FB, IG, YT |
| 9:35 PM | Second story serial, one part a day (चंद्रकांता, a radio drama), only while it has parts left; also as a Story | FB, IG, YT |

Four workflows and a timer, nothing to do by hand:

| Workflow | Job |
|---|---|
| **Prepare and schedule posts** (`schedule-ahead.yml`) | Twice a day: learns from results (`analyze.py`), checks the rules, renders the next 72 hours of posts and uploads them to Facebook as scheduled posts (they go live on the minute). |
| **Copy posts to Instagram and YouTube** (`instagram.yml`) | A few minutes after each Facebook post, copies it to Instagram and YouTube Shorts; 11:10 PM catch-up. |
| **Daily Story** (`stories.yml`) | 7:30 PM kahani as FB + IG Story (Stories can't be scheduled), also as Reels + Short. |
| Story timer (`story-timer.yml`) | Started by the copy job: waits for the next story part, then runs the copy job right after it goes live. |
| **Make samples** (`samples.yml`) | Preview any content type on the `samples` branch. Never posts. |
| Rules check (`rules-check.yml`) | Runs on pull requests only: `python rules.py`. |

Settings are repo variables (all optional): `IG_POST`, `YT_POST`, `STORY_POST`,
`STRATEGY`, `FINANCE_SLOTS`, `SAMAJ`, `SAMAJ_SLOTS`, `VOICE_RATE`, `HINGLISH`, `FB_LINK`, `IG_LINK`, `YT_LINK`
(`off` turns a feature off). Secrets: `FB_PAGE_ID`, `FB_PAGE_TOKEN`,
`PIXABAY_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`.

## One-time Facebook setup (already done; kept for reference)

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

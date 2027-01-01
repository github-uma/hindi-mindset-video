# Standing rules

These rules apply to every video, card and caption, now and in future.
Most are enforced by code, so they hold without anyone checking by hand:

* `rules.finalize()` runs on every caption right before it goes to Facebook,
  Instagram or YouTube.
* `python rules.py` checks every script in `content/`. It runs on every pull
  request (Rules check) and before each scheduling run.

| # | Rule | How it is enforced |
|---|---|---|
| 1 | **Free forever.** No paid services, plans, trials or APIs. | Only free tools are used: GitHub Actions (free minutes), edge-tts, Pixabay, Graph API, YouTube Data API, ffmpeg. Never add a paid key. |
| 2 | **Family-safe.** No adult, violent or intoxicant content in scripts, captions or footage. | `safety.py` word check in `rules.finalize()` (post is stopped) and `rules.py`; footage tag filter + safe-search in `backgrounds.py`. |
| 3 | **Best clear voice.** Real-sounding neural voice, never robotic. | edge-tts `hi-IN-MadhurNeural` at native `VOICE_RATE` (+10%), no time-stretching, no gTTS/espeak fallback in posts; `content/pronounce.json` fixes words that sound wrong; everyday Hinglish via `content/hinglish.json`. |
| 4 | **Footage matches the story.** | Each story line has its own clip search (`story_scenes`), clips ranked by tag match, one main creator per video for a consistent look. |
| 5 | **Links to all accounts in every post.** Facebook, Instagram, YouTube. | `rules.finalize()` adds the links block if it is missing (`links.py`). |
| 6 | **Call to action that fits the app.** Facebook + Instagram: like, comment, follow. YouTube: like, comment, subscribe. | `rules.finalize()` checks the words and adds the right line if one is missing; Instagram/YouTube never ask to follow the Facebook Page. |
| 7 | **Business and money stories in third person** about a named person, owner or shop, never "मैं / मेरा". | `rules.py` fails the check on first-person words in `strategy` and `money` scripts. |
| 8 | **Backed by research or proven practice.** | Every topic needs a `source`; captions show it. Money and business posts carry a "not investment advice" note. "बदलता समाज" history episodes use real years and numbers from the named source, stay neutral (no words about religion, caste, politics or violence; `safety.sensitive`), and explain why the change came (`why`). "कानून की कहानी" law cases tell the law first, then a decided case from its judgment: citation in the source and on screen, a link to the judgment in every caption (`source_url`, checked by `rules.py`), only law in force today called "today's law", no private person named in the video (the full case title is only in the caption), the same neutral-word check, and a "not legal advice" note. |
| 9 | **Reels fit the limits.** 45-89 s Reels, Stories 60 s. | Strategy stories stay under 600 characters (`rules.py`); `make_video.py` caps Reels at 89 s. |
| 10 | **Honest AI label.** | Every video caption carries the AI note and Facebook's AI flag is set. |
| 11 | **Stop the scroll in 2 seconds.** Every video, Reel, Short, Story, bhakti post and card opens with a strong title and first line: a myth to bust, a surprising number, a direct question, a warning, or a story cut at the exciting moment. No greeting or "आज की वीडियो में" first. The hook must be true to what the video says. | `content/hooks.json` has a title (`t`) and opening line (`o`) for every topic, story and verse; `hooks.py` puts them on the first screen, first spoken words, post title, first caption line and YouTube title. `rules.py` fails if an item has no hook, or a hook is too long or starts slow. |
| 12 | **Page name on every poster, video and caption.** "महान लोगों की सीख" in big letters on the white band at the bottom of every card and WhatsApp Status poster. | `poster.draw_brand()` runs for every poster `make_poster()` draws; `make_video.py`, `ghazal.py` and `bhajan.py` draw it on every video; the links block `rules.finalize()` puts in every caption starts with it. |
| 13 | **Story parts stay in order.** The nightly serials (`content/serials.json`: The Count of Monte Cristo 20:35 IST, चंद्रकांता 21:35 IST) run side by side, one new part of each a day. A serial never shows a later part before an earlier one, on any app. Only public-domain classics, retold in our own words. | `serial.py` picks the part from what is queued before and after a slot; Instagram and YouTube hold later parts until the missing one is up. `rules.py` checks length (under 60 s), the "अब तक" line, hooks and scenes. |
| 14 | **Say what it is.** Every caption names its type on the second line ("🏷️ Facebook Reel \| बिज़नेस केस स्टडी", "🏷️ Instagram पोस्टर \| सुविचार"), and the first screen of every video and every poster shows the type as a tag. | Type names live in `apps.py`; `rules.finalize()` swaps the app name when a caption is reused, and `rules.py` fails a caption maker that names no type. |
| 15 | **Fit the app, and always ask for the bell.** Facebook and Instagram: like, follow and the bell icon notification. YouTube: like, subscribe and the bell icon. Said in every video and written in every caption. Facebook posts only ask for Facebook things (Page follow, share, all-posts notifications), Instagram posts for Instagram things (follow, Story share, profile bell), YouTube posts for YouTube things (subscribe, bell, playlist, #Shorts). The three account links stay in every post. | `apps.fit()` rewrites or drops asks for another app's features and `rules.finalize()` stops a caption that still has one. YouTube always gets its own cut with a Subscribe ending, never the Facebook video. Instagram gets its own card with our Instagram name. Facebook and Instagram share one video, so its voice and screens only ask for what both have (like, comment, follow, share, bell notifications). |
| 16 | **Touch the viewer.** Every video asks one question about the viewer's own life, tied to that script, never just "what do you think?". | `rules.py` fails a topic without its own `question`. |
| 17 | **Thought posters: one thought, every morning and evening (09:05 and 19:05).** A video poster with a single thought in everyday Hindi, two or three lines, about exactly what the pencil sketch shows. Never two thoughts on one poster, and nothing that sounds immature. The Page owner's own songs play under it, the part that suits the mood; nobody speaks. The songs were made on Suno's free plan, so they may be used only while the Page and channels earn no money: if that changes, these posts and songs go. The caption names the song. A sher, a line from literature or a fact about a writer may also be the one thought, only from writers in the public domain and checked against a published source. Never a singer's recording or an imitation of a singer's voice. The sketch is from an 1891 book on India (public domain), the Page name is below it. | `content/thoughts.json`, `content/ghazals.json`, `content/songs.json`, `assets/songs/`, `ghazal.py`; `ghazal.problems()` in `rules.py`; sketches from `tools/make_ghazal_sketches.py`. |
| 18 | **Daily quiz, 20:05 IST, same time on all three apps.** A video poster with one tricky shop question, its four choices and one right answer; the next day's post carries that answer. Nobody speaks: a part of the Page owner's own songs plays while people work it out (same songs and same limits as rule 17). Never "comment A or B": openly asking for comments lowers a post's reach on Meta. Instagram also gets the choices as poll buttons, YouTube its own cut with Subscribe. | `content/riddles.json`, `riddle.py`; `riddle.problems()` in `rules.py` works out every answer and checks the poll limits. `quiz_for()` in `schedule_ahead.py` picks the day's question. |

## Business-and-money test (Dec 31 2026 to Jan 13 2027)

For two weeks every app gets only business and money content plus the two
nightly serials: 06:35 money story, 07:35 business case, 09:05 and 19:05
thought posters, 13:35 business video, 20:35 and 21:35 serials. Bhakti (06:05), बदलता समाज
(18:35), the 19:30 kahani and other topics pause. The dates are in `growth.py`
(`FOCUS_FROM`, `FOCUS_UNTIL`).

## Fewer, stronger posts (from Jan 5 2027)

Six posts a day: 07:35 business case, 09:05 thought poster, 13:35 video, 20:05
quiz, 20:35 and 21:35 serials. The 06:35 money story, 19:05 thought poster, bhakti,
बदलता समाज and the 19:30 kahani stop (`LEAN_FROM` in `growth.py`), also after the
test above ends. Until Jan 13 the 13:35 video is a business case every second day
and a business or money story on the others; from Jan 14 it is any topic again.

## Working rules (keep effort low)

* Posting is fully automatic. Facebook gets posts uploaded ahead as
  *scheduled* posts (72 hours ahead, topped up twice a day), Instagram and
  YouTube posts follow at about the same time. Missed Instagram posts are caught
  up later the same day, missed Shorts by the next scheduling run.
* Only four workflows exist (plus a small timer, `story-timer.yml`, that the copy job starts): **Prepare and schedule posts**, **Copy posts to
  Instagram and YouTube**, **Daily Story**, and **Make samples** (preview only,
  never posts). **Rules check** only runs on pull requests.
* New scripts: write them in everyday Hinglish, in third person for business
  and money, with a source and story-matched clip searches, and add a hook
  for each one in `content/hooks.json`. Run
  `python rules.py` (or open a PR) and fix anything it reports.
* Batch changes: one pull request per request, checked by Rules check, with
  one sample from **Make samples** when the look or sound changes.

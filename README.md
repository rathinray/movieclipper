# MovieClipper

Turns a movie link (YouTube) into viral vertical (9:16) movie clips: the strongest action, dialogue, emotional, comedy or twist scenes, with a big title on top and captions below. Runs locally on Windows, next to MyClipper (its own folder, port 5818 and clip library). No Docker, no paid services, no GPU.

## What is different from MyClipper

- **Scenes** (step 5): *Best scenes*, *Action*, *Dialogue*, *Emotional*, *Comedy* or *Twist / reveal*.
  - With an AI key the AI reads the movie's dialogue and picks complete scenes of that kind, with a clip-channel title and a short on-screen hook.
  - *Action* is always found from the picture and sound (motion, quick cuts, loudness), so keep **Watch the picture too** on. The AI still writes the titles.
  - Without a key, Emotional, Comedy and Twist are picked like Dialogue (mass words in `keywords.txt`, turn words, exclamations).
- **No credits**: in full movies (40 minutes or longer) the first 90 seconds and the last 5% are never picked.
- **Cut on scene changes** (step 5, on by default): each clip's start and end move up to 2.5 s onto the nearest hard scene change, so a clip begins and ends on a whole shot. It never cuts through a spoken word or drops one.
- **Movie frame** (the default layout): the movie across the full width over a darkened blur of itself. *Zoom* trims the sides for a bigger picture; *Movie position* moves it up or down.
- **Title on top** (step 4, its own step): the clip's chosen title is burned in, in big letters, for the whole clip; *Title height* places it. *Title style* picks its look: Classic, Impact, Box, Neon, Cinema, Comic or Minimal, with a size, a text colour, an outline / box / glow colour and ALL CAPS. The phone preview shows it, and you can drag the title there to move it. Emoji are left out of the burned-in title (they cannot be drawn), but stay in the title you publish with. Changing a clip's title afterwards changes the published title, not the one in the video.
- Publish to YouTube / Facebook / Instagram works the same and uses the same keys as MyClipper (`.env`, `youtube_token.json` were copied).

Copyright: movie clips are often claimed by YouTube's Content ID (no earnings, or muted), and repeated uploads can bring strikes. Use movies you have the rights to.

## Install

1. Install **Python 3.10 – 3.13** from python.org (tick "Add Python to PATH").
2. Install **FFmpeg**: `winget install ffmpeg` (open a new terminal afterwards).
3. Optional: copy `.env.example` to `.env` and add a free Groq or Gemini key for smarter moment picking. Without a key MovieClipper still works fully using its local scorer.

## Run

Double-click `run.bat`. The first run creates `.venv` and installs everything; then the page opens at <http://127.0.0.1:5818> (set `PORT` in `.env` to change it; if the port is busy the next free one is used).
The menu has three views: **Create**, **My clips** (every job and its clips) and **About**.

On **Create**:

1. **Link** – paste a link and press **Load video**. Only the details and one preview frame are fetched (a few seconds); nothing is downloaded yet.
2. **Frame** – choose a layout and place it on the preview frame. The 9:16 phone preview on the right shows the result.
   - *Movie frame* (default): the movie full width, title above, captions below; set Zoom and Movie position.
   - *Centre crop*: drag the 9:16 strip left or right.
   - *Follow speaker*: finds the face in every clip and pans smoothly to keep it in frame.
   - *Fit*: the whole frame, with the space around it filled.
   - *Select area*: draw exactly the part to keep.
   - *Background* (Movie frame, Fit and Select area): what fills the space around the picture: *Blur* (a darkened blur of the movie, the default), *Black* or *White*.
3. **Subtitles** – switch them off for clips without captions: then nothing is transcribed (faster), and moments are picked from sound and picture (plus YouTube's captions if they came with the audio). With them on: language (*same as the video*, *English* or *Hindi* in Devanagari), position, and a template: Classic, Highlight (the spoken word in your colour), Box, Pop (one word at a time), Minimal or Bold colour.
4. **Title** – *Show a title* on or off. **What it says**: the clip's own title, its hook line, or *My text* (one text for every clip; `{n}` becomes the clip number, e.g. `Part {n}`). **Where**: line it up left, centre or right, set *Across* and *Height* (anywhere from the top to the bottom), or drag it in the phone preview. **When**: the whole clip or only the first seconds. **Comes in with**: nothing, a fade, a pop or a slide up. **Style**: Classic, Impact, Box, Neon, Cinema, Comic or Minimal, with size, colours and ALL CAPS.
5. **Watermark** (optional) – *Text* (e.g. `@yourchannel`, with a colour) or *Logo* (upload a PNG, JPG or WebP; a transparent PNG looks best). Place it with the 3×3 position grid or drag it anywhere on the phone preview, and set its size and opacity. It stays on screen for the whole clip, under the captions. Uploaded logos and drawn text are kept in `logos\`.
6. **Effects** (optional, used on every clip) – *Flip* mirrors the movie left to right; *Speed* (0.75×–1.5×) plays picture and sound faster or slower, so a 60 s pick at 1.2× becomes a 50 s clip; *Voice pitch* (−4 to +4 semitones) makes voices higher or lower without changing the speed; *Filter* gives the colours a look (Vivid, Cinematic, Warm, Cool, Dramatic, Bright, Vintage, Black & white). The title, captions and watermark are never flipped or tinted. The phone preview shows the flip and filter, and your choices are remembered.
7. **Clips** – how many, their length, and quality: *Standard* (720p source, fastest), *High* (1080p, default) or *Best* (up to 4K, slowest). Press **Make clips**.

Clips are saved under `jobs\<id>\`. On each finished clip card, press **Regenerate & analyze** to extract audio again from the clip and its corresponding source segment, regenerate both 32-band spectrogram previews and audio fingerprints, and compare them alongside visual frame coverage. The audio score is the equal-weight average of fingerprint-bit similarity and direct spectrogram-feature correlation; the headline score is the stronger of audio and visual scores. These are similarity measures, not probabilities. Analysis uses the job's original link and downloads only that source segment.

The badge at the top right shows the mode: **Local scoring** (no key) or **AI: groq / gemini / ollama**.

## Publish to YouTube and Facebook

Every clip has a **Publish** button (on Create and in My clips). Tick **YouTube Shorts**, **Facebook Reels** and/or **Instagram Reels**, check the title and description, and choose **Schedule** (a date and time on this PC's clock, at least 15 minutes ahead and at most 75 days) or **Now**.

The clip uploads straight away. With a time set, YouTube and Facebook hold it and make it public at that time themselves, so the PC can be off once the clip shows **Scheduled**. Each clip card shows its uploads: *Waiting → Uploading % → Scheduled / Published*, with an **Open** link, or *Failed* with the reason and **Retry**. Uploads are kept in `uploads.json`; if MovieClipper is closed mid-upload, press Retry after restarting.

### One-time setup: YouTube

1. Go to <https://console.cloud.google.com>, create a project, then **APIs & Services → Library → YouTube Data API v3 → Enable**.
2. **OAuth consent screen**: type *External*, fill in the app name and your e-mail, and add your Google account under **Test users**.
3. **Credentials → Create credentials → OAuth client ID → Desktop app**. Download the JSON and put it in the MovieClipper folder (the name `client_secret_....json` is fine).
4. Restart MovieClipper, open **Publish** and press **Connect YouTube**. Sign in with the channel's account and allow access. The login is saved in `youtube_token.json`.

Limits to know:
- **Unverified apps upload as private.** Until Google approves the app ([YouTube API audit](https://support.google.com/youtube/contact/yt_api_form), free), YouTube keeps API uploads private and ignores the schedule. MovieClipper tells you when this happened; set the video public or scheduled in YouTube Studio.
- While the consent screen is in **Testing**, the login expires after 7 days: press Connect YouTube again. Publishing the consent screen (In production) stops that.
- The free daily quota allows about **6 uploads a day**.

### One-time setup: Facebook

Facebook only allows uploads to a **Page** (not a personal profile).

1. Go to <https://developers.facebook.com/apps>, **Create app** (type *Business*, or *Other → Business*).
2. Open the **Graph API Explorer**, choose your app, add the permissions `pages_show_list`, `pages_manage_posts`, `pages_read_engagement` and `publish_video`, and press **Generate Access Token**.
3. Make it long-lived: paste it in the **Access Token Debugger** and press **Extend Access Token**. Back in the Explorer, with the long-lived token, run `me/accounts`: copy your Page's `id` and `access_token` (a Page token made this way does not expire).
4. Add them to `.env` and restart MovieClipper:
   ```
   FB_PAGE_ID=1234567890
   FB_PAGE_TOKEN=EAAB...
   ```

As an admin of the app this works on your own Page without Meta's app review. Reels must be 3–90 seconds long.

### One-time setup: Instagram

Facebook does not pass Reels uploaded by apps on to Instagram, so MovieClipper posts to Instagram separately. Instagram's API cannot schedule: for a scheduled time MovieClipper uploads the reel 10 minutes before and posts it at the time, so **MovieClipper must be open then**. If it was closed, the reel is posted as soon as MovieClipper starts again, and the card says it was late.

1. In the Instagram app: **Settings → Account type and tools → Switch to professional account** (Creator or Business).
2. Link it to your Facebook Page: Page **Settings → Linked accounts → Instagram → Connect** (or Meta Business Suite → Settings → Instagram accounts).
3. In your Meta app's **Use cases**, add the Instagram use case ("Manage messaging & content on Instagram") with `instagram_basic` and `instagram_content_publish`.
4. In the Graph API Explorer, generate a new user token with the Page permissions **plus** those two, ticking your Page and your Instagram account in the popup. Extend it, run `me/accounts` again and put the new Page token in `FB_PAGE_TOKEN`.
5. Run `v23.0/YOUR_PAGE_ID?fields=instagram_business_account` and copy the `id`.
6. Add it to `.env` and restart MovieClipper:
   ```
   IG_USER_ID=17841400000000000
   ```

Keep `.env`, `client_secret_....json` and `youtube_token.json` private: they give access to your channel and Page.

## How it works

1. **Audio and captions first** – yt-dlp fetches only the audio track and one caption track (a few MB), never the whole video when it can avoid it.
2. **Transcript** – captions become word timings; without captions, faster-whisper transcribes on the CPU (`WHISPER_MODEL`, default `base`; Hindi speech uses at least `small`).
3. **Pick moments** – with a key, the AI reads the timestamped transcript and suggests emotional, funny, surprising or insightful moments. Without a key (or if the AI fails) the local scorer ranks every stretch by loudness, loudness jumps, words per second, excitement words from `keywords.txt`, turn words from `turnwords.txt` (but, why, lekin, achanak: stories and twists) and, with **Watch the picture too** on, picture motion and hard scene cuts measured on a tiny low-res copy of the video. Filler (sponsor reads, "like and subscribe", lines starting with `-` in `turnwords.txt`) is pushed down. Variety rules then keep the picks different from each other: less credit for a clip that repeats the words of one already picked, is the same kind (action or talk), or sits within 2 minutes of one. Clips snap to sentence boundaries and never overlap.
4. **Subtitles in your language** – the transcript's own language, a caption track in the chosen language, or (with a Groq/Gemini key) the clips' lines translated by AI; without a key YouTube's machine translation is used when available.
5. **Render once, from the source** – FFmpeg reads only each clip's seconds straight from the video stream at the chosen quality, lays out the frame, burns in the captions and encodes once (x264 CRF 17-18, Lanczos scaling, 192k audio). If that fails it falls back to downloading the clip's part, then the whole video.

## Settings (`.env`)

| Variable | Values |
|---|---|
| `LLM_PROVIDER` | `none` (default), `groq`, `gemini`, `ollama` |
| `LLM_API_KEY` | key for groq / gemini – [Groq keys](https://console.groq.com/keys), [Google AI Studio](https://aistudio.google.com/app/apikey) |
| `WHISPER_MODEL` | `tiny`, `base` (default), `small` |
| `OLLAMA_MODEL` | default `llama3.2:3b` (Ollama must be running) |
| `PORT` | default `5818`; the next free port is used if it is busy |

## Tests

```
.venv\Scripts\python -m unittest discover -s tests -v
```

They need FFmpeg but no network (one test contacts Groq with a fake key and skips itself when offline).

## Notes

- Only one job runs at a time; others wait.
- The server listens on 127.0.0.1 only, so it is not reachable from other devices.
- Downloaded audio and parts are deleted after rendering; only the clips are kept.
- Follow speaker uses OpenCV (about 110 MB installed) and takes roughly twice as long per clip as a fixed crop.
- Only clip videos you have the right to use.

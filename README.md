# Instagram Story Downloader

A small Python example for downloading Instagram Stories with Chrome cookies and Instagram's mobile `reels_media` API.

This project exists because Instagram Story downloaders often break when Instagram changes private endpoints. In particular, `instaloader` may fail on Stories with GraphQL `400 Bad Request` errors, while `yt-dlp` is useful for browser cookies but is not ideal for photo-heavy Stories.

This script uses a pragmatic split:

```text
yt-dlp: read Chrome cookies
requests: call Instagram mobile API
custom Python: download photo/video Story items
```

## Deep Dive

Full technical write-up:

https://hackmd.io/Uoh2-GpwQr6nmNjB_HemLA

## Features

- Reuses your logged-in Chrome Instagram session.
- Downloads Instagram Story photos and videos.
- Supports multiple target usernames.
- Skips already-downloaded Story items by media ID.
- Saves compressed JSON metadata next to each downloaded file.
- Adds a small random delay between targets.

## Requirements

- Python 3.10+
- Google Chrome logged into Instagram
- `requests`
- `yt-dlp`

Install dependencies:

```bash
python -m pip install requests yt-dlp
```

## Usage

Edit `TARGETS` in `downloader.py`:

```python
TARGETS = [
    "cristiano/",
    # "another_creator/",
]
```

Run:

```bash
python downloader.py
```

Or pass targets from the command line:

```bash
python downloader.py cristiano another_creator
```

Downloaded files are saved under:

```text
instagram_stories/
  cristiano/
    2026-05-06_04-28-18_1234567890123456789.jpg
    2026-05-06_04-28-18_1234567890123456789.json.xz
```

## How It Works

1. Load Instagram cookies from Chrome with `yt_dlp.cookies.extract_cookies_from_browser("chrome")`.
2. Resolve the username to an Instagram user ID:

```text
https://i.instagram.com/api/v1/users/web_profile_info/?username=<username>
```

3. Fetch active Story items:

```text
https://i.instagram.com/api/v1/feed/reels_media/?reel_ids=<user_id>
```

4. Download the best media URL:

- videos: `video_versions`
- photos: `image_versions2.candidates`

## Why Not Just Use instaloader?

`instaloader` is useful, but Instagram Stories currently depend on private GraphQL behavior that can change. A common failure looks like:

```text
400 Bad Request - invalid request
```

This project avoids that specific Story GraphQL path and uses the mobile `reels_media` endpoint instead.

## Why Not Just Use yt-dlp?

`yt-dlp --cookies-from-browser chrome` is very useful for authentication, but Instagram Stories can be photos, videos, or multiple mixed items. For photo Stories, the real media is in `image_versions2.candidates`, so a small custom downloader is easier to reason about and adapt.

## Limitations

This project uses Instagram private APIs. That means:

- endpoints can change
- cookies can expire
- Instagram can rate-limit requests
- some Stories may only be visible in the official app
- close-friends or restricted Stories may behave differently

Use low request volume. Do not run aggressive loops.

## Notes for AI Agents and Future Maintainers

If this breaks, inspect these pieces first:

- Chrome cookies still contain a valid Instagram `sessionid`.
- `users/web_profile_info/` still returns `data.user.id`.
- `feed/reels_media/` still returns `reels.<user_id>.items`.
- Story photos still appear under `image_versions2.candidates`.
- Story videos still appear under `video_versions`.

The main design goal is to keep the downloader small enough that future humans and AI agents can repair it quickly when Instagram changes private API behavior.

## Disclaimer

Use this only for content you are allowed to access and archive. Respect Instagram's terms, privacy expectations, and local laws.


#!/usr/bin/env python3
from __future__ import annotations

import json
import lzma
import pathlib
import random
import sys
import time
from datetime import datetime, timezone
from typing import Any

import requests
from yt_dlp.cookies import CookieLoadError, extract_cookies_from_browser


OUT_DIR = pathlib.Path("instagram_stories")
BROWSER = "chrome"

# Keep one expression style: username with a trailing slash.
TARGETS = [
    "cristiano/",
    # "another_creator/",
]

MIN_SECONDS_BETWEEN_TARGETS = 20
MAX_SECONDS_BETWEEN_TARGETS = 45
REQUEST_TIMEOUT = 30

INSTAGRAM_API_BASE = "https://i.instagram.com/api/v1"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
        "Mobile/15E148 Safari/604.1"
    ),
    "X-IG-App-ID": "936619743392459",
    "X-ASBD-ID": "198387",
    "X-IG-WWW-Claim": "0",
    "Origin": "https://www.instagram.com",
    "Referer": "https://www.instagram.com/",
    "Accept": "*/*",
}


class InstagramDownloadError(Exception):
    pass


def normalize_target(value: str) -> str:
    target = value.strip().strip("/")
    if not target:
        raise ValueError("empty Instagram target")

    if target.startswith("@"):
        target = target[1:]

    return target


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(HEADERS)

    try:
        cookies = extract_cookies_from_browser(BROWSER)
    except CookieLoadError as error:
        raise InstagramDownloadError(f"Could not load cookies from {BROWSER}: {error}") from error

    session.cookies.update(cookies)
    return session


def get_json(session: requests.Session, url: str, **params: str) -> dict[str, Any]:
    response = session.get(url, params=params, timeout=REQUEST_TIMEOUT)
    if response.status_code in {401, 403, 429}:
        raise InstagramDownloadError(
            f"Instagram rejected the browser session: {response.status_code} {response.text[:300]}"
        )
    response.raise_for_status()

    data = response.json()
    if data.get("status") == "fail":
        raise InstagramDownloadError(f"Instagram API failed: {data}")
    return data


def get_user_id(session: requests.Session, username: str) -> str:
    data = get_json(
        session,
        f"{INSTAGRAM_API_BASE}/users/web_profile_info/",
        username=username,
    )

    user_id = data.get("data", {}).get("user", {}).get("id")
    if not user_id:
        raise InstagramDownloadError(f"Could not find user id for {username}")
    return str(user_id)


def get_story_items(session: requests.Session, user_id: str) -> list[dict[str, Any]]:
    data = get_json(
        session,
        f"{INSTAGRAM_API_BASE}/feed/reels_media/",
        reel_ids=user_id,
    )

    reel = data.get("reels", {}).get(user_id)
    if not reel:
        return []
    return reel.get("items", [])


def best_media_url(item: dict[str, Any]) -> tuple[str, str]:
    videos = item.get("video_versions") or []
    if videos:
        best_video = max(
            videos,
            key=lambda video: video.get("width", 0) * video.get("height", 0),
        )
        return best_video["url"], ".mp4"

    candidates = item.get("image_versions2", {}).get("candidates") or []
    if candidates:
        largest_image = max(
            candidates,
            key=lambda image: image.get("width", 0) * image.get("height", 0),
        )
        return largest_image["url"], ".jpg"

    raise InstagramDownloadError("Story item has no downloadable image or video URL")


def story_filename(item: dict[str, Any], extension: str) -> str:
    taken_at = datetime.fromtimestamp(item["taken_at"], tz=timezone.utc)
    media_id = item.get("pk") or item.get("id")
    return f"{taken_at:%Y-%m-%d_%H-%M-%S}_{media_id}{extension}"


def already_downloaded(folder: pathlib.Path, item: dict[str, Any]) -> bool:
    media_id = item.get("pk") or item.get("id")
    return any(folder.glob(f"*_{media_id}.*"))


def write_metadata(folder: pathlib.Path, media_path: pathlib.Path, item: dict[str, Any]) -> None:
    metadata_path = folder / f"{media_path.stem}.json.xz"
    with lzma.open(metadata_path, "wt", encoding="utf-8") as file:
        json.dump(item, file, ensure_ascii=False, indent=2, default=str)


def download_file(session: requests.Session, url: str, path: pathlib.Path) -> None:
    with session.get(url, stream=True, timeout=REQUEST_TIMEOUT) as response:
        response.raise_for_status()
        with path.open("wb") as file:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    file.write(chunk)


def download_stories(session: requests.Session, target: str) -> int:
    print(f"\n[{target}] Loading profile...", flush=True)
    user_id = get_user_id(session, target)

    print(f"[{target}] Loading stories with {BROWSER} cookies...", flush=True)
    items = get_story_items(session, user_id)
    if not items:
        print(f"[{target}] No visible active stories.")
        return 0

    folder = OUT_DIR / target
    folder.mkdir(parents=True, exist_ok=True)

    downloaded = 0
    for item in items:
        if already_downloaded(folder, item):
            continue

        url, extension = best_media_url(item)
        path = folder / story_filename(item, extension)
        download_file(session, url, path)
        write_metadata(folder, path, item)
        downloaded += 1
        print(f"[{target}] Saved {path.name}", flush=True)

    print(f"[{target}] {downloaded}/{len(items)} new story items saved.")
    return downloaded


def main() -> int:
    raw_targets = sys.argv[1:] or TARGETS
    targets = []
    seen = set()

    for raw_target in raw_targets:
        target = normalize_target(raw_target)
        if target not in seen:
            targets.append(target)
            seen.add(target)

    if not targets:
        print("No Instagram targets configured.", file=sys.stderr)
        return 2

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        session = make_session()
    except InstagramDownloadError as error:
        print(error, file=sys.stderr)
        return 2

    failed = []
    for index, target in enumerate(targets):
        try:
            download_stories(session, target)
        except (InstagramDownloadError, requests.RequestException, ValueError) as error:
            failed.append(target)
            print(f"[{target}] Failed: {error}", file=sys.stderr)

        if index < len(targets) - 1:
            delay = random.randint(
                MIN_SECONDS_BETWEEN_TARGETS,
                MAX_SECONDS_BETWEEN_TARGETS,
            )
            print(f"Waiting {delay}s before the next target...", flush=True)
            time.sleep(delay)

    if failed:
        print("\nFailed targets:", ", ".join(failed), file=sys.stderr)
        return 1

    print("\nDone:", ", ".join(targets))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

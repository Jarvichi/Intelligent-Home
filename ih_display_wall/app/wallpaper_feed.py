"""Hourly scenic wallpaper feed for the wall TV (Bing homepage archive).

Writes one 1920x1080 JPEG plus a small JSON file. Same file names and JSON
fields as the old host script (house-wall-feed.jpg / house-wall-feed.json).
On any failure the last good image and JSON stay untouched.
"""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ARCHIVE_URL = "https://www.bing.com/HPImageArchive.aspx?format=js&idx=0&n=8&mkt=en-GB"
BASE_URL = "https://www.bing.com"
USER_AGENT = "IntelligentHome-WallDisplay-Wallpaper/1.0"
IMAGE_NAME = "house-wall-feed.jpg"
META_NAME = "house-wall-feed.json"


def fetch(url, timeout=25):
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout) as r:
        return r.read()


def choose(images, now=None):
    if not images:
        raise ValueError("wallpaper feed returned no images")
    now = now or datetime.now(timezone.utc)
    return images[(int(now.timestamp()) // 3600) % len(images)]


def update(out_dir, archive_url=ARCHIVE_URL, base_url=BASE_URL, now=None, force=False):
    out_dir = Path(out_dir)
    image_path = out_dir / IMAGE_NAME
    meta_path = out_dir / META_NAME
    archive = json.loads(fetch(archive_url))
    image = choose(archive.get("images", []), now)
    key = image.get("hsh") or image.get("urlbase") or image.get("url")
    if not force and image_path.exists() and meta_path.exists():
        try:
            if json.loads(meta_path.read_text()).get("key") == key:
                return "unchanged"
        except (OSError, ValueError):
            pass
    remote = urljoin(base_url, image["url"])
    body = fetch(remote)
    if len(body) < 100_000 or not body.startswith(b"\xff\xd8") or not body.endswith(b"\xff\xd9"):
        raise ValueError("wallpaper download was not a complete JPEG")
    out_dir.mkdir(parents=True, exist_ok=True)
    image_tmp = out_dir / (IMAGE_NAME + ".tmp")
    meta_tmp = out_dir / (META_NAME + ".tmp")
    image_tmp.write_bytes(body)
    meta_tmp.write_text(json.dumps({
        "key": key,
        "title": image.get("title", ""),
        "copyright": image.get("copyright", ""),
        "source": remote,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }, ensure_ascii=False, indent=2) + "\n")
    os.replace(image_tmp, image_path)
    os.replace(meta_tmp, meta_path)
    return "updated %d bytes: %s" % (len(body), image.get("title", "untitled"))


def run_loop(out_dir, interval=900, log=print, stop=None):
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            log(update(out_dir))
        except Exception as error:  # keep the last good image
            log("wallpaper feed kept last good image: %s" % error)
        stop.wait(interval)


def start(out_dir, interval=900):
    t = threading.Thread(target=run_loop, args=(out_dir, interval), daemon=True)
    t.start()
    return t

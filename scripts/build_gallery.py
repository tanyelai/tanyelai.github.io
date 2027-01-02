#!/usr/bin/env python3
"""Build seen.html from data/photos.json, add new frames, or prune hidden ones.

The site stays plain static HTML with no runtime dependency: edit data/photos.json
(for example set "show": false to hide a frame, reorder entries, or edit a caption)
and run this script to regenerate seen.html.

    python3 scripts/build_gallery.py
    python3 scripts/build_gallery.py --add ~/Desktop/new.jpg --caption "Morning light"
    python3 scripts/build_gallery.py --prune
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import shutil
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_PATH = os.path.join(ROOT, "data", "photos.json")
OUT_PATH = os.path.join(ROOT, "seen.html")
FULL_DIR = os.path.join(ROOT, "assets", "gallery", "full")
THUMB_DIR = os.path.join(ROOT, "assets", "gallery", "thumb")

ASSET_VERSION = 26
THUMB_MAX_EDGE = 1600
THUMB_QUALITY = 90

MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


def format_date(iso_date: str) -> str:
    if not iso_date:
        return ""
    parts = iso_date.split("-")
    if len(parts) >= 2:
        try:
            year = int(parts[0])
            month = int(parts[1])
            if 1 <= month <= 12:
                return f"{MONTHS[month - 1]} {year}"
        except ValueError:
            pass
    return iso_date


def format_exif(photo: dict) -> str:
    bits = []
    if photo.get("camera"):
        bits.append(str(photo["camera"]))
    if photo.get("aperture"):
        bits.append(str(photo["aperture"]))
    if photo.get("shutter"):
        bits.append(str(photo["shutter"]))
    if photo.get("iso"):
        bits.append(f"ISO {photo['iso']}")
    return " · ".join(bits)


def find_cwebp() -> str:
    found = shutil.which("cwebp")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/cwebp", "/usr/local/bin/cwebp"):
        if os.path.exists(candidate):
            return candidate
    raise RuntimeError("cwebp not found on PATH; install webp (brew install webp).")


def jpeg_dimensions(path: str) -> tuple[int, int]:
    with open(path, "rb") as f:
        data = f.read()
    if data[:2] == b"\xff\xd8":
        i = 2
        n = len(data)
        while i < n:
            if data[i] != 0xFF:
                break
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            length = struct.unpack(">H", data[i:i + 2])[0]
            if marker in (
                0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
            ):
                h, w = struct.unpack(">HH", data[i + 3:i + 7])
                return w, h
            i += length
    out = subprocess.check_output(
        ["sips", "-g", "pixelWidth", "-g", "pixelHeight", path],
        text=True,
    )
    w = h = None
    for line in out.splitlines():
        if "pixelWidth:" in line:
            w = int(line.split(":", 1)[1].strip())
        elif "pixelHeight:" in line:
            h = int(line.split(":", 1)[1].strip())
    if not w or not h:
        raise RuntimeError(f"Could not read dimensions of {path}")
    return w, h


def read_sips_date(path: str) -> str:
    try:
        out = subprocess.check_output(["sips", "-g", "creation", path], text=True)
        for line in out.splitlines():
            if "creation:" in line:
                val = line.split(":", 1)[1].strip()
                if val and val != "<nil>":
                    date_part = val.split()[0].replace(":", "-")
                    if len(date_part) == 10 and date_part[4] == "-":
                        return date_part
    except Exception:
        pass
    return datetime.date.today().isoformat()


def make_thumb(src: str, dst: str, w: int, h: int) -> None:
    cwebp = find_cwebp()
    cmd = [cwebp, "-quiet", "-q", str(THUMB_QUALITY), "-m", "5", "-sharp_yuv", "-metadata", "icc"]
    if max(w, h) > THUMB_MAX_EDGE:
        if w >= h:
            cmd += ["-resize", str(THUMB_MAX_EDGE), "0"]
        else:
            cmd += ["-resize", "0", str(THUMB_MAX_EDGE)]
    cmd += [src, "-o", dst]
    subprocess.run(cmd, check=True)


def load_photos() -> list[dict]:
    with open(DATA_PATH, encoding="utf-8") as f:
        return json.load(f)


def save_photos(photos: list[dict]) -> None:
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(photos, f, indent=2, ensure_ascii=False)
        f.write("\n")


def add_photos(paths: list[str], caption: str, date_override: str | None, camera: str | None) -> None:
    photos = load_photos()
    existing_ids = {p["id"] for p in photos}
    os.makedirs(FULL_DIR, exist_ok=True)
    os.makedirs(THUMB_DIR, exist_ok=True)

    added = []
    for src in paths:
        if not os.path.isfile(src):
            raise FileNotFoundError(src)
        ext = os.path.splitext(src)[1].lower() or ".jpg"
        if ext == ".jpeg":
            ext = ".jpg"
        dstr = date_override or read_sips_date(src)
        n = 1
        while f"{dstr}-{n:02d}" in existing_ids:
            n += 1
        pid = f"{dstr}-{n:02d}"
        existing_ids.add(pid)

        full_name = f"{pid}{ext}"
        thumb_name = f"{pid}.webp"
        full_dst = os.path.join(FULL_DIR, full_name)
        thumb_dst = os.path.join(THUMB_DIR, thumb_name)

        shutil.copy2(src, full_dst)
        w, h = jpeg_dimensions(full_dst)
        make_thumb(full_dst, thumb_dst, w, h)

        rec = {
            "id": pid,
            "file": full_name,
            "thumb": thumb_name,
            "width": w,
            "height": h,
            "date": dstr,
            "caption": caption.strip(),
            "camera": camera,
            "aperture": None,
            "shutter": None,
            "iso": None,
            "show": True,
        }
        added.append(rec)
        print(f"Added {pid} ({w}x{h})")

    photos = added + photos
    save_photos(photos)


def prune_hidden() -> None:
    photos = load_photos()
    kept_full = {p["file"] for p in photos if p.get("show", True)}
    kept_thumb = {p["thumb"] for p in photos if p.get("show", True)}
    removed = 0
    for directory, kept in ((FULL_DIR, kept_full), (THUMB_DIR, kept_thumb)):
        if not os.path.isdir(directory):
            continue
        for name in sorted(os.listdir(directory)):
            if name.startswith("."):
                continue
            if name not in kept:
                os.remove(os.path.join(directory, name))
                removed += 1
    print(f"Pruned {removed} hidden/unreferenced image file(s).")


def thumb_pixel_width(w: int, h: int) -> int:
    if max(w, h) <= THUMB_MAX_EDGE:
        return w
    if w >= h:
        return THUMB_MAX_EDGE
    return max(1, round(w * THUMB_MAX_EDGE / h))


def render_figure(p: dict, idx: int, in_pair: bool, indent: str) -> str:
    w = int(p["width"])
    h = int(p["height"])
    ar_num = w / h
    ar = f"{ar_num:.4f}"
    caption = (p.get("caption") or "").strip()
    date_label = format_date(p.get("date") or "")
    exif_label = format_exif(p)

    alt = (p.get("alt") or "").strip() or caption or (f"Photograph, {date_label}" if date_label else "Photograph")
    attrs = [
        'class="frame"',
        f'style="--ar:{ar}"',
        f'data-id="{html.escape(p["id"], quote=True)}"',
    ]
    if date_label:
        attrs.append(f'data-date="{html.escape(date_label, quote=True)}"')
    if exif_label:
        attrs.append(f'data-exif="{html.escape(exif_label, quote=True)}"')

    full_url = f'/assets/gallery/full/{html.escape(p["file"], quote=True)}'
    thumb_url = f'/assets/gallery/thumb/{html.escape(p["thumb"], quote=True)}'
    tw = thumb_pixel_width(w, h)
    if tw < w:
        if in_pair:
            sizes = "(max-width: 560px) 96vw, (max-width: 1088px) 48vw, 520px"
        elif ar_num >= 1.65:
            sizes = "(max-width: 1088px) 96vw, 1040px"
        else:
            sizes = "(max-width: 560px) 96vw, (max-width: 900px) 48vw, 480px"
        srcset = f' srcset="{thumb_url} {tw}w, {full_url} {w}w" sizes="{sizes}"'
    else:
        srcset = ""

    loading = 'fetchpriority="high"' if idx < 3 else ('decoding="async"' if idx < 6 else 'loading="lazy" decoding="async"')
    cap_html = f'\n{indent}  <figcaption class="vh">{html.escape(caption)}</figcaption>' if caption else ""

    return (
        f'{indent}<figure {" ".join(attrs)}>\n'
        f'{indent}  <a class="frame-open" href="{full_url}">'
        f'<img src="{thumb_url}"{srcset} '
        f'alt="{html.escape(alt, quote=True)}" width="{w}" height="{h}" {loading}></a>'
        f'{cap_html}\n'
        f'{indent}</figure>'
    )


def build_html() -> None:
    photos = load_photos()
    visible = [p for p in photos if p.get("show", True)]

    missing = []
    for p in visible:
        full_path = os.path.join(FULL_DIR, p["file"])
        thumb_path = os.path.join(THUMB_DIR, p["thumb"])
        if not os.path.isfile(full_path):
            missing.append(full_path)
        if not os.path.isfile(thumb_path):
            missing.append(thumb_path)

    if missing:
        raise FileNotFoundError(f"Missing {len(missing)} gallery file(s), e.g. {missing[0]}")

    # Group consecutive frames that share a non-empty "pair" key into locked
    # diptych/triptych containers so related shots stay side by side.
    blocks = []
    i = 0
    n = len(visible)
    while i < n:
        pair_key = (visible[i].get("pair") or "").strip()
        if pair_key:
            j = i + 1
            while j < n and (visible[j].get("pair") or "").strip() == pair_key:
                j += 1
            if j - i > 1:
                group = visible[i:j]
                total_ar = sum(int(p["width"]) / int(p["height"]) for p in group)
                cls = "pair pair--wide" if total_ar > 3.2 else "pair"
                inner = "\n".join(
                    render_figure(p, i + k, True, "        ")
                    for k, p in enumerate(group)
                )
                blocks.append(
                    f'      <div class="{cls}" style="--ar:{total_ar:.4f}" data-pair="{html.escape(pair_key, quote=True)}">\n'
                    f'{inner}\n'
                    f'      </div>'
                )
                i = j
                continue
        blocks.append(render_figure(visible[i], i, False, "      "))
        i += 1

    body_frames = "\n".join(blocks)
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>World through my eyes · Toygar Tanyel</title>
<meta name="description" content="World through my eyes — photographs by Toygar Tanyel.">
<meta name="author" content="Toygar Tanyel">
<link rel="canonical" href="https://tanyelai.github.io/seen">
<meta property="og:title" content="World through my eyes · Toygar Tanyel">
<meta property="og:description" content="Things I stopped to look at along the way.">
<meta property="og:type" content="website">
<meta property="og:url" content="https://tanyelai.github.io/seen">
<meta property="og:image" content="https://tanyelai.github.io/assets/og.png?v=4">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Toygar Tanyel">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="World through my eyes · Toygar Tanyel">
<meta name="twitter:image" content="https://tanyelai.github.io/assets/og.png?v=4">
<link rel="icon" href="/assets/favicon.png?v=4" type="image/png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:ital,wght@0,400..600;1,400&family=Newsreader:ital,opsz,wght@0,6..72,400..600;1,6..72,400..500&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/assets/style.css?v={ASSET_VERSION}">
<script>try{{var d=document.documentElement,t=localStorage.getItem("theme"),l=localStorage.getItem("lang");if(t)d.setAttribute("data-theme",t);if(l)d.setAttribute("data-lang",l)}}catch(e){{}}</script>
</head>
<body>

<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" style="position:absolute;width:0;height:0;overflow:hidden">
  <symbol id="i-scholar" viewBox="0 0 24 24"><path d="M2.5 9.5 12 4.5l9.5 5-9.5 5z"/><path d="M6.5 11.8v4.4c0 1.4 2.5 2.8 5.5 2.8s5.5-1.4 5.5-2.8v-4.4"/><path d="M21.5 9.5v5"/></symbol>
  <symbol id="i-github" viewBox="0 0 16 16"><path fill="currentColor" stroke="none" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"/></symbol>
  <symbol id="i-linkedin" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18" rx="3.5"/><path d="M8 10.5V17"/><circle cx="8" cy="7.3" r="0.7" fill="currentColor"/><path d="M12 17v-6.5"/><path d="M12 13.4c0-1.7 1.1-2.9 2.6-2.9s2.4 1.1 2.4 2.9V17"/></symbol>
  <symbol id="i-mail" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3.8 6.6 12 13l8.2-6.4"/></symbol>
</svg>

<header class="site-head">
  <div class="col site-head-inner">
    <a class="site-home" href="/" aria-label="Home" title="Home">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
           stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M3.6 10.6 12 3.8l8.4 6.8"></path>
        <path d="M5.9 9v10.4a.9.9 0 0 0 .9.9h3.5v-5.6h3.4v5.6h3.5a.9.9 0 0 0 .9-.9V9"></path>
      </svg>
    </a>
    <nav class="site-nav" aria-label="Site">
      <a href="/research">Research</a>
      <a href="/publications">Publications</a>
      <a href="/path">Path</a>
      <a href="/essays/">Essays</a>
      <a href="/cv.pdf">CV</a>
    </nav>
    <span class="nav-tools">
      <button class="toggle theme-toggle" type="button" aria-label="Switch to the dark theme">
        <svg class="moon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <path d="M20.8 13.6A8.6 8.6 0 1 1 10.4 3.2a6.7 6.7 0 0 0 10.4 10.4z"></path>
        </svg>
        <svg class="sun" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="4.1"></circle>
          <path d="M12 2.2v2.1M12 19.7v2.1M4.5 4.5l1.5 1.5M18 18l1.5 1.5M2.2 12h2.1M19.7 12h2.1M4.5 19.5L6 18M18 6l1.5-1.5"></path>
        </svg>
      </button>
    </span>
  </div>
</header>

<main>
  <div class="col page-top">
    <h1 class="page-title">World through my eyes</h1>
    <blockquote class="photo-epigraph">
      <p>A photograph is a secret about a secret. The more it tells you the less you know.</p>
      <footer>Diane Arbus</footer>
    </blockquote>
  </div>

  <div class="wide">
    <div class="gallery" aria-label="Photographs">
{body_frames}
    </div>
  </div>
</main>

<footer class="site-foot">
  <div class="col site-foot-inner">
    <span class="foot-links"><a href="/">Toygar Tanyel</a><span class="foot-sep" aria-hidden="true">&middot;</span><a href="/seen" aria-current="page">World through my eyes</a></span>
    <span class="contact-row">
      <a class="icon-link" href="mailto:contact.toygar@gmail.com" aria-label="Email" title="Email"><svg class="icon" aria-hidden="true"><use href="#i-mail"></use></svg></a>
      <a class="icon-link" href="https://scholar.google.com/citations?user=Nj5PIzcAAAAJ" rel="external noopener" aria-label="Google Scholar" title="Google Scholar"><svg class="icon" aria-hidden="true"><use href="#i-scholar"></use></svg></a>
      <a class="icon-link" href="https://github.com/tanyelai" rel="external noopener" aria-label="GitHub" title="GitHub"><svg class="icon" aria-hidden="true"><use href="#i-github"></use></svg></a>
      <a class="icon-link" href="https://linkedin.com/in/toygar-tanyel" rel="external noopener" aria-label="LinkedIn" title="LinkedIn"><svg class="icon" aria-hidden="true"><use href="#i-linkedin"></use></svg></a>
    </span>
  </div>
</footer>

<script src="/assets/site.js?v={ASSET_VERSION}" defer></script>

</body>
</html>
"""
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Wrote {OUT_PATH} with {len(visible)} photograph(s) (out of {len(photos)} in data/photos.json).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build seen.html from data/photos.json.")
    parser.add_argument("--add", nargs="+", metavar="FILE", help="Add one or more full-res photos to the top of the gallery.")
    parser.add_argument("--caption", default="", help="Caption for newly added photo(s).")
    parser.add_argument("--date", default=None, help="Capture date override (YYYY-MM-DD) for --add.")
    parser.add_argument("--camera", default=None, help="Camera name for --add.")
    parser.add_argument("--prune", action="store_true", help="Delete image files for entries marked show: false.")
    args = parser.parse_args()

    if args.add:
        add_photos(args.add, args.caption, args.date, args.camera)
    if args.prune:
        prune_hidden()
    build_html()


if __name__ == "__main__":
    main()

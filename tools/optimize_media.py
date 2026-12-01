#!/usr/bin/env python3
"""Optimise the images and GIFs the site's pages use, and point the pages at them.

What it does, for every page except the template demo pages:
  * <img> PNG/JPG/JFIF  -> WebP resized to how big it is shown, with width/height set
  * gallery links       -> a 1920px WebP for the lightbox
  * GIFs                -> muted, looping H.264 MP4 that loads when scrolled into view,
                           with a WebP poster frame
  * <video> files       -> re-encoded to 1280px wide if that makes them smaller,
                           preload="none" and a poster frame
  * YouTube iframes     -> loading="lazy"
Everything goes into media/, mirroring the folders under images/. The originals are not
touched. Commented-out HTML is left exactly as it is.

Needs Python 3 with Pillow, and ffmpeg/ffprobe on PATH. Safe to re-run: existing outputs
are reused, and pages that were already converted are not converted again.

Usage: python3 tools/optimize_media.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "media"
SKIP_PAGES = {"elements.html", "no-sidebar.html", "right-sidebar.html"}  # template demos
IMG_EXT = {".png", ".jpg", ".jpeg", ".jfif"}

# Display widths (CSS px x2 for high-density screens), by the class of the wrapper.
W_THUMB = 800      # gallery thumbnails and homepage project tiles
W_BANNER = 1600    # full-width banners and spotlights
W_PORTRAIT = 600   # round portrait in the homepage banner
W_FULL = 1920      # lightbox images
W_VIDEO = 1280

os.chdir(ROOT)


def slug_path(src, suffix, ext):
    """images/projects/x/Foo Bar (1).PNG -> media/projects/x/foo-bar-1-800.webp"""
    rel = urllib.parse.unquote(src)
    rel = rel[len("images/"):] if rel.startswith("images/") else rel
    folder, name = os.path.split(rel)
    base = os.path.splitext(name)[0].lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return f"{OUT}/{folder}/{base}{suffix}.{ext}" if folder else f"{OUT}/{base}{suffix}.{ext}"


def webp(src, width, q=80):
    """Write a WebP no wider than `width`; return (path, w, h)."""
    dst = slug_path(src, f"-{width}", "webp")
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        im = ImageOps.exif_transpose(Image.open(urllib.parse.unquote(src)))
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        im.save(dst, "WEBP", quality=q, method=5)
    with Image.open(dst) as im:
        return dst, im.width, im.height


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height", "-of", "json", path],
        capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    return s["width"], s["height"]


def poster_for(video_src, dst_video):
    poster = dst_video.rsplit(".", 1)[0] + "-poster.webp"
    if not os.path.exists(poster):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video_src, "-frames:v", "1",
                        "-vf", f"scale='min({W_THUMB},iw)':-2", "-c:v", "libwebp",
                        "-quality", "75", poster], check=True)
    return poster


def gif_to_mp4(src):
    """GIF -> silent looping MP4 + poster; return (mp4, poster, w, h)."""
    path = urllib.parse.unquote(src)
    dst = slug_path(src, "", "mp4")
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-an", "-movflags", "+faststart",
                        "-vf", f"scale='trunc(min({W_VIDEO},iw)/2)*2':-2,format=yuv420p",
                        "-c:v", "libx264", "-preset", "slow", "-crf", "27", dst], check=True)
    w, h = probe(dst)
    return dst, poster_for(dst, dst), w, h


def reencode_video(src):
    """Existing MP4 -> 1280px H.264 if that is smaller; return (mp4, poster)."""
    path = urllib.parse.unquote(src)
    dst = slug_path(src, "", "mp4")
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-movflags", "+faststart",
                        "-vf", f"scale='trunc(min({W_VIDEO},iw)/2)*2':-2,format=yuv420p",
                        "-c:v", "libx264", "-preset", "slow", "-crf", "26",
                        "-c:a", "aac", "-b:a", "128k", dst], check=True)
        if os.path.getsize(dst) >= os.path.getsize(path):
            shutil.copyfile(path, dst)  # re-encoding didn't help; keep the original bytes
    return dst, poster_for(dst, dst)


def attr(tag, name):
    m = re.search(rf'\b{name}="([^"]*)"', tag)
    return m.group(1) if m else None


def set_attr(tag, name, value):
    """Set or replace an attribute on an opening tag string."""
    if value is None:
        return re.sub(rf'\s+{name}="[^"]*"', "", tag)
    if re.search(rf'\b{name}="[^"]*"', tag):
        return re.sub(rf'\b{name}="[^"]*"', f'{name}="{value}"', tag, count=1)
    return re.sub(r"\s*/?>$", f' {name}="{value}"' + (" />" if tag.rstrip().endswith("/>") else ">"), tag)


def drop_dupe_attrs(tag):
    seen, out = set(), tag
    for m in list(re.finditer(r'\s+([a-z-]+)="[^"]*"', tag)):
        if m.group(1) in seen:
            out = out.replace(m.group(0), "", 1)
        seen.add(m.group(1))
    return out


def is_local(src):
    return src and not re.match(r"^(https?:|data:|//)", src)


def ext_of(src):
    return os.path.splitext(urllib.parse.unquote(src))[1].lower()


def width_for(context):
    if "overlayed" in context and "main" not in context:
        return W_PORTRAIT
    if "image2" in context:
        return W_THUMB
    return W_BANNER


def convert_segment(seg, state):
    """Rewrite one non-comment stretch of HTML."""

    # GIF inside a gallery link: the link opened the GIF in the lightbox, which can't show
    # video, so the tile becomes a plain looping video.
    def gallery_gif(m):
        a_open, img = m.group(1), m.group(2)
        src = attr(img, "src")
        if not (is_local(src) and ext_of(src) == ".gif"):
            return m.group(0)
        mp4, poster, w, h = gif_to_mp4(src)
        cls = attr(a_open, "class")
        state["lazy_video"] = True
        return (f'<span class="{cls} is-video"><video class="lazy-video" data-src="{mp4}" '
                f'poster="{poster}" width="{w}" height="{h}" muted loop playsinline '
                f'preload="none"></video></span>')

    seg = re.sub(r'(<a\b[^>]*class="image2[^"]*"[^>]*>)\s*(<img\b[^>]*>)\s*</a>', gallery_gif, seg)

    # Gallery links that open a local image in the lightbox -> 1920px WebP.
    def gallery_href(m):
        tag = m.group(0)
        href = attr(tag, "href")
        if is_local(href) and ext_of(href) in IMG_EXT:
            full, _, _ = webp(href, W_FULL, q=82)
            tag = set_attr(tag, "href", full)
        return tag

    seg = re.sub(r'<a\b[^>]*class="image2[^"]*"[^>]*>', gallery_href, seg)

    # Every remaining <img>.
    def img(m):
        tag = m.group(0)
        src = attr(tag, "src")
        if not is_local(src) or src.startswith(OUT + "/"):
            return tag
        before = seg[max(0, m.start() - 300):m.start()]
        wrappers = re.findall(r'<(?:a|span|div)\b[^>]*class="([^"]*)"', before)
        context = wrappers[-1] if wrappers else ""
        e = ext_of(src)
        if e == ".gif":
            # A GIF used as a big spotlight image: keep a still <img> (the template reads it
            # as the section background) and lay a looping video over it.
            mp4, poster, w, h = gif_to_mp4(src)
            with Image.open(poster) as pim:  # the still is hidden behind the video anyway
                big, bw, bh = poster, pim.width, pim.height
            state["lazy_video"] = True
            state["spotlight_gif"] = True
            still = set_attr(set_attr(set_attr(tag, "src", big), "width", str(bw)), "height", str(bh))
            return (still + f'<video class="lazy-video" data-src="{mp4}" poster="{poster}" '
                    f'width="{w}" height="{h}" muted loop playsinline preload="none"></video>')
        if e not in IMG_EXT or "/accolades/" in src:
            return tag  # accolade logos are small already
        new, w, h = webp(src, width_for(context))
        tag = set_attr(tag, "src", new)
        tag = set_attr(tag, "width", str(w))
        tag = set_attr(tag, "height", str(h))
        if state["first_img"]:
            # The first picture on the page is above the fold: load it straight away.
            tag = set_attr(tag, "loading", None)
            tag = set_attr(tag, "fetchpriority", "high")
            state["first_img"] = False
        else:
            tag = set_attr(tag, "loading", "lazy")
        return drop_dupe_attrs(tag)

    seg = re.sub(r"<img\b[^>]*>", img, seg)

    # Existing video files.
    def video(m):
        tag = m.group(0)
        src = attr(tag, "src")
        if not is_local(src) or src.startswith(OUT + "/") or "lazy-video" in tag:
            return tag
        mp4, poster = reencode_video(src)
        tag = set_attr(tag, "src", mp4)
        tag = set_attr(tag, "poster", poster)
        tag = set_attr(tag, "preload", "none")
        return tag

    seg = re.sub(r"<video\b[^>]*>", video, seg)

    # YouTube embeds: don't load the player until it's near the screen.
    seg = re.sub(r"<iframe\b(?![^>]*\bloading=)", '<iframe loading="lazy"', seg)
    return seg


def convert_page(path):
    html = open(path, encoding="utf-8").read()
    html = html.replace('src="iimages/', 'src="images/').replace('href="iimages/', 'href="images/')
    state = {"first_img": True, "lazy_video": False, "spotlight_gif": False}
    parts = re.split(r"(<!--.*?-->)", html, flags=re.S)
    parts = [p if p.startswith("<!--") else convert_segment(p, state) for p in parts]
    html = "".join(parts)

    if state["spotlight_gif"]:
        # Mark the spotlight section and its image wrapper so media.css can place the video.
        html = re.sub(r'(<section\b[^>]*class="spotlight[^"]*)("[^>]*>\s*<span class="image[^"]*main)(")(>\s*<img\b[^>]*>\s*<video class="lazy-video")',
                      r'\1 has-video\2 has-video\3\4', html)
    if "media.css" not in html:
        html = html.replace('<link rel="stylesheet" href="assets/css/main.css" />',
                            '<link rel="stylesheet" href="assets/css/main.css" />\n\t<link rel="stylesheet" href="assets/css/media.css" />', 1)
    if state["lazy_video"] and "lazy-video.js" not in html:
        html = html.replace("</body>", '\t<script src="assets/js/lazy-video.js"></script>\n</body>', 1)
    # The lazysizes tag pointed at a placeholder path and 404'd on every visit.
    html = re.sub(r'\s*<script src="path/to/lazysizes\.min\.js" async></script>', "", html)
    open(path, "w", encoding="utf-8").write(html)


def main():
    pages = sorted(p for p in os.listdir(".") if p.endswith(".html") and p not in SKIP_PAGES)
    for p in pages:
        print("converting", p, flush=True)
        convert_page(p)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Turn a new screenshot or gameplay clip into the files the site uses, and print the
lines to paste into _data/projects.yml.

  Screenshot -> <name>-800.webp (gallery thumbnail) and <name>-1920.webp (lightbox)
  Clip       -> <name>.mp4 (H.264, no audio, at most 1280px wide, starts fast on the web)
                and <name>-poster.webp (first frame, shown until the clip loads)

Files go into media/projects/<folder>/, next to that project's other media.
Needs Python 3 with Pillow, and ffmpeg on PATH for clips.

Usage:
  python3 tools/add_media.py image <file> <folder> [name]
  python3 tools/add_media.py clip  <file> <folder> [name] [--start 12.5] [--length 8]

  <folder> is the project's media folder, e.g. holyhell or autogunheroes.
  [name] defaults to the file's name in lower case with dashes.
  --start and --length cut a section of a longer recording (in seconds).

Then paste the printed lines under that project's `gallery:`, or use the clip lines as
its `loop:` to make it the clip on the home page and at the top of the project page.
"""
import argparse
import os
import re
import subprocess
import sys

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THUMB, FULL, VIDEO_W = 800, 1920, 1280


def slug(path):
    base = os.path.splitext(os.path.basename(path))[0].lower()
    return re.sub(r"[^a-z0-9]+", "-", base).strip("-")


def save_webp(im, width, dst, q=80):
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.save(dst, "WEBP", quality=q, method=6)
    return im.size


def image(args, out, name):
    im = ImageOps.exif_transpose(Image.open(args.file)).convert("RGB")
    w, h = save_webp(im, THUMB, f"{out}/{name}-{THUMB}.webp")
    save_webp(im, FULL, f"{out}/{name}-{FULL}.webp")
    rel = os.path.relpath(out, ROOT)
    print(f"  - full: {rel}/{name}-{FULL}.webp\n    src: {rel}/{name}-{THUMB}.webp\n    w: {w}\n    h: {h}")


def clip(args, out, name):
    mp4, poster = f"{out}/{name}.mp4", f"{out}/{name}-poster.webp"
    cut = (["-ss", str(args.start)] if args.start else []) + (["-t", str(args.length)] if args.length else [])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cut, "-i", args.file, "-an",
                    "-vf", f"scale='min({VIDEO_W},iw)':-2", "-c:v", "libx264", "-preset", "slow",
                    "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4], check=True)
    frame = f"{out}/{name}-poster.png"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", mp4, "-frames:v", "1", frame], check=True)
    im = Image.open(frame).convert("RGB")
    w, h = im.size
    save_webp(im, VIDEO_W, poster, q=75)
    os.remove(frame)
    rel = os.path.relpath(out, ROOT)
    print(f"# In `gallery:`\n  - clip: {rel}/{name}.mp4\n    poster: {rel}/{name}-poster.webp\n    w: {w}\n    h: {h}")
    print(f"# Or as the project's `loop:`\n  loop:\n    src: {rel}/{name}.mp4\n    poster: {rel}/{name}-poster.webp\n    w: {w}\n    h: {h}")
    print(f"# {os.path.getsize(mp4) // 1024} KB", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["image", "clip"])
    ap.add_argument("file")
    ap.add_argument("folder")
    ap.add_argument("name", nargs="?")
    ap.add_argument("--start", type=float)
    ap.add_argument("--length", type=float)
    args = ap.parse_args()
    out = os.path.join(ROOT, "media", "projects", args.folder)
    os.makedirs(out, exist_ok=True)
    name = args.name or slug(args.file)
    (image if args.kind == "image" else clip)(args, out, name)


if __name__ == "__main__":
    main()

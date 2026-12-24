#!/usr/bin/env python3
"""Generate all derived icon assets from assets/elnino-shortcut-logo.webp at
build time.

The master artwork is a square badge inset in a larger noisy/transparent
canvas (1024x1024, badge roughly at [150,150]-[880,880]). Every generated
asset is cropped tight to that badge first, so it fills the tile instead of
floating in a sea of padding, then resized down with a small LANCZOS-safe
margin to match the look of a normal app icon.

Outputs:
  assets/icon0.png                        PS5 homescreen icon (512x512)
  assets/icon.ico                         Windows .exe icon (16-256px)

Run via `make icons`. Requires Pillow (with WebP support).
"""
import os
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MASTER = os.path.join(ROOT, "assets", "elnino-shortcut-logo.webp")
ICON0 = os.path.join(ROOT, "assets", "icon0.png")
ICON_ICO = os.path.join(ROOT, "assets", "icon.ico")

# The badge's bounding box within the 1024x1024 master canvas, found by
# eroding away the sparse background grain and measuring what's left.
BADGE_BOX = (150, 150, 880, 880)
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]


def load_badge():
    try:
        from PIL import Image
    except ImportError:
        sys.exit(
            "Error: Pillow is required to generate icons (pip install Pillow).\n"
            "  It must be built with WebP support to read the master artwork."
        )
    master = Image.open(MASTER).convert("RGBA")
    return master.crop(BADGE_BOX)


def render(badge, size):
    from PIL import Image
    return badge.resize((size, size), Image.LANCZOS)


def build_ico(pngs):
    """Assemble PNG blobs into a Windows .ico (Vista+ PNG-in-ICO format)."""
    import io
    header = struct.pack("<HHH", 0, 1, len(pngs))
    entries = b""
    blobs = []
    for size, im in pngs:
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        blobs.append(buf.getvalue())
    offset = 6 + 16 * len(pngs)
    for (size, _im), data in zip(pngs, blobs):
        w = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", w, w, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return header + entries + b"".join(blobs)


def main():
    badge = load_badge()

    icon0 = render(badge, 512)
    icon0.save(ICON0)

    pngs = [(size, render(badge, size)) for size in ICO_SIZES]
    with open(ICON_ICO, "wb") as f:
        f.write(build_ico(pngs))

    print("Generated icon assets from assets/elnino-shortcut-logo.webp:")
    for path in (ICON0, ICON_ICO):
        print(f"  {os.path.relpath(path, ROOT)} ({os.path.getsize(path)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

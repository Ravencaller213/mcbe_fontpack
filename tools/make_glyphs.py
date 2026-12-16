#!/usr/bin/env python3
"""Rasterize a TTF/OTF into Bedrock glyph pages (font/glyph_XX.png, 256x256 RGBA,
16x16 grid of 16px cells -- the format used by vanilla's texts/ja_JP/font/).

Requires Pillow (pip install pillow).
"""
import argparse
import sys
from pathlib import Path

LATIN_PAGES = (
    [f"{i:02X}" for i in range(0x00, 0x04)]      # Latin, Greek, Cyrillic-adjacent
    + [f"{i:02X}" for i in range(0x20, 0x23)]    # punctuation, currency, arrows/math
    + [f"{i:02X}" for i in range(0x25, 0x27)]    # box drawing, symbols
)


def resolve_pages(spec):
    if spec in (None, "latin"):
        return LATIN_PAGES
    if spec == "all":
        return [f"{i:02X}" for i in range(256)]
    return [str(p).upper().zfill(2) for p in spec]


def render_page(font, page_hex, cell=16, baseline_frac=0.82):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (cell * 16, cell * 16), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    base = int(page_hex, 16) << 8
    drew = False
    for idx in range(256):
        cp = base + idx
        if 0xD800 <= cp <= 0xDFFF or cp < 0x20 or 0x7F <= cp < 0xA0:
            continue
        ch = chr(cp)
        try:
            bbox = font.getbbox(ch)
            if bbox is None or bbox[2] - bbox[0] <= 0 or bbox[3] - bbox[1] <= 0:
                continue
            x0, y0 = (idx % 16) * cell, (idx // 16) * cell
            # left-align (engine derives advance from the pixels); anchor baseline in the cell
            draw.text((x0 - bbox[0], y0 + int(cell * baseline_frac)), ch, font=font,
                      fill=(255, 255, 255, 255), anchor="ls")
        except (RuntimeError, OSError, ValueError):
            continue  # codepoint the font/shaper can't render: leave the cell empty
        drew = True
    return img if drew else None


def rasterize(ttf, out_dir, pixel_size=12, pages=None, ascii8=False, cell=16):
    """pixel_size is expressed for a 16px cell and scaled up for larger cells (cell=32/64 = HD pages; unverified in-engine)."""
    from PIL import Image, ImageDraw, ImageFont
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    scale = cell / 16
    font = ImageFont.truetype(str(ttf), max(1, round(pixel_size * scale)), layout_engine=ImageFont.Layout.BASIC)
    written = []
    for p in resolve_pages(pages):
        img = render_page(font, p, cell=cell)
        if img is not None:
            name = f"glyph_{p}.png"
            img.save(out / name)
            written.append(name)
    if ascii8:
        small = ImageFont.truetype(str(ttf), 8, layout_engine=ImageFont.Layout.BASIC)
        img = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for cp in range(0x20, 0x100):
            if 0x7F <= cp < 0xA0:
                continue
            x0, y0 = (cp % 16) * 8, (cp // 16) * 8
            bb = small.getbbox(chr(cp))
            d.text((x0 - (bb[0] if bb else 0), y0 + 7), chr(cp), font=small, fill=(255, 255, 255, 255), anchor="ls")
        img.save(out / "default8.png")
        written.append("default8.png")
    return written


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("ttf")
    ap.add_argument("out_dir")
    ap.add_argument("--size", type=int, default=12)
    ap.add_argument("--cell", type=int, default=16, help="cell px: 16 (vanilla), 32, 64 (HD, unverified)")
    ap.add_argument("--ascii8", action="store_true", help="also write font/default8.png")
    ap.add_argument("--pages", default="latin", help="latin | all | comma list of hex pages, e.g. 00,01,25")
    a = ap.parse_args()
    pages = a.pages if a.pages in ("latin", "all") else a.pages.split(",")
    names = rasterize(a.ttf, a.out_dir, a.size, pages, a.ascii8, a.cell)
    print(f"wrote {len(names)} files to {a.out_dir}")


if __name__ == "__main__":
    sys.exit(main())

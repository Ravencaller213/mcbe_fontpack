#!/usr/bin/env python3
"""Derive the dark-theme texture overrides from a vanilla resource pack.

Vanilla ships many matched light/dark UI texture pairs (e.g. button_borderless_light.png /
button_borderless_dark.png). For every `*light*` texture that has a `*dark*` twin, this writes the
twin's pixels (and nine-slice .json, if any) over the light name, so wherever the game draws the
light variant, the dark art appears.

Optionally, themes/dark/derive.json can list extra texture stems under "invert": their lightness is
inverted (hue/alpha kept). Curate that list from in-game screenshots; blind inversion breaks white icons.

Output goes to themes/dark/textures_generated/ which is .gitignored: these are Mojang assets
(Minecraft EULA), derived on YOUR machine from a vanilla copy and never committed.

Usage:
  python tools/derive_dark_textures.py <path-to>/resource_pack/textures/ui [--dry-run]
Source: clone https://github.com/Mojang/bedrock-samples and point at resource_pack/textures/ui.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json  # noqa: E402

# 'light' at a word-ish boundary: start, after _ - or digit, or capitalised 'Light'. Excludes 'highlight', 'flight'.
LIGHT = re.compile(r"(?:(?<=[_\-0-9])|^)light|Light")


def dark_twin(stem: str):
    if not LIGHT.search(stem):
        return None
    return LIGHT.sub(lambda m: "Dark" if m.group(0) == "Light" else "dark", stem)


def find_pairs(src: Path):
    stems = {p.stem for p in src.glob("*.png")}
    pairs = []
    for stem in sorted(stems):
        twin = dark_twin(stem)
        if twin and twin != stem and twin in stems:
            pairs.append((stem, twin))
    return pairs


def invert_lightness(src_png: Path, dst_png: Path):
    import colorsys
    from PIL import Image
    im = Image.open(src_png).convert("RGBA")
    px = im.load()
    for y in range(im.size[1]):
        for x in range(im.size[0]):
            r, g, b, a = px[x, y]
            h, l, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            r2, g2, b2 = colorsys.hls_to_rgb(h, 1 - l, sat)
            px[x, y] = (round(r2 * 255), round(g2 * 255), round(b2 * 255), a)
    im.save(dst_png)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("textures_ui", help="vanilla resource_pack/textures/ui directory")
    ap.add_argument("--out", default=str(ROOT / "themes" / "dark" / "textures_generated" / "ui"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    src = Path(a.textures_ui)
    if not src.is_dir():
        sys.exit(f"not a directory: {src}")
    pairs = find_pairs(src)
    for light, dark in pairs:
        print(f"  {light}  <-  {dark}")
    print(f"{len(pairs)} light/dark pairs")
    if a.dry_run:
        return
    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for light, dark in pairs:
        shutil.copy(src / f"{dark}.png", out / f"{light}.png")
        if (src / f"{dark}.json").exists():
            shutil.copy(src / f"{dark}.json", out / f"{light}.json")
    cfg_path = ROOT / "themes" / "dark" / "derive.json"
    inverted = 0
    if cfg_path.exists():
        for stem in load_json(cfg_path).get("invert", []):
            if (src / f"{stem}.png").exists():
                invert_lightness(src / f"{stem}.png", out / f"{stem}.png")
                if (src / f"{stem}.json").exists():
                    shutil.copy(src / f"{stem}.json", out / f"{stem}.json")
                inverted += 1
            else:
                print(f"  warning: invert target not found: {stem}")
    print(f"wrote {out} ({len(pairs)} pair swaps, {inverted} inversions)")


if __name__ == "__main__":
    main()

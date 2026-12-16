#!/usr/bin/env python3
"""Build Minecraft Bedrock resource-pack variants (.mcpack) from this project.

A variant = (font x default text color x UI theme). Bedrock packs have no
in-game settings, so each combination is its own installable pack.

Examples:
  python tools/build.py --list
  python tools/build.py --font my_font --color light_blue --theme dark
  python tools/build.py --font my_font --color all --theme all
  python tools/build.py --all
"""
import argparse
import fnmatch
import json
import shutil
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, contrast_ratio, hex_to_float_rgb, load_json  # noqa: E402

CATALOG = ROOT / "data" / "vanilla_text_color_vars.json"


def load_project():
    cfg = load_json(ROOT / "config" / "pack.json")
    dyes = load_json(ROOT / "data" / "dye_colors.json")
    themes = {}
    for p in sorted((ROOT / "themes").glob("*/theme.json")):
        t = load_json(p)
        themes[t["id"]] = {**t, "dir": p.parent}
    fonts = {}
    for p in sorted((ROOT / "fonts").glob("*/font.json")):
        f = load_json(p)
        fonts[f["id"]] = {**f, "dir": p.parent}
    return cfg, dyes, themes, fonts


def select_recolor_vars(cfg):
    if not CATALOG.exists():
        sys.exit(f"missing {CATALOG}; run tools/extract_vars.py first")
    vanilla = load_json(CATALOG)["variables"]
    rc = cfg["recolor"]
    want = rc["match_value"]
    picked = []
    for name, val in vanilla.items():
        if not name.endswith("_text_color") or list(val[:3]) != want:
            continue
        if any(fnmatch.fnmatch(name, pat) for pat in rc["exclude_patterns"]):
            continue
        picked.append(name)
    for name in rc.get("extra_include", []):
        if name in vanilla and name not in picked:
            picked.append(name)
    return sorted(picked)


def variant_key(font, color, theme):
    return f"{font}__{color}__{theme}"


def build_variant(cfg, dyes, themes, fonts, font_id, color_id, theme_id, out_dir):
    font, dye, theme = fonts[font_id], dyes[color_id], themes[theme_id]
    warnings = []

    ratio = contrast_ratio(dye["hex"], theme["approx_background_hex"])
    if ratio < cfg.get("contrast_warn_below", 3.0):
        warnings.append(f"low contrast {ratio:.2f}:1 for {dye['name']} text on {theme['name']} "
                        f"(~{theme['approx_background_hex']}); text may be hard to read")

    key = variant_key(font_id, color_id, theme_id)
    ns = uuid.UUID(cfg["uuid_namespace"])
    header_uuid, module_uuid = str(uuid.uuid5(ns, key + "/header")), str(uuid.uuid5(ns, key + "/module"))
    title = f"{cfg['name']} - {font['name']} / {dye['name']} / {theme['name']}"

    manifest = {
        "format_version": 2,
        "header": {
            "name": title,
            "description": cfg["description"],
            "uuid": header_uuid,
            "version": cfg["version"],
            "min_engine_version": cfg["min_engine_version"],
        },
        "modules": [{"type": "resources", "description": title, "uuid": module_uuid, "version": cfg["version"]}],
    }

    with tempfile.TemporaryDirectory() as tmp:
        pack = Path(tmp) / "pack"
        (pack / "ui").mkdir(parents=True)
        (pack / "texts").mkdir()
        (pack / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")

        # --- default text color + theme overrides -> ui/_global_variables.json (only changed keys)
        rgb = hex_to_float_rgb(dye["hex"])
        overrides = {name: list(rgb) for name in select_recolor_vars(cfg)}
        overrides.update(theme.get("variable_overrides", {}))
        (pack / "ui" / "_global_variables.json").write_text(json.dumps(overrides, indent=2) + "\n")

        # --- font
        fdir = font["dir"]
        prebuilt = fdir / "font"
        if prebuilt.is_dir():
            shutil.copytree(prebuilt, pack / "font")
        elif font.get("source") and (fdir / font["source"]).exists():
            from make_glyphs import rasterize
            rasterize(fdir / font["source"], pack / "font", font.get("pixel_size", 12), font.get("pages", "latin"))
        else:
            warnings.append(f"font '{font_id}' has no source file or font/ folder; built without font changes")

        # --- theme textures (mirror of pack textures/)
        tex = theme["dir"] / "textures"
        if tex.is_dir() and any(p.is_file() and p.name != ".gitkeep" for p in tex.rglob("*")):
            shutil.copytree(tex, pack / "textures", ignore=shutil.ignore_patterns(".gitkeep"), dirs_exist_ok=True)

        # --- pack icon (user-provided assets/pack_icon.png, else generated swatch of the chosen color)
        icon = ROOT / "assets" / "pack_icon.png"
        if icon.exists():
            shutil.copy(icon, pack / "pack_icon.png")
        else:
            try:
                from PIL import Image
                Image.new("RGB", (256, 256), tuple(int(v * 255) for v in rgb)).save(pack / "pack_icon.png")
            except ImportError:
                pass

        # --- licenses of bundled fonts
        if font.get("license"):
            (pack / "texts" / "FONT_LICENSE.txt").write_text(
                f"{font['name']}\nLicense: {font['license']}\n{font.get('license_url', '')}\n")

        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"{key}.mcpack"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(pack.rglob("*")):
                if p.is_file():
                    z.write(p, p.relative_to(pack).as_posix())
    return out, warnings


def expand(arg, universe, label):
    if arg == "all":
        return list(universe)
    ids = arg.split(",")
    bad = [i for i in ids if i not in universe]
    if bad:
        sys.exit(f"unknown {label}: {', '.join(bad)}. Available: {', '.join(universe)}")
    return ids


def main():
    cfg, dyes, themes, fonts = load_project()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="show available fonts, colors, themes")
    ap.add_argument("--font", help="font id(s), comma-separated, or 'all'")
    ap.add_argument("--color", help="dye color id(s), comma-separated, or 'all'")
    ap.add_argument("--theme", help="theme id(s), comma-separated, or 'all'")
    ap.add_argument("--all", action="store_true", help="every font x color x theme")
    ap.add_argument("--out", default=str(ROOT / cfg["output_dir"]))
    a = ap.parse_args()

    if a.list:
        print("fonts: ", ", ".join(fonts) or "(none yet; see fonts/README.md)")
        print("colors:", ", ".join(dyes))
        print("themes:", ", ".join(themes))
        print(f"recolored variables: {len(select_recolor_vars(cfg))}")
        return
    if a.all:
        a.font = a.color = a.theme = "all"
    if not (a.font and a.color and a.theme):
        ap.error("give --font, --color and --theme (or --all / --list)")
    if not fonts:
        sys.exit("no fonts found under fonts/<id>/font.json")

    combos = [(f, c, t) for f in expand(a.font, fonts, "font") for c in expand(a.color, dyes, "color")
              for t in expand(a.theme, themes, "theme")]
    n_warn = 0
    for f, c, t in combos:
        out, warns = build_variant(cfg, dyes, themes, fonts, f, c, t, Path(a.out))
        print(f"built {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
        for w in warns:
            n_warn += 1
            print(f"  warning: {w}")
    print(f"{len(combos)} pack(s), {n_warn} warning(s)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build Minecraft Bedrock resource packs from this project.

Two output modes:

  modular (default)  Three stackable packs, each with *subpacks* so the choice appears in the
                     pack's own settings screen in game:
                       <name> Fonts       subpack per font
                       <name> Text Color  subpack per dye color (16)
                       <name> UI Theme    subpack: Light (default) / Dark
                     Also bundled as one .mcaddon for one-click import.

  variants           One standalone .mcpack per font x color x theme (no in-game settings needed;
                     the fallback if subpacks/stacking misbehave).

Examples:
  python tools/build.py --list
  python tools/build.py                              # modular, all fonts/colors/themes
  python tools/build.py --mode variants --font nms_futura --color light_blue --theme dark
  python tools/build.py --mode variants --font all --color all --theme all
"""
import argparse
import fnmatch
import json
import re
import shutil
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, contrast_ratio, hex_to_float_rgb, load_json  # noqa: E402

CATALOG = ROOT / "data" / "vanilla_text_color_vars.json"


# ----------------------------------------------------------------------------- project loading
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
    by_order = lambda d: dict(sorted(d.items(), key=lambda kv: (kv[1].get("order", 100), kv[0])))  # noqa: E731
    return cfg, dyes, by_order(themes), by_order(fonts)   # first entry = first/default subpack


def vanilla_vars():
    if not CATALOG.exists():
        sys.exit(f"missing {CATALOG}; run tools/extract_vars.py first")
    return load_json(CATALOG)["variables"]


def select_recolor_vars(cfg):
    rc, van = cfg["recolor"], vanilla_vars()
    picked = [n for n, v in van.items()
              if n.endswith("_text_color") and list(v[:3]) == rc["match_value"]
              and not any(fnmatch.fnmatch(n, pat) for pat in rc["exclude_patterns"])]
    picked += [n for n in rc.get("extra_include", []) if n in van and n not in picked]
    return sorted(picked)


def theme_text_overrides(theme):
    """Dark theme only (when enabled): vanilla dark-gray text -> light."""
    if not theme.get("text_swap_enabled"):
        return {}
    sw = theme["text_swap"]
    to = hex_to_float_rgb(sw["to"])
    return {n: list(to) for n, v in vanilla_vars().items()
            if n.endswith("_text_color") and max(v[:3]) <= sw["max_value"]}


# ----------------------------------------------------------------------------- writers (into a directory)
def write_vars(dest: Path, overrides: dict):
    if not overrides:
        return
    f = dest / "ui" / "_global_variables.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    cur = json.loads(f.read_text()) if f.exists() else {}
    cur.update(overrides)
    f.write_text(json.dumps(cur, indent=2) + "\n")


def write_color(cfg, dye, dest: Path):
    rgb = hex_to_float_rgb(dye["hex"])
    write_vars(dest, {n: list(rgb) for n in select_recolor_vars(cfg)})


def write_font(font, dest: Path, warnings):
    fdir = font["dir"]
    if (fdir / "font").is_dir():
        shutil.copytree(fdir / "font", dest / "font", dirs_exist_ok=True)
    elif font.get("source") and (fdir / font["source"]).exists():
        from make_glyphs import rasterize
        rasterize(fdir / font["source"], dest / "font", font.get("pixel_size", 12),
                  font.get("pages", "latin"), font.get("ascii8", False), font.get("cell", 16))
        if font.get("ship_ttf"):
            shutil.copy(fdir / font["source"], dest / "font" / font["source"])
    else:
        warnings.append(f"font '{font['id']}' has no source file or font/ folder; no font changes")
    if font.get("license_file") and (fdir / font["license_file"]).exists():
        (dest / "licenses").mkdir(exist_ok=True)
        shutil.copy(fdir / font["license_file"], dest / "licenses" / f"{font['id']}.txt")
    if not font.get("redistribution_verified", False):
        warnings.append(f"font '{font['id']}': redistribution terms NOT verified ({font.get('license', 'unknown license')}); "
                        "confirm before sharing (including on a Realm)")


def write_theme(theme, dest: Path):
    for sub in ("textures", "textures_generated"):
        src = theme["dir"] / sub
        if src.is_dir() and any(p.is_file() and p.name != ".gitkeep" for p in src.rglob("*")):
            # textures_generated/ui/... maps to pack textures/ui/...
            shutil.copytree(src, dest / "textures", ignore=shutil.ignore_patterns(".gitkeep"), dirs_exist_ok=True)
    write_vars(dest, {**theme.get("variable_overrides", {}), **theme_text_overrides(theme)})


# ----------------------------------------------------------------------------- packaging
def make_uuid(cfg, key):
    return str(uuid.uuid5(uuid.UUID(cfg["uuid_namespace"]), key))


def manifest(cfg, key, title, desc, subpacks=None):
    m = {
        "format_version": 2,
        "header": {"name": title, "description": desc, "uuid": make_uuid(cfg, key + "/header"),
                   "version": cfg["version"], "min_engine_version": cfg["min_engine_version"]},
        "modules": [{"type": "resources", "description": desc, "uuid": make_uuid(cfg, key + "/module"),
                     "version": cfg["version"]}],
    }
    if subpacks:
        m["subpacks"] = [{"folder_name": f, "name": n, "memory_performance_tier": cfg.get("subpack_memory_tier", 0)}
                         for f, n in subpacks]
    return m


def write_icon(dest: Path, rgb):
    icon = ROOT / "assets" / "pack_icon.png"
    if icon.exists():
        shutil.copy(icon, dest / "pack_icon.png")
        return
    try:
        from PIL import Image
        Image.new("RGB", (256, 256), tuple(int(v * 255) for v in rgb)).save(dest / "pack_icon.png")
    except ImportError:
        pass


def zip_dir(src: Path, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(src.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(src).as_posix())
    return out


def contrast_warning(cfg, dye, theme):
    r = contrast_ratio(dye["hex"], theme["approx_text_surface_hex"])
    if r < cfg.get("contrast_warn_below", 3.0):
        return (f"low contrast {r:.2f}:1 for {dye['name']} text on {theme['name']} "
                f"(~{theme['approx_text_surface_hex']}); may be hard to read")


# ----------------------------------------------------------------------------- variants mode
def build_variant(cfg, dyes, themes, fonts, font_id, color_id, theme_id, out_dir):
    font, dye, theme = fonts[font_id], dyes[color_id], themes[theme_id]
    warnings = []
    w = contrast_warning(cfg, dye, theme)
    if w:
        warnings.append(w)
    key = f"{font_id}__{color_id}__{theme_id}"
    title = f"{cfg['name']} - {font['name']} / {dye['name']} / {theme['name']}"
    with tempfile.TemporaryDirectory() as tmp:
        pack = Path(tmp) / "pack"
        pack.mkdir()
        (pack / "manifest.json").write_text(json.dumps(manifest(cfg, key, title, cfg["description"]), indent=2) + "\n")
        write_color(cfg, dye, pack)
        write_theme(theme, pack)       # merges into the same _global_variables.json
        write_font(font, pack, warnings)
        write_icon(pack, hex_to_float_rgb(dye["hex"]))
        return zip_dir(pack, out_dir / f"{key}.mcpack"), warnings


# ----------------------------------------------------------------------------- modular (subpack) mode
def build_modular(cfg, dyes, themes, fonts, font_ids, color_ids, theme_ids, out_dir):
    warnings, outputs = [], []
    n = cfg["name"]

    def pack(key, title, desc, entries, writer, icon_rgb):
        """entries: [(folder, display_name, payload)]; writer(payload, dest_dir)"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pack"
            root.mkdir()
            for folder, _name, payload in entries:
                d = root / "subpacks" / folder
                d.mkdir(parents=True)
                writer(payload, d)
            (root / "manifest.json").write_text(
                json.dumps(manifest(cfg, key, title, desc, [(f, nm) for f, nm, _ in entries]), indent=2) + "\n")
            write_icon(root, icon_rgb)
            outputs.append(zip_dir(root, out_dir / f"{key}.mcpack"))

    pack("fonts", f"{n} - Fonts", "Choose a font in this pack's settings.",
         [(i, fonts[i]["name"], fonts[i]) for i in font_ids],
         lambda f, d: write_font(f, d, warnings), [0.9, 0.9, 0.9])
    pack("textcolor", f"{n} - Text Color", "Choose the default text color in this pack's settings.",
         [(i, dyes[i]["name"], dyes[i]) for i in color_ids],
         lambda dye, d: write_color(cfg, dye, d), [0.5, 0.5, 0.9])
    pack("uitheme", f"{n} - UI Theme", "Switch between Light (default) and Dark UI in this pack's settings.",
         [(i, themes[i]["name"], themes[i]) for i in theme_ids],
         lambda t, d: write_theme(t, d), [0.2, 0.2, 0.25])

    seen_surfaces = {}                        # contrast, once per distinct surface color
    for tid in theme_ids:
        seen_surfaces.setdefault(themes[tid]["approx_text_surface_hex"], themes[tid])
    for cid in color_ids:
        for theme in seen_surfaces.values():
            w = contrast_warning(cfg, dyes[cid], theme)
            if w:
                warnings.append(w)

    addon = out_dir / f"{cfg['name'].replace(' ', '_').replace('&', 'and')}.mcaddon"
    with zipfile.ZipFile(addon, "w", zipfile.ZIP_DEFLATED) as z:
        for p in outputs:
            z.write(p, p.name)
    outputs.append(addon)
    return outputs, list(dict.fromkeys(warnings))


# ----------------------------------------------------------------------------- cli
def expand(arg, universe, label):
    if arg in (None, "all"):
        return list(universe)
    ids = arg.split(",")
    bad = [i for i in ids if i not in universe]
    if bad:
        sys.exit(f"unknown {label}: {', '.join(bad)}. Available: {', '.join(universe)}")
    return ids


def main():
    cfg, dyes, themes, fonts = load_project()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--mode", choices=["modular", "variants"], default="modular")
    ap.add_argument("--font", help="font id(s), comma-separated (default: all)")
    ap.add_argument("--color", help="dye color id(s), comma-separated (default: all)")
    ap.add_argument("--theme", help="theme id(s), comma-separated (default: all)")
    ap.add_argument("--out", default=str(ROOT / cfg["output_dir"]))
    a = ap.parse_args()

    if a.list:
        print("fonts: ", ", ".join(fonts) or "(none; see fonts/README.md)")
        print("colors:", ", ".join(dyes))
        print("themes:", ", ".join(themes))
        print(f"recolored variables: {len(select_recolor_vars(cfg))}")
        return
    if not fonts:
        sys.exit("no fonts found under fonts/<id>/font.json")
    out = Path(a.out)
    fids, cids, tids = expand(a.font, fonts, "font"), expand(a.color, dyes, "color"), expand(a.theme, themes, "theme")

    if a.mode == "modular":
        outs, warns = build_modular(cfg, dyes, themes, fonts, fids, cids, tids, out)
        for p in outs:
            print(f"built {p}")
        n_pack = len(outs)
    else:
        warns, n_pack = [], 0
        for f in fids:
            for c in cids:
                for t in tids:
                    p, w = build_variant(cfg, dyes, themes, fonts, f, c, t, out)
                    print(f"built {p}")
                    warns += w
                    n_pack += 1
        warns = list(dict.fromkeys(warns))
    for w in warns:
        print(f"  warning: {w}")
    print(f"{n_pack} file(s), {len(warns)} warning(s)")


if __name__ == "__main__":
    main()

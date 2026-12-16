# mcbe_fontpack

Build tool for a Minecraft Bedrock resource pack with:

- **Selectable fonts** (drop a TTF/OTF or pre-made glyph pages into `fonts/<id>/`)
- **Default text color** = any of the 16 dye colors (`data/dye_colors.json`)
- **Dark / light UI** themes (`themes/<id>/`)

## How "choosing" works

Bedrock resource packs have **no in-game settings or runtime toggles**. So each
combination of *font × color × theme* is built as its own installable `.mcpack`.
You pick by activating the pack you want (each variant has a stable, unique UUID,
so they install side by side and updates replace in place).

```bash
pip install pillow                 # only needed to rasterize TTFs
python tools/build.py --list
python tools/build.py --font my_font --color light_blue --theme dark
python tools/build.py --font all --color all --theme all   # full matrix -> dist/
python -m unittest discover -s tests -v
```

Output: `dist/<font>__<color>__<theme>.mcpack` (double-click to import on Windows/Bedrock).

## How each feature is implemented

| Feature | Mechanism |
|---|---|
| Default text color | Generated `ui/_global_variables.json` overriding 30 vanilla `$*_text_color` variables (white ones, minus hover/pressed/locked). Selection rules live in `config/pack.json`; the variable list is catalogued from Mojang's samples by `tools/extract_vars.py`. |
| Fonts | `font/glyph_XX.png` pages (256×256 RGBA, 16×16 cells) rasterized by `tools/make_glyphs.py`, or your own prebuilt `font/` folder. |
| Dark/light | `themes/<id>/theme.json` variable overrides + `themes/<id>/textures/` replacement textures. **Dark = vanilla (no changes). Light is a scaffold, see below.** |

A contrast warning is printed when a color is hard to read on a theme's background.
Several dyes fail on dark UI by design (e.g. Black ≈ 1.3:1, Red ≈ 2.0:1).

## Status: what is and isn't verified

Verified here: the build, manifest/UUID generation, color math, the recolor variable
selection against Mojang's `bedrock-samples` (`1.26.70` engine), glyph-page format
(matches vanilla's `texts/ja_JP/font/*.png`), 8 unit tests.

**Not verified (no Minecraft client in this environment); test in-game first:**
1. Whether replacing `glyph_XX.png` changes the font in every place you expect. The vanilla UI
   uses four font types (`smooth` ×188, `MinecraftTen` ×21, `default`, `rune`); `smooth`/`MinecraftTen`
   may be TTF-backed in the engine and not affected by glyph pages.
2. That the game merges a partial `_global_variables.json` (only changed keys) rather than needing
   the full file.
3. In-world text (signs, name tags, tooltips) and chat messages that use formatting codes are
   colored by the engine, not UI variables. The default-color feature covers UI labels, not these.
4. Marketplace/Realms/store screens may ignore pack UI overrides.
5. `default8.png` is generated but may be unused by current engine versions.

## Light mode

Vanilla's UI is dark-themed with light panels mixed in. A real light mode needs replacement
textures (panels, buttons, slots, backgrounds) and a coherent set of `$dark_*`/`$light_*` variable
overrides. That is an art job: put textures in `themes/light/textures/` (mirroring the pack's
`textures/` tree) and overrides in `themes/light/theme.json`.

## Layout

```
config/pack.json     pack name, version, min engine, recolor rules
data/                dye colors, vanilla variable catalog (generated)
fonts/<id>/          font.json + TTF or prebuilt font/ pages
themes/<id>/         theme.json + textures/
tools/               build.py, make_glyphs.py, extract_vars.py
tests/
assets/pack_icon.png optional; else a color swatch is generated
```

Regenerate the variable catalog when targeting a new game version:
`python tools/extract_vars.py <bedrock-samples>/resource_pack/ui/_global_variables.json`

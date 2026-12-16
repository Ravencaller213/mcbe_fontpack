# mcbe_fontpack

Build tool for a Minecraft Bedrock resource pack with:

- **Selectable fonts** (smooth TTF/OTF fonts or pre-made glyph pages in `fonts/<id>/`)
- **Default text color** = any of the 16 dye colors (`data/dye_colors.json`)
- **Light (default) / Dark UI** (`themes/<id>/`)

## How choosing works (in game)

Bedrock has no runtime toggles, but **manifest subpacks** put a selector in a pack's own settings
screen. The default build (`modular`) makes three packs, each a set of subpacks:

| Pack | Settings choice |
|---|---|
| `fonts.mcpack` | font (NMS Futura, NMS Geo Sans, ...) |
| `textcolor.mcpack` | one of the 16 dye colors |
| `uitheme.mcpack` | Light UI (default, = vanilla) / Dark UI |

Activate all three; each has its own settings. They are also bundled as `dist/Font_and_Color_Pack.mcaddon`
(one-click import on Windows). Packs applied to a Realm are downloaded by every player, including consoles.

```bash
pip install pillow fonttools         # Pillow rasterizes TTFs
python tools/build.py --list
python tools/build.py                # modular build -> dist/
python tools/build.py --mode variants --font nms_futura --color light_blue --theme dark   # fallback
python -m unittest discover -s tests -v
```

`--mode variants` builds standalone `.mcpack`s per font x color x theme, with no subpacks and no stacking.
Use it if subpacks misbehave (see "Not verified").

## How each feature is implemented

| Feature | Mechanism |
|---|---|
| Default text color | `ui/_global_variables.json` overriding 30 vanilla `$*_text_color` variables (those vanilla draws white, minus hover/pressed/locked). Rules in `config/pack.json`; the variable catalog comes from Mojang's samples via `tools/extract_vars.py`. |
| Fonts | `font/glyph_XX.png` pages rasterized from a TTF by `tools/make_glyphs.py`, or your own prebuilt `font/` folder. Per-font options in `font.json` (`cell`, `pixel_size`, `pages`, `ship_ttf`). |
| Dark UI | Textures in the `dark` subpack (from `tools/derive_dark_textures.py`) + optional text-color swap. **Only partly done, see below.** |

## Status: what is and isn't verified

Verified here: builds, manifests and unique UUIDs, color math, recolor-variable selection against Mojang's
`bedrock-samples` (engine 1.26.70), glyph rendering (previewed), subpack schema fields (`memory_performance_tier` is
an integer 0-5 per Mojang's Subpack schema 3.0.0), 10 unit tests.

**Not verified (no Minecraft client here); test in game first:**
1. **Subpacks.** Whether several subpacks sharing tier 0 all appear and are selectable in the pack settings, and which
   one is active before you choose (the build lists Light / the first font first, hoping that is the default).
2. **Stacking.** `textcolor` and `uitheme` can both write `ui/_global_variables.json`. Whether the game merges that
   file across packs is unknown. (Today the Light/Dark theme writes none unless `text_swap_enabled`.)
3. **Fonts.** Whether replacing `glyph_XX.png` changes the font everywhere. The vanilla UI uses `smooth` (188 uses),
   `MinecraftTen` (21), `default`, `rune`; the first two may be TTF-backed and ignore glyph pages.
   `cell` 32/64 (HD pages) and `ship_ttf` are experiments; kerning is not carried over.
4. Signs, name tags, tooltips and formatting-code chat text are colored by the engine, not UI variables.
5. Marketplace/store screens may ignore UI overrides.

## Dark UI: current state

Vanilla ships only **8** matched `*_light`/`*_dark` UI texture pairs, so swapping them (done) is not a dark mode.
Most light panels have no dark twin. A convincing dark UI needs a curated list of panel textures to recolor
(`themes/dark/derive.json` -> `"invert"`), chosen from in-game screenshots; automatic inversion would also turn
white icons black. `text_swap_enabled` stays **off** until enough panels are darkened, otherwise text becomes
unreadable on still-light panels.

To generate the dark textures locally (Mojang assets, gitignored, never committed):

```bash
git clone --depth 1 https://github.com/Mojang/bedrock-samples
python tools/derive_dark_textures.py bedrock-samples/resource_pack/textures/ui
```

## Fonts and licenses

`nms_futura` and `nms_geosans` are SIL OFL 1.1 (copyright No Man's Sky Community Developers and Designers, 2020);
the full license is bundled into each pack under `licenses/`. `nms_alphabet` is FontStruct-licensed with
unverified redistribution terms (the build warns), and it is a novelty script: Latin keys render as alien glyphs.
Converting to glyph pages counts as a modified version under the OFL, so keep the license text with it.

## Layout

```
config/pack.json     pack name, version, min engine, recolor rules, subpack tier
data/                dye colors, vanilla variable catalog (generated)
fonts/<id>/          font.json + TTF or prebuilt font/ pages
themes/<id>/         theme.json + textures/
tools/               build.py, make_glyphs.py, extract_vars.py
tests/
assets/pack_icon.png optional; else a color swatch is generated
```

Regenerate the variable catalog when targeting a new game version:
`python tools/extract_vars.py <bedrock-samples>/resource_pack/ui/_global_variables.json`

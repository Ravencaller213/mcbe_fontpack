# Fonts

One folder per font: `fonts/<id>/`

```
fonts/my_font/
  font.json        <- metadata (see below)
  MyFont.ttf       <- source font (OR a prebuilt `font/` folder of glyph_XX.png pages)
```

`font.json`:

```json
{
  "id": "my_font",
  "name": "My Font",
  "source": "MyFont.ttf",
  "pixel_size": 12,
  "pages": "latin",
  "license": "OFL-1.1",
  "license_url": "https://..."
}
```

- `pages`: `"latin"` (default, U+0000-03FF, U+2000-22FF, U+2500-26FF), `"all"`, or a list of
  two-digit hex page names, e.g. `["00","01","25"]`.
- If a `font/` folder exists next to `font.json`, it is copied as-is instead of rasterizing the TTF.
  Use this for hand-drawn pixel fonts.
- Only add fonts whose license permits redistribution inside a pack. Record it in `font.json`.

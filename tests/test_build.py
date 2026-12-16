import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import build  # noqa: E402
from common import contrast_ratio, hex_to_float_rgb, strip_json_comments  # noqa: E402

SYSTEM_TTF = next((p for p in [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf", "C:/Windows/Fonts/arial.ttf"] if Path(p).exists()), None)


class Basics(unittest.TestCase):
    def test_all_16_dyes_present_and_valid(self):
        dyes = json.loads((build.ROOT / "data" / "dye_colors.json").read_text())
        self.assertEqual(len(dyes), 16)
        for d in dyes.values():
            self.assertRegex(d["hex"], r"^#[0-9A-F]{6}$")

    def test_hex_to_float(self):
        self.assertEqual(hex_to_float_rgb("#FFFFFF"), [1.0, 1.0, 1.0])
        self.assertEqual(hex_to_float_rgb("#000000"), [0.0, 0.0, 0.0])

    def test_contrast(self):
        self.assertAlmostEqual(contrast_ratio("#000000", "#FFFFFF"), 21.0, places=1)

    def test_comment_stripping_keeps_strings(self):
        s = '{"a": "http://x//y", // c\n "b": 1, /* z */ "c": [1,],}'
        self.assertEqual(json.loads(strip_json_comments(s)), {"a": "http://x//y", "b": 1, "c": [1]})

    def test_recolor_selection_is_nonempty_and_excludes_hover(self):
        cfg = build.load_json(build.ROOT / "config" / "pack.json")
        picked = build.select_recolor_vars(cfg)
        self.assertIn("$body_text_color", picked)
        self.assertIn("$chat_text_color", picked)
        self.assertFalse([p for p in picked if "hover" in p])


@unittest.skipUnless(SYSTEM_TTF, "no system TTF available")
class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        fdir = t / "fonts" / "t"
        fdir.mkdir(parents=True)
        (fdir / "t.ttf").write_bytes(Path(SYSTEM_TTF).read_bytes())
        self.cfg, self.dyes, self.themes, _ = build.load_project()
        self.fonts = {"t": {"id": "t", "name": "Test", "source": "t.ttf", "pages": ["00"], "dir": fdir}}
        self.out = t / "out"

    def tearDown(self):
        self.tmp.cleanup()

    def test_variant_contents(self):
        path, warns = build.build_variant(self.cfg, self.dyes, self.themes, self.fonts, "t", "red", "dark", self.out)
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            self.assertIn("manifest.json", names)
            self.assertIn("font/glyph_00.png", names)
            self.assertIn("ui/_global_variables.json", names)
            ui = json.loads(z.read("ui/_global_variables.json"))
            self.assertEqual(ui["$body_text_color"], hex_to_float_rgb("#B02E26"))
            m = json.loads(z.read("manifest.json"))
            self.assertEqual(m["header"]["min_engine_version"], [1, 26, 70])

    def test_uuids_stable_and_distinct(self):
        def uuids(color):
            p, _ = build.build_variant(self.cfg, self.dyes, self.themes, self.fonts, "t", color, "dark", self.out)
            return json.loads(zipfile.ZipFile(p).read("manifest.json"))["header"]["uuid"]
        self.assertEqual(uuids("red"), uuids("red"))
        self.assertNotEqual(uuids("red"), uuids("blue"))

    def test_modular_build_structure(self):
        fonts = {"t": {"id": "t", "name": "Test", "source": "t.ttf", "pages": ["00"], "dir": self.fonts["t"]["dir"],
                       "redistribution_verified": True}}
        outs, _ = build.build_modular(self.cfg, self.dyes, self.themes, fonts, ["t"], list(self.dyes), list(self.themes), self.out)
        names = {p.name for p in outs}
        self.assertEqual(names, {"fonts.mcpack", "textcolor.mcpack", "uitheme.mcpack", "Font_and_Color_Pack.mcaddon"})
        with zipfile.ZipFile(self.out / "textcolor.mcpack") as z:
            m = json.loads(z.read("manifest.json"))
            self.assertEqual(len(m["subpacks"]), 16)
            for sp in m["subpacks"]:
                self.assertIn(f"subpacks/{sp['folder_name']}/ui/_global_variables.json", z.namelist())
                self.assertTrue(0 <= sp["memory_performance_tier"] <= 5)  # Mojang Subpack schema 3.0.0
        with zipfile.ZipFile(self.out / "uitheme.mcpack") as z:
            self.assertEqual([s["folder_name"] for s in json.loads(z.read("manifest.json"))["subpacks"]], ["light", "dark"])

    def test_all_pack_uuids_unique(self):
        outs, _ = build.build_modular(self.cfg, self.dyes, self.themes, self.fonts, ["t"], ["red"], ["light"], self.out)
        ids = []
        for p in outs:
            if p.suffix == ".mcpack":
                m = json.loads(zipfile.ZipFile(p).read("manifest.json"))
                ids += [m["header"]["uuid"], m["modules"][0]["uuid"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_low_contrast_warns(self):
        _, w = build.build_variant(self.cfg, self.dyes, self.themes, self.fonts, "t", "black", "dark", self.out)
        self.assertTrue(any("contrast" in x for x in w))
        _, w = build.build_variant(self.cfg, self.dyes, self.themes, self.fonts, "t", "white", "dark", self.out)
        self.assertFalse(any("contrast" in x for x in w))


if __name__ == "__main__":
    unittest.main()

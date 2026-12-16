#!/usr/bin/env python3
"""Catalog the text-color variables in a vanilla `ui/_global_variables.json`.

Point it at Mojang's bedrock-samples (https://github.com/Mojang/bedrock-samples)
`resource_pack/ui/_global_variables.json` -- ideally the version matching your
target game version -- and it writes data/vanilla_text_color_vars.json.
Re-run whenever you retarget a new game version.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import ROOT, load_json  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("global_variables", help="path to vanilla ui/_global_variables.json")
    ap.add_argument("--out", default=str(ROOT / "data" / "vanilla_text_color_vars.json"))
    ap.add_argument("--source-note", default="", help="e.g. 'bedrock-samples @ <commit>'")
    a = ap.parse_args()

    data = load_json(a.global_variables, lenient=True)
    colors = {
        k: v for k, v in data.items()
        if k.endswith("_color") and isinstance(v, list) and len(v) in (3, 4)
        and all(isinstance(x, (int, float)) for x in v)
    }
    out = {"_source": a.source_note or str(a.global_variables), "count": len(colors),
           "variables": dict(sorted(colors.items()))}
    Path(a.out).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {a.out}: {len(colors)} color variables")


if __name__ == "__main__":
    main()

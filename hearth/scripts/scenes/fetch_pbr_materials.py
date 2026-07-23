"""Fetch CC0 PBR material sets (Color + NormalGL + Roughness) from ambientCG.

Upgrades the table-texture axis from flat diffuse JPGs to full PBR — the
randomize_table_texture term auto-discovers the extra maps by filename.
Layout per set: <out>/<Id>/<Id>_2K-JPG_Color.jpg (+ _NormalGL, _Roughness).

    python hearth/scripts/scenes/fetch_pbr_materials.py --out /lambda/nfs/hearth/assets/pbr
"""

import argparse
import io
import urllib.request
import zipfile
from pathlib import Path

# our proven week-2 set + a few additions in the same families.
# Fabric* sets double as tablecloths (plan-1A step 8): randomize_table_texture
# draws from them with RandomizationCfg.tablecloth_prob.
DEFAULT_IDS = [
    "Wood048",
    "Wood051",
    "Wood062",
    "Wood067",
    "WoodFloor043",
    "PaintedWood005",
    "Marble012",
    "Marble006",
    "Fabric077",
    "Tiles074",
    "Tiles101",
    "Granite002",
    "Fabric030",
    "Fabric032",
    "Fabric060",
]
KEEP = ("_Color.jpg", "_NormalGL.jpg", "_Roughness.jpg")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--ids", nargs="*", default=DEFAULT_IDS)
    parser.add_argument("--res", type=str, default="2K")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ok = 0
    for mid in args.ids:
        dst = out / mid
        if dst.exists() and any(dst.iterdir()):
            ok += 1
            continue
        url = f"https://ambientcg.com/get?file={mid}_{args.res}-JPG.zip"
        print(f"  {mid} <- {url}")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "hearth-fetch/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
        except Exception as e:
            print(f"  skip {mid}: {e}")
            continue
        dst.mkdir(exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                if name.endswith(KEEP):
                    (dst / Path(name).name).write_bytes(z.read(name))
        ok += 1

    print(f"PBR_FETCH_OK: {ok}/{len(args.ids)} material sets in {out} (CC0)")


if __name__ == "__main__":
    main()

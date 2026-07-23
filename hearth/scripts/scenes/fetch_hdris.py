"""Fetch CC0 indoor/kitchen HDRIs from Poly Haven for dome-light randomization.

Poly Haven assets are CC0 (public domain) — commercially clean even for sold
datasets, no attribution required. Stdlib only; run anywhere:

    python hearth/scripts/scenes/fetch_hdris.py --out /lambda/nfs/hearth/assets/hdris --res 4k

Writes <out>/<id>_<res>.hdr + <out>/manifest.json (id, name, tags — the tags
let generation pick "kitchen" vs generic indoor later).
"""

import argparse
import json
import urllib.request
from pathlib import Path

API = "https://api.polyhaven.com"
# Poly Haven's "indoor" is studio-heavy (122/298 tagged studio; only 7 tagged
# kitchen, several of THOSE photo studios). Domestic-furniture tags minus
# studio gear yields ~62 livable interiors — measured 2026-07-15.
DOMESTIC_TAGS = {
    "kitchen",
    "dining",
    "table",
    "couch",
    "chair",
    "window",
    "home",
    "living",
    "bedroom",
    "wood",
    "carpet",
    "fireplace",
}
STUDIO_TAGS = {
    "studio",
    "umbrella",
    "softbox",
    "infinity",
    "backplates",
    "warehouse",
    "industrial",
    "abandoned",
    "garage",
    "photo",
}


UA = {"User-Agent": "hearth-fetch/1.0 (robotics synthetic-data pipeline)"}


def get_json(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.loads(r.read())


def download(url: str, dst: Path):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=600) as r:
        dst.write_bytes(r.read())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, required=True)
    parser.add_argument("--res", type=str, default="4k", help="1k/2k/4k/8k")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--all_indoor", action="store_true", help="skip the household-tag filter")
    args = parser.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    assets = get_json(f"{API}/assets?type=hdris&categories=indoor")
    picked = []
    for aid, meta in assets.items():
        tags = set(meta.get("tags", [])) | set(meta.get("categories", []))
        if args.all_indoor or (tags & DOMESTIC_TAGS and not tags & STUDIO_TAGS):
            picked.append((aid, meta))
    # kitchens/dining first, then other domestic interiors; popular first within each
    kitchen_tags = {"kitchen", "dining"}
    picked.sort(
        key=lambda x: (
            -bool(kitchen_tags & set(x[1].get("tags", []))),
            -x[1].get("download_count", 0),
        )
    )
    picked = picked[: args.limit]
    print(f"{len(picked)} HDRIs selected (of {len(assets)} indoor)")

    manifest = []
    for aid, meta in picked:
        dst = out / f"{aid}_{args.res}.hdr"
        if not dst.exists():
            files = get_json(f"{API}/files/{aid}")
            try:
                url = files["hdri"][args.res]["hdr"]["url"]
            except KeyError:
                print(f"  skip {aid}: no {args.res} hdr")
                continue
            print(f"  {aid} <- {url}")
            download(url, dst)
        manifest.append(
            {
                "file": dst.name,
                "id": aid,
                "name": meta.get("name", aid),
                "tags": sorted(set(meta.get("tags", [])))[:12],
                "license": "CC0",
            }
        )

    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(f"HDRI_FETCH_OK: {len(manifest)} files in {out}")


if __name__ == "__main__":
    main()

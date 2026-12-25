"""Download the open data. Nothing here needs an account or a key.

    python scripts/fetch_data.py --raw <folder>

Files land in <folder>. A file that is already there is kept. About 1.4 GB to download, and 2.6 GB on the disk once the road map is unpacked.
"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

import requests

FILES = {
    # Department for Transport: every road collision in Great Britain where the police recorded an injury, last five full years
    "collisions.csv": "https://data.dft.gov.uk/road-accidents-safety-data/dft-road-casualty-statistics-collision-last-5-years.csv",
    # Department for Transport: average vehicles a day, by count point and year
    "aadf.zip": "https://storage.googleapis.com/dft-statistics/road-traffic/downloads/data-gov-uk/dft_traffic_counts_aadf.zip",
    # Office for National Statistics: ONS Postcode Directory, November 2026
    "onspd.zip": "https://www.arcgis.com/sharing/rest/content/items/c30935856807445cb57da840abf54b29/data",
    # Ordnance Survey: OS Open Roads, Great Britain
    "openroads.zip": "https://api.os.uk/downloads/v1/products/OpenRoads/downloads?area=GB&format=GeoPackage&redirect",
}
ROADS_VERSION = "https://api.os.uk/downloads/v1/products/OpenRoads"
ONS = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/{}/FeatureServer/0/query"
OUTLINES = {
    "neighbours.geojson": ("Countries_December_2025_Boundaries_UK_BGC", "CTRY25NM IN ('Wales','Scotland')", 2),
    "authorities.geojson": ("Counties_and_Unitary_Authorities_December_2024_Boundaries_UK_BGC", "CTYUA24CD LIKE 'E%'", 153),
    "regions.geojson": ("Regions_December_2024_Boundaries_EN_BGC", "1=1", 9),
}
"""File, layer, which outlines, and how many there must be."""


def fetch(url: str, path: Path):
    part, done, said = path.with_suffix(".part"), 0, 0
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(part, "wb") as f:
            for block in r.iter_content(1 << 20):
                f.write(block)
                done += len(block)
                if done - said > 100e6:
                    said = done
                    print(f"  {path.name}: {done / 1e6:.0f} MB so far", flush=True)
    part.replace(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw", required=True, type=Path)
    raw = ap.parse_args().raw
    raw.mkdir(parents=True, exist_ok=True)
    for name, (layer, which, many) in OUTLINES.items():
        path = raw / name
        if not path.exists():
            features = []
            while len(features) < many:
                ask = {"where": which, "outFields": "*", "outSR": 27700, "f": "geojson", "resultOffset": len(features), "resultRecordCount": 40, "orderByFields": "FID"}
                r = requests.get(ONS.format(layer), params=ask, timeout=300)
                r.raise_for_status()
                new = r.json().get("features", [])
                if not new:
                    raise SystemExit(f"{name}: expected {many} outlines, got {len(features)}. {r.text[:300]}")
                features += new
            if len(features) != many:
                raise SystemExit(f"{name}: expected {many} outlines, got {len(features)}")
            path.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
        print(f"{name}: {path.stat().st_size / 1e6:.1f} MB", flush=True)
    for name, url in FILES.items():
        path = raw / name
        if name == "openroads.zip" and (raw / "openroads.gpkg").exists():
            continue
        if not path.exists():
            fetch(url, path)
        print(f"{name}: {path.stat().st_size / 1e6:.1f} MB", flush=True)
    if not (raw / "openroads.gpkg").exists():
        (raw / "openroads.json").write_text(requests.get(ROADS_VERSION, timeout=60).text)
        with zipfile.ZipFile(raw / "openroads.zip") as z:
            inside = [n for n in z.namelist() if n.lower().endswith(".gpkg")]
            print(z.namelist(), flush=True)
            with z.open(inside[0]) as f, open(raw / "openroads.part", "wb") as out:
                while block := f.read(1 << 24):
                    out.write(block)
        (raw / "openroads.part").replace(raw / "openroads.gpkg")
        (raw / "openroads.zip").unlink()  # unpacked, and the two together would fill the disk
    print(f"openroads.gpkg: {(raw / 'openroads.gpkg').stat().st_size / 1e6:.0f} MB, version {json.loads((raw / 'openroads.json').read_text())['version']}")


if __name__ == "__main__":
    main()

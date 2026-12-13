"""Write app/zip_points.json: the center point of every ZIP area in gold.area_profile, for the app's map.

The points are the Census Bureau's internal points (INTPTLAT, INTPTLONG) from the Gazetteer ZIP Code
Tabulation Area file of 2024, which lists the 2020 ZIP areas of area_profile. Not the "2020" Gazetteer: it
came out before the 2020 ZIP areas were final and lacks 44 of ours (campus, federal and PO-box ZIP areas such
as 24061 and 20059). Public domain (U.S. Census Bureau). Download it into an empty folder and pass its path
(v2 Phase 6, D-049):
    https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip

Usage:
    python -I scripts/make_zip_points.py --gazetteer <folder>/2024_Gaz_zcta_national.txt --schema-prefix v2_
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
OUT = REPO / "app" / "zip_points.json"


class GazetteerError(Exception):
    """The Gazetteer file is not what this script expects."""


def zip_points(lines, wanted: set[str]) -> dict[str, list[float]]:
    """{zcta: [lat, lon]} for the wanted ZIP areas, from the Gazetteer's tab-separated lines (header first).
    Rounded to 5 decimals (about a meter). Every wanted ZIP area must be in the file."""
    rows = iter(lines)
    header = [h.strip() for h in next(rows).split("\t")]
    try:
        geoid, lat, lon = header.index("GEOID"), header.index("INTPTLAT"), header.index("INTPTLONG")
    except ValueError as exc:
        raise GazetteerError(f"missing column: {exc}") from exc
    points = {}
    for line in rows:
        cells = [c.strip() for c in line.split("\t")]
        if len(cells) > max(geoid, lat, lon) and cells[geoid] in wanted:
            points[cells[geoid]] = [round(float(cells[lat]), 5), round(float(cells[lon]), 5)]
    missing = wanted - set(points)
    if missing:
        raise GazetteerError(f"{len(missing)} ZIP areas are not in the file, e.g. {sorted(missing)[:5]}")
    return dict(sorted(points.items()))


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(REPO / "scripts"))
    import run_sql

    parser = argparse.ArgumentParser(description="Write app/zip_points.json from the Census Gazetteer.")
    parser.add_argument("--gazetteer", type=pathlib.Path, required=True)
    parser.add_argument("--catalog", type=run_sql.identifier, default="workspace")
    parser.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"))
    parser.add_argument("--schema-prefix", type=run_sql.schema_prefix, default="")
    args = parser.parse_args(argv)

    from databricks.sdk import WorkspaceClient

    client = WorkspaceClient(profile=args.profile) if args.profile else WorkspaceClient()
    warehouse = run_sql.find_warehouse(client)
    sql = run_sql.redirect("SELECT DISTINCT zcta FROM gold.area_profile", args.schema_prefix)
    wanted = {row[0] for row in run_sql.query_rows(client, warehouse, args.catalog, sql)}
    with args.gazetteer.open(encoding="utf-8") as handle:
        points = zip_points(handle, wanted)
    OUT.write_text(json.dumps(points, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"wrote {len(points)} ZIP area points to {OUT.relative_to(REPO)} ({OUT.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code:
        sys.exit(exit_code)

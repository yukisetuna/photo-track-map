#!/usr/bin/env python
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tabi_track.map import write_map


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an interactive Folium map from cleaned track data.")
    parser.add_argument("--track-csv", type=Path, default=Path("outputs/track_points.csv"))
    parser.add_argument("--track-geojson", type=Path, default=Path("outputs/track.geojson"))
    parser.add_argument("--output-html", type=Path, default=Path("outputs/track_map.html"))
    parser.add_argument(
        "--tiles",
        default=None,
        help="Optional Folium tile layer such as OpenStreetMap. Default omits online tiles for privacy.",
    )
    parser.add_argument(
        "--max-link-distance-km",
        type=float,
        default=None,
        help="Deprecated; reliable line breaks are now read from segment_id in the track CSV.",
    )
    parser.add_argument(
        "--arrows",
        action="store_true",
        help="Draw repeated directional arrows along each trajectory segment.",
    )
    args = parser.parse_args()

    track = pd.read_csv(args.track_csv)
    tiles = None if args.tiles in {None, "", "none", "None"} else args.tiles
    write_map(
        track,
        args.output_html,
        tiles=tiles,
        arrows=args.arrows,
    )
    print(f"Wrote map for {len(track)} points to {args.output_html}")


if __name__ == "__main__":
    main()

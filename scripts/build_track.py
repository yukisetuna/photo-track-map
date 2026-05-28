#!/usr/bin/env python
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tabi_track.track import clean_track, write_geojson, write_track_csv


def main() -> None:
    parser = argparse.ArgumentParser(description="Build cleaned track CSV and GeoJSON from photo metadata.")
    parser.add_argument("--metadata", type=Path, default=Path("data/metadata/photos_metadata.csv"))
    parser.add_argument("--output-csv", type=Path, default=Path("outputs/track_points.csv"))
    parser.add_argument("--output-geojson", type=Path, default=Path("outputs/track.geojson"))
    parser.add_argument("--timezone", default="Asia/Tokyo", help="Timezone for naive timestamps, e.g. Asia/Tokyo")
    parser.add_argument("--max-speed-kmh", type=float, default=80.0)
    parser.add_argument("--max-time-gap-minutes", type=float, default=5.0)
    parser.add_argument("--max-segment-distance-km", type=float, default=1.0)
    parser.add_argument(
        "--max-link-distance-km",
        type=float,
        default=None,
        help="Deprecated alias for --max-segment-distance-km.",
    )
    args = parser.parse_args()
    max_segment_distance_km = (
        args.max_link_distance_km
        if args.max_link_distance_km is not None
        else args.max_segment_distance_km
    )

    metadata = pd.read_csv(args.metadata)
    track, summary = clean_track(
        metadata,
        timezone=args.timezone,
        max_speed_kmh=args.max_speed_kmh,
        max_time_gap_minutes=args.max_time_gap_minutes,
        max_segment_distance_km=max_segment_distance_km,
    )
    write_track_csv(track, args.output_csv)
    write_geojson(track, args.output_geojson)
    print(
        "Track build summary: "
        f"input={summary.input_rows}, "
        f"invalid_dropped={summary.dropped_invalid_rows}, "
        f"outliers_dropped={summary.dropped_outlier_rows}, "
        f"output={summary.output_rows}, "
        f"segments={summary.segments}"
    )


if __name__ == "__main__":
    main()

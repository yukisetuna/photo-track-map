#!/usr/bin/env python
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tabi_track.exif import extract_photo_metadata, extract_photo_metadata_exiftool


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract local photo EXIF metadata to CSV.")
    parser.add_argument("--input", type=Path, default=Path("/mnt/D/journey/20260522-20260527_japan"))
    parser.add_argument("--output", type=Path, default=Path("data/metadata/photos_metadata.csv"))
    parser.add_argument(
        "--method",
        choices=["auto", "python", "exiftool"],
        default="auto",
        help="Use exiftool when available, direct Pillow extraction, or automatic selection.",
    )
    args = parser.parse_args()

    method = args.method
    if method == "auto":
        method = "exiftool" if shutil.which("exiftool") else "python"

    if method == "exiftool":
        metadata = extract_photo_metadata_exiftool(args.input)
    else:
        metadata = extract_photo_metadata(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    metadata.to_csv(args.output, index=False)
    print(f"Wrote {len(metadata)} metadata rows to {args.output} using {method}")


if __name__ == "__main__":
    main()

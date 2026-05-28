from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any

import pandas as pd
from PIL import ExifTags, Image, UnidentifiedImageError


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".tif", ".tiff", ".heic", ".png"}
GPS_INFO_TAG = 34853


def iter_image_files(input_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in input_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def _ratio_to_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _gps_coord_to_decimal(value: Any, ref: str | None) -> float | None:
    if not value or len(value) != 3:
        return None
    degrees = _ratio_to_float(value[0])
    minutes = _ratio_to_float(value[1])
    seconds = _ratio_to_float(value[2])
    if degrees is None or minutes is None or seconds is None:
        return None
    decimal = degrees + minutes / 60.0 + seconds / 3600.0
    if ref in {"S", "W"}:
        decimal *= -1
    return decimal


def _read_exif(path: Path) -> dict[str, Any]:
    with Image.open(path) as image:
        raw_exif = image.getexif()
        if not raw_exif:
            return {}

        exif: dict[str, Any] = {}
        for tag_id, value in raw_exif.items():
            tag_name = ExifTags.TAGS.get(tag_id, tag_id)
            if tag_name == "GPSInfo":
                exif["GPSInfo"] = _read_gps_ifd(raw_exif, value)
            else:
                exif[str(tag_name)] = value
        return exif


def _read_gps_ifd(raw_exif: Image.Exif, value: Any) -> dict[str, Any]:
    gps_ifd = value if isinstance(value, dict) else {}
    if not gps_ifd:
        try:
            gps_ifd = raw_exif.get_ifd(GPS_INFO_TAG)
        except (KeyError, TypeError):
            gps_ifd = {}
    return {
        ExifTags.GPSTAGS.get(gps_id, gps_id): gps_value
        for gps_id, gps_value in gps_ifd.items()
    }


def extract_photo_metadata(input_dir: Path) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for path in iter_image_files(input_dir):
        try:
            exif = _read_exif(path)
        except (OSError, UnidentifiedImageError):
            exif = {}
        gps = exif.get("GPSInfo") or {}
        latitude = _gps_coord_to_decimal(gps.get("GPSLatitude"), gps.get("GPSLatitudeRef"))
        longitude = _gps_coord_to_decimal(gps.get("GPSLongitude"), gps.get("GPSLongitudeRef"))
        rows.append(
            {
                "file_name": str(path),
                "DateTimeOriginal": exif.get("DateTimeOriginal"),
                "CreateDate": exif.get("DateTimeDigitized") or exif.get("DateTime"),
                "GPSDateTime": _format_gps_datetime(gps),
                "GPSLatitude": latitude,
                "GPSLongitude": longitude,
                "GPSAltitude": _ratio_to_float(gps.get("GPSAltitude")),
                "GPSImgDirection": _ratio_to_float(gps.get("GPSImgDirection")),
            }
        )
    return pd.DataFrame(rows)


def extract_photo_metadata_exiftool(input_dir: Path) -> pd.DataFrame:
    if shutil.which("exiftool") is None:
        raise RuntimeError("exiftool executable was not found on PATH")

    command = [
        "exiftool",
        "-csv",
        "-r",
        "-n",
        "-FileName",
        "-SourceFile",
        "-DateTimeOriginal",
        "-CreateDate",
        "-GPSDateTime",
        "-GPSLatitude",
        "-GPSLongitude",
        "-GPSAltitude",
        "-GPSImgDirection",
        str(input_dir),
    ]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("exiftool failed while extracting metadata")
    if not result.stdout.strip():
        return pd.DataFrame()
    from io import StringIO

    return pd.read_csv(StringIO(result.stdout))


def _format_gps_datetime(gps: dict[str, Any]) -> str | None:
    date_stamp = gps.get("GPSDateStamp")
    time_stamp = gps.get("GPSTimeStamp")
    if not date_stamp or not time_stamp or len(time_stamp) != 3:
        return None
    hour = _ratio_to_float(time_stamp[0])
    minute = _ratio_to_float(time_stamp[1])
    second = _ratio_to_float(time_stamp[2])
    if hour is None or minute is None or second is None:
        return None
    return f"{date_stamp} {int(hour):02d}:{int(minute):02d}:{int(second):02d}Z"

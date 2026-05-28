from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd
from dateutil import parser


OUTPUT_COLUMNS = [
    "file_name",
    "timestamp",
    "latitude",
    "longitude",
    "altitude",
    "direction",
    "segment_id",
    "prev_time_gap_minutes",
    "prev_distance_km",
    "prev_speed_kmh",
    "connect_to_prev",
    "break_reason",
]


@dataclass(frozen=True)
class TrackSummary:
    input_rows: int
    dropped_invalid_rows: int
    dropped_outlier_rows: int
    output_rows: int
    segments: int


def first_present(row: pd.Series, names: list[str]) -> Any:
    lower_map = {str(column).lower(): column for column in row.index}
    for name in names:
        column = lower_map.get(name.lower())
        if column is None:
            continue
        value = row[column]
        if pd.notna(value) and str(value).strip() != "":
            return value
    return None


def parse_timestamp(value: Any, timezone: str = "local") -> str | pd.NaT:
    if pd.isna(value) or str(value).strip() == "":
        return pd.NaT

    text = str(value).strip()
    if len(text) >= 10 and text[4] == ":" and text[7] == ":":
        text = f"{text[:4]}-{text[5:7]}-{text[8:]}"
    try:
        parsed = parser.parse(text)
    except (ValueError, TypeError, OverflowError):
        return pd.NaT

    if parsed.tzinfo is None:
        tzinfo = datetime.now().astimezone().tzinfo if timezone == "local" else ZoneInfo(timezone)
        parsed = parsed.replace(tzinfo=tzinfo)
    return pd.Timestamp(parsed).isoformat()


def parse_coordinate(value: Any) -> float | None:
    if pd.isna(value) or str(value).strip() == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)

    text = str(value).strip()
    try:
        return float(text)
    except ValueError:
        pass

    # ExifTool often emits values like: 35 deg 39' 12.34" N
    direction = text[-1].upper() if text[-1:].upper() in {"N", "S", "E", "W"} else None
    cleaned = (
        text.replace("deg", " ")
        .replace("'", " ")
        .replace('"', " ")
        .replace(",", " ")
    )
    parts = [part for part in cleaned.split() if _is_number(part)]
    if not parts:
        return None
    degrees = float(parts[0])
    minutes = float(parts[1]) if len(parts) > 1 else 0.0
    seconds = float(parts[2]) if len(parts) > 2 else 0.0
    decimal = abs(degrees) + minutes / 60.0 + seconds / 3600.0
    if direction in {"S", "W"} or degrees < 0:
        decimal *= -1
    return decimal


def _is_number(value: str) -> bool:
    try:
        float(value)
    except ValueError:
        return False
    return True


def valid_coordinate(latitude: Any, longitude: Any) -> bool:
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (TypeError, ValueError):
        return False
    return -90 <= lat <= 90 and -180 <= lon <= 180


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0088
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(delta_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2) ** 2
    )
    return radius_km * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def speed_kmh(previous: pd.Series, current: pd.Series) -> float:
    delta_hours = (
        pd.Timestamp(current["timestamp"]) - pd.Timestamp(previous["timestamp"])
    ).total_seconds() / 3600.0
    if delta_hours <= 0:
        return 0.0
    distance = haversine_km(
        float(previous["latitude"]),
        float(previous["longitude"]),
        float(current["latitude"]),
        float(current["longitude"]),
    )
    return distance / delta_hours


def normalize_metadata(metadata: pd.DataFrame, timezone: str = "local") -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for _, row in metadata.iterrows():
        timestamp_value = first_present(row, ["timestamp", "DateTimeOriginal", "CreateDate", "GPSDateTime"])
        latitude = parse_coordinate(first_present(row, ["latitude", "GPSLatitude", "GPS Latitude"]))
        longitude = parse_coordinate(first_present(row, ["longitude", "GPSLongitude", "GPS Longitude"]))
        rows.append(
            {
                "file_name": first_present(row, ["file_name", "FileName", "SourceFile", "filename"]),
                "timestamp": parse_timestamp(timestamp_value, timezone=timezone),
                "latitude": latitude,
                "longitude": longitude,
                "altitude": _parse_optional_float(first_present(row, ["altitude", "GPSAltitude", "GPS Altitude"])),
                "direction": _parse_optional_float(first_present(row, ["direction", "GPSImgDirection", "GPS Img Direction"])),
            }
        )
    return pd.DataFrame(rows)


def _parse_optional_float(value: Any) -> float | None:
    if pd.isna(value) or str(value).strip() == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().split()[0]
    try:
        return float(text)
    except ValueError:
        return None


def clean_track(
    metadata: pd.DataFrame,
    timezone: str = "local",
    max_speed_kmh: float = 80.0,
    max_time_gap_minutes: float = 5.0,
    max_segment_distance_km: float = 1.0,
) -> tuple[pd.DataFrame, TrackSummary]:
    normalized = normalize_metadata(metadata, timezone=timezone)
    input_rows = len(normalized)
    valid_mask = normalized.apply(
        lambda row: pd.notna(row["timestamp"]) and valid_coordinate(row["latitude"], row["longitude"]),
        axis=1,
    )
    valid = normalized.loc[valid_mask].copy()
    dropped_invalid = input_rows - len(valid)

    if valid.empty:
        empty = pd.DataFrame(columns=OUTPUT_COLUMNS)
        return empty, TrackSummary(input_rows, dropped_invalid, 0, 0, 0)

    valid["timestamp_sort"] = pd.to_datetime(valid["timestamp"])
    valid = valid.sort_values("timestamp_sort").reset_index(drop=True)

    cleaned = add_segment_diagnostics(
        valid,
        max_time_gap_minutes=max_time_gap_minutes,
        max_segment_distance_km=max_segment_distance_km,
        max_speed_kmh=max_speed_kmh,
    )
    cleaned = cleaned[OUTPUT_COLUMNS]
    summary = TrackSummary(
        input_rows=input_rows,
        dropped_invalid_rows=dropped_invalid,
        dropped_outlier_rows=0,
        output_rows=len(cleaned),
        segments=int(cleaned["segment_id"].nunique()) if not cleaned.empty else 0,
    )
    return cleaned, summary


def add_segment_diagnostics(
    track: pd.DataFrame,
    max_time_gap_minutes: float = 5.0,
    max_segment_distance_km: float = 1.0,
    max_speed_kmh: float = 80.0,
) -> pd.DataFrame:
    cleaned = track.copy().reset_index(drop=True)
    segment_ids = []
    prev_time_gap_minutes: list[float | None] = []
    prev_distance_km: list[float | None] = []
    prev_speed_kmh: list[float | None] = []
    connect_to_prev: list[bool] = []
    break_reasons: list[str] = []
    current_segment = 0

    for index, row in cleaned.iterrows():
        if index == 0:
            segment_ids.append(current_segment)
            prev_time_gap_minutes.append(None)
            prev_distance_km.append(None)
            prev_speed_kmh.append(None)
            connect_to_prev.append(False)
            break_reasons.append("start")
            continue

        previous = cleaned.iloc[index - 1]
        gap_minutes, distance_km, implied_speed_kmh = previous_link_metrics(previous, row)
        reasons = connection_break_reasons(
            previous,
            row,
            gap_minutes=gap_minutes,
            distance_km=distance_km,
            implied_speed_kmh=implied_speed_kmh,
            max_time_gap_minutes=max_time_gap_minutes,
            max_segment_distance_km=max_segment_distance_km,
            max_speed_kmh=max_speed_kmh,
        )
        connects = not reasons
        if not connects:
            current_segment += 1
        segment_ids.append(current_segment)
        prev_time_gap_minutes.append(gap_minutes)
        prev_distance_km.append(distance_km)
        prev_speed_kmh.append(implied_speed_kmh)
        connect_to_prev.append(connects)
        break_reasons.append("" if connects else ";".join(reasons))

    cleaned["segment_id"] = segment_ids
    cleaned["prev_time_gap_minutes"] = prev_time_gap_minutes
    cleaned["prev_distance_km"] = prev_distance_km
    cleaned["prev_speed_kmh"] = prev_speed_kmh
    cleaned["connect_to_prev"] = connect_to_prev
    cleaned["break_reason"] = break_reasons
    return cleaned


def previous_link_metrics(previous: pd.Series, current: pd.Series) -> tuple[float, float, float | None]:
    gap_minutes = (
        pd.Timestamp(current["timestamp"]) - pd.Timestamp(previous["timestamp"])
    ).total_seconds() / 60.0
    distance_km = haversine_km(
        float(previous["latitude"]),
        float(previous["longitude"]),
        float(current["latitude"]),
        float(current["longitude"]),
    )
    if gap_minutes <= 0:
        return gap_minutes, distance_km, None
    return gap_minutes, distance_km, distance_km / (gap_minutes / 60.0)


def connection_break_reasons(
    previous: pd.Series,
    current: pd.Series,
    gap_minutes: float,
    distance_km: float,
    implied_speed_kmh: float | None,
    max_time_gap_minutes: float,
    max_segment_distance_km: float,
    max_speed_kmh: float,
) -> list[str]:
    reasons: list[str] = []
    previous_timestamp = pd.Timestamp(previous["timestamp"])
    current_timestamp = pd.Timestamp(current["timestamp"])
    if current_timestamp.date() != previous_timestamp.date():
        reasons.append("date_change")
    if gap_minutes <= 0:
        reasons.append("non_positive_time_gap")
    if gap_minutes > max_time_gap_minutes:
        reasons.append("time_gap")
    if distance_km > max_segment_distance_km:
        reasons.append("distance")
    if implied_speed_kmh is not None and implied_speed_kmh > max_speed_kmh:
        reasons.append("speed")
    return reasons


def build_geojson(track: pd.DataFrame) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    for segment_id, segment in track.groupby("segment_id", sort=True):
        if len(segment) < 2:
            continue
        coordinates = [
            [float(row["longitude"]), float(row["latitude"])]
            for _, row in segment.iterrows()
        ]
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": coordinates},
                "properties": {"segment_id": int(segment_id), "kind": "trajectory"},
            }
        )

    for _, row in track.iterrows():
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [float(row["longitude"]), float(row["latitude"])],
                },
                "properties": {
                    "file_name": row["file_name"],
                    "timestamp": row["timestamp"],
                    "altitude": _json_value(row["altitude"]),
                    "direction": _json_value(row["direction"]),
                    "segment_id": int(row["segment_id"]),
                    "connect_to_prev": bool(row["connect_to_prev"]),
                    "break_reason": row["break_reason"],
                },
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _json_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    return value


def write_track_csv(track: pd.DataFrame, output_csv: Path) -> None:
    output_csv.parent.mkdir(parents=True, exist_ok=True)
    track.to_csv(output_csv, index=False)


def write_geojson(
    track: pd.DataFrame,
    output_geojson: Path,
) -> None:
    output_geojson.parent.mkdir(parents=True, exist_ok=True)
    output_geojson.write_text(
        json.dumps(build_geojson(track), indent=2),
        encoding="utf-8",
    )

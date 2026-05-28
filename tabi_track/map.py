from __future__ import annotations

from pathlib import Path

import folium
import pandas as pd
from folium import plugins


def build_map(
    track: pd.DataFrame,
    tiles: str | None = None,
    arrows: bool = False,
) -> folium.Map:
    if track.empty:
        return folium.Map(location=[0, 0], zoom_start=2, tiles=tiles)

    center = [float(track["latitude"].mean()), float(track["longitude"].mean())]
    photo_map = folium.Map(location=center, zoom_start=13, tiles=tiles)

    for segment_id, segment in track.groupby("segment_id", sort=True):
        if len(segment) < 2:
            continue
        coordinates = [
            [float(row["latitude"]), float(row["longitude"])]
            for _, row in segment.iterrows()
        ]
        line = folium.PolyLine(
            coordinates,
            color="#2563eb",
            weight=4,
            opacity=0.85,
            tooltip=f"Segment {segment_id}",
        )
        line.add_to(photo_map)
        if arrows:
            plugins.PolyLineTextPath(
                line,
                "  >  ",
                repeat=True,
                offset=8,
                attributes={"fill": "#1d4ed8", "font-weight": "bold", "font-size": "12"},
            ).add_to(photo_map)

    for index, row in track.iterrows():
        popup = folium.Popup(
            "<br>".join(
                [
                    f"<strong>{_escape(row['file_name'])}</strong>",
                    f"timestamp: {_escape(row['timestamp'])}",
                    f"segment_id: {int(row['segment_id'])}",
                    f"sequence_index: {index}",
                ]
            ),
            max_width=320,
        )
        folium.CircleMarker(
            location=[float(row["latitude"]), float(row["longitude"])],
            radius=4,
            color="#1f2937",
            fill=True,
            fill_color="#f97316",
            fill_opacity=0.9,
            popup=popup,
        ).add_to(photo_map)

        if index == 0:
            folium.Marker(
                [float(row["latitude"]), float(row["longitude"])],
                popup=folium.Popup(f"Start<br>{_escape(row['timestamp'])}", max_width=240),
                icon=folium.Icon(color="green", icon="play"),
            ).add_to(photo_map)
        elif index == len(track) - 1:
            folium.Marker(
                [float(row["latitude"]), float(row["longitude"])],
                popup=folium.Popup(f"End<br>{_escape(row['timestamp'])}", max_width=240),
                icon=folium.Icon(color="red", icon="stop"),
            ).add_to(photo_map)

    bounds = [
        [float(track["latitude"].min()), float(track["longitude"].min())],
        [float(track["latitude"].max()), float(track["longitude"].max())],
    ]
    photo_map.fit_bounds(bounds, padding=(24, 24))
    return photo_map


def write_map(
    track: pd.DataFrame,
    output_html: Path,
    tiles: str | None = None,
    arrows: bool = False,
) -> None:
    output_html.parent.mkdir(parents=True, exist_ok=True)
    build_map(
        track,
        tiles=tiles,
        arrows=arrows,
    ).save(output_html)


def _escape(value: object) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#x27;")
    )

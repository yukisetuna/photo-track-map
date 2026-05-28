# tabi_track 使用说明

这个仓库用于把照片里的 GPS/时间元数据整理成旅行轨迹地图。它适合多人旅行后各自用本地照片生成自己的路线图，或者把大家的照片元数据合并后生成一张轨迹图。

整个流程在本地运行，不需要上传照片，也不使用在线地理编码服务。

## 重要隐私提醒

照片 EXIF 元数据可能包含精确位置、拍摄时间、设备信息。请注意：

- 不要把原始照片提交到 GitHub。
- 不要把 `data/metadata/` 和 `outputs/` 里的真实轨迹结果提交到公开仓库，除非你确认可以公开这些位置和时间信息。
- 生成带 `--tiles OpenStreetMap` 的 HTML 地图后，打开地图时浏览器会向 OpenStreetMap 请求地图瓦片，对方可能看到你的 IP 和当前查看区域。
- 默认 `.gitignore` 已忽略 `data/photos/`、`data/metadata/`、`outputs/`。

## 功能

- 从照片目录提取 EXIF 元数据。
- 支持 iPhone HEIC/JPG、相机 JPG 等常见照片格式。
- 推荐用 ExifTool 提取元数据，尤其是 iPhone HEIC。
- 清洗无效 GPS/时间数据。
- 保留所有有效照片点作为地图 marker。
- 只在相邻照片点足够可靠时画轨迹线。
- 导出：
  - `outputs/track_points.csv`
  - `outputs/track.geojson`
  - `outputs/track_map.html`

## 安装

推荐使用 conda：

```bash
conda create -n photo-track python=3.11
conda activate photo-track
conda install -c conda-forge pandas folium pillow python-dateutil pytest exiftool -y
```

如果使用 iPhone HEIC，强烈建议安装 ExifTool：

```bash
conda install -c conda-forge exiftool
```

也可以使用普通虚拟环境：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 快速开始

假设你的照片在：

```text
/path/to/photos
```

### 1. 提取照片元数据

默认 `--method auto` 会优先使用本机 ExifTool；如果找不到 ExifTool，才退回 Python/Pillow。

```bash
python scripts/extract_metadata.py \
  --input /path/to/photos \
  --output data/metadata/photos_metadata.csv
```

如果你确定要强制使用 ExifTool：

```bash
python scripts/extract_metadata.py \
  --input /path/to/photos \
  --output data/metadata/photos_metadata.csv \
  --method exiftool
```

如果你的照片主要是 iPhone HEIC，请优先使用 ExifTool。Python/Pillow 对 HEIC EXIF 的支持有限，可能只能读出少量 JPG 的 GPS。

### 2. 生成清洗后的轨迹数据

```bash
python scripts/build_track.py \
  --metadata data/metadata/photos_metadata.csv \
  --output-csv outputs/track_points.csv \
  --output-geojson outputs/track.geojson \
  --timezone Asia/Tokyo \
  --max-time-gap-minutes 5 \
  --max-segment-distance-km 1 \
  --max-speed-kmh 80
```

这些参数决定相邻两张照片是否连线：

- `--max-time-gap-minutes 5`：两点时间差超过 5 分钟就断线。
- `--max-segment-distance-km 1`：两点距离超过 1 km 就断线。
- `--max-speed-kmh 80`：两点隐含速度超过 80 km/h 就断线。
- 跨天默认断线。

断线不会删除照片点，只是不画两点之间的轨迹线。

### 3. 生成 HTML 地图

不加载在线地图底图：

```bash
python scripts/build_map.py \
  --track-csv outputs/track_points.csv \
  --track-geojson outputs/track.geojson \
  --output-html outputs/track_map.html \
  --arrows
```

加载 OpenStreetMap 真实地图底图：

```bash
python scripts/build_map.py \
  --track-csv outputs/track_points.csv \
  --track-geojson outputs/track.geojson \
  --output-html outputs/track_map.html \
  --tiles OpenStreetMap \
  --arrows
```

生成后，用浏览器打开：

```text
outputs/track_map.html
```

## CSV 输出字段

`outputs/track_points.csv` 包含：

```text
file_name
timestamp
latitude
longitude
altitude
direction
segment_id
prev_time_gap_minutes
prev_distance_km
prev_speed_kmh
connect_to_prev
break_reason
```

字段含义：

- `file_name`：照片文件名或路径。
- `timestamp`：标准化后的拍摄时间。
- `latitude` / `longitude`：纬度和经度。
- `altitude`：海拔，可能为空。
- `direction`：拍摄方向，可能为空。
- `segment_id`：可靠轨迹段编号。
- `prev_time_gap_minutes`：和前一个有效点的时间差。
- `prev_distance_km`：和前一个有效点的距离。
- `prev_speed_kmh`：和前一个有效点之间的隐含速度。
- `connect_to_prev`：是否和前一个点连线。
- `break_reason`：为什么不和前一个点连线。

`break_reason` 常见值：

- `start`：第一个点。
- `date_change`：跨天。
- `non_positive_time_gap`：时间没有递增。
- `time_gap`：时间间隔太大。
- `distance`：距离太远。
- `speed`：隐含速度太快。

多个原因会用分号连接，例如：

```text
time_gap;distance;speed
```

## GeoJSON 说明

`outputs/track.geojson` 会包含：

- 每个有效照片点的 `Point` feature。
- 每个可靠轨迹段的 `LineString` feature。

注意 GeoJSON 坐标顺序是：

```text
[longitude, latitude]
```

也就是 `[经度, 纬度]`，不是 `[纬度, 经度]`。

## 手动使用 ExifTool CSV

如果你想自己先用 ExifTool 导出 CSV，可以运行：

```bash
exiftool -csv -r -n \
  -FileName -SourceFile -DateTimeOriginal -CreateDate -GPSDateTime \
  -GPSLatitude -GPSLongitude -GPSAltitude -GPSImgDirection \
  /path/to/photos > data/metadata/photos_metadata.csv
```

然后从第二步开始运行：

```bash
python scripts/build_track.py \
  --metadata data/metadata/photos_metadata.csv \
  --output-csv outputs/track_points.csv \
  --output-geojson outputs/track.geojson \
  --timezone Asia/Tokyo
```

## 常见问题

### 为什么 iPhone HEIC 只生成了几个点？

通常是因为使用了 Python/Pillow 直接提取，而它没有正确读取 HEIC 的 EXIF。请安装 ExifTool，并使用：

```bash
python scripts/extract_metadata.py \
  --input /path/to/photos \
  --output data/metadata/photos_metadata.csv \
  --method exiftool
```

### 为什么轨迹线断成很多段？

这是预期行为。照片点通常很稀疏，如果强行连线，会把不相关的位置连起来，地图看起来很乱。

默认只有满足这些条件才会连线：

- 时间递增。
- 不跨天。
- 时间差不超过 5 分钟。
- 距离不超过 1 km。
- 隐含速度不超过 80 km/h。

如果你想让线更连续，可以适当放宽参数，例如：

```bash
python scripts/build_track.py \
  --metadata data/metadata/photos_metadata.csv \
  --output-csv outputs/track_points.csv \
  --output-geojson outputs/track.geojson \
  --timezone Asia/Tokyo \
  --max-time-gap-minutes 10 \
  --max-segment-distance-km 2 \
  --max-speed-kmh 120
```

### 可以把多个人的照片放一起吗？

可以，把照片放到同一个目录下再提取 metadata 即可。但要注意：

- 不同人的相机时间可能有偏差。
- 多个人同时在不同地点拍照时，轨迹会频繁断线。
- 如果要做每个人独立路线，建议每个人单独跑一遍。

## 测试

```bash
python -m pytest
```

测试只使用合成 metadata，不需要真实照片。

## 上传 GitHub 前检查

提交前建议运行：

```bash
git status --short
```

确认不要提交这些目录：

```text
data/photos/
data/metadata/
outputs/
```

如果你已经生成了真实轨迹，这些文件会留在本地，但默认不会被 git 跟踪。

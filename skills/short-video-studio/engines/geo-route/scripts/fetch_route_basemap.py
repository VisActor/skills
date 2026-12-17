#!/usr/bin/env python3
"""Fetch real WGS84 Esri satellite/topo/globe basemaps and compute normalized stop coordinates.

Supports 3 styles matching geo-route's data-driven route components:
  - satellite: 2x HD Esri World Imagery (2160x3840) for `sat-flight-map` (budget-transit)
  - topo:      Esri World Topographic Map (960x1180) for `route-map` (city-guide)
  - globe:     Equirectangular 2048x1024 world satellite texture for `globe-route` (globe-budget)
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

TILE_URLS = {
    "satellite": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    "topo": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
    "globe": "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
}
USER_AGENT = "VisActorTravelSkill/2.4"
TILE_CACHE_DIR = Path(tempfile.gettempdir()) / "visactor-tile-cache"


def deg2num(lat_deg: float, lon_deg: float, zoom: int) -> tuple[float, float]:
    lat_rad = math.radians(lat_deg)
    n = 2.0**zoom
    x = (lon_deg + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    return x, y


def fetch_tile(url: str, retries: int = 4) -> Image.Image:
    TILE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = TILE_CACHE_DIR / f"{hashlib.sha1(url.encode('utf-8')).hexdigest()}.jpg"
    if cache_path.is_file() and cache_path.stat().st_size > 256:
        try:
            with Image.open(cache_path) as cached:
                return cached.convert("RGB")
        except Exception:
            cache_path.unlink(missing_ok=True)

    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=22) as resp:
                data = resp.read()
            im = Image.open(io.BytesIO(data)).convert("RGB")
            tmp_path = cache_path.with_suffix(f".{attempt}.tmp")
            tmp_path.write_bytes(data)
            tmp_path.replace(cache_path)
            return im
        except Exception as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(0.6 * (2**attempt))
    raise RuntimeError(f"failed to fetch tile after {retries} attempts: {url} ({last_exc})")


def _fetch_grid(coords: list[tuple[int, int, str]]) -> dict[tuple[int, int], Image.Image]:
    out: dict[tuple[int, int], Image.Image] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {(tx, ty): pool.submit(fetch_tile, url) for tx, ty, url in coords}
        for key, fut in futs.items():
            out[key] = fut.result()
    return out


def build_globe(
    out_path: Path, zoom: int = 3, stops: list[dict] | None = None, detail_out: Path | None = None
) -> dict:
    n = 2**zoom
    ts = 256
    merc = Image.new("RGB", (n * ts, n * ts))
    world_jobs = [
        (tx, ty, TILE_URLS["globe"].format(z=zoom, x=tx, y=ty))
        for tx in range(n)
        for ty in range(n)
    ]
    world_tiles = _fetch_grid(world_jobs)
    for (tx, ty), im in world_tiles.items():
        merc.paste(im, (tx * ts, ty * ts))
    w, h = 2048, 1024
    eq = Image.new("RGB", (w, h))
    mpix, epix = merc.load(), eq.load()
    mw, mh = merc.size
    max_lat = math.degrees(math.atan(math.sinh(math.pi)))
    for y in range(h):
        lat = 90.0 - (y + 0.5) / h * 180.0
        lat_c = max(-max_lat + 0.01, min(max_lat - 0.01, lat))
        my = int((1.0 - math.asinh(math.tan(math.radians(lat_c))) / math.pi) / 2.0 * mh)
        my = max(0, min(mh - 1, my))
        for x in range(w):
            epix[x, y] = mpix[int((x / w) * mw) % mw, my]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    eq.save(out_path, "JPEG", quality=92)
    result = {
        "style": "globe",
        "output": str(out_path),
        "size": [w, h],
        "credit": "© Esri, Maxar, Earthstar Geographics",
    }
    # When regional stops are supplied, also fetch a high-resolution equirectangular satellite patch
    # covering the route's padded bounding box so deep regional globe zoom stays razor-sharp.
    if stops and len(stops) >= 2:
        lons = [float(s["lon"]) for s in stops]
        lats = [float(s["lat"]) for s in stops]
        mid_lat = (min(lats) + max(lats)) * 0.5
        cos_lat = max(0.25, math.cos(math.radians(mid_lat)))
        span_lon = max(0.35, max(lons) - min(lons))
        span_lat = max(0.35, max(lats) - min(lats))
        eff_span = max(span_lon * cos_lat, span_lat)
        if eff_span < 42.0:
            # Pad generously (~1.35x on each side) so the spherical zoom viewport never shows patch seams
            half_lon = max(span_lon * 1.45, span_lat / cos_lat * 1.35, 1.4)
            half_lat = max(span_lat * 1.45, span_lon * cos_lat * 1.35, 1.1)
            c_lon = (min(lons) + max(lons)) * 0.5
            c_lat = mid_lat
            d_min_lon = max(-179.5, c_lon - half_lon)
            d_max_lon = min(179.5, c_lon + half_lon)
            d_min_lat = max(-80.0, c_lat - half_lat)
            d_max_lat = min(80.0, c_lat + half_lat)
            # Pick tile zoom so ~6..10 tiles span the patch (~1500-2500 px source detail)
            patch_span = max(d_max_lon - d_min_lon, d_max_lat - d_min_lat)
            dz = (
                9
                if patch_span < 3.5
                else (8 if patch_span < 7.5 else (7 if patch_span < 15.0 else 6))
            )
            x0, y0 = deg2num(d_max_lat, d_min_lon, dz)
            x1, y1 = deg2num(d_min_lat, d_max_lon, dz)
            tx0, ty0 = int(math.floor(x0)), int(math.floor(y0))
            tx1, ty1 = int(math.floor(x1)), int(math.floor(y1))
            # Guard tile count <= 81 for fast fetch
            while (tx1 - tx0 + 1) * (ty1 - ty0 + 1) > 81 and dz > 4:
                dz -= 1
                x0, y0 = deg2num(d_max_lat, d_min_lon, dz)
                x1, y1 = deg2num(d_min_lat, d_max_lon, dz)
                tx0, ty0 = int(math.floor(x0)), int(math.floor(y0))
                tx1, ty1 = int(math.floor(x1)), int(math.floor(y1))
            pm = Image.new("RGB", ((tx1 - tx0 + 1) * ts, (ty1 - ty0 + 1) * ts))
            patch_jobs = [
                (tx, ty, TILE_URLS["globe"].format(z=dz, x=tx, y=ty))
                for tx in range(tx0, tx1 + 1)
                for ty in range(ty0, ty1 + 1)
            ]
            patch_tiles = _fetch_grid(patch_jobs)
            for (tx, ty), im in patch_tiles.items():
                pm.paste(im, ((tx - tx0) * ts, (ty - ty0) * ts))
            dw, dh = 1536, 1536
            deq = Image.new("RGB", (dw, dh))
            pm_pix, deq_pix = pm.load(), deq.load()
            pm_w, pm_h = pm.size
            for py in range(dh):
                lat = d_max_lat - (py + 0.5) / dh * (d_max_lat - d_min_lat)
                _, my_f = deg2num(lat, d_min_lon, dz)
                sy = max(0, min(pm_h - 1, int((my_f - ty0) * ts)))
                for px in range(dw):
                    lon = d_min_lon + (px + 0.5) / dw * (d_max_lon - d_min_lon)
                    mx_f, _ = deg2num(lat, lon, dz)
                    sx = max(0, min(pm_w - 1, int((mx_f - tx0) * ts)))
                    deq_pix[px, py] = pm_pix[sx, sy]
            d_path = detail_out or out_path.with_name(f"{out_path.stem}-detail.jpg")
            d_path.parent.mkdir(parents=True, exist_ok=True)
            deq.save(d_path, "JPEG", quality=92)
            bbox = [
                round(d_min_lon, 5),
                round(d_min_lat, 5),
                round(d_max_lon, 5),
                round(d_max_lat, 5),
            ]
            meta_path = d_path.with_suffix(".json")
            meta_path.write_text(
                json.dumps({"bbox": bbox, "zoom": dz, "size": [dw, dh]}, indent=2) + "\n",
                encoding="utf-8",
            )
            result["detail_output"] = str(d_path)
            result["detail_bbox"] = bbox
            result["detail_zoom"] = dz
    return result


def build_region(
    style: str,
    stops: list[dict],
    out_path: Path,
    coords_out: Path | None,
    width: int,
    height: int,
    zoom: int | None,
) -> dict:
    if len(stops) < 2:
        raise ValueError("need at least 2 stops with lon/lat")
    lons = [float(s["lon"]) for s in stops]
    lats = [float(s["lat"]) for s in stops]
    span_lon = max(0.006, max(lons) - min(lons))
    span_lat = max(0.006, max(lats) - min(lats))
    pad_x = span_lon * 0.42
    pad_y = span_lat * 0.45
    min_lon, max_lon = min(lons) - pad_x, max(lons) + pad_x
    min_lat, max_lat = max(-80.0, min(lats) - pad_y), min(80.0, max(lats) + pad_y)

    # Adjust bbox to match target aspect ratio cleanly in Web Mercator space
    aspect = width / height
    if zoom is None:
        max_span = max(max_lon - min_lon, max_lat - min_lat)
        if max_span > 20:
            zoom = 5
        elif max_span > 8:
            zoom = 7 if style == "satellite" else 6
        elif max_span > 2:
            zoom = 8
        elif max_span > 0.3:
            zoom = 11
        elif max_span > 0.05:
            zoom = 14
        else:
            zoom = 16

    x0, y0 = deg2num(max_lat, min_lon, zoom)
    x1, y1 = deg2num(min_lat, max_lon, zoom)
    cur_w, cur_h = max(1e-4, x1 - x0), max(1e-4, y1 - y0)
    if cur_w / cur_h < aspect:
        need_w = cur_h * aspect
        cx = (x0 + x1) / 2
        x0, x1 = cx - need_w / 2, cx + need_w / 2
    else:
        need_h = cur_w / aspect
        cy = (y0 + y1) / 2
        y0, y1 = cy - need_h / 2, cy + need_h / 2

    # Keep vertical window inside valid Esri satellite imagery latitude bounds (76N .. 70S)
    # so wide intercontinental routes (e.g. Shanghai -> Milan) never show a grey Arctic no-data band.
    _, y_north_limit = deg2num(76.0, 0.0, zoom)
    _, y_south_limit = deg2num(-70.0, 0.0, zoom)
    max_valid_h = max(1e-4, y_south_limit - y_north_limit)
    if (y1 - y0) > max_valid_h:
        y0, y1 = y_north_limit, y_south_limit
        need_w = max_valid_h * aspect
        cx = (x0 + x1) / 2
        x0, x1 = cx - need_w / 2, cx + need_w / 2
    else:
        if y0 < y_north_limit:
            shift = y_north_limit - y0
            y0, y1 = y0 + shift, y1 + shift
        if y1 > y_south_limit:
            shift = y1 - y_south_limit
            y0, y1 = max(y_north_limit, y0 - shift), y_south_limit

    n_tiles = 1 << zoom
    tx0, ty0 = int(math.floor(x0)), int(math.floor(y0))
    tx1, ty1 = int(math.floor(x1)), int(math.floor(y1))
    ts = 256
    canvas = Image.new("RGB", ((tx1 - tx0 + 1) * ts, (ty1 - ty0 + 1) * ts))
    region_jobs = [
        (tx, ty, TILE_URLS[style].format(z=zoom, x=tx % n_tiles, y=max(0, min(n_tiles - 1, ty))))
        for tx in range(tx0, tx1 + 1)
        for ty in range(ty0, ty1 + 1)
    ]
    region_tiles = _fetch_grid(region_jobs)
    for (tx, ty), im in region_tiles.items():
        canvas.paste(im, ((tx - tx0) * ts, (ty - ty0) * ts))

    cropped = canvas.crop(((x0 - tx0) * ts, (y0 - ty0) * ts, (x1 - tx0) * ts, (y1 - ty0) * ts))
    resized = cropped.resize((width, height), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fmt = "PNG" if out_path.suffix.lower() == ".png" else "JPEG"
    resized.save(out_path, fmt, quality=91)

    normalized = []
    for s in stops:
        px, py = deg2num(float(s["lat"]), float(s["lon"]), zoom)
        normalized.append(
            {
                **s,
                "x": round((px - x0) / (x1 - x0), 4),
                "y": round((py - y0) / (y1 - y0), 4),
            }
        )
    if coords_out:
        coords_out.parent.mkdir(parents=True, exist_ok=True)
        coords_out.write_text(
            json.dumps(normalized, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    credit = (
        "© Esri, Maxar, Earthstar Geographics"
        if style == "satellite"
        else "© Esri · World Topographic Map"
    )
    return {
        "style": style,
        "zoom": zoom,
        "output": str(out_path),
        "size": [width, height],
        "stops": normalized,
        "credit": credit,
    }


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Fetch real WGS84 Esri basemaps and compute normalized stop coordinates."
    )
    ap.add_argument("--style", choices=("satellite", "topo", "globe"), required=True)
    ap.add_argument(
        "--stops",
        help="JSON file containing [{name, lon, lat, ...}] (required for satellite/topo; recommended for globe regional HD patch)",
    )
    ap.add_argument("--out", required=True, help="Output image path (.jpg or .png)")
    ap.add_argument(
        "--detail-out", help="Optional output path for globe regional HD satellite patch"
    )
    ap.add_argument(
        "--coords-out", help="Optional output JSON path for normalized stop coordinates"
    )
    ap.add_argument("--width", type=int, help="Override output width")
    ap.add_argument("--height", type=int, help="Override output height")
    ap.add_argument("--zoom", type=int, help="Override slippy tile zoom level")
    args = ap.parse_args()

    out_path = Path(args.out)
    if args.style == "globe":
        stops = json.loads(Path(args.stops).read_text(encoding="utf-8")) if args.stops else None
        detail_out = Path(args.detail_out) if args.detail_out else None
        result = build_globe(out_path, zoom=args.zoom or 3, stops=stops, detail_out=detail_out)
        if args.coords_out and result.get("detail_bbox"):
            Path(args.coords_out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.coords_out).write_text(
                json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
    else:
        if not args.stops:
            raise SystemExit("--stops JSON is required for satellite and topo styles")
        stops = json.loads(Path(args.stops).read_text(encoding="utf-8"))
        w = args.width or (2160 if args.style == "satellite" else 960)
        h = args.height or (3840 if args.style == "satellite" else 1180)
        result = build_region(
            args.style,
            stops,
            out_path,
            Path(args.coords_out) if args.coords_out else None,
            w,
            h,
            args.zoom,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

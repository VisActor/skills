#!/usr/bin/env python3
"""Render a sourced WGS84 map specification to a static, editable SVG.

Input contract and usage: references/geographic-map.md. No network requests.
"""

from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
from file_output import require_new, write_new


def object_value(value, label):
    if not isinstance(value, dict):
        raise ValueError(
            f"{label}: provide a JSON object, not null, an array or a string; see geographic-map.md"
        )
    return value


def coordinate(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("Coordinates must be [longitude, latitude]")
    lon, lat = value
    if any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in value
    ):
        raise ValueError("Coordinates must be finite numbers")
    if not -180 <= lon <= 180 or not -85 <= lat <= 85:
        raise ValueError("WGS84 longitude/latitude out of supported range")
    return float(lon), float(lat)


def mercator(point):
    lon, lat = coordinate(point)
    return math.radians(lon), math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def project_factory(bbox, width, height, padding=45):
    if not isinstance(bbox, list) or len(bbox) != 4:
        raise ValueError("bbox must be [west, south, east, north]")
    west, south = coordinate(bbox[:2])
    east, north = coordinate(bbox[2:])
    if west >= east or south >= north:
        raise ValueError("bbox must increase; antimeridian crossing is not supported")
    if width < 300 or height < 300:
        raise ValueError("Map canvas must be at least 300 × 300")
    x0, y0 = mercator([west, south])
    x1, y1 = mercator([east, north])
    scale = min((width - padding * 2) / (x1 - x0), (height - padding * 2) / (y1 - y0))
    ox = (width - scale * (x1 - x0)) / 2
    oy = (height - scale * (y1 - y0)) / 2

    def project(point):
        lon, lat = coordinate(point)
        if not west <= lon <= east or not south <= lat <= north:
            raise ValueError("Geometry outside bbox; clip or expand the source extent first")
        x, y = mercator(point)
        return ox + (x - x0) * scale, oy + (y1 - y) * scale

    return project


def render(spec, width=650, height=850):
    object_value(spec, "Map input")
    source = object_value(spec.get("source", {}), "source")
    for key in ("name", "url", "attribution", "retrieved"):
        if not isinstance(source.get(key), str) or not source[key].strip():
            raise ValueError(f"Map source.{key} is required")
    if not source["url"].startswith(("https://", "http://")):
        raise ValueError("Map source URL must be HTTP(S)")
    project = project_factory(spec.get("bbox"), width, height)
    stops = spec.get("stops", [])
    if not isinstance(stops, list):
        raise ValueError("stops: provide an array of 1–8 stop objects; see geographic-map.md")
    if not 1 <= len(stops) <= 8:
        raise ValueError("Use 1–8 stops; split dense routes across pages")
    indexed = {}
    for stop in stops:
        object_value(stop, "stops[]")
        key = stop.get("id")
        if not isinstance(key, str) or not key or key in indexed:
            raise ValueError("Stop ids must be unique nonempty strings")
        if any(
            not isinstance(stop.get(k), str) or not stop[k].strip() for k in ("label", "source")
        ):
            raise ValueError("Every stop needs a label and coordinate source")
        indexed[key] = (stop, project(stop.get("coordinates")))
    order = spec.get("order", list(indexed))
    if (
        not isinstance(order, list)
        or any(not isinstance(k, str) for k in order)
        or len(order) != len(indexed)
        or len(set(order)) != len(order)
        or set(order) != set(indexed)
    ):
        raise ValueError("order must contain each stop id exactly once")
    features = spec.get("features", [])
    if not isinstance(features, list) or not features:
        raise ValueError("A geographic map requires sourced base geometry")
    styles = {
        "green": ("#d9e4da", "#cad9cd", 1),
        "water": ("#b8d5d9", "#9cbdc1", 1),
        "building": ("#d4c5ae", "#c2af95", 1),
        "road": ("none", "#c3cbc5", 3),
        "path": ("none", "#aebeb4", 1.6),
        "boundary": ("none", "#8aa696", 1.5),
    }
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" data-image-policy="diagram" data-image-reason="Sourced WGS84 geography; dashed connectors show visit order, not navigation">',
        "<title>地理位置与建议游览顺序</title>",
        f"<desc>{html.escape(source['name'])} · {html.escape(source['retrieved'])}; Web Mercator, north up.</desc>",
        f'<rect width="{width}" height="{height}" fill="#e9eeea"/>',
    ]
    for feature in features:
        object_value(feature, "features[]")
        geom = object_value(feature.get("geometry", {}), "features[].geometry")
        kind = object_value(feature.get("properties", {}), "features[].properties").get("kind")
        if not isinstance(kind, str) or kind not in styles:
            raise ValueError(f"Unknown feature kind: {kind}")
        typ, coords = geom.get("type"), geom.get("coordinates")
        if not isinstance(coords, list):
            raise ValueError(
                "features[].geometry.coordinates: provide an array of WGS84 coordinates; Polygon uses an array of closed rings"
            )
        if typ not in ("LineString", "Polygon"):
            raise ValueError("Supported geometry: LineString or Polygon (including holes)")
        rings = coords if typ == "Polygon" else [coords]
        d = []
        for ring in rings:
            if not isinstance(ring, list) or len(ring) < (4 if typ == "Polygon" else 2):
                raise ValueError("Geometry has too few vertices")
            if typ == "Polygon" and ring[0] != ring[-1]:
                raise ValueError("Polygon rings must be closed")
            pts = [project(p) for p in ring]
            d.append(
                "M"
                + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
                + (" Z" if typ == "Polygon" else "")
            )
        fill, stroke, sw = styles[kind]
        if typ != "Polygon":
            fill = "none"
        parts.append(
            f'<path d="{" ".join(d)}" fill="{fill}" fill-rule="evenodd" stroke="{stroke}" stroke-width="{sw}"/>'
        )
    # Deliberately straight connectors: geographic endpoints, no routing claim.
    for left, right in zip(order, order[1:]):
        x1, y1 = indexed[left][1]
        x2, y2 = indexed[right][1]
        parts.append(
            f'<path data-from="{html.escape(left, quote=True)}" data-to="{html.escape(right, quote=True)}" d="M{x1:.2f},{y1:.2f} L{x2:.2f},{y2:.2f}" fill="none" stroke="#225b58" stroke-width="4" stroke-dasharray="8 7"/>'
        )
    for number, key in enumerate(order, 1):
        stop, (x, y) = indexed[key]
        parts.append(
            f'<g data-stop="{html.escape(key, quote=True)}"><title>{html.escape(stop["label"])}</title><circle cx="{x:.2f}" cy="{y:.2f}" r="22" fill="#225b58" stroke="#f2f5f5" stroke-width="3"/><text x="{x:.2f}" y="{y + 7:.2f}" text-anchor="middle" font-family="sans-serif" font-size="20" fill="white">{number:02}</text></g>'
        )
    parts.append(
        f'<path d="M{width - 36},63 L{width - 36},32 M{width - 44},42 L{width - 36},32 L{width - 28},42" fill="none" stroke="#225b58" stroke-width="2"/><text x="{width - 36}" y="85" text-anchor="middle" font-family="sans-serif" font-size="17" fill="#225b58">N</text>'
    )
    attribution = source["attribution"]
    line_length = max(18, (width - 28) // 14)
    lines = [attribution[i : i + line_length] for i in range(0, len(attribution), line_length)]
    if len(lines) > 4:
        raise ValueError("Attribution too long for the map; use a concise credit and link")
    credit_height = len(lines) * 19 + 12
    parts.append(
        f'<rect x="0" y="{height - credit_height}" width="{width}" height="{credit_height}" fill="#f2f5f5"/>'
    )
    parts.append(f'<a href="{html.escape(source["url"], quote=True)}">')
    for i, line in enumerate(lines):
        parts.append(
            f'<text x="14" y="{height - credit_height + 21 + i * 19}" font-family="sans-serif" font-size="14" fill="#233b3a">{html.escape(line)}</text>'
        )
    parts.append("</a>")
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--width", type=int, default=650)
    parser.add_argument("--height", type=int, default=850)
    args = parser.parse_args()
    try:
        require_new(args.output)
        spec = json.loads(args.input.read_text(encoding="utf-8"))
        svg = render(spec, args.width, args.height)
        write_new(args.output, svg)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(
            1,
            f"Map generation failed: {error}\nCorrect the stated input using references/geographic-map.md; keep existing artifacts and retry with a new --output filename.\n",
        )


if __name__ == "__main__":
    main()

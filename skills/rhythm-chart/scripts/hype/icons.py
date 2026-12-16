"""Pure data-driven icon normalization & resolution for Rhythm Chart.

Zero built-in icon assets or hardcoded brand/keyword tables: every dataset supplies
its own ``icons`` map (``{iconId: "data:image/...;base64,..."}``) in its evidence JSON,
and references those IDs uniformly across ``events[]``, ``ranking.entries[]``, and
``dynamicBar.entities{}``.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from base64 import b64decode, b64encode

_DATA_URI_RE = re.compile(r"^data:image/(svg\+xml|png|webp|jpeg|jpg|gif);base64,([A-Za-z0-9+/=\s]+)$", re.IGNORECASE)
_DUP_XMLNS_RE = re.compile(r'\s+xmlns="http://www\.w3\.org/2000/svg"')


def sanitize_svg_data_uri(uri: str, target_dim: int = 128) -> str:
    """Ensure SVG data URIs are valid single-xmlns XML with explicit pixel width/height for Canvas2D."""
    m = _DATA_URI_RE.match(uri.strip())
    if not m or m.group(1).lower() != "svg+xml":
        return uri.strip()
    try:
        raw_text = b64decode(m.group(2)).decode("utf-8", errors="replace").strip()
        # Fix duplicate xmlns="http://www.w3.org/2000/svg" on the root <svg> tag before strict XML parsing
        first_gt = raw_text.find(">")
        if first_gt > 0:
            head = raw_text[:first_gt]
            if head.count('xmlns="http://www.w3.org/2000/svg"') > 1:
                head = _DUP_XMLNS_RE.sub("", head)
                head = head.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
                raw_text = head + raw_text[first_gt:]
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        root = ET.fromstring(raw_text)
        # Drop any literal un-namespaced xmlns key that would duplicate the default namespace declaration
        root.attrib.pop("xmlns", None)
        vb_raw = (root.attrib.get("viewBox") or "").strip()
        w_out = h_out = target_dim
        if vb_raw:
            parts = [float(x) for x in re.split(r"[\s,]+", vb_raw) if x]
            if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
                vw, vh = parts[2], parts[3]
                if vw >= vh:
                    w_out = target_dim
                    h_out = max(1, round(target_dim * vh / vw))
                else:
                    h_out = target_dim
                    w_out = max(1, round(target_dim * vw / vh))
        root.attrib["width"] = str(w_out)
        root.attrib["height"] = str(h_out)
        svg_bytes = ET.tostring(root, encoding="utf-8", xml_declaration=False)
        return "data:image/svg+xml;base64," + b64encode(svg_bytes).decode("ascii")
    except Exception:
        return uri.strip()


def is_valid_icon_uri(value) -> bool:
    """Return True iff ``value`` is a well-formed inline base64 image data URI."""
    return isinstance(value, str) and bool(_DATA_URI_RE.match(value.strip()))


def normalize_icon_key(key: str) -> str:
    return str(key or "").strip().removeprefix("logos/").removesuffix(".png")


def normalize_icons_map(*maps) -> dict[str, str]:
    """Merge one or more ``{iconId: data_uri}`` dicts into one validated clean icon map."""
    out: dict[str, str] = {}
    for raw in maps:
        if not isinstance(raw, dict):
            continue
        for raw_key, val in raw.items():
            key = normalize_icon_key(str(raw_key or ""))
            if not key or key == "_bin":
                continue
            if is_valid_icon_uri(val):
                out[key] = sanitize_svg_data_uri(val)
    return out


def lookup_icon(key: str, available_icons: dict[str, str] | None) -> tuple[str, str]:
    """Resolve an icon reference (key or inline data URI) against ``available_icons``.

    Returns ``(canonical_key, data_uri)`` or ``("", "")`` when unavailable.
    """
    raw = str(key or "").strip()
    if not raw:
        return "", ""
    if is_valid_icon_uri(raw):
        return raw, raw
    if not isinstance(available_icons, dict) or not available_icons:
        return "", ""
    if raw in available_icons and is_valid_icon_uri(available_icons[raw]):
        return raw, available_icons[raw]
    norm = normalize_icon_key(raw)
    if norm in available_icons and is_valid_icon_uri(available_icons[norm]):
        return norm, available_icons[norm]
    lo = norm.lower()
    if lo in available_icons and is_valid_icon_uri(available_icons[lo]):
        return lo, available_icons[lo]
    for k, v in available_icons.items():
        if k.lower() == lo and is_valid_icon_uri(v):
            return k, v
    return "", ""


def is_brand_icon(icon_id: str, available_icons: dict[str, str] | None = None) -> bool:
    """Return True iff ``icon_id`` resolves to a valid image URI in ``available_icons``."""
    k, uri = lookup_icon(icon_id, available_icons)
    return bool(k and uri)


def resolve_event_icon(event: dict, *, available_icons: dict[str, str] | None = None) -> dict:
    """Resolve ``{icon, brand, color, explicit}`` strictly from the dataset's own ``icons`` map."""
    if not isinstance(event, dict):
        return {"icon": "", "brand": "", "color": "", "explicit": False}
    raw_icon = str(event.get("icon") or event.get("logo") or "").strip()
    explicit_brand = str(event.get("brand") or "").strip()[:24]
    explicit_color = str(event.get("iconColor") or event.get("color") or "").strip()[:16]
    key, uri = lookup_icon(raw_icon, available_icons)
    if key and uri:
        return {
            "icon": key,
            "brand": explicit_brand,
            "color": explicit_color,
            "explicit": True,
        }
    return {"icon": "", "brand": "", "color": "", "explicit": False}

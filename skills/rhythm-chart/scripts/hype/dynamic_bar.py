"""Pure data-driven Dynamic Bar Race HUD schema & normalization (zero built-in data or icons).

Powers the ``dynamic-bar`` component module (动态条形榜挂件) using multi-period real-entity
snapshots and dataset-supplied ``icons`` from each dataset's evidence JSON.
"""

from __future__ import annotations

import math

from hype.icons import is_valid_icon_uri, normalize_icons_map
from hype.ranking import infer_decimals, resolve_entity_visual

VALID_POSITIONS = ("top-right", "top-left")

MISSING_DYNAMIC_BAR_ERROR = (
    "缺少动态条形榜（dynamicBar）真实实体数据：引擎已移除年份兜底合成。"
    "请在证据 JSON 中提供与标的强相关的真实实体 dynamicBar（含 entities 与至少 2 期 snapshots 及顶层 icons 映射），"
    "或显式关闭动态条形榜（--no-dynamic-bar）。"
)


def normalize_dynamic_bar_view(view: dict | None) -> dict:
    """Normalize dynamic-bar widget settings from either structured or flat UI ``view`` keys."""
    view = view if isinstance(view, dict) else {}
    raw_cfg = view.get("dynamicBar")
    enabled = True
    top = 5
    position = "top-right"

    if isinstance(raw_cfg, bool):
        enabled = raw_cfg
    elif isinstance(raw_cfg, dict):
        if "enabled" in raw_cfg:
            enabled = bool(raw_cfg["enabled"])
        if raw_cfg.get("top") is not None:
            try:
                top = int(raw_cfg["top"])
            except (TypeError, ValueError):
                top = 5
        if isinstance(raw_cfg.get("position"), str) and raw_cfg["position"] in VALID_POSITIONS:
            position = raw_cfg["position"]

    if "dynamic_bar" in view:
        enabled = bool(view["dynamic_bar"])
    if view.get("dynamic_bar_top") is not None:
        try:
            top = int(view["dynamic_bar_top"])
        except (TypeError, ValueError):
            pass
    pos_flat = view.get("dynamic_bar_pos")
    if isinstance(pos_flat, str) and pos_flat in VALID_POSITIONS:
        position = pos_flat

    top = max(1, min(10, int(top)))
    return {"enabled": bool(enabled), "top": top, "position": position}


def normalize_dynamic_bar(
    raw: dict | None,
    series=None,
    *,
    available_icons: dict[str, str] | None = None,
    shared_logos: dict | None = None,
    max_keep: int = 14,
) -> dict | None:
    """Validate and normalize a dynamic-bar payload strictly against dataset-supplied icons."""
    if not isinstance(raw, dict):
        return None
    raw_entities = raw.get("entities")
    raw_snaps = raw.get("snapshots")
    if not isinstance(raw_entities, dict) or not raw_entities:
        return None
    if not isinstance(raw_snaps, list) or not raw_snaps:
        return None

    order = str(raw.get("order") or "desc").strip().lower()
    if order not in ("desc", "asc"):
        order = "desc"
    direction = -1 if order == "desc" else 1
    compute_change = bool(raw.get("computeChange", True))

    parsed_snaps = []
    seen_dates: set[str] = set()
    for snap in raw_snaps:
        if not isinstance(snap, dict):
            continue
        day = str(snap.get("date") or "").strip()
        if not day or day in seen_dates:
            continue
        vals_map = snap.get("values")
        if not isinstance(vals_map, dict) or not vals_map:
            continue
        amts_map = snap.get("amounts") if isinstance(snap.get("amounts"), dict) else {}
        quotes_map = snap.get("quotes") if isinstance(snap.get("quotes"), dict) else {}
        vals: dict[str, float] = {}
        amts: dict[str, float] = {}
        quotes: dict[str, float] = {}
        for code, val in vals_map.items():
            if code not in raw_entities or val is None:
                continue
            if not isinstance(val, (int, float)) or not math.isfinite(val):
                continue
            vals[code] = float(val)
            a = amts_map.get(code)
            if isinstance(a, (int, float)) and math.isfinite(a):
                amts[code] = float(a)
            q = quotes_map.get(code)
            if isinstance(q, (int, float)) and math.isfinite(q):
                quotes[code] = float(q)
        if not vals:
            continue
        seen_dates.add(day)
        parsed_snaps.append({"date": day, "values": vals, "amounts": amts, "quotes": quotes})

    if not parsed_snaps:
        return None
    parsed_snaps.sort(key=lambda s: s["date"])

    # Slice snapshots to the active series window while keeping one anchor snapshot <= first_date.
    if series is not None and getattr(series, "dates", None):
        first_day = str(series.dates[0])
        last_day = str(series.dates[-1])
        before = [s for s in parsed_snaps if s["date"] <= first_day]
        inside = [s for s in parsed_snaps if first_day < s["date"] <= last_day]
        after = [s for s in parsed_snaps if s["date"] > last_day]
        selected = []
        if before:
            selected.append(before[-1])
        selected.extend(inside)
        if not selected:
            selected.append(after[0] if after else parsed_snaps[0])
        elif len(selected) == 1 and after:
            selected.append(after[0])
        parsed_snaps = selected

    kept_codes: set[str] = set()
    for snap in parsed_snaps:
        ranked = sorted(snap["values"].items(), key=lambda kv: (direction * kv[1], kv[0]))
        for code, _ in ranked[:max_keep]:
            kept_codes.add(code)

    if not kept_codes:
        return None

    out_snaps = []
    all_vals: list[float] = []
    prev_vals: dict[str, float] = {}
    has_any_change = False
    for idx, snap in enumerate(parsed_snaps):
        rows = []
        for code, val in snap["values"].items():
            if code not in kept_codes:
                continue
            chg = snap["amounts"].get(code)
            if chg is None and compute_change and idx > 0:
                pv = prev_vals.get(code)
                if pv is not None and abs(pv) > 1e-9:
                    raw_chg = (val - pv) / abs(pv) * 100.0
                    chg = max(-99.9, min(999.9, round(raw_chg, 2)))
            if chg is not None:
                has_any_change = True
            q = snap["quotes"].get(code)
            row: list = [code, round(val, 4)]
            if chg is not None or q is not None:
                row.append(round(chg, 2) if chg is not None else None)
            if q is not None:
                row.append(round(q, 2))
            rows.append(row)
            all_vals.append(val)
        rows.sort(key=lambda r: (direction * r[1], r[0]))
        if rows:
            out_snaps.append({"date": snap["date"], "rows": rows})
        prev_vals = snap["values"]

    if not out_snaps:
        return None

    icon_pool = normalize_icons_map(available_icons, shared_logos, raw.get("logoData"))
    shared = shared_logos if isinstance(shared_logos, dict) else {}
    used_logos: dict[str, str] = {}
    entities: dict[str, dict] = {}
    for code in sorted(kept_codes):
        meta = raw_entities.get(code)
        if not isinstance(meta, dict) or not meta.get("name"):
            continue
        name = str(meta["name"]).strip()[:24]
        entry: dict = {"name": name}
        icon_key, data_uri = resolve_entity_visual(
            code,
            name,
            icon=str(meta.get("icon") or ""),
            logo=str(meta.get("logo") or ""),
            available_icons=icon_pool,
        )
        if icon_key and data_uri:
            if is_valid_icon_uri(icon_key):
                short_k = f"db-{code.lower()}"
                icon_pool[short_k] = data_uri
                icon_key = short_k
            entry["icon"] = icon_key
            if available_icons is None and icon_key not in shared:
                used_logos[icon_key] = data_uri
            backdrop = str(meta.get("iconBackdrop") or meta.get("logoBackdrop") or "").strip().lower()
            if backdrop == "light":
                entry["iconBackdrop"] = "light"
        entities[code] = entry

    decimals = raw.get("decimals")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 4:
        decimals = infer_decimals(all_vals, compact=True)

    fallback_title = series.title if series is not None else "实时排行"
    change_label = str(raw.get("changeLabel") or ("区间涨跌" if has_any_change else ""))[:16]
    quote_prefix = str(raw.get("quotePrefix") or "")[:6]

    out = {
        "title": str(raw.get("title") or fallback_title)[:32],
        "changeLabel": change_label,
        "metric": str(raw.get("metric") or "排行指标")[:20],
        "unit": str(raw.get("unit") or "")[:16],
        "decimals": decimals,
        "order": order,
        "source": str(raw.get("source") or (series.source if series is not None else ""))[:140],
        "entities": entities,
        "snapshots": out_snaps,
    }
    if used_logos:
        out["logoData"] = used_logos
    if quote_prefix:
        out["quotePrefix"] = quote_prefix
    return out

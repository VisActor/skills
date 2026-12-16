"""Turn a validated rhythm-chart dataset into one clean OHLC series.

The hype engine reads the same CSV + evidence JSON the workbench already
accepts. Optional evidence fields unlock richer overlays automatically:

* ``subtitle``  – short Latin name shown under the title (``NASDAQ-100``)
* ``eras``      – ``[{"from": "1990-01-01", "to": "1997-06-30", "label": "黄金时代"}]``
* ``levels``    – explicit milestone prices, e.g. ``[1000, 5000, 10000]``
* ``hotspots``  – event id → 1..3 priority (3 = main storyline)
* ``peers``     – ``[{"label": "标普 500", "color": "#60a5fa", "points": [["1990-01-01", 330], ...]}]``
* ``leaders``   – ``[{"from": "1995-01-01", "title": "核心权重", "items": [{"name": "微软", "note": "软件龙头"}]}]``
"""

import math
import re
from bisect import bisect_left
from dataclasses import dataclass, field

from market import close_segments

from hype.icons import normalize_icons_map, resolve_event_icon
from hype.ranking import normalize_ranking


@dataclass
class Series:
    title: str
    subtitle: str
    unit: str
    decimals: int
    granularity: str
    dates: list
    open: list
    high: list
    low: list
    close: list
    synthetic: list            # True when O/H/L were derived from closes only
    breaks: list = field(default_factory=list)
    events: list = field(default_factory=list)
    eras: list = field(default_factory=list)
    levels: list = field(default_factory=list)
    peers: list = field(default_factory=list)
    leaders: list = field(default_factory=list)
    threads: list = field(default_factory=list)
    source: str = ""
    outro_note: dict | None = None
    card_density: str = "normal"
    ranking: dict | None = None
    dynamic_bar: dict | None = None
    chapters: dict | None = None
    icons: dict = field(default_factory=dict)

    def __len__(self):
        return len(self.close)

    def index_of(self, day):
        """First observation on or after ``day`` (ISO date)."""
        return min(len(self.dates) - 1, bisect_left(self.dates, day))


def _clean_title(title):
    # "纳斯达克 100 · 1985—2026" → "纳斯达克 100"
    return re.split(r"[·|]\s*\d{4}", title or "", maxsplit=1)[0].strip() or title


def _normalize_peers(raw_peers, series):
    peers = []
    for entry in raw_peers or []:
        if not isinstance(entry, dict) or not entry.get("label") or not isinstance(entry.get("points"), list):
            continue
        pts = []
        for item in entry["points"]:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                day, val = str(item[0]), item[1]
            elif isinstance(item, dict) and "date" in item and "value" in item:
                day, val = str(item["date"]), item["value"]
            else:
                continue
            if isinstance(val, (int, float)) and math.isfinite(val) and val > 0:
                pts.append((series.index_of(day), round(float(val), 4)))
        if len(pts) < 2:
            continue
        # Deduplicate indices keeping latest value per index
        merged = {}
        for idx, val in pts:
            merged[idx] = val
        ordered = sorted(merged.items())
        peers.append({
            "label": str(entry["label"])[:14],
            "color": str(entry.get("color") or "#60a5fa")[:20],
            "i": [p[0] for p in ordered],
            "v": [p[1] for p in ordered],
        })
    return peers[:4]


def _normalize_leaders(raw_leaders, series):
    leaders = []
    for entry in raw_leaders or []:
        if not isinstance(entry, dict) or not entry.get("from") or not isinstance(entry.get("items"), list):
            continue
        items = []
        for it in entry["items"][:5]:
            if isinstance(it, str) and it.strip():
                items.append({"name": it.strip()[:12], "tag": "", "note": ""})
            elif isinstance(it, dict) and it.get("name"):
                items.append({
                    "name": str(it["name"])[:12],
                    "tag": str(it.get("tag") or "")[:8],
                    "note": str(it.get("note") or "")[:14],
                })
        if items:
            leaders.append({
                "i": series.index_of(str(entry["from"])),
                "title": str(entry.get("title") or "时代代表")[:12],
                "items": items,
            })
    leaders.sort(key=lambda item: item["i"])
    return leaders


def normalize_threads(raw_threads, series):
    """Resolve macro policy / recurring series threads and group monotonic directional cycles."""
    out = []
    seen_ids = set()
    first_day, last_day = series.dates[0], series.dates[-1]
    for entry in raw_threads or ():
        spec = entry if isinstance(entry, dict) else None
        if not isinstance(spec, dict):
            continue
        tid = str(spec.get("id") or f"thread-{len(out) + 1}")
        if tid in seen_ids:
            continue
        seen_ids.add(tid)
        raw_items = sorted(
            [it for it in (spec.get("items") or ()) if isinstance(it, dict) and it.get("date")],
            key=lambda x: str(x["date"]),
        )
        # Partition full historical series into monotonic same-direction cycles BEFORE slicing to series dates
        # so cycle ordinals ("第 N 次") always reflect the true macro cycle step!
        cycles = []
        cur_cycle = []
        cur_dir = None
        for it in raw_items:
            day = str(it["date"])
            val = it.get("value")
            delta = it.get("delta")
            src = str(it.get("source") or "").strip()
            if not isinstance(val, (int, float)) or not isinstance(delta, (int, float)) or delta == 0:
                continue
            if not src:
                continue
            d_dir = "up" if delta > 0 else "down"
            # Split cycle if direction flips OR gap between consecutive same-direction moves exceeds ~2.2 years (800 days).
            gap_days = 0
            if cur_cycle:
                prev_d = cur_cycle[-1]["date"]
                gap_days = (int(day[:4]) - int(prev_d[:4])) * 365 + (int(day[5:7]) - int(prev_d[5:7])) * 30
            if d_dir != cur_dir or gap_days > 800:
                if cur_cycle:
                    cycles.append(cur_cycle)
                cur_cycle = []
                cur_dir = d_dir
            cur_cycle.append({
                "date": day,
                "value": round(float(val), 4),
                "delta": round(float(delta), 4),
                "dir": d_dir,
                "source": src,
            })
        if cur_cycle:
            cycles.append(cur_cycle)

        mapped_items = []
        for c_idx, cyc in enumerate(cycles):
            c_total = len(cyc)
            for step_idx, it in enumerate(cyc, start=1):
                day = it["date"]
                if day < first_day or day > last_day:
                    continue
                mapped_items.append({
                    **it,
                    "i": series.index_of(day),
                    "cycleId": f"{tid}-c{c_idx + 1}",
                    "cycleStep": step_idx,
                    "cycleTotal": c_total,
                })
        if mapped_items:
            out.append({
                "id": tid,
                "labelUp": str(spec.get("labelUp") or spec.get("label") or "上调")[:10],
                "labelDown": str(spec.get("labelDown") or "下调")[:10],
                "sub": str(spec.get("sub") or "")[:28],
                "unit": str(spec.get("unit") or "%")[:8],
                "deltaUnit": str(spec.get("deltaUnit") or "")[:10],
                "sourceLabel": str(spec.get("sourceLabel") or "")[:28],
                "items": mapped_items,
            })
    return out


def series_from_data(data, extras=None):
    extras = extras or {}
    rows = {}
    for row in data["observations"]:
        if row["entityId"] != data["entities"][0]["id"]:
            continue
        rows.setdefault(row["time"], {})[row["metricId"]] = row["value"]
    metrics = {metric["id"]: metric for metric in data["metrics"]}
    close_metric = metrics.get("close") or data["metrics"][-1]
    dates, o, h, lows, c, synthetic = [], [], [], [], [], []
    previous = None
    for day in sorted(rows):
        values = rows[day]
        close = values.get("close")
        if close is None or not math.isfinite(close):
            continue
        op, hi, lo = values.get("open"), values.get("high"), values.get("low")
        derived = op is None or hi is None or lo is None
        if op is None:
            op = previous if previous is not None else close
        if hi is None:
            hi = max(op, close)
        if lo is None:
            lo = min(op, close)
        hi = max(hi, op, close)
        lo = min(lo, op, close)
        dates.append(day)
        o.append(float(op))
        h.append(float(hi))
        lows.append(float(lo))
        c.append(float(close))
        synthetic.append(bool(derived))
        previous = close
    if len(c) < 2:
        raise ValueError("行情至少需要两个真实收盘日。")
    breaks = close_segments(data, [{"time": day} for day in dates], close_metric.get("maxGapDays", 7))[1:]
    for i in breaks:
        if synthetic[i]:
            o[i] = h[i] = lows[i] = c[i]

    series = Series(
        title=_clean_title(extras.get("title") or data["title"]),
        subtitle=str(extras.get("subtitle") or "")[:40],
        unit=close_metric.get("unit", ""),
        decimals=int(close_metric.get("decimals", 2)),
        granularity=close_metric.get("granularity", "day"),
        dates=dates, open=o, high=h, low=lows, close=c, synthetic=synthetic, breaks=breaks,
        source=next((s["label"] for s in data.get("sources", []) if s.get("id") != "soundtrack"), ""),
    )

    raw_ranking = extras.get("ranking") or data.get("ranking")
    raw_dyn = extras.get("dynamicBar") or data.get("dynamicBar")
    available_icons = normalize_icons_map(
        extras.get("icons"),
        data.get("icons"),
        raw_ranking.get("logoData") if isinstance(raw_ranking, dict) else None,
        raw_dyn.get("logoData") if isinstance(raw_dyn, dict) else None,
    )

    hotspots = {**(data.get("hotspots") or {}), **(extras.get("hotspots") or {})}
    weights = extras.get("eventWeights") or {}
    seen_ids = set()
    for event in (*(data.get("events") or ()), *(extras.get("events") or ())):
        ev_id = event.get("id")
        if ev_id and ev_id in seen_ids:
            continue
        if ev_id:
            seen_ids.add(ev_id)
        day = event.get("time")
        if not day or day < dates[0] or day > dates[-1]:
            continue
        tier = int(hotspots.get(ev_id, 0) or (1 if hotspots else 2))
        summary = event.get("summary") or event.get("text") or ""
        # Strip leading date / date-range prefixes ("1971-08-15 · ...", "2000-04-10 至 2000-04-14 · ...") since the card displays the date.
        summary = re.sub(
            r"^\d{4}(?:-\d{2}){0,2}(?:\s*至\s*\d{4}(?:-\d{2}){0,2})?(?:（[^）]{1,18}）)?\s*[·：:]\s*",
            "",
            summary,
        ).strip()
        item = {
            "id": ev_id, "i": series.index_of(day), "date": day,
            "title": str(event.get("title", ""))[:28], "summary": summary[:68], "tier": max(1, min(3, tier)),
        }
        resolved_icon = resolve_event_icon(
            {
                "title": item["title"],
                "summary": item["summary"],
                "icon": event.get("icon"),
                "logo": event.get("logo"),
                "brand": event.get("brand"),
                "iconColor": event.get("iconColor"),
            },
            available_icons=available_icons,
        )
        if resolved_icon["icon"]:
            item["icon"] = resolved_icon["icon"]
        if resolved_icon["brand"]:
            item["brand"] = resolved_icon["brand"]
        if event.get("iconColor"):
            item["iconColor"] = str(event["iconColor"]).strip()[:16]
        w = weights.get(ev_id, event.get("weight"))
        if isinstance(w, (int, float)):
            item["weight"] = float(w)
        series.events.append(item)

    for era in extras.get("eras") or []:
        try:
            a, b = series.index_of(era["from"]), series.index_of(era["to"])
        except (KeyError, TypeError):
            continue
        if b > a and era.get("label"):
            series.eras.append({"i0": a, "i1": b, "label": str(era["label"])[:10]})
    series.levels = sorted(float(v) for v in extras.get("levels") or [] if isinstance(v, (int, float)) and v > 0)
    series.peers = _normalize_peers(extras.get("peers"), series)
    series.leaders = _normalize_leaders(extras.get("leaders"), series)
    series.threads = normalize_threads(extras.get("threads"), series)
    outro_note = extras.get("outroNote")
    if isinstance(outro_note, dict) and outro_note.get("title"):
        series.outro_note = {
            "title": str(outro_note["title"])[:48],
            **({"sub": str(outro_note["sub"])[:64]} if outro_note.get("sub") else {}),
        }
    cd = str(extras.get("cardDensity") or "").strip().lower()
    if cd in ("high", "ultra"):
        series.card_density = cd
    series.ranking = normalize_ranking(raw_ranking, series=series, available_icons=available_icons) if raw_ranking else None
    from hype.dynamic_bar import normalize_dynamic_bar
    series.dynamic_bar = (
        normalize_dynamic_bar(raw_dyn, series=series, available_icons=available_icons)
        if raw_dyn else None
    )
    raw_chapters = extras.get("chapters") or data.get("chapters")
    if isinstance(raw_chapters, dict) and (raw_chapters.get("events") or raw_chapters.get("promotions")):
        series.chapters = raw_chapters
    series.icons = available_icons
    return series

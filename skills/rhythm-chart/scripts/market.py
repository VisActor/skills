#!/usr/bin/env python3
"""Load real daily/periodic OHLC CSV price series and attach verified evidence."""
import csv
from bisect import bisect_right
from datetime import date

from story import as_number, canonical_date, require, validate_data

COLUMNS = {
    "date": ("date", "trade_date"),
    "open": ("open", "open_points"),
    "high": ("high", "high_points"),
    "low": ("low", "low_points"),
    "close": ("close", "close_points", "ndx_close_points"),
}
YEAR_PERIODS = {"day": 252, "month": 12, "quarter": 4, "year": 1}


def close_segments(data, rows, gap):
    """Return the start index of each uninterrupted run of observed closes."""
    ordinals = [date.fromisoformat(row["time"]).toordinal() for row in rows]
    missing = sorted(date.fromisoformat(row["time"]).toordinal() for row in data["observations"]
                     if row["entityId"] == "series" and row["metricId"] == "close" and row["value"] is None)
    closed = {(entry["before"], entry["after"]) for entry in data.get("marketClosures", [])}
    starts = [0]
    for i, (before, after) in enumerate(zip(ordinals, ordinals[1:]), 1):
        hole = bisect_right(missing, before)
        absent = hole < len(missing) and missing[hole] < after
        if absent or (after - before > gap and (rows[i - 1]["time"], rows[i]["time"]) not in closed):
            starts.append(i)
    return starts


def load_prices(path, title, source, url, unit, gap, start=None, end=None, *,
                granularity="day", close_label="收盘"):
    for boundary in (start, end):
        if boundary is not None:
            canonical_date(boundary, granularity)
    require(start is None or end is None or start <= end, "--from must be on or before --to")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        lookup = {name.strip().lower(): name for name in (reader.fieldnames or [])}
        fields = {key: next((lookup[name] for name in aliases if name in lookup), None)
                  for key, aliases in COLUMNS.items()}
        require(fields["date"] and fields["close"], "CSV needs a date and close column")
        observations = []
        for row in reader:
            day = (row[fields["date"]] or "").strip()
            canonical_date(day, granularity)
            if (start is not None and day < start) or (end is not None and day > end):
                continue
            for key in ("open", "high", "low", "close"):
                if fields[key]:
                    value = as_number(row[fields[key]] or "", ["", "NA", "null"])
                    observations.append(dict(time=day, metricId=key, entityId="series", value=value, sourceId="input"))
    metadata = dict(id="input", label=source, kind="public" if url else "user")
    if url:
        metadata["url"] = url
    data = {
        "schemaVersion": 1, "title": title,
        "entities": [{"id": "series", "label": title, "color": "#e3bf76"}],
        "metrics": [dict(id=key, label=label, unit=unit, granularity=granularity, decimals=2, maxGapDays=gap)
                    for key, label in (("open", "开盘"), ("high", "最高"), ("low", "最低"), ("close", close_label)) if fields[key]],
        "sources": [metadata],
        "observations": sorted(observations, key=lambda row: (row["time"], row["metricId"])),
    }
    validate_data(data)
    return data


def load_evidenced_prices(path, evidence, title=None):
    """Load a dated series and link sourced events to observed periods."""
    fields = {"title", "unit", "granularity", "closeLabel", "maxGapDays", "source"}
    require(isinstance(evidence, dict) and fields <= evidence.keys(), "证据 JSON 缺少指标名称、单位、频率或来源。")
    source = evidence["source"]
    require(isinstance(source, dict) and {"label", "url"} <= source.keys(), "证据 JSON 的 source 需要名称和网址。")
    data = load_prices(path, title or evidence["title"], source["label"], source["url"], evidence["unit"],
                       evidence["maxGapDays"], granularity=evidence["granularity"], close_label=evidence["closeLabel"])
    if "decimals" in evidence:
        for metric in data["metrics"]:
            metric["decimals"] = evidence["decimals"]
    if source.get("note"):
        data["sources"][0]["note"] = source["note"]
    by_date = evidence.get("observationSources", {})
    for day, url in by_date.items():
        data["sources"].append({"id": f"period-{day}", "label": source["label"], "kind": "public", "url": url})
    for row in data["observations"]:
        if row["time"] in by_date:
            row["sourceId"] = f"period-{row['time']}"
    data["sources"].extend(evidence.get("sources", []))
    data["events"] = evidence.get("events", [])
    if "hotspots" in evidence:
        data["hotspots"] = evidence["hotspots"]
    if "growthFocus" in evidence:
        data["growthFocus"] = evidence["growthFocus"]
    if "marketClosures" in evidence:
        data["marketClosures"] = evidence["marketClosures"]
    validate_data(data)
    require(all(event.get("origin", "external") == "external" for event in data["events"]),
            "上传的事件属于外部事件，行情特征由影片根据观测值计算。")
    days = {row["time"] for row in data["observations"] if row["metricId"] == "close" and row["value"] is not None}
    for event in data["events"]:
        require(event["time"] in days, f"事件 {event['title']} 需要匹配有数值的观测期。")
    return data

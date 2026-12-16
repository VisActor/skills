#!/usr/bin/env python3
"""Shared schema constants, JSON I/O, date/number parsers, and dataset validators."""
import json
import os
import re
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile

ASSETS = Path(__file__).resolve().parents[1] / "assets"
ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
GRANULARITIES = {"year", "quarter", "month", "day"}
SOUNDTRACK_TYPES = {".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav"}
OFFLINE_HTML_LIMIT = 10_000_000
SOUND_CUES = ("bass_hit", "treble_hit", "drop", "build", "break", "reentry", "roll_end")
FILM_ASPECTS = ("9:16", "4:5", "2:3", "3:4", "1:1", "4:3", "3:2", "16:9", "21:9")
FILM_FRAMINGS = ("standard",)
CHART_LABELS = {
    "glow": "K 线图",
    "column": "柱状图",
    "bar": "条形图",
    "area": "面积图",
    "waterfall": "瀑布图",
    "polyline": "折线图",
    "stepline": "阶梯折线图",
    "baseline": "基准分界图",
    "ribbon": "波幅通道图",
    "lollipop": "棒棒糖图",
    "treemap": "矩形树图",
    "terrain3d": "山脉地形",
    "ridge3d": "层峦波峰",
}
CHART_STYLES = tuple(CHART_LABELS)
BAR_AXIS_CHARTS = ("column", "bar", "lollipop")
CHART_THEMES = {
    "classic": "经典红绿",
    "us": "国际绿红",
    "ocean": "蓝橙",
    "ultraviolet": "紫金",
    "ice": "冰蓝",
    "cyberpunk": "赛博霓虹",
    "aurora": "极光幻彩",
    "sunset": "落日熔金",
    "emerald": "流金翡翠",
    "lava": "赤焰电紫",
}
DEFAULT_CHART_THEME = "classic"
BAR_AXES = {"scene":"分镜基准", "zero":"零基线"}
BEAT_ROLES = ("drum", "downbeat", "climax")
DRUM_TIMBRE = re.compile(r"(kick|snare|cymbal|mixed)-[1-9][0-9]?")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_drum_timbre(value):
    return isinstance(value, str) and DRUM_TIMBRE.fullmatch(value) is not None


def validate_film_format(aspect, framing):
    require(aspect in FILM_ASPECTS, "请选择支持的画幅。")
    require(framing in FILM_FRAMINGS, "请选择支持的构图。")


def parse_json(text):
    def unique_keys(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "JSON contains duplicate object keys")
        return result

    def reject_constant(value):
        raise ValueError(f"JSON contains nonstandard number {value}")

    return json.loads(text, object_pairs_hook=unique_keys, parse_constant=reject_constant)


def read_json(path):
    return parse_json(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, value):
    write_text(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False) as target:
            temp_path = Path(target.name)
            target.write(text)
        os.replace(temp_path, path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def shape(value, required, optional, label):
    require(isinstance(value, dict), f"{label} must be an object")
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    require(not missing, f"{label} is missing {', '.join(sorted(missing))}")
    require(not unknown, f"{label} has unknown fields {', '.join(sorted(unknown))}")


def nonempty(value, label):
    require(isinstance(value, str) and bool(value.strip()), f"{label} must be nonempty text")


def finite(value):
    return type(value) in (int, float) and abs(value) <= 1e100


def as_date(value, granularity="day"):
    require(isinstance(value, str) or type(value) is int, f"invalid date {value!r}")
    value = str(value).strip()
    quarter = re.fullmatch(r"([0-9]{4})-?[Qq]([1-4])", value)
    if quarter and granularity == "quarter":
        value = f"{quarter[1]}-{int(quarter[2]) * 3 - 2:02d}-01"
    if granularity == "year" and re.fullmatch(r"[0-9]{4}", value):
        value += "-01-01"
    if granularity == "month" and re.fullmatch(r"[0-9]{4}-[0-9]{2}", value):
        value += "-01"
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value), f"invalid {granularity} date {value!r}")
    parsed = date.fromisoformat(value)
    if granularity == "year":
        require(parsed.month == parsed.day == 1, f"{value} must start a year")
    if granularity == "quarter":
        require(parsed.month in (1, 4, 7, 10) and parsed.day == 1, f"{value} must start a quarter")
    if granularity == "month":
        require(parsed.day == 1, f"{value} must start a month")
    return parsed.isoformat()


def canonical_date(value, granularity="day"):
    require(value == as_date(value, granularity), f"{value!r} must use canonical YYYY-MM-DD")


def index_items(items, name, required, optional, allow_empty=False):
    require(isinstance(items, list) and (items or allow_empty), f"{name} must be an array with entries")
    by_id = {}
    for item in items:
        shape(item, ["id", *required], optional, name)
        identifier = item["id"]
        require(isinstance(identifier, str) and ID.fullmatch(identifier), f"invalid {name} id {identifier!r}")
        require(identifier not in by_id, f"duplicate {name} id {identifier}")
        by_id[identifier] = item
    return by_id


def validate_event_camera(camera, day):
    mode = camera.get("mode", "detail")
    require(mode in ("detail", "context", "tracking"), "event camera mode must be detail, context or tracking")
    require(mode!="context" or "referenceDate" in camera, "a context camera needs an earlier reference date")
    require(mode!="tracking" or "referenceDate" not in camera, "a tracking camera uses the ongoing price view")
    if "referenceDate" in camera:
        reference = camera["referenceDate"]
        canonical_date(reference)
        require(reference<day, "event camera reference date must precede the event")


def validate_data(data):
    shape(data, ["schemaVersion", "title", "metrics", "entities", "sources", "observations"],
          ["events", "ecosystem", "growthFocus", "hotspots", "marketClosures"], "dataset")
    require(type(data["schemaVersion"]) is int and data["schemaVersion"] == 1, "schemaVersion must be 1")
    nonempty(data["title"], "dataset title")
    metrics = index_items(data["metrics"], "metric", ["label", "unit", "granularity"], ["rankOrder", "decimals", "maxGapDays"])
    for metric in metrics.values():
        for field in ("label", "unit"):
            nonempty(metric[field], f"metric {field}")
        require(metric["granularity"] in GRANULARITIES, "invalid metric granularity")
        require(metric.get("rankOrder", "desc") in ("asc", "desc"), "rankOrder must be asc or desc")
        decimals = metric.get("decimals", 2)
        require(type(decimals) is int and 0 <= decimals <= 8, "decimals must be an integer from 0 to 8")
        gap = metric.get("maxGapDays", 1)
        require(type(gap) is int and gap > 0, "maxGapDays must be a positive integer")
    entities = index_items(data["entities"], "entity", ["label"], ["color"])
    for entity in entities.values():
        nonempty(entity["label"], "entity label")
        if "color" in entity:
            require(isinstance(entity["color"], str) and re.fullmatch(r"#[\da-fA-F]{6}", entity["color"]), "entity color must be #RRGGBB")
    sources = index_items(data["sources"], "source", ["label", "kind"], ["url", "note"])
    for source in sources.values():
        nonempty(source["label"], "source label")
        require(source["kind"] in ("user", "public", "demo"), "invalid source kind")
        if source["kind"] == "public" or "url" in source:
            require(isinstance(source.get("url"), str) and re.fullmatch(r"https?://[^\s/]+[^\s]*", source["url"]), "source URL must be HTTP(S)")
        if "note" in source:
            nonempty(source["note"], "source note")
    observations = data["observations"]
    require(isinstance(observations, list) and observations, "dataset needs observations")
    seen = set()
    for row in observations:
        shape(row, ["time", "metricId", "entityId", "value", "sourceId"], [], "observation")
        require(row["metricId"] in metrics and row["entityId"] in entities and row["sourceId"] in sources,
                f"unknown reference in observation {row}")
        canonical_date(row["time"], metrics[row["metricId"]]["granularity"])
        require(row["value"] is None or finite(row["value"]), f"invalid value in observation {row}")
        key = (row["metricId"], row["entityId"], row["time"])
        require(key not in seen, f"duplicate observation {key}")
        seen.add(key)
    if "marketClosures" in data:
        closures=data["marketClosures"]
        require(isinstance(closures,list),"marketClosures needs a list of sourced trading interruptions")
        days=sorted(row["time"] for row in observations
                    if row["entityId"]=="series" and row["metricId"]=="close" and row["value"] is not None)
        adjacent=set(zip(days,days[1:]))
        previous=""
        for entry in closures:
            shape(entry,["before","after","sourceId"],[],"market closure")
            before,after=entry["before"],entry["after"]
            require(metrics.get("close",{}).get("granularity")=="day"
                    and all(isinstance(entry[key],str) for key in ("before","after","sourceId"))
                    and (before,after) in adjacent and before>=previous and sources.get(entry["sourceId"],{}).get("url"),
                    "market closure needs ordered adjacent dated closes and a source")
            previous=after
    events = index_items(data.get("events", []), "event", ["time", "title", "sourceId"],
                        ["text", "summary", "lens", "camera", "origin", "feature", "weight", "icon", "brand", "iconColor"], allow_empty=True)
    if "hotspots" in data:
        priorities=data["hotspots"]
        require(isinstance(priorities,dict) and all(
            key in events and type(weight) is int and 1<=weight<=3 and sources.get(events[key]["sourceId"],{}).get("url")
            for key,weight in priorities.items()),"hotspots need sourced event IDs and priorities from 1 through 3")
    if "growthFocus" in data:
        focus=data["growthFocus"]
        shape(focus,["levels","eventIds"],[],"growthFocus")
        levels,ids=focus["levels"],focus["eventIds"]
        require(isinstance(levels,list) and 2<=len(levels)<=5,"growthFocus needs 2–5 observed-series thresholds")
        previous=0
        for level in levels:
            shape(level,["value","label"],[],"growthFocus level")
            require(finite(level["value"]) and level["value"]>previous,"growthFocus levels must increase")
            previous=level["value"]
            nonempty(level["label"],"growthFocus level label")
        require(isinstance(ids,list) and all(isinstance(key,str) and key in events for key in ids)
                and len(set(ids))==len(ids),"growthFocus needs distinct sourced event IDs")
    close_values = ({row["time"]:row for row in observations if row["metricId"]=="close"
                     and row["entityId"]=="series" and row["value"] is not None}
                    if any(event.get("origin")=="market" for event in events.values()) else {})
    for event in events.values():
        canonical_date(event["time"])
        nonempty(event["title"], "event title")
        require(event["sourceId"] in sources, "unknown event sourceId")
        require("weight" not in event or type(event["weight"]) is int and 1<=event["weight"]<=10,
                "event weight must be an integer from 1 through 10")
        origin = event.get("origin", "external")
        require(origin in ("external", "market") and (origin=="market")== ("feature" in event),
                "computed market events need feature evidence; external events use a source")
        if origin=="market":
            feature = event["feature"]
            shape(feature,["kind"],["from","trough","strength"],"market feature")
            quote = close_values.get(event["time"])
            require(quote and quote["sourceId"]==event["sourceId"],"market feature must cite its actual close")
            kind = feature["kind"]
            require(kind in ("peak","trough","advance","drawdown","recovery","shock","streak","momentum",
                             "range","rebound","volatility","gap","wick","wipeout","close"),"unknown market feature kind")
            require("strength" not in feature or finite(feature["strength"]) and feature["strength"]>0,
                    "market feature strength must be a positive number")
            for field in ("from","trough"):
                if field in feature:
                    canonical_date(feature[field])
                    require(feature[field] in close_values and feature[field]<event["time"],
                            "market evidence must be an earlier observed close")
            require(kind not in ("advance","drawdown","recovery") or "from" in feature,
                    "market moves and recoveries need a reference observation")
            if "trough" in feature:
                require(kind=="recovery" and "from" in feature and feature["from"]<feature["trough"]
                        and close_values[feature["trough"]]["value"]<close_values[feature["from"]]["value"]<=quote["value"],
                        "a recovery needs a lower trough between the peak and the recovered close")
        if "text" in event:
            nonempty(event["text"], "event text")
        if "summary" in event:
            nonempty(event["summary"], "event summary")
            require(not any(char in event["summary"] for char in "\r\n"), "event summary must be a single line")
        if "icon" in event:
            require(isinstance(event["icon"], str) and (event["icon"] == "" or re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", event["icon"])),
                    "event icon must be a lowercase slug or empty string")
        if "brand" in event:
            require(isinstance(event["brand"], str) and len(event["brand"]) <= 32
                    and not any(char in event["brand"] for char in "\r\n"),
                    "event brand must be a single-line string up to 32 chars")
        if "iconColor" in event:
            require(isinstance(event["iconColor"], str) and (event["iconColor"] == "" or re.fullmatch(r"#[0-9a-fA-F]{6}", event["iconColor"])),
                    "event iconColor must be #RRGGBB or empty string")
        if "lens" in event:
            lens = event["lens"]
            shape(lens, ["scale", "driver", "kind"], [], "event lens")
            require(lens["scale"] in ("structure", "cycle", "event")
                    and lens["kind"] in ("fact", "expectation", "sentiment"), "unknown event lens")
            nonempty(lens["driver"], "event driver")
        if "camera" in event:
            camera = event["camera"]
            shape(camera, ["mode"], ["referenceDate", "periods", "approach", "release"], "event camera")
            validate_event_camera(camera, event["time"])
            require(camera["mode"]!="tracking" or not {"periods", "release"}&camera.keys(),
                    "tracking cameras use the existing view and need no release")
            require("periods" not in camera or finite(camera["periods"]) and camera["periods"]>=5,
                    "event camera needs at least five visible periods")
            require(all(finite(camera[key]) and .30<=camera[key]<=3 for key in ("approach", "release") if key in camera),
                    "event camera transitions must be between 0.30 and 3 seconds")
    if "ecosystem" in data:
        states = data["ecosystem"]
        fields = ["from", "name", "interaction", "explanation", "expectation", "alternative",
                  "sentiment", "legacy", "watch", "disconfirm", "evidence"]
        states_by_id = index_items(states, "market state", fields, [])
        lower, upper = min(row["time"] for row in observations), max(row["time"] for row in observations)
        for state in states_by_id.values():
            canonical_date(state["from"])
            require(lower <= state["from"] <= upper, "market state starts outside the dataset")
            for field in fields[1:-1]:
                nonempty(state[field], f"market state {field}")
            evidence = state["evidence"]
            require(isinstance(evidence, list) and len(evidence) >= 2
                    and all(isinstance(eid, str) and eid in events for eid in evidence)
                    and len(set(evidence)) == len(evidence), "market state needs distinct known evidence events")
        require(all(a["from"] < b["from"] for a, b in zip(states, states[1:])), "market states must be chronological")



def as_number(value, null_tokens):
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if value in null_tokens:
            return None
        require(NUMBER.fullmatch(value), f"ambiguous numeric cell {value!r}; normalize separators and units explicitly")
        value = float(value)
    require(finite(value), f"invalid numeric cell {value!r}")
    return value



def validate_sound_cues(cues, times):
    require(isinstance(cues,list), "soundCues must be a list")
    previous = (-1.,"")
    for cue in cues:
        shape(cue,["at","kind","strength"],[],"sound cue")
        at, kind, strength = cue["at"],cue["kind"],cue["strength"]
        require(kind in SOUND_CUES and finite(at) and at in times and previous<(at,kind)
                and finite(strength) and 0<strength<=1, "sound cues must match ordered measured beats")
        previous = at,kind

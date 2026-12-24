#!/usr/bin/env python3
"""General-purpose Dark-Observatory Data-Physics Cinema Compiler (`data-physics-cinema`).

Brings 3Blue1Brown / The Pudding continuous data-particle storytelling to `short-video-studio`:
- Accepts EITHER a real tabular CSV/JSON file (`data.csvPath` / `data.jsonPath` with field
  mapping `valueField`, `groupField`, `xField`, `yField`) OR deterministic parametric
  `data.syntheticGroups` (for pure-concept data literacy videos without an external CSV).
- Automatically computes exact overall mean, min/max, multi-bin histograms, per-group
  quartiles/whiskers/outliers, and overall + per-group OLS regression lines (`r`).
- Drives a continuous HTML5 Canvas particle choreography across 7 composable `scenes[]`
  primitives (`mean-shatter`, `bin-morph`, `group-boxplot`, `scatter-reveal`,
  `lab-monitors`, `prompt-showcase`, `orbit-outro`), locked to single-source-of-truth
  narration (`studio_voice.py`), locked multi-weight webfonts (`studio_fonts.py`), and
  real official icons (`brand.logoImage`, never fabricated).
"""
from __future__ import annotations

import csv
import html as html_lib
import json
import math
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ENGINE_ROOT = Path(__file__).resolve().parents[1]
STUDIO_ROOT = ENGINE_ROOT.parents[1]
STUDIO_SCRIPTS = STUDIO_ROOT / "scripts"
if str(STUDIO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(STUDIO_SCRIPTS))

from studio_fonts import build_studio_font_assets  # noqa: E402

DATA_PHYSICS_MECHANISMS = ("data-physics-cinema",)

PALETTES: dict[str, dict[str, Any]] = {
    "obsidian-cyan": {
        "bg": "#060a13",
        "bgGrad": "radial-gradient(circle at 50% 34%, #101c36 0%, #070c17 62%, #04070e 100%)",
        "nebula": "rgba(56, 189, 248, 0.11)",
        "primary": "#38bdf8",
        "alert": "#fb7185",
        "ctaGrad": "linear-gradient(135deg,#2563eb,#0ea5e9)",
        "ctaGlow": "rgba(14,165,233,0.45)",
        "groupColors": ["#38bdf8", "#34d399", "#fbbf24", "#a78bfa"],
    },
    "emerald-matrix": {
        "bg": "#050d0b",
        "bgGrad": "radial-gradient(circle at 50% 34%, #0c2620 0%, #061310 62%, #030908 100%)",
        "nebula": "rgba(52, 211, 153, 0.11)",
        "primary": "#34d399",
        "alert": "#fb7185",
        "ctaGrad": "linear-gradient(135deg,#059669,#10b981)",
        "ctaGlow": "rgba(16,185,129,0.45)",
        "groupColors": ["#34d399", "#38bdf8", "#fbbf24", "#f472b6"],
    },
    "amber-telemetry": {
        "bg": "#0c0a08",
        "bgGrad": "radial-gradient(circle at 50% 34%, #261b0e 0%, #110d09 62%, #080604 100%)",
        "nebula": "rgba(251, 191, 36, 0.10)",
        "primary": "#fbbf24",
        "alert": "#f43f5e",
        "ctaGrad": "linear-gradient(135deg,#d97706,#f59e0b)",
        "ctaGlow": "rgba(245,158,11,0.45)",
        "groupColors": ["#fbbf24", "#38bdf8", "#34d399", "#fb7185"],
    },
}


def _bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for cand in (f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}", f"/usr/bin/{name}"):
        if Path(cand).is_file():
            return cand
    return name


def _probe_dur(path: Path) -> float:
    out = subprocess.check_output(
        [_bin("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def _split_subtitle_beats(text: str, v_start: float, v_dur: float) -> list[dict[str, Any]]:
    raw = [p.strip() for p in re.split(r"[。！？!?；;，,、]+", str(text or "")) if p.strip()]
    if not raw:
        return []
    merged: list[str] = []
    for seg in raw:
        if merged and len(merged[-1]) + len(seg) <= 18:
            merged[-1] += "，" + seg
        else:
            merged.append(seg)
    weights = [max(2, len(m)) for m in merged]
    tot = sum(weights)
    beats: list[dict[str, Any]] = []
    cur = v_start
    for m, w in zip(merged, weights):
        d = v_dur * (w / tot)
        beats.append({"start": round(cur, 3), "end": round(cur + d, 3), "text": m})
        cur += d
    return beats


def _ols(pts: list[tuple[float, float]]) -> dict[str, float]:
    n = len(pts)
    if n < 2:
        return {"r": 0.0, "slope": 0.0, "intercept": 0.0, "x0": 0.0, "y0": 0.0, "x1": 1.0, "y1": 0.0}
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    syy = sum((y - my) ** 2 for _, y in pts)
    sxy = sum((x - mx) * (y - my) for x, y in pts)
    slope = sxy / sxx if sxx else 0.0
    intercept = my - slope * mx
    r = sxy / math.sqrt(sxx * syy) if (sxx > 0 and syy > 0) else 0.0
    xs = [x for x, _ in pts]
    x0, x1 = min(xs), max(xs)
    return {
        "r": round(r, 3),
        "slope": round(slope, 5),
        "intercept": round(intercept, 5),
        "x0": round(x0, 3),
        "y0": round(slope * x0 + intercept, 3),
        "x1": round(x1, 3),
        "y1": round(slope * x1 + intercept, 3),
    }


def _quantiles(vals: list[float]) -> dict[str, Any]:
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return {"n": 0, "q1": 0.0, "med": 0.0, "q3": 0.0, "wlo": 0.0, "whi": 0.0, "outliers": []}

    def q(p: float) -> float:
        pos = p * (n - 1)
        lo = int(math.floor(pos))
        hi = min(n - 1, lo + 1)
        return s[lo] + (s[hi] - s[lo]) * (pos - lo)

    q1, med, q3 = q(0.25), q(0.50), q(0.75)
    iqr = q3 - q1
    lo_fence = q1 - 1.5 * iqr
    hi_fence = q3 + 1.5 * iqr
    inliers = [v for v in s if lo_fence <= v <= hi_fence] or s
    outliers = [round(v, 3) for v in s if v < lo_fence or v > hi_fence]
    return {
        "n": n,
        "q1": round(q1, 3),
        "med": round(med, 3),
        "q3": round(q3, 3),
        "wlo": round(min(inliers), 3),
        "whi": round(max(inliers), 3),
        "outliers": outliers[:6],
    }


def _parse_float(raw: Any) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.upper() in ("NA", "NAN", "NULL", "NONE", "-"):
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def _build_dataset(spec: dict[str, Any], spec_dir: Path, group_palette: list[str]) -> dict[str, Any]:
    cfg = spec.get("data") or {}
    val_scale = float(cfg.get("valueScale", 1.0))
    x_scale = float(cfg.get("xScale", 1.0))
    y_scale = float(cfg.get("yScale", 1.0))
    max_points = int(cfg.get("maxPoints", 360))
    group_labels_map: dict[str, str] = dict(cfg.get("groupLabels") or {})

    rows: list[dict[str, Any]] = []
    source_mode = "synthetic"

    # 1. Load from real CSV / JSON if provided
    csv_raw = str(cfg.get("csvPath") or "").strip()
    json_raw = str(cfg.get("jsonPath") or "").strip()
    if csv_raw or json_raw:
        p = Path(csv_raw or json_raw)
        cand = p if p.is_absolute() else (spec_dir / p)
        if not cand.is_file():
            alt = ENGINE_ROOT / p
            if alt.is_file():
                cand = alt
        if cand.is_file():
            vf = str(cfg.get("valueField") or "value")
            gf = str(cfg.get("groupField") or "group")
            xf = str(cfg.get("xField") or vf)
            yf = str(cfg.get("yField") or vf)
            if csv_raw:
                with open(cand, encoding="utf-8") as fh:
                    raw_records = list(csv.DictReader(fh))
            else:
                loaded = json.loads(cand.read_text(encoding="utf-8"))
                raw_records = loaded if isinstance(loaded, list) else list(loaded.get("rows") or [])
            for r in raw_records:
                v = _parse_float(r.get(vf))
                xv = _parse_float(r.get(xf))
                yv = _parse_float(r.get(yf))
                g = str(r.get(gf) or "Group A").strip()
                if v is None:
                    continue
                rows.append({
                    "g": g,
                    "v": round(v * val_scale, 4),
                    "x": round((xv if xv is not None else v) * x_scale, 4),
                    "y": round((yv if yv is not None else v) * y_scale, 4),
                })
            if rows:
                source_mode = "file"
                if len(rows) > max_points:
                    step = len(rows) / max_points
                    rows = [rows[int(i * step)] for i in range(max_points)]

    # 2. Fallback or explicit inline rows / parametric synthetic groups (deterministic seed)
    if not rows and isinstance(cfg.get("rows"), list) and cfg["rows"]:
        for r in cfg["rows"]:
            v = _parse_float(r.get("v") if "v" in r else r.get("value"))
            if v is None:
                continue
            x = _parse_float(r.get("x"))
            y = _parse_float(r.get("y"))
            rows.append({
                "g": str(r.get("g") or r.get("group") or "Group A"),
                "v": round(v * val_scale, 4),
                "x": round((x if x is not None else v) * x_scale, 4),
                "y": round((y if y is not None else v) * y_scale, 4),
            })
        if rows:
            source_mode = "inline"

    if not rows:
        rng = random.Random(int(cfg.get("seed", 42)))
        groups_cfg = cfg.get("syntheticGroups") or [
            {"id": "GroupA", "label": "样本组 A", "n": 110, "vMean": 3.65, "vStd": 0.42, "xMean": 39.0, "xStd": 2.6, "yMean": 18.4, "yStd": 1.15, "r": 0.42},
            {"id": "GroupB", "label": "样本组 B", "n": 75, "vMean": 3.70, "vStd": 0.34, "xMean": 48.5, "xStd": 2.8, "yMean": 18.2, "yStd": 1.05, "r": 0.64, "outliers": [2.72, 4.78]},
            {"id": "GroupC", "label": "样本组 C", "n": 115, "vMean": 5.05, "vStd": 0.48, "xMean": 47.5, "xStd": 3.0, "yMean": 15.0, "yStd": 0.98, "r": 0.65},
        ]
        for gc in groups_cfg:
            gid = str(gc.get("id") or gc.get("label") or "Group")
            if gc.get("label"):
                group_labels_map.setdefault(gid, str(gc["label"]))
            cnt = int(gc.get("n", 90))
            vm, vs = float(gc.get("vMean", 4.0)), max(0.05, float(gc.get("vStd", 0.5)))
            xm, xs = float(gc.get("xMean", 40.0)), max(0.1, float(gc.get("xStd", 3.0)))
            ym, ys = float(gc.get("yMean", 16.0)), max(0.1, float(gc.get("yStd", 1.2)))
            rho = max(-0.95, min(0.95, float(gc.get("r", 0.55))))
            s_orth = math.sqrt(max(0.01, 1.0 - rho * rho))
            for _ in range(cnt):
                z1, z2, z3 = rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)
                xv = xm + xs * z1
                yv = ym + ys * (rho * z1 + s_orth * z2)
                vv = vm + vs * z3
                rows.append({"g": gid, "v": round(vv, 3), "x": round(xv, 3), "y": round(yv, 3)})
            for ov in gc.get("outliers") or []:
                rows.append({"g": gid, "v": round(float(ov), 3), "x": round(xm + rng.gauss(0, xs), 3), "y": round(ym + rng.gauss(0, ys), 3)})

    # Preserve group order cleanly (cap at 4 visible groups for crisp color encoding)
    seen_groups: list[str] = []
    for r in rows:
        if r["g"] not in seen_groups:
            seen_groups.append(r["g"])
    seen_groups = seen_groups[:4]

    group_meta: list[dict[str, Any]] = []
    for gi, gkey in enumerate(seen_groups):
        sub = [r for r in rows if r["g"] == gkey]
        group_meta.append({
            "id": gkey,
            "label": group_labels_map.get(gkey, gkey),
            "color": group_palette[gi % len(group_palette)],
            "box": _quantiles([r["v"] for r in sub]),
            "reg": _ols([(r["x"], r["y"]) for r in sub]),
        })

    all_v = [r["v"] for r in rows]
    all_x = [r["x"] for r in rows]
    all_y = [r["y"] for r in rows]
    v_min, v_max = min(all_v), max(all_v)
    x_min, x_max = min(all_x), max(all_x)
    y_min, y_max = min(all_y), max(all_y)
    v_pad = max(0.05, (v_max - v_min) * 0.06)
    x_pad = max(0.05, (x_max - x_min) * 0.05)
    y_pad = max(0.05, (y_max - y_min) * 0.08)

    return {
        "sourceMode": source_mode,
        "count": len(rows),
        "valueUnit": str(cfg.get("valueUnit") or ""),
        "valueDecimals": int(cfg.get("valueDecimals", 2)),
        "countUnit": str(cfg.get("countUnit") or "条观测"),
        "xLabel": str(cfg.get("xLabel") or "特征 X"),
        "yLabel": str(cfg.get("yLabel") or "特征 Y"),
        "mean": round(sum(all_v) / len(all_v), 4),
        "vMin": round(v_min, 4),
        "vMax": round(v_max, 4),
        "vAxisMin": round(v_min - v_pad, 4),
        "vAxisMax": round(v_max + v_pad, 4),
        "xAxisMin": round(x_min - x_pad, 4),
        "xAxisMax": round(x_max + x_pad, 4),
        "yAxisMin": round(y_min - y_pad, 4),
        "yAxisMax": round(y_max + y_pad, 4),
        "overallReg": _ols([(r["x"], r["y"]) for r in rows]),
        "groups": group_meta,
        "rows": rows,
    }


def _mix_physics_audio(
    out_wav: Path,
    duration: float,
    bgm_path: Path | None,
    bgm_vol: float,
    voice_cues: list[dict[str, Any]],
    sfx_cues: list[tuple[float, Path, float]],
) -> None:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [_bin("ffmpeg"), "-y"]
    parts: list[str] = []
    labels: list[str] = []
    idx = 0

    if bgm_path and bgm_path.is_file():
        cmd += ["-stream_loop", "-1", "-i", str(bgm_path)]
        fade_out = max(0.0, duration - 1.4)
        parts.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"lowpass=f=4800,volume={bgm_vol:.3f},"
            f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out:.3f}:d=1.4[bgm]"
        )
        labels.append("[bgm]")
        idx += 1
    else:
        cmd += ["-f", "lavfi", "-t", f"{duration:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        labels.append("[0:a]")
        idx += 1

    for vc in voice_cues:
        wav = vc.get("wav")
        if wav and Path(wav).is_file():
            cmd += ["-i", str(wav)]
            ms = int(round(vc["voiceStart"] * 1000))
            parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={ms}|{ms},volume=1.22[v{idx}]"
            )
            labels.append(f"[v{idx}]")
            idx += 1

    for t, p, vol in sfx_cues:
        if p and p.is_file() and 0.0 <= t < duration:
            cmd += ["-i", str(p)]
            ms = int(round(t * 1000))
            parts.append(
                f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                f"adelay={ms}|{ms},volume={vol:.3f}[s{idx}]"
            )
            labels.append(f"[s{idx}]")
            idx += 1

    parts.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
        + "alimiter=limit=0.92:attack=5:release=60[out]"
    )
    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", "[out]",
        "-t", f"{duration:.3f}",
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(out_wav),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def compile_data_physics_cinema(
    spec: dict[str, Any],
    spec_dir: Path,
    out_dir: Path,
    *,
    bgm_arg: str = "auto",
    tts_mode: str = "auto",
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    aspect = str(spec.get("aspect", "3:4")).strip()
    dw, dh = {"3:4": (1080, 1440), "9:16": (1080, 1920), "16:9": (1280, 720), "1:1": (1080, 1080)}.get(aspect, (1080, 1440))
    width = int(spec.get("width", dw))
    height = int(spec.get("height", dh))
    fps = int(spec.get("fps", 30))

    raw_scenes = list(spec.get("scenes") or [])
    if not raw_scenes:
        raise ValueError("data-physics-cinema requires a non-empty `scenes` list.")

    # Step 1: Synthesize narration via unified studio_voice
    spoken_indices: list[int] = []
    spoken_texts: list[str] = []
    for idx, sc in enumerate(raw_scenes):
        txt = str(sc.get("spoken") or "").strip()
        if txt:
            spoken_indices.append(idx)
            spoken_texts.append(txt)

    voice_map: dict[int, tuple[str, float]] = {}
    if spoken_texts:
        if tts_mode == "none":
            for si, txt in zip(spoken_indices, spoken_texts):
                voice_map[si] = ("", max(2.4, round(len(txt) * 0.16, 2)))
        else:
            import studio_voice  # noqa: E402

            gender = str(spec.get("voiceGender", "male")).strip().lower()
            if gender not in ("male", "female"):
                gender = "male"
            default_rate = "+10%" if gender == "male" else "+12%"
            rate = str(spec.get("voiceRate", default_rate))
            vdir = out_dir / "assets/voice"
            vdir.mkdir(parents=True, exist_ok=True)
            wav_paths = studio_voice.synthesize_studio_edge(
                spoken_texts, vdir, voice_gender=gender, rate=rate
            )
            for si, wp in zip(spoken_indices, wav_paths):
                voice_map[si] = (str(wp), round(_probe_dur(Path(wp)), 3))

    # Step 2: Audio-locked scene timeline + tactile SFX
    sfx_dir = STUDIO_ROOT / "engines/narrative/assets/audio"
    sfx_pop = sfx_dir / "sfx-pop.wav"
    sfx_click = sfx_dir / "scrapbook-click.wav"
    sfx_ding = sfx_dir / "sfx-ding.wav"

    scenes_tl: list[dict[str, Any]] = []
    voice_cues: list[dict[str, Any]] = []
    sub_beats: list[dict[str, Any]] = []
    sfx_cues: list[tuple[float, Path, float]] = []

    cursor_t = 0.0
    for idx, sc in enumerate(raw_scenes):
        stype = str(sc.get("type") or "mean-shatter").strip()
        pre_pad = float(sc.get("prePad", 0.14 if idx == 0 else 0.24))
        post_pad = float(sc.get("postPad", 0.70 if stype == "orbit-outro" else 0.32))
        default_min = {
            "mean-shatter": 6.2,
            "bin-morph": 7.2,
            "group-boxplot": 8.0,
            "scatter-reveal": 10.2,
            "lab-monitors": 9.2,
            "prompt-showcase": 7.4,
            "orbit-outro": 5.8,
        }.get(stype, 5.5)
        min_dur = float(sc.get("minDuration", default_min))

        wav_path, vdur = voice_map.get(idx, ("", 0.0))
        dur = max(min_dur, round(pre_pad + vdur + post_pad, 3)) if vdur > 0 else max(min_dur, float(sc.get("duration", default_min)))
        start_t = round(cursor_t, 3)
        end_t = round(cursor_t + dur, 3)

        if vdur > 0:
            v_start = round(start_t + pre_pad, 3)
            voice_cues.append({"sceneIdx": idx, "voiceStart": v_start, "voiceDur": vdur, "wav": wav_path})
            sub_beats.extend(_split_subtitle_beats(str(sc.get("spoken", "")), v_start, vdur))

        if stype == "mean-shatter":
            sfx_cues.append((start_t + dur * 0.34, sfx_pop, 0.50))
        elif stype == "bin-morph":
            sfx_cues.append((start_t + dur * 0.28, sfx_click, 0.42))
            sfx_cues.append((start_t + dur * 0.58, sfx_click, 0.46))
        elif stype == "group-boxplot":
            sfx_cues.append((start_t + dur * 0.12, sfx_pop, 0.36))
            sfx_cues.append((start_t + dur * 0.62, sfx_ding, 0.30))
        elif stype == "scatter-reveal":
            sfx_cues.append((start_t + dur * 0.46, sfx_click, 0.44))
            sfx_cues.append((start_t + dur * 0.50, sfx_ding, 0.50))
        elif stype == "lab-monitors":
            sfx_cues.append((start_t + dur * 0.05, sfx_pop, 0.32))
            sfx_cues.append((start_t + dur * 0.36, sfx_click, 0.34))
            sfx_cues.append((start_t + dur * 0.68, sfx_click, 0.34))
        elif stype == "orbit-outro":
            sfx_cues.append((start_t + 0.16, sfx_ding, 0.42))

        entry = dict(sc)
        entry["type"] = stype
        entry["start"] = start_t
        entry["end"] = end_t
        entry["duration"] = round(dur, 3)
        scenes_tl.append(entry)
        cursor_t = end_t

    total_duration = round(cursor_t, 3)

    # Step 3: Audio mixing (dark electronic BGM low-passed & ducked below narration)
    default_bgm = ENGINE_ROOT / "assets/audio/opus_showcase_bgm.m4a"
    bgm_path: Path | None = None
    if bgm_arg == "none":
        bgm_path = None
    elif bgm_arg not in ("auto", "default", "procedural"):
        cand = Path(bgm_arg)
        if not cand.is_absolute():
            cand = (spec_dir / cand).resolve()
        if cand.is_file():
            bgm_path = cand
    else:
        bgm_path = default_bgm if default_bgm.is_file() else None

    bgm_vol = float(spec.get("bgmVolume", 0.13 if voice_cues else 0.32))
    _mix_physics_audio(out_dir / "assets/audio.wav", total_duration, bgm_path, bgm_vol, voice_cues, sfx_cues)

    # Step 4: Locked fonts, palette, and dataset statistics
    theme_cfg = spec.get("theme") or {}
    pal_id = str(theme_cfg.get("palette") or spec.get("palette") or "obsidian-cyan").strip().lower()
    pal = dict(PALETTES.get(pal_id, PALETTES["obsidian-cyan"]))
    dataset = _build_dataset(spec, spec_dir, list(pal["groupColors"]))

    font_css, font_loader_html = build_studio_font_assets(spec, out_dir, default_preset="editorial-serif")

    brand = spec.get("brand") or {}
    payload = {
        "duration": total_duration,
        "width": width,
        "height": height,
        "fps": fps,
        "brand": {
            "name": str(brand.get("name") or spec.get("title") or "Data Physics Cinema"),
            "logoImage": str(brand.get("logoImage") or spec.get("logoImage") or "").strip(),
            "tagline": str(brand.get("tagline") or ""),
            "cta": str(brand.get("cta") or ""),
            "footnote": str(brand.get("footnote") or ""),
        },
        "palette": pal,
        "dataset": dataset,
        "scenes": scenes_tl,
        "subs": sub_beats,
    }

    html_str = _build_physics_html(spec, payload, font_css, font_loader_html)
    (out_dir / "index.html").write_text(html_str, encoding="utf-8")

    tl = {
        "mechanism": "data-physics-cinema",
        "width": width,
        "height": height,
        "fps": fps,
        "duration": total_duration,
        "bgmSource": bgm_path.name if bgm_path else "none",
        "dataSourceMode": dataset["sourceMode"],
        "particleCount": dataset["count"],
        "voiceCount": len(voice_cues),
        "sceneCount": len(scenes_tl),
        "scenes": [{"idx": i, "type": s["type"], "start": s["start"], "end": s["end"]} for i, s in enumerate(scenes_tl)],
    }
    (out_dir / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False, indent=2), encoding="utf-8")
    return tl


def _build_physics_html(
    spec: dict[str, Any],
    payload: dict[str, Any],
    font_css: str,
    font_loader_html: str,
) -> str:
    width = payload["width"]
    height = payload["height"]
    fps = payload["fps"]
    duration = payload["duration"]
    pal = payload["palette"]
    title_esc = html_lib.escape(str(spec.get("title") or payload["brand"]["name"]))
    payload_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")

    scale = min(width / 1080.0, height / 1440.0)
    ox = (width - 1080.0 * scale) / 2.0
    oy = (height - 1440.0 * scale) / 2.0

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={width},height={height},initial-scale=1" />
<title>{title_esc}</title>
{font_loader_html}
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  {font_css}
  :root {{
    --bg: {pal["bg"]};
    --primary: {pal["primary"]};
    --alert: {pal["alert"]};
  }}
  html, body {{
    width: {width}px; height: {height}px; overflow: hidden;
    background: var(--bg);
    font-family: var(--font-sans, "Noto Sans SC", sans-serif);
    color: #f8fafc;
    -webkit-font-smoothing: antialiased;
    user-select: none;
  }}
  #stage-root {{
    position: relative; width: {width}px; height: {height}px; overflow: hidden;
    background: {pal["bgGrad"]};
  }}
  #canvas-1080 {{
    position: absolute; left: {ox:.2f}px; top: {oy:.2f}px; width: 1080px; height: 1440px;
    transform: scale({scale:.6f}); transform-origin: top left; overflow: hidden;
  }}
  #data-canvas {{
    position: absolute; inset: 0; width: 1080px; height: 1440px; z-index: 10;
  }}
  #hud-layer {{
    position: absolute; inset: 0; z-index: 30; pointer-events: none;
  }}
  .serif {{ font-family: var(--font-serif, "Noto Serif SC", serif); text-wrap: balance; }}
  .num {{ font-family: var(--font-num, "Barlow Condensed", "Space Grotesk", sans-serif); }}
  .mono {{ font-family: var(--font-mono, "Space Grotesk", monospace); }}

  #top-hud {{
    position: absolute; left: 52px; right: 52px; top: 44px; height: 44px;
    display: flex; align-items: center; justify-content: space-between;
    border-bottom: 1px solid rgba(148, 163, 184, 0.16);
    padding-bottom: 10px; z-index: 40;
  }}
  .monitor-card {{
    background: linear-gradient(160deg, rgba(15,23,42,0.92), rgba(7,12,24,0.96));
    border: 1.5px solid rgba(56, 189, 248, 0.34);
    border-radius: 22px;
    box-shadow: 0 28px 70px rgba(0, 0, 0, 0.60), 0 0 38px rgba(56, 189, 248, 0.12);
    overflow: hidden;
  }}
  #sub-wrap {{
    position: absolute; left: 48px; right: 48px; bottom: 52px; z-index: 90;
    display: flex; justify-content: center; pointer-events: none;
  }}
  #sub-pill {{
    display: none;
    max-width: 970px;
    padding: 15px 32px;
    border-radius: 18px;
    background: rgba(6, 10, 19, 0.86);
    border: 1px solid rgba(56, 189, 248, 0.28);
    color: #f8fafc;
    font-size: 32px; font-weight: 700; line-height: 1.38;
    letter-spacing: 0.02em; text-align: center;
    box-shadow: 0 16px 40px rgba(0, 0, 0, 0.48);
  }}
</style>
</head>
<body>
<div id="stage-root" data-width="{width}" data-height="{height}" data-fps="{fps}" data-duration="{duration:.3f}">
<div id="canvas-1080">
  <canvas id="data-canvas" width="1080" height="1440"></canvas>

  <div id="top-hud">
    <div id="top-brand" style="display:flex;align-items:center;gap:11px;"></div>
    <div id="hud-act-tag" class="mono" style="font-size:17px;font-weight:700;color:var(--primary);letter-spacing:0.08em;"></div>
  </div>

  <div id="hud-layer"></div>
  <div id="sub-wrap"><div id="sub-pill"></div></div>
</div>
</div>
<audio id="master-audio" src="assets/audio.wav" preload="auto"></audio>

<script>
const D = {payload_json};
const $ = (id) => document.getElementById(id);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
const easeOut = (x) => 1 - Math.pow(1 - clamp(x, 0, 1), 3);
const easeInOut = (x) => {{ const t = clamp(x, 0, 1); return t < 0.5 ? 4*t*t*t : 1 - Math.pow(-2*t + 2, 3) / 2; }};
const easeOutBack = (x) => {{ const t = clamp(x, 0, 1), c1 = 1.42, c3 = c1 + 1; return 1 + c3*Math.pow(t-1,3) + c1*Math.pow(t-1,2); }};
const esc = (s) => String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function highlightSpan(text, hl, color) {{
  const raw = String(text || "");
  if (!hl || !raw.includes(hl)) return esc(raw);
  return raw.split(hl).map(esc).join(`<span style="color:${{color}};">${{esc(hl)}}</span>`);
}}

// Populate brand header (authentic icon only — hidden when omitted)
$("top-brand").innerHTML = `${{D.brand.logoImage ? `<img src="${{esc(D.brand.logoImage)}}" style="width:28px;height:28px;border-radius:7px;object-fit:contain;filter:drop-shadow(0 0 8px rgba(56,189,248,0.45));" />` : ""}}<span style="font-size:20px;font-weight:800;letter-spacing:0.02em;color:#f1f5f9;">${{esc(D.brand.name)}}</span>`;

// Preload every image before frame 0
const imgs = [];
if (D.brand.logoImage) imgs.push(D.brand.logoImage);
for (const sc of D.scenes) {{
  if (sc.image) imgs.push(sc.image);
  if (sc.monitors) for (const m of sc.monitors) {{
    if (m.image) imgs.push(m.image);
    if (m.panels) for (const pn of m.panels) if (pn.image) imgs.push(pn.image);
  }}
  if (sc.cards) for (const c of sc.cards) if (c.image) imgs.push(c.image);
}}
window.__mediaReady = Promise.all(Array.from(new Set(imgs.filter(Boolean))).map((u) => new Promise((res) => {{
  const im = new Image();
  im.onload = () => (im.decode ? im.decode().catch(() => {{}}).finally(res) : res());
  im.onerror = () => res();
  im.src = u;
}})));

const canvas = $("data-canvas");
const ctx = canvas.getContext("2d");
const hud = $("hud-layer");
const actTag = $("hud-act-tag");
const subEl = $("sub-pill");

function hash(i, salt = 1) {{
  const s = Math.sin(i * 127.1 + salt * 311.7) * 43758.5453;
  return s - Math.floor(s);
}}
function hexToRgb(hex) {{
  const v = parseInt(String(hex || "#38bdf8").replace("#", ""), 16);
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255];
}}
function mixColor(c1, c2, t) {{
  const a = hexToRgb(c1), b = hexToRgb(c2);
  return `rgb(${{Math.round(lerp(a[0], b[0], t))}},${{Math.round(lerp(a[1], b[1], t))}},${{Math.round(lerp(a[2], b[2], t))}})`;
}}

const DS = D.dataset;
const rows = DS.rows;
const N = rows.length;
const groups = DS.groups;
const groupColorMap = {{}};
groups.forEach((g) => {{ groupColorMap[g.id] = g.color; }});

const PLOT = {{ left: 108, right: 984, top: 470, bottom: 1120 }};
const PLOT_W = PLOT.right - PLOT.left;
const PLOT_H = PLOT.bottom - PLOT.top;

const vSpan = Math.max(1e-6, DS.vAxisMax - DS.vAxisMin);
const xSpan = Math.max(1e-6, DS.xAxisMax - DS.xAxisMin);
const ySpan = Math.max(1e-6, DS.yAxisMax - DS.yAxisMin);

const valToX = (v) => PLOT.left + ((v - DS.vAxisMin) / vSpan) * PLOT_W;
const xToPx = (x) => PLOT.left + ((x - DS.xAxisMin) / xSpan) * PLOT_W;
const yToPx = (y) => PLOT.bottom - ((y - DS.yAxisMin) / ySpan) * PLOT_H;
const fmtVal = (v) => `${{Number(v).toFixed(DS.valueDecimals)}}${{DS.valueUnit ? " " + DS.valueUnit : ""}}`;

function buildHist(numBins) {{
  const loV = DS.vMin, hiV = Math.max(DS.vMin + 1e-4, DS.vMax);
  const bw = (hiV - loV) / numBins;
  const buckets = Array.from({{ length: numBins }}, () => []);
  rows.forEach((r, i) => {{
    const bi = clamp(Math.floor((r.v - loV) / bw), 0, numBins - 1);
    buckets[bi].push(i);
  }});
  const maxC = Math.max(1, ...buckets.map((b) => b.length));
  const bwPx = PLOT_W / numBins;
  const pos = new Array(N);
  const bars = buckets.map((b, bi) => {{
    const bx = PLOT.left + bi * bwPx;
    const bh = (b.length / maxC) * (PLOT_H * 0.78);
    const cols = Math.max(1, Math.min(6, Math.round(bwPx / 12)));
    b.forEach((pIdx, k) => {{
      const col = k % cols;
      const row = Math.floor(k / cols);
      const cellW = (bwPx - 6) / cols;
      const maxRows = Math.ceil(b.length / cols);
      const cellH = Math.min(13, (bh - 8) / Math.max(1, maxRows));
      pos[pIdx] = {{
        x: bx + 3 + (col + 0.5) * cellW,
        y: PLOT.bottom - 10 - (row + 0.5) * cellH,
      }};
    }});
    return {{
      x: bx + 2, y: PLOT.bottom - bh, w: Math.max(4, bwPx - 4), h: bh,
      count: b.length,
      lo: (loV + bi * bw).toFixed(DS.valueDecimals),
      hi: (loV + (bi + 1) * bw).toFixed(DS.valueDecimals),
      mid: loV + (bi + 0.5) * bw,
    }};
  }});
  return {{ pos, bars, maxC }};
}}

const histCache = {{}};
function getHist(k) {{
  if (!histCache[k]) histCache[k] = buildHist(k);
  return histCache[k];
}}
const histBase = getHist(10);

// Group horizontal lanes for group-boxplot (2 to 4 groups)
const laneYs = groups.length <= 2 ? [660, 930] : (groups.length === 3 ? [590, 795, 1000] : [550, 705, 860, 1015]);
const laneMap = {{}};
groups.forEach((g, i) => {{ laneMap[g.id] = laneYs[i] || 795; }});
const boxPos = rows.map((r, i) => ({{
  x: valToX(r.v),
  y: (laneMap[r.g] || 795) + (hash(i, 3) - 0.5) * (groups.length >= 4 ? 46 : 62),
}}));

const scatterPos = rows.map((r) => ({{ x: xToPx(r.x), y: yToPx(r.y) }}));
const starPos = rows.map((_, i) => ({{ x: 40 + hash(i, 11) * 1000, y: 120 + hash(i, 17) * 1200 }}));
const orbitPos = rows.map((_, i) => {{
  const ring = i % 3;
  const ang = (i / Math.max(1, N)) * Math.PI * 2 * 3 + ring * 0.7;
  const rad = 148 + ring * 56 + (hash(i, 23) - 0.5) * 28;
  return {{ ang, rad, ring }};
}});

function drawGridBg(t) {{
  ctx.save();
  ctx.strokeStyle = "rgba(148, 163, 184, 0.065)";
  ctx.lineWidth = 1;
  for (let x = 36; x < 1080; x += 54) {{ ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 1440); ctx.stroke(); }}
  for (let y = 36; y < 1440; y += 54) {{ ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(1080, y); ctx.stroke(); }}
  const gx = 540 + Math.sin(t * 0.4) * 140;
  const gy = 580 + Math.cos(t * 0.35) * 90;
  const grad = ctx.createRadialGradient(gx, gy, 40, gx, gy, 540);
  grad.addColorStop(0, D.palette.nebula);
  grad.addColorStop(1, "rgba(6, 10, 19, 0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 1080, 1440);
  ctx.restore();
}}

function drawValueAxis(yBase, alpha = 1) {{
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = "rgba(148, 163, 184, 0.42)";
  ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(PLOT.left, yBase); ctx.lineTo(PLOT.right, yBase); ctx.stroke();
  ctx.fillStyle = "#94a3b8";
  ctx.font = '600 20px "Space Grotesk", "Noto Sans SC", sans-serif';
  ctx.textAlign = "center";
  const ticks = 5;
  for (let i = 0; i <= ticks; i++) {{
    const v = DS.vMin + (DS.vMax - DS.vMin) * (i / ticks);
    const x = valToX(v);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.35)";
    ctx.beginPath(); ctx.moveTo(x, yBase); ctx.lineTo(x, yBase + 10); ctx.stroke();
    ctx.fillText(fmtVal(v), x, yBase + 36);
  }}
  ctx.restore();
}}

let mountedIdx = -1;
function mountScene(sc, idx) {{
  mountedIdx = idx;
  actTag.textContent = sc.stepLabel || `0${{idx + 1}} / 0${{D.scenes.length}}`;
  const prim = D.palette.primary;
  const alrt = D.palette.alert;

  if (sc.type === "mean-shatter") {{
    const heroNum = sc.heroNumber || Number(DS.mean).toFixed(DS.valueDecimals);
    const heroUnit = sc.heroUnit ?? DS.valueUnit;
    hud.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:116px;">
        <div class="mono" style="font-size:20px;font-weight:700;color:${{prim}};letter-spacing:0.10em;margin-bottom:10px;">${{esc(sc.kicker || `REAL DATA · n = ${{N}}`)}}</div>
        <div class="serif" style="font-size:64px;font-weight:900;line-height:1.18;color:#f8fafc;">${{highlightSpan(sc.title || "平均值，是最会撒谎的数字。", sc.highlight || "撒谎", alrt)}}</div>
        ${{sc.subtitle ? `<div style="margin-top:14px;font-size:25px;color:#94a3b8;font-weight:500;">${{esc(sc.subtitle)}}</div>` : ""}}
      </div>
      <div id="dp-mean-hero" style="position:absolute;left:0;right:0;top:464px;text-align:center;">
        <div class="num" style="font-size:192px;font-weight:800;line-height:0.95;letter-spacing:-0.02em;color:#f8fafc;text-shadow:0 0 60px rgba(56,189,248,0.42);">${{esc(heroNum)}}<span style="font-size:70px;color:${{prim}};margin-left:10px;">${{esc(heroUnit)}}</span></div>
        <div style="margin-top:16px;display:inline-flex;align-items:center;gap:10px;padding:8px 22px;border-radius:999px;background:rgba(251,113,133,0.16);border:1.5px solid rgba(251,113,133,0.5);color:#fda4af;font-size:24px;font-weight:700;">${{esc(sc.warningBadge || "⚠ 仅看均值，你以为大多数样本都在这里")}}</div>
      </div>
      <div id="dp-range-pill" style="position:absolute;right:68px;top:430px;padding:12px 22px;border-radius:16px;background:rgba(15,23,42,0.88);border:1.5px solid rgba(56,189,248,0.45);opacity:0;">
        <div style="font-size:18px;color:#94a3b8;font-weight:600;">${{esc(sc.rangeLabel || "真实观测范围")}}</div>
        <div class="num" style="font-size:42px;font-weight:800;color:${{prim}};line-height:1.1;">${{Number(DS.vMin).toFixed(DS.valueDecimals)}} – ${{Number(DS.vMax).toFixed(DS.valueDecimals)}} <span style="font-size:20px;">${{esc(DS.valueUnit)}}</span></div>
      </div>`;
  }} else if (sc.type === "bin-morph") {{
    const binsList = sc.bins || [10, 20, 30];
    hud.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:116px;">
        <div class="mono" style="font-size:20px;font-weight:700;color:${{prim}};letter-spacing:0.10em;margin-bottom:10px;">${{esc(sc.kicker || "DYNAMIC HISTOGRAM · LIVE MORPH")}}</div>
        <div class="serif" style="font-size:60px;font-weight:900;line-height:1.18;color:#f8fafc;">${{highlightSpan(sc.title || "换个分箱粒度，真相大变", sc.highlight || "真相大变", prim)}}</div>
        ${{sc.subtitle ? `<div style="margin-top:12px;font-size:24px;color:#94a3b8;">${{esc(sc.subtitle)}}</div>` : ""}}
      </div>
      <div style="position:absolute;left:96px;top:352px;display:flex;align-items:center;gap:14px;">
        <span class="mono" style="font-size:20px;color:#94a3b8;font-weight:700;">${{esc(sc.binsLabel || "分箱数 BINS")}}</span>
        <div style="display:flex;gap:10px;padding:6px;border-radius:14px;background:rgba(15,23,42,0.86);border:1px solid rgba(148,163,184,0.24);">
          ${{binsList.map((b) => `<span id="dp-bin-${{b}}" class="mono" style="padding:8px 20px;border-radius:10px;font-size:22px;font-weight:800;">${{b}}</span>`).join("")}}
        </div>
      </div>
      <div style="position:absolute;right:96px;top:346px;padding:12px 22px;border-radius:16px;background:rgba(15,23,42,0.92);border:1.5px solid rgba(56,189,248,0.5);text-align:right;">
        <div id="dp-bin-range" class="mono" style="font-size:18px;color:${{prim}};font-weight:700;"></div>
        <div id="dp-bin-cnt" style="font-size:26px;font-weight:800;color:#f8fafc;margin-top:2px;"></div>
      </div>`;
  }} else if (sc.type === "group-boxplot") {{
    const lanesHtml = groups.map((g, gi) => `
      <div style="position:absolute;left:56px;top:${{(laneYs[gi] || 795) - 72}}px;font-size:23px;font-weight:800;color:${{g.color}};">
        ${{esc(g.label)}} <span class="mono" style="font-size:18px;color:#94a3b8;margin-left:8px;">中位数 ${{fmtVal(g.box.med)}} · n=${{g.box.n}}</span>
      </div>`).join("");
    hud.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:116px;">
        <div class="mono" style="font-size:20px;font-weight:700;color:#34d399;letter-spacing:0.10em;margin-bottom:10px;">${{esc(sc.kicker || "BOXPLOT · QUARTILES & OUTLIERS")}}</div>
        <div class="serif" style="font-size:58px;font-weight:900;line-height:1.18;color:#f8fafc;">${{highlightSpan(sc.title || "按分组拆开，分布真相才浮现", sc.highlight || "分布真相", prim)}}</div>
        ${{sc.subtitle ? `<div style="margin-top:12px;font-size:24px;color:#94a3b8;">${{esc(sc.subtitle)}}</div>` : ""}}
      </div>
      ${{lanesHtml}}
      <div id="dp-box-badge" style="position:absolute;left:56px;right:56px;top:1182px;padding:14px 24px;border-radius:16px;background:rgba(15,23,42,0.88);border:1.5px solid rgba(52,211,153,0.42);display:flex;align-items:center;justify-content:space-between;opacity:0;">
        <span style="font-size:21px;font-weight:700;color:#6ee7b7;">${{esc(sc.footerNote || "✦ 保留箱须外离群点（不武断当成脏数据删掉）")}}</span>
        <span class="mono" style="font-size:18px;color:#94a3b8;">${{esc(sc.footerTag || "口径透明")}}</span>
      </div>`;
  }} else if (sc.type === "scatter-reveal") {{
    const legHtml = groups.map((g) => `<span style="padding:9px 18px;border-radius:12px;background:rgba(15,23,42,0.86);border:1.5px solid ${{g.color}};font-size:21px;font-weight:800;color:${{g.color}};">● ${{esc(g.label)}} r = ${{g.reg.r >= 0 ? "+" : ""}}${{g.reg.r.toFixed(2)}}</span>`).join("");
    hud.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:112px;">
        <div id="dp-sr-kicker" class="mono" style="font-size:20px;font-weight:700;color:${{alrt}};letter-spacing:0.10em;margin-bottom:10px;">${{esc(sc.beforeKicker || "THE STATISTICAL TRAP · UNCOLORED")}}</div>
        <div id="dp-sr-title" class="serif" style="font-size:58px;font-weight:900;line-height:1.18;color:#f8fafc;">${{highlightSpan(sc.beforeTitle || "合在一起看：表面趋势竟是反的？", sc.beforeHighlight || "反的", alrt)}}</div>
        <div id="dp-sr-sub" style="margin-top:10px;font-size:24px;color:#94a3b8;">${{esc(sc.beforeSubtitle || `整体相关系数 r = ${{DS.overallReg.r.toFixed(2)}}`)}}</div>
      </div>
      <div id="dp-sr-cmd" style="position:absolute;left:50%;top:358px;transform:translateX(-50%);padding:12px 26px;border-radius:999px;background:rgba(15,23,42,0.95);border:2px solid ${{prim}};box-shadow:0 0 36px rgba(56,189,248,0.38);display:flex;align-items:center;gap:12px;opacity:0;white-space:nowrap;">
        <span class="mono" style="color:${{prim}};font-weight:900;font-size:22px;">❯</span>
        <span style="font-size:23px;font-weight:800;color:#f8fafc;">${{esc(sc.commandText || "按分组着色，保持横纵坐标范围不变")}}</span>
      </div>
      <div id="dp-sr-legend" style="position:absolute;left:56px;right:56px;top:1202px;display:flex;justify-content:center;gap:14px;flex-wrap:wrap;opacity:0;">
        ${{legHtml}}
      </div>`;
  }} else if (sc.type === "lab-monitors") {{
    const mons = sc.monitors || [];
    const monsHtml = mons.map((m, mi) => {{
      if (m.layout === "triple" && Array.isArray(m.panels)) {{
        const p0 = m.panels[0] || {{}};
        const p1 = m.panels[1] || {{}};
        const p2 = m.panels[2] || {{}};
        return `<div id="dp-mon-${{mi}}" style="position:absolute;left:56px;right:56px;top:340px;height:760px;display:flex;flex-direction:column;gap:18px;opacity:0;">
          <div class="monitor-card" style="flex:1.05;padding:16px 20px;display:flex;flex-direction:column;">
            <div style="display:flex;justify-content:space-between;margin-bottom:10px;"><span style="font-size:22px;font-weight:800;color:${{esc(p0.accent || '#fda4af')}};">${{esc(p0.title)}}</span><span class="mono" style="font-size:16px;color:#94a3b8;">${{esc(p0.subtitle || "")}}</span></div>
            <div style="flex:1;background:#ffffff;border-radius:12px;padding:10px;overflow:hidden;display:flex;align-items:center;justify-content:center;">${{p0.image ? `<img src="${{esc(p0.image)}}" style="width:100%;height:100%;object-fit:contain;" />` : `<span style="color:#64748b;font-size:20px;font-weight:700;">${{esc(p0.title)}}</span>`}}</div>
          </div>
          <div style="flex:1;display:grid;grid-template-columns:1fr 1fr;gap:18px;">
            ${{[p1, p2].map((px, pi) => `<div class="monitor-card" style="padding:14px;display:flex;flex-direction:column;">
              <div style="font-size:19px;font-weight:800;color:${{esc(px.accent || (pi===0 ? '#7dd3fc' : '#6ee7b7'))}};margin-bottom:8px;">${{esc(px.title)}}</div>
              <div style="flex:1;background:#ffffff;border-radius:10px;padding:8px;overflow:hidden;display:flex;align-items:center;justify-content:center;">${{px.image ? `<img src="${{esc(px.image)}}" style="width:100%;height:100%;object-fit:contain;" />` : `<span style="color:#64748b;font-size:18px;font-weight:700;">${{esc(px.title)}}</span>`}}</div>
            </div>`).join("")}}
          </div>
        </div>`;
      }}
      return `<div id="dp-mon-${{mi}}" class="monitor-card" style="position:absolute;left:56px;right:56px;top:340px;height:760px;padding:24px;display:flex;flex-direction:column;opacity:0;">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;">
          <span style="font-size:26px;font-weight:800;color:#f8fafc;">${{esc(m.title)}}</span>
          ${{m.badge ? `<span class="mono" style="padding:6px 14px;border-radius:999px;background:rgba(56,189,248,0.16);color:${{prim}};font-size:17px;font-weight:800;">${{esc(m.badge)}}</span>` : ""}}
        </div>
        <div style="flex:1;background:#ffffff;border-radius:16px;padding:18px;display:flex;align-items:center;justify-content:center;overflow:hidden;">
          ${{m.image ? `<img src="${{esc(m.image)}}" style="width:100%;height:100%;object-fit:contain;" />` : `<span style="color:#475569;font-size:24px;font-weight:800;">${{esc(m.title)}}</span>`}}
        </div>
        ${{m.note ? `<div style="margin-top:16px;font-size:22px;color:#cbd5e1;font-weight:600;">${{esc(m.note)}}</div>` : ""}}
      </div>`;
    }}).join("");

    hud.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:114px;">
        <div class="mono" style="font-size:20px;font-weight:700;color:${{prim}};letter-spacing:0.10em;margin-bottom:10px;">${{esc(sc.kicker || "DARK LAB MONITORS")}}</div>
        <div class="serif" style="font-size:58px;font-weight:900;line-height:1.18;color:#f8fafc;">${{highlightSpan(sc.title || "从数据探索到专业诊断", sc.highlight || "专业诊断", "#fbbf24")}}</div>
        ${{sc.subtitle ? `<div style="margin-top:10px;font-size:24px;color:#94a3b8;">${{esc(sc.subtitle)}}</div>` : ""}}
      </div>
      ${{monsHtml}}`;
  }} else if (sc.type === "prompt-showcase") {{
    const att = sc.attachment || {{ badge: "CSV", name: "dataset.csv", meta: `${{N}} rows` }};
    const badges = sc.badges || ["✓ 按问题自动选图", "✓ 保留离群与缺失", "✓ 交付交互网页"];
    const cards = sc.cards || [];
    hud.innerHTML = `
      <div style="position:absolute;left:56px;right:56px;top:118px;">
        <div class="mono" style="font-size:20px;font-weight:700;color:${{prim}};letter-spacing:0.10em;margin-bottom:10px;">${{esc(sc.kicker || "ASK A QUESTION, NOT A CHART NAME")}}</div>
        <div class="serif" style="font-size:58px;font-weight:900;line-height:1.18;color:#f8fafc;">${{highlightSpan(sc.title || "讲清问题，直出交互网页", sc.highlight || "交互网页", prim)}}</div>
      </div>
      <div style="position:absolute;left:56px;right:56px;top:308px;padding:20px 24px;border-radius:20px;background:rgba(15,23,42,0.92);border:1.5px solid rgba(56,189,248,0.48);box-shadow:0 20px 54px rgba(0,0,0,0.5);">
        <div style="display:flex;align-items:center;gap:10px;margin-bottom:12px;">
          <span class="mono" style="padding:4px 10px;border-radius:6px;background:#2563eb;color:#fff;font-size:15px;font-weight:800;">${{esc(att.badge)}}</span>
          <span style="font-size:19px;font-weight:700;color:#e2e8f0;">${{esc(att.name)}}</span>
          <span style="font-size:16px;color:#64748b;">${{esc(att.meta)}}</span>
          ${{sc.skillTag ? `<span style="margin-left:auto;padding:4px 12px;border-radius:999px;background:rgba(56,189,248,0.16);color:${{prim}};font-size:16px;font-weight:800;">/${{esc(sc.skillTag)}}</span>` : ""}}
        </div>
        <div style="font-size:25px;font-weight:700;color:#f8fafc;line-height:1.42;min-height:36px;">
          <span id="dp-ps-typed"></span><span style="display:inline-block;width:3px;height:26px;background:${{prim}};vertical-align:-4px;margin-left:3px;"></span>
        </div>
      </div>
      <div id="dp-ps-pills" style="position:absolute;left:56px;right:56px;top:488px;display:flex;gap:14px;justify-content:center;flex-wrap:wrap;opacity:0;">
        ${{badges.map((b, bi) => `<span style="padding:10px 20px;border-radius:999px;background:rgba(15,23,42,0.88);border:1px solid ${{D.palette.groupColors[bi % D.palette.groupColors.length]}};font-size:20px;font-weight:800;color:${{D.palette.groupColors[bi % D.palette.groupColors.length]}};">${{esc(b)}}</span>`).join("")}}
      </div>
      <div id="dp-ps-cards" style="position:absolute;left:56px;right:56px;top:568px;height:590px;display:flex;flex-direction:column;gap:18px;opacity:0;">
        ${{cards.map((c, ci) => `<div class="monitor-card" style="flex:1;padding:14px;background:#ffffff;border-color:${{D.palette.groupColors[ci % D.palette.groupColors.length]}};display:flex;align-items:center;justify-content:center;">${{c.image ? `<img src="${{esc(c.image)}}" style="width:100%;height:100%;object-fit:contain;" />` : `<span style="color:#334155;font-size:24px;font-weight:800;">${{esc(c.label || "交互成品")}}</span>`}}</div>`).join("")}}
      </div>`;
  }} else if (sc.type === "orbit-outro") {{
    const brandTitle = sc.brandTitle || D.brand.name;
    const slogan = sc.slogan || D.brand.tagline;
    const cta = sc.cta || D.brand.cta;
    const foot = sc.footnote || D.brand.footnote;
    hud.innerHTML = `
      <div id="dp-outro" style="position:absolute;left:56px;right:56px;top:290px;display:flex;flex-direction:column;align-items:center;text-align:center;">
        ${{D.brand.logoImage ? `<div style="width:168px;height:168px;border-radius:40px;background:rgba(15,23,42,0.92);border:2px solid rgba(56,189,248,0.65);box-shadow:0 0 80px rgba(37,99,235,0.55);display:flex;align-items:center;justify-content:center;padding:24px;margin-top:68px;"><img src="${{esc(D.brand.logoImage)}}" style="width:100%;height:100%;object-fit:contain;" /></div>` : `<div style="height:236px;"></div>`}}
        <div class="serif" style="margin-top:168px;font-size:68px;font-weight:900;color:#f8fafc;line-height:1.15;">${{esc(brandTitle)}}</div>
        ${{slogan ? `<div style="margin-top:18px;font-size:30px;font-weight:600;color:#94a3b8;line-height:1.45;">${{esc(slogan)}}</div>` : ""}}
        ${{cta ? `<div style="margin-top:38px;padding:20px 44px;border-radius:999px;background:${{D.palette.ctaGrad}};color:#ffffff;font-size:28px;font-weight:800;box-shadow:0 16px 46px ${{D.palette.ctaGlow}};">${{esc(cta)}}</div>` : ""}}
        ${{foot ? `<div class="mono" style="margin-top:22px;padding:10px 22px;border-radius:12px;background:rgba(15,23,42,0.85);border:1px solid rgba(148,163,184,0.28);font-size:19px;color:#7dd3fc;">${{esc(foot)}}</div>` : ""}}
      </div>`;
  }}
}}

window.__seekAsync = async function(t) {{
  t = clamp(t, 0, D.duration);

  // Single-source-of-truth subtitle pill
  let activeSub = "";
  for (const sb of D.subs) {{
    if (t >= sb.start - 0.02 && t <= sb.end + 0.14) {{ activeSub = sb.text; break; }}
  }}
  if (activeSub) {{
    subEl.style.display = "block";
    subEl.textContent = activeSub;
  }} else {{
    subEl.style.display = "none";
  }}

  let scIdx = D.scenes.length - 1;
  for (let i = 0; i < D.scenes.length; i++) {{
    if (t >= D.scenes[i].start && t < D.scenes[i].end) {{ scIdx = i; break; }}
  }}
  const sc = D.scenes[scIdx];
  if (mountedIdx !== scIdx) mountScene(sc, scIdx);

  const lt = Math.max(0, t - sc.start);
  const p = clamp(lt / Math.max(0.1, sc.duration), 0, 1);
  const prim = D.palette.primary;
  const alrt = D.palette.alert;

  ctx.clearRect(0, 0, 1080, 1440);
  drawGridBg(t);

  if (sc.type === "mean-shatter") {{
    const sh = easeOut(clamp((p - 0.34) / 0.44, 0, 1));
    const hero = $("dp-mean-hero");
    if (hero) {{
      const fade = 1 - easeOut(clamp((p - 0.28) / 0.16, 0, 1));
      hero.style.opacity = String(fade.toFixed(3));
      hero.style.transform = `scale(${{(1 + (1 - fade) * 0.18).toFixed(3)}})`;
    }}
    const rp = $("dp-range-pill");
    if (rp) rp.style.opacity = String(easeOut(clamp((p - 0.62) / 0.18, 0, 1)).toFixed(3));

    drawValueAxis(PLOT.bottom, clamp(p / 0.20, 0.35, 1));

    const meanX = valToX(DS.mean);
    ctx.save();
    ctx.setLineDash([8, 8]);
    ctx.strokeStyle = alrt;
    ctx.globalAlpha = 0.72;
    ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(meanX, 460); ctx.lineTo(meanX, PLOT.bottom); ctx.stroke();
    ctx.setLineDash([]);
    ctx.globalAlpha = 1;
    ctx.fillStyle = alrt;
    ctx.font = '700 20px "Space Grotesk", "Noto Sans SC", sans-serif';
    ctx.textAlign = "center";
    ctx.fillText(`均值 ${{fmtVal(DS.mean)}}`, meanX, 446);

    if (sh > 0.35) {{
      const ba = clamp((sh - 0.35) / 0.65, 0, 1);
      histBase.bars.forEach((b) => {{
        ctx.fillStyle = `rgba(56, 189, 248, ${{(0.15 * ba).toFixed(3)}})`;
        ctx.strokeStyle = `rgba(56, 189, 248, ${{(0.42 * ba).toFixed(3)}})`;
        ctx.lineWidth = 1.5;
        ctx.fillRect(b.x, b.y, b.w, b.h);
        ctx.strokeRect(b.x, b.y, b.w, b.h);
      }});
    }}

    for (let i = 0; i < N; i++) {{
      const tgt = histBase.pos[i];
      const ang = hash(i, 5) * Math.PI * 2;
      const burstR = Math.sin(sh * Math.PI) * (90 + hash(i, 7) * 180);
      const px = lerp(meanX, tgt.x, sh) + Math.cos(ang) * burstR * 0.45;
      const py = lerp(825, tgt.y, sh) + Math.sin(ang) * burstR * 0.45;
      const rad = p < 0.34 ? 10 : lerp(7, 4.4, sh);
      ctx.beginPath();
      ctx.arc(px, py, rad, 0, Math.PI * 2);
      ctx.fillStyle = p < 0.34 ? alrt : prim;
      ctx.shadowColor = p < 0.34 ? alrt : prim;
      ctx.shadowBlur = p < 0.34 ? 22 : 8;
      ctx.fill();
    }}
    ctx.restore();

  }} else if (sc.type === "bin-morph") {{
    drawValueAxis(PLOT.bottom, 1);
    const binsList = sc.bins || [10, 20, 30];
    const segCount = binsList.length;
    const segIdx = Math.min(segCount - 1, Math.floor(p * segCount));
    const prevIdx = Math.max(0, segIdx - 1);
    const localP = clamp((p * segCount) - segIdx, 0, 1);
    const mT = segIdx === 0 ? 1 : easeInOut(clamp(localP / 0.45, 0, 1));
    const fromH = getHist(binsList[prevIdx]);
    const toH = getHist(binsList[segIdx]);
    const activeBin = binsList[segIdx];

    binsList.forEach((b) => {{
      const el = $(`dp-bin-${{b}}`);
      if (!el) return;
      const on = b === activeBin;
      el.style.background = on ? "#2563eb" : "transparent";
      el.style.color = on ? "#ffffff" : "#64748b";
    }});

    const curBars = toH.bars;
    const scanIdx = Math.min(curBars.length - 1, Math.floor(((p * 2.4) % 1) * curBars.length));
    const sb = curBars[scanIdx];
    if (sb) {{
      $("dp-bin-range").textContent = `${{sb.lo}} – ${{sb.hi}} ${{DS.valueUnit}}`.trim();
      $("dp-bin-cnt").textContent = `${{sb.count}} ${{DS.countUnit}}`;
    }}

    const tailThresh = Number(sc.highlightThreshold ?? (DS.vMin + (DS.vMax - DS.vMin) * 0.58));
    ctx.save();
    curBars.forEach((b, bi) => {{
      const isScan = bi === scanIdx;
      const isTail = segIdx >= 1 && b.mid >= tailThresh && b.count >= 4;
      const grad = ctx.createLinearGradient(0, b.y, 0, PLOT.bottom);
      if (isScan) {{
        grad.addColorStop(0, "rgba(251, 191, 36, 0.85)");
        grad.addColorStop(1, "rgba(251, 191, 36, 0.22)");
      }} else if (isTail) {{
        grad.addColorStop(0, "rgba(52, 211, 153, 0.72)");
        grad.addColorStop(1, "rgba(52, 211, 153, 0.14)");
      }} else {{
        grad.addColorStop(0, "rgba(56, 189, 248, 0.58)");
        grad.addColorStop(1, "rgba(37, 99, 235, 0.12)");
      }}
      ctx.fillStyle = grad;
      ctx.fillRect(b.x, b.y, b.w, b.h);
      ctx.strokeStyle = isScan ? "#fbbf24" : (isTail ? "#34d399" : "rgba(56,189,248,0.55)");
      ctx.lineWidth = isScan ? 2.5 : 1.2;
      ctx.strokeRect(b.x, b.y, b.w, b.h);
    }});

    if (segIdx === segCount - 1 && sc.peakNote) {{
      const tx = valToX(Number(sc.peakValue ?? tailThresh));
      ctx.fillStyle = "#34d399";
      ctx.font = '800 22px "Noto Sans SC", sans-serif';
      ctx.textAlign = "center";
      ctx.fillText(sc.peakNote, clamp(tx, 260, 820), PLOT.top + 165);
    }}

    for (let i = 0; i < N; i++) {{
      const a = fromH.pos[i], b = toH.pos[i];
      ctx.beginPath();
      ctx.arc(lerp(a.x, b.x, mT), lerp(a.y, b.y, mT), 3.6, 0, Math.PI * 2);
      ctx.fillStyle = "#e0f2fe";
      ctx.fill();
    }}
    ctx.restore();

  }} else if (sc.type === "group-boxplot") {{
    const mT = easeInOut(clamp(p / 0.34, 0, 1));
    const bDraw = easeOut(clamp((p - 0.28) / 0.30, 0, 1));
    const badge = $("dp-box-badge");
    if (badge) badge.style.opacity = String(easeOut(clamp((p - 0.56) / 0.20, 0, 1)).toFixed(3));
    const prevHist = getHist(30);

    drawValueAxis(PLOT.bottom + 14, 1);
    ctx.save();
    laneYs.forEach((cy) => {{
      ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(PLOT.left, cy); ctx.lineTo(PLOT.right, cy); ctx.stroke();
    }});

    for (let i = 0; i < N; i++) {{
      const a = prevHist.pos[i], b = boxPos[i];
      const gCol = groupColorMap[rows[i].g] || prim;
      ctx.beginPath();
      ctx.arc(lerp(a.x, b.x, mT), lerp(a.y, b.y, mT), 4.4, 0, Math.PI * 2);
      ctx.fillStyle = mixColor("#e0f2fe", gCol, mT);
      ctx.globalAlpha = 0.72;
      ctx.fill();
    }}
    ctx.globalAlpha = 1;

    if (bDraw > 0.01) {{
      groups.forEach((g, gi) => {{
        const st = g.box;
        const cy = laneYs[gi] || 795;
        const col = g.color;
        const xQ1 = valToX(st.q1), xMed = valToX(st.med), xQ3 = valToX(st.q3);
        const xLo = valToX(st.wlo), xHi = valToX(st.whi);
        const bh = groups.length >= 4 ? 52 : 66;

        ctx.strokeStyle = col;
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(lerp(xQ1, xLo, bDraw), cy); ctx.lineTo(xQ1, cy);
        ctx.moveTo(xQ3, cy); ctx.lineTo(lerp(xQ3, xHi, bDraw), cy);
        ctx.moveTo(lerp(xQ1, xLo, bDraw), cy - 16); ctx.lineTo(lerp(xQ1, xLo, bDraw), cy + 16);
        ctx.moveTo(lerp(xQ3, xHi, bDraw), cy - 16); ctx.lineTo(lerp(xQ3, xHi, bDraw), cy + 16);
        ctx.stroke();

        ctx.fillStyle = "rgba(15, 23, 42, 0.72)";
        ctx.fillRect(xQ1, cy - bh / 2, (xQ3 - xQ1) * bDraw, bh);
        ctx.strokeRect(xQ1, cy - bh / 2, (xQ3 - xQ1) * bDraw, bh);

        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 4.5;
        ctx.beginPath(); ctx.moveTo(xMed, cy - bh / 2 - 4); ctx.lineTo(xMed, cy + bh / 2 + 4); ctx.stroke();

        if (st.outliers && st.outliers.length && p > 0.50) {{
          const pulse = 1 + 0.22 * Math.sin(lt * 7);
          st.outliers.forEach((ov) => {{
            const ox = valToX(ov);
            ctx.beginPath(); ctx.arc(ox, cy, 13 * pulse, 0, Math.PI * 2);
            ctx.strokeStyle = alrt; ctx.lineWidth = 3; ctx.stroke();
            ctx.beginPath(); ctx.arc(ox, cy, 6, 0, Math.PI * 2);
            ctx.fillStyle = alrt; ctx.fill();
          }});
        }}
      }});
    }}
    ctx.restore();

  }} else if (sc.type === "scatter-reveal") {{
    const mT = easeInOut(clamp(p / 0.24, 0, 1));
    const negLineT = easeOut(clamp((p - 0.16) / 0.22, 0, 1));
    const cmdShow = p >= 0.40 && p < 0.68;
    const revT = easeOut(clamp((p - 0.48) / 0.22, 0, 1));
    const posLineT = easeOut(clamp((p - 0.56) / 0.24, 0, 1));

    const cmdEl = $("dp-sr-cmd");
    if (cmdEl) {{
      cmdEl.style.opacity = cmdShow ? "1" : "0";
      cmdEl.style.transform = `translateX(-50%) scale(${{(cmdShow ? 1 : 0.92).toFixed(3)}})`;
    }}
    const legEl = $("dp-sr-legend");
    if (legEl) legEl.style.opacity = String(easeOut(clamp((p - 0.56) / 0.18, 0, 1)).toFixed(3));

    if (p >= 0.50) {{
      $("dp-sr-kicker").textContent = sc.afterKicker || "GROUP STRUCTURE REVEALED";
      $("dp-sr-kicker").style.color = "#34d399";
      $("dp-sr-title").innerHTML = highlightSpan(sc.afterTitle || "拆开一看：趋势彻底反转！", sc.afterHighlight || "彻底反转", "#34d399");
      $("dp-sr-sub").textContent = sc.afterSubtitle || "按分组着色后，各组内部呈现真实一致趋势";
    }} else {{
      $("dp-sr-kicker").textContent = sc.beforeKicker || "THE STATISTICAL TRAP · UNCOLORED";
      $("dp-sr-kicker").style.color = alrt;
      $("dp-sr-title").innerHTML = highlightSpan(sc.beforeTitle || "合在一起看：表面趋势竟是反的？", sc.beforeHighlight || "反的", alrt);
      $("dp-sr-sub").textContent = sc.beforeSubtitle || `整体相关系数 r = ${{DS.overallReg.r.toFixed(2)}}`;
    }}

    ctx.save();
    ctx.strokeStyle = "rgba(148, 163, 184, 0.36)";
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(PLOT.left, PLOT.top); ctx.lineTo(PLOT.left, PLOT.bottom); ctx.lineTo(PLOT.right, PLOT.bottom); ctx.stroke();

    ctx.fillStyle = "#94a3b8";
    ctx.font = '600 19px "Space Grotesk", "Noto Sans SC", sans-serif';
    ctx.textAlign = "center";
    for (let i = 0; i <= 4; i++) {{
      const xv = DS.xAxisMin + xSpan * (0.1 + i * 0.2);
      ctx.fillText(xv.toFixed(0), xToPx(xv), PLOT.bottom + 32);
    }}
    ctx.fillText(DS.xLabel, (PLOT.left + PLOT.right) / 2, PLOT.bottom + 64);

    ctx.textAlign = "right";
    for (let i = 0; i <= 4; i++) {{
      const yv = DS.yAxisMin + ySpan * (0.12 + i * 0.2);
      ctx.fillText(yv.toFixed(0), PLOT.left - 14, yToPx(yv) + 6);
    }}

    if (p >= 0.48 && p < 0.72) {{
      const sw = clamp((p - 0.48) / 0.24, 0, 1);
      ctx.beginPath(); ctx.arc(540, 795, 40 + sw * 680, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(56, 189, 248, ${{(0.75 * (1 - sw)).toFixed(3)}})`;
      ctx.lineWidth = 5; ctx.stroke();
    }}

    for (let i = 0; i < N; i++) {{
      const a = boxPos[i], b = scatterPos[i];
      const gCol = groupColorMap[rows[i].g] || prim;
      const col = revT > 0 ? mixColor("#cbd5e1", gCol, revT) : mixColor(gCol, "#cbd5e1", mT);
      ctx.beginPath();
      ctx.arc(lerp(a.x, b.x, mT), lerp(a.y, b.y, mT), revT > 0.2 ? 6.2 : 5.4, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.shadowColor = revT > 0.2 ? col : "transparent";
      ctx.shadowBlur = revT > 0.2 ? 12 : 0;
      ctx.fill();
    }}
    ctx.shadowBlur = 0;

    if (negLineT > 0 && revT < 0.98) {{
      const rg = DS.overallReg;
      const x0 = xToPx(rg.x0), y0 = yToPx(rg.y0);
      const x1 = xToPx(rg.x1), y1 = yToPx(rg.y1);
      const lx = lerp(x0, x1, negLineT), ly = lerp(y0, y1, negLineT);
      ctx.globalAlpha = 1 - revT * 0.88;
      ctx.setLineDash([14, 10]); ctx.strokeStyle = alrt; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(lx, ly); ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = alrt;
      ctx.font = '800 24px "Space Grotesk", "Noto Sans SC", sans-serif';
      ctx.textAlign = "right";
      ctx.fillText(sc.overallLineLabel || `整体拟合 r = ${{rg.r.toFixed(2)}}`, lx, ly - 18);
      ctx.globalAlpha = 1;
    }}

    if (posLineT > 0) {{
      groups.forEach((g) => {{
        const rg = g.reg;
        const x0 = xToPx(rg.x0), y0 = yToPx(rg.y0);
        const x1 = xToPx(rg.x1), y1 = yToPx(rg.y1);
        const lx = lerp(x0, x1, posLineT), ly = lerp(y0, y1, posLineT);
        ctx.strokeStyle = g.color; ctx.lineWidth = 5.5;
        ctx.shadowColor = g.color; ctx.shadowBlur = 16;
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(lx, ly); ctx.stroke();
        ctx.shadowBlur = 0;
        if (posLineT > 0.65) {{
          ctx.fillStyle = g.color;
          ctx.font = '800 22px "Space Grotesk", sans-serif';
          ctx.textAlign = "left";
          ctx.fillText(`${{rg.r >= 0 ? "↗ +" : "↘ "}}${{rg.r.toFixed(2)}}`, lx - 72, ly - 16);
        }}
      }});
    }}
    ctx.restore();

  }} else if (sc.type === "lab-monitors") {{
    const drift = easeOut(clamp(p / 0.16, 0, 1));
    ctx.save();
    for (let i = 0; i < N; i++) {{
      const px = lerp(scatterPos[i].x, starPos[i].x, drift);
      const py = lerp(scatterPos[i].y, starPos[i].y, drift) + Math.sin(t * 1.1 + i) * 6;
      ctx.beginPath(); ctx.arc(px, py, 2.2, 0, Math.PI * 2);
      ctx.fillStyle = groupColorMap[rows[i].g] || prim;
      ctx.globalAlpha = 0.24;
      ctx.fill();
    }}
    ctx.restore();

    const mons = sc.monitors || [];
    const cnt = Math.max(1, mons.length);
    mons.forEach((_, mi) => {{
      const el = $(`dp-mon-${{mi}}`);
      if (!el) return;
      const a0 = mi / cnt, a1 = (mi + 1) / cnt;
      const active = p >= a0 && (p < a1 || mi === cnt - 1);
      if (!active) {{ el.style.opacity = "0"; return; }}
      const prog = clamp((p - a0) / Math.max(0.01, a1 - a0), 0, 1);
      const ent = easeOut(clamp(prog / 0.18, 0, 1));
      const ext = (mi < cnt - 1 && prog > 0.86) ? 1 - clamp((prog - 0.86) / 0.14, 0, 1) : 1;
      el.style.opacity = String((ent * ext).toFixed(3));
      el.style.transform = `translateY(${{((1 - ent) * 32).toFixed(1)}}px) scale(${{(0.96 + ent * 0.04).toFixed(4)}})`;
    }});

  }} else if (sc.type === "prompt-showcase") {{
    ctx.save();
    for (let i = 0; i < N; i++) {{
      const px = starPos[i].x + Math.cos(t * 0.7 + i) * 10;
      const py = starPos[i].y + Math.sin(t * 0.8 + i) * 10;
      ctx.beginPath(); ctx.arc(px, py, 2.4, 0, Math.PI * 2);
      ctx.fillStyle = groupColorMap[rows[i].g] || prim;
      ctx.globalAlpha = 0.26;
      ctx.fill();
    }}
    ctx.restore();

    const full = String(sc.prompt || "根据这份数据表，自动分析分布形态与分组差异");
    const typed = $("dp-ps-typed");
    if (typed) typed.textContent = full.slice(0, Math.max(1, Math.floor(clamp(p / 0.36, 0, 1) * full.length)));
    const pills = $("dp-ps-pills");
    if (pills) pills.style.opacity = String(easeOut(clamp((p - 0.32) / 0.18, 0, 1)).toFixed(3));
    const cards = $("dp-ps-cards");
    if (cards) {{
      const cp = easeOut(clamp((p - 0.44) / 0.22, 0, 1));
      cards.style.opacity = String(cp.toFixed(3));
      cards.style.transform = `translateY(${{((1 - cp) * 44).toFixed(1)}}px)`;
    }}

  }} else if (sc.type === "orbit-outro") {{
    const conv = easeOut(clamp(p / 0.42, 0, 1));
    ctx.save();
    for (let i = 0; i < N; i++) {{
      const orb = orbitPos[i];
      const ang = orb.ang + lt * (0.28 + orb.ring * 0.08);
      const tx = 540 + Math.cos(ang) * orb.rad;
      const ty = 445 + Math.sin(ang) * orb.rad * 0.88;
      ctx.beginPath();
      ctx.arc(lerp(starPos[i].x, tx, conv), lerp(starPos[i].y, ty, conv), 3.4, 0, Math.PI * 2);
      const col = groupColorMap[rows[i].g] || prim;
      ctx.fillStyle = col;
      ctx.globalAlpha = 0.65;
      ctx.shadowColor = col;
      ctx.shadowBlur = 10;
      ctx.fill();
    }}
    ctx.restore();

    const wrap = $("dp-outro");
    if (wrap) {{
      const pop = easeOutBack(clamp(p / 0.30, 0, 1));
      wrap.style.opacity = String(clamp(p / 0.16, 0, 1).toFixed(3));
      wrap.style.transform = `scale(${{(0.92 + pop * 0.08).toFixed(4)}})`;
    }}
  }}
}};

window.__seek = (t) => window.__seekAsync(t);
window.__seekAsync(0);

const audioEl = $("master-audio");
let rafId = null;
function tick() {{
  if (!audioEl.paused) {{
    window.__seekAsync(audioEl.currentTime);
    rafId = requestAnimationFrame(tick);
  }}
}}
document.body.addEventListener("click", () => {{
  if (audioEl.paused) audioEl.play().then(() => {{ rafId = requestAnimationFrame(tick); }}).catch(() => {{}});
  else {{ audioEl.pause(); if (rafId) cancelAnimationFrame(rafId); }}
}});
</script>
</body>
</html>"""

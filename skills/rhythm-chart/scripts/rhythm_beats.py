"""Load the click timeline produced by the built-in music metronome."""

import csv
import math
from bisect import bisect_left
from collections import Counter
from io import StringIO
from statistics import median

from rhythm_music import TURNING_TO_SOUND_CUE, trim_structural_fields
from story import (
    BEAT_ROLES,
    SOUND_CUES,
    finite,
    read_json,
    require,
    valid_drum_timbre,
    validate_sound_cues,
)

METRONOME_ENGINE = "音乐节拍器 CSV"
METRONOME_COLUMNS = {"time_sec", "sample", "beat_index", "kind", "accent"}
SEGMENTED_COLUMNS = METRONOME_COLUMNS | {"section", "bpm"}
BAR_COLUMNS = {"downbeat"}


def read_beatmap(path):
    if path.suffix.lower() == ".csv":
        return path.read_text(encoding="utf-8-sig")
    require(path.suffix.lower() == ".json", "拍表文件须为 beats.csv 或已有的节拍 JSON。")
    return read_json(path)


def metronome_rhythm(contents, source_duration, clip):
    """Validate the source clock, then map its beats onto the film clock."""
    rows = csv.DictReader(StringIO(contents.removeprefix("\ufeff"), newline=""), strict=True)
    fields = rows.fieldnames
    require(fields is not None and len(fields) == len(set(fields))
            and set(fields) - BAR_COLUMNS in (METRONOME_COLUMNS, SEGMENTED_COLUMNS),
            "请选择音乐节拍器生成的 beats.csv。")
    segmented = "section" in fields
    separates_accents = "downbeat" in fields
    start = clip["start"] if clip else 0
    duration = clip["duration"] if clip else source_duration
    end = round(start + duration, 6) if clip else source_duration
    beats, periods, subdivisions = [], [], []
    sections = []
    last_time = last_sample = last_phase = -1
    for row in rows:
        try:
            at = float(row["time_sec"])
            sample = int(row["sample"])
            index = int(row["beat_index"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"beats.csv 第 {rows.line_num} 行的时间或拍号无效。") from exc
        kind = row["kind"]
        accent = row["accent"]
        downbeat = row.get("downbeat", accent)
        phase = 2 * index + (kind == "offbeat")
        require(None not in row and last_time < at < source_duration and at >= 0
                and sample >= 0 and sample > last_sample and index >= 1 and phase > last_phase
                and kind in ("beat", "offbeat") and accent in ("True", "False") and downbeat in ("True", "False")
                and (kind == "beat" or accent == downbeat == "False"),
                f"beats.csv 第 {rows.line_num} 行无效。时间、采样和拍号须按序排列，并落在配套音频内。")
        if segmented:
            try:
                section, local_bpm = int(row["section"]), float(row["bpm"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"beats.csv 第 {rows.line_num} 行的节奏段或 BPM 无效。") from exc
            require(local_bpm > 0 and math.isfinite(local_bpm)
                    and (section == len(sections) + 1 or sections and section == len(sections)
                         and local_bpm == sections[-1]["bpm"]),
                    f"beats.csv 第 {rows.line_num} 行的节奏段或 BPM 无效。")
            if section > len(sections):
                if sections:
                    sections[-1]["to"] = at
                sections.append({"from": at if sections else 0., "to": source_duration, "bpm": local_bpm})
        if last_phase >= 0:
            periods.append(2 * (at - last_time) / (phase - last_phase))
        last_time, last_sample, last_phase = at, sample, phase
        if start <= at < end:
            film_at = round(at - start, 6)
            if film_at < duration:
                role = "downbeat" if downbeat == "True" else "drum"
                strength = 1. if role == "downbeat" else .5 if kind == "offbeat" else .7
                beat = {"at": film_at, "role": role, "strength": strength}
                if separates_accents:
                    beat["accent"] = accent == "True"
                beats.append(beat)
                if kind == "offbeat":
                    subdivisions.append(film_at)
    require(len(beats) >= 2 and all(a["at"] < b["at"] for a, b in zip(beats, beats[1:])),
            "所选音频区间内需要至少两个不同的 CSV 拍点。")
    # Use the original beat indices, so half-time, offbeat and double-time exports retain their base tempo.
    period = median(periods)
    bpm = round(60 / period, 4) if period > 0 else None
    raw = {"beats": beats, "bpm": bpm, "runs": []}
    if segmented:
        raw["tempoSections"] = clip_tempo_sections(sections, start, duration, [beat["at"] for beat in beats])
    rhythm = supplied_rhythm(raw, duration)
    rhythm.update(engine=METRONOME_ENGINE, subdivisions=subdivisions)
    return rhythm


def clip_tempo_sections(sections, start, duration, times):
    result = []
    for index, section in enumerate(sections):
        left = round(max(0., section["from"] - start), 6)
        right = round(min(duration, section["to"] - start), 6)
        if index == len(sections) - 1 and 0 <= duration - right <= .001:
            right = round(duration, 6)
        if left < right:
            beat_index = bisect_left(times, left)
            first = times[beat_index] if beat_index < len(times) and times[beat_index] < right else None
            result.append({"from": left, "to": right, "bpm": section["bpm"], "firstBeat": first})
    return result


def soundtrack_rhythm(beatmap, source_duration, clip=None):
    require(beatmap is not None, "请同时提供节拍器生成的配乐和 beats.csv。")
    if isinstance(beatmap, str):
        rhythm = metronome_rhythm(beatmap, source_duration, clip)
    elif clip:
        rhythm = trimmed_beatmap(beatmap, source_duration, clip)
    else:
        require(not isinstance(beatmap, dict) or "clip" not in beatmap, "节拍 JSON 对应裁剪片段，请匹配裁剪设置。")
        rhythm = supplied_rhythm(beatmap, source_duration)
    if clip:
        rhythm["clip"] = clip
    return rhythm


def beat_runs(times, pulse):
    groups, run = [], []
    short_gap = min(.36, pulse*.70)
    for at in times:
        if run and at-run[-1] > short_gap:
            if len(run) >= 2:
                groups.append(run)
            run = []
        run.append(at)
    if len(run) >= 2:
        groups.append(run)
    return groups


def counts(rhythm):
    roles = Counter(beat["role"] for beat in rhythm["beats"])
    sounds = Counter(cue["kind"] for cue in rhythm.get("soundCues",[]))
    result = {**{role:roles[role] for role in BEAT_ROLES},"runs":len(rhythm["runs"]),"loops":len(rhythm["loops"]),
              **{kind:sounds[kind] for kind in SOUND_CUES}}
    if any("accent" in beat for beat in rhythm["beats"]):
        result["accent"] = sum(beat.get("accent", False) for beat in rhythm["beats"])
    if "turningPoints" in rhythm:
        result["turningPoints"] = len(rhythm["turningPoints"])
    return result


_BEAT_EXTRA_FLOATS = ("energy", "bass", "mid", "bright", "activity", "hype")
_BEAT_EXTRA_BOOLS = ("drop", "down")
_BEAT_EXTRA_STRS = ("mood", "turn")


def supplied_rhythm(raw, duration):
    """Normalize authored beats and timing maps saved by earlier versions."""
    rhythm = {"beats":raw} if isinstance(raw,list) else raw
    require(isinstance(rhythm,dict) and isinstance(rhythm.get("beats"),list),
            "节拍 JSON 需要 beats 数组，或直接输入节拍数组。")
    normalized = []
    for cue in rhythm["beats"]:
        require(isinstance(cue,dict) and "at" in cue, "每个节拍需要 at 秒数。")
        at, strength, role = cue["at"],cue.get("strength",.7),cue.get("role","drum")
        require(type(at) in (int,float) and 0<=at<duration and math.isfinite(at)
                and type(strength) in (int,float) and 0<strength<=1 and role in BEAT_ROLES,
                "节拍需要有效时刻、强度（0–1）和 drum / downbeat / climax 类型。")
        entry = {"at":round(at,6),"strength":strength,"role":role}
        if "accent" in cue:
            require(type(cue["accent"]) is bool, "响度重音需要布尔值。")
            entry["accent"] = cue["accent"]
        if "timbre" in cue:
            require(valid_drum_timbre(cue["timbre"]),"鼓点音色组无效。")
            entry["timbre"]=cue["timbre"]
        for key in _BEAT_EXTRA_FLOATS:
            if key in cue and type(cue[key]) in (int, float) and math.isfinite(cue[key]):
                entry[key] = round(float(cue[key]), 4)
        for key in _BEAT_EXTRA_BOOLS:
            if key in cue and type(cue[key]) is bool:
                entry[key] = cue[key]
        for key in _BEAT_EXTRA_STRS:
            if key in cue and isinstance(cue[key], str) and cue[key]:
                entry[key] = cue[key]
        normalized.append(entry)
    times = [cue["at"] for cue in normalized]
    require(len(times)>=2 and all(a<b for a,b in zip(times,times[1:])) and times[-1]<duration,
            "节拍必须严格递增，并且至少有两个。")
    bpm = rhythm.get("bpm")
    require(bpm is None or type(bpm) in (int,float) and math.isfinite(bpm) and bpm>0, "BPM 必须为正数。")
    runs = rhythm.get("runs")
    if runs is None:
        runs = beat_runs(times,60/bpm if bpm else .5)
    previous = -1
    available = set(times)
    require(isinstance(runs,list), "连击需要 runs 数组。")
    for run in runs:
        require(isinstance(run,list) and len(run)>=2 and all(type(t) in (int,float) and t in available for t in run)
                and previous<run[0] and all(a<b for a,b in zip(run,run[1:])), "连击组需要有序的已有节拍。")
        previous=run[-1]
    loops = rhythm.get("loops",[])
    require(isinstance(loops,list), "循环节拍需要 loops 数组。")
    for loop in loops:
        keys = ("from","to","period","correlation","repeats")
        require(isinstance(loop,dict) and all(type(loop.get(key)) in (int,float) and math.isfinite(loop[key]) for key in keys)
                and 0<=loop["from"]<loop["to"]<=duration+.04 and loop["period"]>0
                and loop["repeats"]>=(0 if "starts" in loop else 2),
                "循环节拍需要有效的 from、to、period、correlation、repeats。")
        if "starts" in loop:
            starts=loop["starts"]
            require(isinstance(starts,list) and all(type(at) in (int,float) and at in available
                    and loop["from"]<=at<loop["to"] for at in starts)
                    and all(a<b for a,b in zip(starts,starts[1:]))
                    and finite(loop.get("phase",0)) and 0<=loop.get("phase",0)<loop["period"],
                    "循环句首必须是有序的实测起音。")
    engine = rhythm.get("engine") if isinstance(rhythm.get("engine"), str) and rhythm.get("engine") else "导入实测节拍"
    result={"version":1,"duration":round(duration,6),"engine":engine,"bpm":bpm,
            "beats":normalized,"runs":runs,"loops":loops}
    if "tempoSections" in rhythm:
        sections = [dict(sec) for sec in rhythm["tempoSections"]]
        require(isinstance(sections, list) and sections, "节奏段需要 tempoSections 数组。")
        # Align minor container-vs-PCM tail rounding on the final section.
        if abs(sections[-1].get("to", 0.) - duration) <= .12 and sections[-1].get("from", 0.) < duration:
            sections[-1]["to"] = round(duration, 6)
        edge = 0.
        for section in sections:
            require(isinstance(section, dict) and all(finite(section.get(key)) for key in ("from", "to", "bpm"))
                    and abs(section["from"] - edge) <= 1e-6 and section["from"] < section["to"] <= duration + 1e-6
                    and section["bpm"] > 0, "节奏段需要连续的起止时间和有效 BPM。")
            first = section.get("firstBeat")
            require(first is None or finite(first) and first in available and section["from"] <= first < section["to"],
                    "节奏段首拍需要对应已有拍点。")
            edge = section["to"]
        require(abs(edge - duration) <= 1e-6, "节奏段需要覆盖完整选段。")
        tempos = {section["bpm"] for section in sections}
        result.update(tempoSections=sections, bpm=next(iter(tempos)) if len(tempos) == 1 else None)
    if "period" in rhythm and finite(rhythm["period"]) and rhythm["period"] > 0:
        result["period"] = round(float(rhythm["period"]), 6)
    if isinstance(rhythm.get("key"), dict):
        result["key"] = dict(rhythm["key"])
    if isinstance(rhythm.get("moodSections"), list):
        result["moodSections"] = [dict(sec) for sec in rhythm["moodSections"]]
    if isinstance(rhythm.get("turningPoints"), list):
        result["turningPoints"] = [dict(tp) for tp in rhythm["turningPoints"]]
    if isinstance(rhythm.get("intensity"), list):
        result["intensity"] = list(rhythm["intensity"])
        result["intensityStep"] = float(rhythm.get("intensityStep", 0.25))
    if isinstance(rhythm.get("tailFade"), dict) and "from" in rhythm["tailFade"] and "to" in rhythm["tailFade"]:
        result["tailFade"] = dict(rhythm["tailFade"])

    if "soundCues" in rhythm:
        sound_cues = rhythm["soundCues"]
    else:
        sound_cues = [{"at":run[-1],"kind":"roll_end","strength":min(1.,.5+len(run)*.07)}
                      for run in runs if len(run)>=3]
        seen = {(cue["at"], cue["kind"]) for cue in sound_cues}
        for tp in result.get("turningPoints", ()):
            cue_kind = TURNING_TO_SOUND_CUE.get(tp.get("kind"))
            idx = tp.get("beat")
            if cue_kind and isinstance(idx, int) and 0 <= idx < len(normalized):
                at = normalized[idx]["at"]
                if (at, cue_kind) not in seen:
                    seen.add((at, cue_kind))
                    sound_cues.append({"at": at, "kind": cue_kind, "strength": max(.1, min(1., float(tp.get("intensity", .7))))})
        sound_cues.sort(key=lambda cue: cue["at"])
    validate_sound_cues(sound_cues,available)
    result["soundCues"]=sound_cues
    groove=rhythm.get("groove")
    if groove is not None:
        require(isinstance(groove,dict) and {"bpm","period","confidence","halfTime","beats"}<=groove.keys()
                and all(type(groove[key]) in (int,float) and math.isfinite(groove[key]) for key in ("bpm","period","confidence"))
                and 0<groove["bpm"]<=400 and 0<groove["period"]<=2 and 0<=groove["confidence"]<=1
                and type(groove["halfTime"]) is bool and isinstance(groove["beats"],list)
                and all(type(at) in (int,float) and at in available for at in groove["beats"])
                and all(a<b for a,b in zip(groove["beats"],groove["beats"][1:])), "低频节拍需要实测落点和有效拍长。")
        result["groove"]=groove
    result["counts"]=counts(result)
    return result


def trimmed_beatmap(raw, source_duration, clip):
    if isinstance(raw,dict) and "clip" in raw:
        require(raw["clip"]==clip,"节拍 JSON 的裁剪区间与当前项目不同。")
        return supplied_rhythm(raw,clip["duration"])
    rhythm=supplied_rhythm(raw,source_duration)
    start,length=clip["start"],clip["duration"]
    end=round(start+length,6)
    positions={cue["at"]:round(cue["at"]-start,6) for cue in rhythm["beats"] if start<=cue["at"]<end}
    loops=[]
    for loop in rhythm["loops"]:
        left,right=max(start,loop["from"]),min(end,loop["to"])
        period=loop["period"]
        phase=loop.get("phase",0)+left-loop["from"]
        repeats=math.floor((phase+right-left)/period+.01)-math.ceil(phase/period-1e-7)
        if repeats>=2 or ("starts" in loop and right-left>=loop["period"]*.5):
            section={**loop,"from":round(left-start,6),"to":round(right-start,6),"repeats":max(0,repeats)}
            if "starts" in loop:
                section["starts"]=[positions[at] for at in loop["starts"] if at in positions]
                section["phase"]=phase%period
            loops.append(section)
    runs=[[positions[t] for t in run if t in positions] for run in rhythm["runs"]]
    groove=rhythm.get("groove")
    if groove:
        groove={**groove,"beats":[positions[at] for at in groove["beats"] if at in positions]}
    trimmed_beats = [{**b,"at":positions[b["at"]]} for b in rhythm["beats"] if b["at"] in positions]
    result={"engine":rhythm.get("engine"),"bpm":rhythm["bpm"],"beats":trimmed_beats,
            "runs":[run for run in runs if len(run)>=2],"loops":loops,"groove":groove,
            "soundCues":[{**c,"at":positions[c["at"]]} for c in rhythm["soundCues"]
                         if c["at"] in positions]}
    if "period" in rhythm:
        result["period"] = rhythm["period"]
    if "tempoSections" in rhythm:
        result["tempoSections"] = clip_tempo_sections(rhythm["tempoSections"], start, length, list(positions.values()))
    result.update(trim_structural_fields(rhythm, start, length, trimmed_beats))
    return supplied_rhythm(result,length)

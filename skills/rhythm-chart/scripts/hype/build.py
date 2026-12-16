"""Orchestrate a hype film: dataset → features → beat clock → SFX mix → player."""

import json
import math
from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory

from story import BAR_AXES, BAR_AXIS_CHARTS, CHART_STYLES, CHART_THEMES, FILM_ASPECTS, require

from hype import features as feature_mod
from hype import music as music_mod
from hype import sfx as sfx_mod
from hype import timeline as timeline_mod
from hype.audio_dsp import waveform_peaks as _waveform_peaks
from hype.dataset import series_from_data

SCRIPTS_WEB = Path(__file__).resolve().parents[1] / "web"
ASSETS = Path(__file__).resolve().parents[2] / "assets" / "hype"
HTML_LIMIT = 64 * 1024 * 1024


def _silent_music(duration, bpm=128.0):
    period = 60 / bpm
    beats = [{"at": round(0.25 + k * period, 6), "strength": 1.0 if k % 4 == 0 else 0.7,
              "role": "downbeat" if k % 4 == 0 else "drum", "down": k % 4 == 0, "energy": 0.7,
              "bass": 0.7, "hype": 0.7, "mood": "climax" if (k // 16) % 2 == 1 else "calm",
              "drop": k > 0 and k % 32 == 0}
             for k in range(int((duration - 0.25) / period))]
    return {"duration": duration, "period": period, "beats": beats,
            "moodSections": [{"from": 0.0, "to": round(duration, 4), "mood": "climax", "energy": 0.7, "bass": 0.7, "hype": 0.7}],
            "turningPoints": [{"at": b["at"], "beat": k, "kind": "drop", "intensity": 0.85} for k, b in enumerate(beats) if b["drop"]],
            "intensity": [], "intensityStep": 0.25}


def _round_series(series):
    digits = max(2, min(6, series.decimals + 1))

    def r(values):
        return [round(v, digits) for v in values]

    return {"d": series.dates, "o": r(series.open), "h": r(series.high), "l": r(series.low), "c": r(series.close),
            "s": [1 if flag else 0 for flag in series.synthetic], "breaks": series.breaks}


def script_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")


def resolve_hype_runtime():
    for candidate in (SCRIPTS_WEB / "hype.bundle.js", ASSETS / "hype.bundle.js"):
        if candidate.is_file():
            return candidate
    raise ValueError("缺少高燃播放器构建产物，请在仓库根目录运行 pnpm build:workbench。")


def write_player(payload, output):
    runtime_path = resolve_hype_runtime()
    from hype.pack import build_packed_html
    html = build_packed_html(ASSETS / "player.html", runtime_path, payload)
    if len(html.encode("utf-8")) > HTML_LIMIT:
        raise ValueError("高燃影片超出 64 MB，请缩短音乐选段。")
    output.write_text(html, encoding="utf-8")


def _track_display_name(track_id):
    if not track_id:
        return "自定义音频"
    try:
        from rhythm_catalogue import TRACKS
        entry = TRACKS.get(track_id)
        if entry and entry.get("name"):
            return entry["name"]
    except Exception:
        pass
    p = Path(str(track_id))
    return p.stem if (p.suffix or "/" in str(track_id) or "\\" in str(track_id)) else str(track_id)


def _build_timeline_report(D, info, plan, *, audio, mix_samples, music_plan, track_id, clip,
                           sfx_events=None, sfx_waveform=None, sfx_audio=None, sfx_bank=False):
    music_segments = []
    if audio is not None and music_plan and music_plan.get("segments"):
        for seg in music_plan["segments"]:
            tid = seg.get("track") or ""
            music_segments.append({
                "index": seg.get("index", len(music_segments)),
                "sectionId": seg.get("sectionId", ""),
                "track": tid,
                "name": _track_display_name(tid),
                "t0": round(float(seg.get("t0", 0.0)), 3),
                "t1": round(float(seg.get("t1", D)), 3),
                "srcFrom": round(float(seg.get("src_from", 0.0)), 3),
                "srcTo": round(float(seg.get("src_to", 0.0)), 3),
                "bpm": round(float(seg.get("bpm") or 0.0), 1),
                "key": (seg.get("key") or {}).get("name") or "",
                "seam": seg.get("seam") or "",
                "transition": seg.get("transition") or "",
                "enter": seg.get("enter") or "",
                "exit": seg.get("exit") or "",
            })
    elif audio is not None:
        src_from = round(float(clip["start"]), 3) if clip else 0.0
        src_to = round(src_from + float(D), 3)
        period = float(info.get("period") or 0.0)
        bpm = round(60.0 / period, 1) if period > 0 else 0.0
        music_segments.append({
            "index": 0,
            "sectionId": "main",
            "track": track_id or "upload",
            "name": _track_display_name(track_id),
            "t0": 0.0,
            "t1": round(float(D), 3),
            "srcFrom": src_from,
            "srcTo": src_to,
            "bpm": bpm,
            "key": (info.get("key") or {}).get("name") or "",
            "seam": "",
            "transition": "cut",
            "enter": "",
            "exit": "",
        })

    fb_wins = list(plan.get("flashbackWindows") or ())
    fx_cues = []
    all_cues = list(plan.get("cues") or ())
    all_cam_cues = list(plan.get("cameraCues") or ())
    all_combos = list(plan.get("combos") or ())
    all_cards = list(plan.get("cards") or ())
    for fb in fb_wins:
        all_cues.extend(fb.get("cues") or ())
        all_cam_cues.extend(fb.get("cameraCues") or ())
        all_combos.extend(fb.get("combos") or ())
        all_cards.extend(fb.get("cards") or ())
        fx_cues.append({
            "kind": "rewind",
            "type": "camera",
            "at": round(float(fb.get("tRewind", 0.0)), 3),
            "from": round(max(0.0, float(fb.get("tRewind", 0.0))), 3),
            "to": round(min(float(D), float(fb.get("t1", 0.0))), 3),
            "label": "倒带回撤",
        })
    for cue in all_cues:
        t0 = round(float(cue.get("t", 0.0)), 3)
        t1 = round(float(cue.get("until", t0 + 0.5)), 3)
        fx_cues.append({
            "kind": cue.get("grade") or cue.get("type") or "fx",
            "type": cue.get("type") or "grade",
            "from": max(0.0, t0),
            "to": min(round(float(D), 3), max(t0 + 0.1, t1)),
            "label": {"danger": "危机红调", "mono": "灰度滤镜"}.get(cue.get("grade"), cue.get("grade") or "调色"),
        })
    for cc in all_cam_cues:
        t = float(cc.get("t", 0.0))
        pre = float(cc.get("pre", 0.0))
        hold = float(cc.get("hold", 0.0))
        post = float(cc.get("post", 0.0))
        kind = cc.get("kind") or "camera"
        fx_cues.append({
            "kind": kind,
            "type": "camera",
            "at": round(t, 3),
            "from": round(max(0.0, t - pre), 3),
            "to": round(min(float(D), t + hold + post), 3),
            "label": cc.get("label") or {"focus": "聚焦特写", "approach": "慢动作蓄力"}.get(kind, kind),
        })
    fx_cues.sort(key=lambda c: float(c.get("from", 0.0)))
    all_combos.sort(key=lambda c: float(c.get("from", 0.0)))
    all_cards.sort(key=lambda c: float(c.get("t", 0.0)))

    return {
        "duration": round(float(D), 3),
        "musicSegments": music_segments,
        "waveform": _waveform_peaks(mix_samples, bins=900) if audio is not None else [],
        "beats": [[round(float(b["at"]), 4), 1 if b.get("down") else 0, round(float(b.get("hype", b.get("energy", 0.5))), 2)]
                  for b in info.get("beats") or ()],
        "moodSections": [{"from": round(float(m["from"]), 3), "to": round(float(m["to"]), 3), "mood": m.get("mood", "climax")}
                         for m in info.get("moodSections") or ()],
        "turningPoints": [{"at": round(float(tp["at"]), 3), "kind": tp.get("kind", ""),
                           "category": tp.get("category", ""), "label": tp.get("label", "")}
                          for tp in info.get("turningPoints") or ()],
        "combos": [{"from": round(float(c["from"]), 3), "to": round(float(c["to"]), 3),
                    "count": len(c.get("hits") or ()), "tier": int(c.get("tier", 2)),
                    "cascade": bool(c.get("cascade")), "metric": c.get("metric", "")}
                   for c in all_combos],
        "cards": [{"t": round(float(c["t"]), 3), "until": round(float(c["until"]), 3),
                   "title": c.get("title", ""), "tier": int(c.get("tier", 2)), "kind": c.get("kind", ""),
                   **({"icon": c["icon"]} if c.get("icon") else {}),
                   **({"brand": c["brand"]} if c.get("brand") else {})}
                  for c in all_cards],
        "icons": [{"t": round(float(ic["t"]), 3), "until": round(float(ic["until"]), 3),
                   "title": ic.get("title", ""), "icon": ic.get("icon", ""),
                   "brand": ic.get("brand", ""), "date": ic.get("date", ""),
                   "source": ic.get("source", "data"),
                   **({"color": ic["color"]} if ic.get("color") else {})}
                  for ic in plan.get("icons") or ()],
        "fxCues": fx_cues,
        "sfxEvents": list(sfx_events or ()),
        "sfxWaveform": list(sfx_waveform or ()),
        "sfxAudio": sfx_audio,
        "sfxBank": bool(sfx_bank),
    }


def _silent_music_plan(chapters, duration, bpm=128.0):
    """Synthesize a multi-segment beat-grid music plan for silent multi-chapter films."""
    k = max(1, len(chapters))
    period = 60.0 / bpm
    total_d = max(float(duration), k * 8.0)
    seg_len = total_d / k
    segments = []
    all_beats = []
    all_moods = []
    all_tps = []
    for idx, ch in enumerate(chapters):
        t0 = round(idx * seg_len, 6)
        t1 = round(total_d if idx == k - 1 else (idx + 1) * seg_len, 6)
        n_b = max(4, int((t1 - t0) / period))
        seg_beats = []
        for b_idx in range(n_b):
            bt = round(t0 + b_idx * period, 6)
            if bt >= t1 - 1e-4:
                break
            b = {
                "at": bt,
                "strength": 1.0 if b_idx % 4 == 0 else 0.7,
                "role": "downbeat" if b_idx % 4 == 0 else "drum",
                "down": b_idx % 4 == 0,
                "energy": 0.72, "bass": 0.72, "hype": 0.72,
                "mood": "climax", "drop": b_idx == 0,
            }
            seg_beats.append(b)
            all_beats.append(b)
        seg_moods = [{"from": t0, "to": t1, "mood": "climax", "energy": 0.72, "bass": 0.72, "hype": 0.72}]
        seg_tps = [{"at": seg_beats[0]["at"], "beat": 0, "kind": "drop", "intensity": 0.85}] if seg_beats else []
        all_moods.extend(seg_moods)
        all_tps.extend(seg_tps)
        prev_ex = chapters[idx - 1].get("exit", "pivot") if idx > 0 else "cut"
        tr_silent = "cut" if idx == 0 else (prev_ex if prev_ex in ("aftermath", "ignite", "pivot", "rewind") else "pivot")
        segments.append({
            "index": idx,
            "sectionId": ch["id"],
            "track": "none",
            "t0": t0,
            "t1": t1,
            "src_from": 0.0,
            "src_to": round(t1 - t0, 6),
            "bpm": bpm,
            "period": period,
            "key": None,
            "seam": "cut" if idx == 0 else tr_silent,
            "transition": tr_silent,
            "enter": ch.get("enter", "drop"),
            "exit": ch.get("exit", "pivot"),
            "rewindDur": round(float(chapters[idx - 1].get("rewindDur") or 1.10), 4) if tr_silent == "rewind" else 0.0,
            "freezeDur": round(float(chapters[idx - 1].get("freezeDur") or 1.00), 4) if tr_silent == "rewind" else 0.0,
            "beats": seg_beats,
            "moodSections": seg_moods,
            "turningPoints": seg_tps,
            "onsets": [{"at": b["at"], "s": b["strength"], "k": 0.8} for b in seg_beats],
        })
    return {
        "duration": round(total_d, 6),
        "period": period,
        "bpm": bpm,
        "key": None,
        "beats": all_beats,
        "moodSections": all_moods,
        "turningPoints": all_tps,
        "intensity": [],
        "intensityStep": 0.25,
        "segments": segments,
    }


_CHART_ALIASES = {"hype": "glow", "terrain": "terrain3d", "ridge": "ridge3d"}


def normalize_chart_style(chart):
    c = _CHART_ALIASES.get(chart or "glow", chart or "glow")
    require(c in CHART_STYLES, "请选择支持的图表样式。")
    return c


def normalize_theme(theme):
    t = theme or "classic"
    if t in ("western", "green-up"):
        return "us"
    return t if t in ("cn", *CHART_THEMES) else "classic"


def build_hype(data, output_dir, *, extras=None, audio=None, click_audio=None, rhythm=None, clip=None, duration=None,
               view=None, volume=None, track_id=None, track_ids=None, auto_acts=True, click_timbre="none",
               track_assign="mood", sfx_palette="cinema", chapter_plan=None, min_ranking_entries=None):
    """Write film.html, video.json, film-story.json and film-report.json into ``output_dir``.

    For full-length films (``clip is None`` and ``D > 65 s``) with audio and ``auto_acts=True``,
    automatically arranges 2–4 unified continuous chapters with emotion-driven BGM arcs,
    cinema transitions (aftermath / ignite / pivot), narrative devices, and distinct camera modes.
    When ``chapter_plan`` is supplied, honors explicit chapter count (1–6), boundaries,
    per-chapter camera technique, and per-chapter music track.
    """
    view = dict(view or {})
    eff_density = float(view["density"]) if view.get("density") is not None else None
    chart = normalize_chart_style(view.get("chart", "glow"))
    aspect = view.get("aspect", "3:4")
    bar_axis = view.get("bar_axis", "scene")
    require(aspect in FILM_ASPECTS, "请选择支持的影片画幅。")
    require(bar_axis in tuple(BAR_AXES), "请选择支持的柱条基准。")
    explicit_count = None
    if isinstance(chapter_plan, dict):
        if chapter_plan.get("count") is not None:
            explicit_count = int(chapter_plan["count"])
        elif chapter_plan.get("chapters"):
            explicit_count = len(chapter_plan["chapters"])
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    series = series_from_data(data, extras)
    from hype.dynamic_bar import MISSING_DYNAMIC_BAR_ERROR, normalize_dynamic_bar_view
    from hype.ranking import validate_ranking_entries
    dyn_bar_view = normalize_dynamic_bar_view(view)
    if dyn_bar_view["enabled"] and series.dynamic_bar is None:
        raise ValueError(MISSING_DYNAMIC_BAR_ERROR)
    if isinstance(chapter_plan, dict):
        raw_plan_chs = chapter_plan.get("chapters") or ()
        if any(isinstance(c, dict) and c.get("camera") == "ranking" for c in raw_plan_chs):
            validate_ranking_entries(series.ranking, min_entries=min_ranking_entries)
    with TemporaryDirectory() as folder:
        scratch = Path(folder)
        samples = mix_samples = None
        info = None
        D = 0.0
        pcm_cache = {}
        # Fast path for catalogue tracks eligible for auto_acts: read cached analysis first so we
        # never spend ~1.8s decoding & re-analyzing the full primary song only to discard it!
        if audio is not None and auto_acts and clip is None and track_id and len(series) >= 20:
            from hype import stitch as stitch_mod
            try:
                cached_primary = stitch_mod.analyze_track(track_id)
                if float(cached_primary.get("duration") or 0.0) >= 15.0:
                    info = cached_primary
                    D = float(cached_primary["duration"])
            except Exception:
                info = None

        if audio is not None and info is None:
            samples = music_mod.decode(audio, clip)
            pcm_cache[str(Path(audio))] = samples
            info = music_mod.analyse(samples, rhythm)
            D = info["duration"]
        elif audio is None:
            length = float(30 if duration is None else duration)
            require(math.isfinite(length) and 2 <= length <= 3600, "无音乐影片的时长需在 2 秒到 1 小时之间。")
            info = _silent_music(length)
            D = info["duration"]

        feats = feature_mod.analyse(series, duration=D)

        # Auto-arrange 2–6 unified continuous chapters + phrase-driven BGM arcs for full-length films,
        # or honor explicit user chapter_plan (including silent multi-chapter or explicit 1-chapter mode).
        multi_plan = None
        music_plan = None
        compact_single = False
        plan_chs_raw = chapter_plan.get("chapters") if isinstance(chapter_plan, dict) else None
        if plan_chs_raw:
            n_chase_req = max(
                1,
                sum(1 for c in plan_chs_raw if isinstance(c, dict) and c.get("camera") not in ("ranking", "flashback")),
            )
        else:
            n_chase_req = explicit_count or 1
        want_explicit_multi = (
            explicit_count is not None
            and explicit_count >= 2
            and len(series) >= max(20, n_chase_req * 12)
        )
        if auto_acts and audio is None and want_explicit_multi:
            from hype import auto_acts as auto_acts_mod
            c_series, c_feats = auto_acts_mod.prepare_chapter_inputs(series, feats, duration=D)
            auto = auto_acts_mod.build_auto_acts(
                c_series, c_feats, total_duration=D,
                allow_multi_bgm=False, chapter_plan=chapter_plan,
                min_ranking_entries=min_ranking_entries,
            )
            if auto and len(auto["chapters"]) >= 2:
                music_plan = _silent_music_plan(auto["chapters"], D)
                info = music_plan
                D = music_plan["duration"]
                c_feats = feature_mod.analyse(c_series, duration=D)
                feats = c_feats
                multi_plan = timeline_mod.plan_acts(
                    c_series, c_feats, music_plan, auto["chapters"],
                    density=eff_density,
                )
        elif auto_acts and audio is not None and clip is None and (D > 52.0 or (want_explicit_multi and D >= 16.0)) and len(series) >= 20:
            from hype import auto_acts as auto_acts_mod
            from hype import stitch as stitch_mod
            c_series, c_feats = auto_acts_mod.prepare_chapter_inputs(series, feats, duration=D)
            run_auto = (
                False if explicit_count == 1
                else (want_explicit_multi if explicit_count is not None else (D > 65.0 and len(series) >= 60))
            )
            auto = (
                auto_acts_mod.build_auto_acts(
                    c_series, c_feats, total_duration=D,
                    primary_track=track_id, primary_audio=audio, primary_clip=clip,
                    allow_multi_bgm=True, selected_tracks=track_ids,
                    track_assign=track_assign, chapter_plan=chapter_plan,
                    min_ranking_entries=min_ranking_entries,
                )
                if run_auto
                else None
            )
            if auto and len(auto["chapters"]) >= 2:
                sb_sections = []
                for i, ch in enumerate(auto["chapters"]):
                    prev_ch = auto["chapters"][i - 1] if i > 0 else None
                    prev_exit = prev_ch.get("exit", "pivot") if prev_ch else "cut"
                    if i == 0:
                        tr_kind = "cut"
                    else:
                        tr_kind = prev_exit if prev_exit in ("aftermath", "ignite", "pivot", "rewind") else "pivot"
                    t_info = auto["trackInfos"].get((ch.get("music") or {}).get("track")) or {}
                    cur_period = float(t_info.get("period") or 0.5)
                    sb_sections.append({
                        "id": ch["id"],
                        "music": ch["music"],
                        "holdOutro": ch.get("holdOutro", 0.0),
                        "transition": tr_kind,
                        "enter": ch.get("enter", "drop"),
                        "exit": ch.get("exit", "pivot"),
                        "igniteGap": 0.0,
                        "aftermathDur": round(min(4.0, max(2.6, 8.0 * cur_period)), 4) if tr_kind == "aftermath" else 0.0,
                        "rewindDur": round(float(prev_ch.get("rewindDur") or 1.10), 4) if (prev_ch and tr_kind == "rewind") else 0.0,
                        "freezeDur": round(float(prev_ch.get("freezeDur") or 1.00), 4) if (prev_ch and tr_kind == "rewind") else 0.0,
                        "intoRanking": bool(i > 0 and ch.get("camera") == "ranking"),
                    })
                music_plan = stitch_mod.resolve_music_plan(sb_sections, track_cache=auto["trackInfos"])
                eff_click = click_timbre if click_audio is not None else "none"
                stitched, _ = stitch_mod.stitch_audio(music_plan, click_timbre=eff_click, pcm_cache=pcm_cache)
                mix_samples = stitched
                info = music_plan
                D_new = music_plan["duration"]
                if len(series) < 2500 and abs(D_new - D) / max(D, 1.0) > 0.20:
                    c_feats = feature_mod.analyse(c_series, duration=D_new)
                    feats = c_feats
                D = D_new
                multi_plan = timeline_mod.plan_acts(
                    c_series, c_feats, music_plan, auto["chapters"],
                    density=eff_density,
                )
            elif auto is None and len(series) < 280:
                compact = auto_acts_mod.pick_compact_single_arc(
                    series, total_duration=D, primary_track=track_id, primary_audio=audio,
                )
                if compact is not None:
                    sb_one = [{
                        "id": "ch-1",
                        "music": {"track": compact["track"], "from": compact["from"], "to": compact["to"]},
                        "holdOutro": 0.0,
                        "transition": "cut",
                        "enter": "intro",
                        "exit": "end",
                    }]
                    music_plan = stitch_mod.resolve_music_plan(sb_one, track_cache=compact["trackInfos"])
                    eff_click = click_timbre if click_audio is not None else "none"
                    stitched, _ = stitch_mod.stitch_audio(music_plan, click_timbre=eff_click, pcm_cache=pcm_cache)
                    mix_samples = stitched
                    info = music_plan
                    D = music_plan["duration"]
                    feats = feature_mod.analyse(series, duration=D)
                    compact_single = True

        if multi_plan is not None:
            plan = multi_plan
            overlay_series = c_series
        else:
            # Honor explicit 1-chapter musical section [from, to] or track override when provided.
            ch0_spec = (chapter_plan.get("chapters") or [{}])[0] if (explicit_count == 1 and isinstance(chapter_plan, dict)) else {}
            ch0_from = ch0_spec.get("from")
            ch0_to = ch0_spec.get("to")
            ch0_tid = ch0_spec.get("track")
            if explicit_count == 1 and audio is not None and clip is None and not compact_single:
                from rhythm_catalogue import TRACKS, track_path

                from hype.auto_acts import is_resolvable_track
                eff_tid = ch0_tid if is_resolvable_track(ch0_tid, TRACKS) else track_id
                if isinstance(ch0_from, (int, float)) and isinstance(ch0_to, (int, float)) and float(ch0_to) > float(ch0_from) + 3.9:
                    from hype import stitch as stitch_mod
                    s_tid = eff_tid or str(audio)
                    t_info = stitch_mod.analyze_track(s_tid)
                    t_dur = float(t_info.get("duration") or D or 0.0)
                    s0 = max(0.0, min(t_dur - 4.0, float(ch0_from)))
                    s1 = max(s0 + 4.0, min(t_dur, float(ch0_to)))
                    sb_one = [{
                        "id": "ch-1",
                        "music": {"track": s_tid, "from": round(s0, 6), "to": round(s1, 6)},
                        "holdOutro": 0.0,
                        "transition": "cut",
                        "enter": "intro",
                        "exit": "end",
                    }]
                    music_plan = stitch_mod.resolve_music_plan(sb_one, track_cache={s_tid: t_info})
                    eff_click = click_timbre if click_audio is not None else "none"
                    stitched, _ = stitch_mod.stitch_audio(music_plan, click_timbre=eff_click, pcm_cache=pcm_cache)
                    mix_samples = stitched
                    info = music_plan
                    D = music_plan["duration"]
                    feats = feature_mod.analyse(series, duration=D)
                    track_id = eff_tid if eff_tid in TRACKS else track_id
                    compact_single = True
                elif is_resolvable_track(ch0_tid, TRACKS) and ch0_tid != track_id:
                    track_id = ch0_tid if ch0_tid in TRACKS else None
                    audio = track_path(ch0_tid) if ch0_tid in TRACKS else Path(ch0_tid)
                    samples = None
            if audio is not None and not compact_single:
                if samples is None:
                    samples = music_mod.decode(audio, clip)
                    info = music_mod.analyse(samples, rhythm)
                    D = info["duration"]
                if click_audio is not None and Path(click_audio) != Path(audio):
                    import numpy as np
                    mix_samples = music_mod.decode(click_audio, clip)
                    if len(mix_samples) > len(samples):
                        mix_samples = mix_samples[:len(samples)]
                    elif len(mix_samples) < len(samples):
                        pad = np.zeros((len(samples) - len(mix_samples), mix_samples.shape[1]), dtype=mix_samples.dtype)
                        mix_samples = np.concatenate([mix_samples, pad], axis=0)
                else:
                    mix_samples = samples
            plan = timeline_mod.plan(series, feats, info, D, density=eff_density)
            overlay_series = series
            if explicit_count == 1:
                from hype.auto_acts import CHAPTER_CAMERAS
                ch0 = ch0_spec or {}
                ch0_cam = ch0.get("camera")
                if isinstance(ch0_cam, str) and ch0_cam in CHAPTER_CAMERAS:
                    plan["camera"] = ch0_cam
                else:
                    ch0_cam = plan.get("camera") or "follow"
                src_from = round(float(clip["start"]), 3) if clip else 0.0
                if music_plan and music_plan.get("segments"):
                    src_from = round(float(music_plan["segments"][0].get("src_from", 0.0)), 3)
                    src_to = round(float(music_plan["segments"][0].get("src_to", D)), 3)
                else:
                    src_to = round(src_from + float(D), 3)
                t_arr = round(float(plan.get("tEnd") or D), 6)
                is_rk_single = (ch0_cam == "ranking")
                is_fb_single = (ch0_cam == "flashback")
                if is_fb_single and D >= 14.0 and len(series) >= 30:
                    import numpy as np
                    fb_t1 = round(min(12.2, float(D) * 0.36), 6)
                    origin_i = int(min(len(series) - 2, max(3, len(series) // 220)))
                    fb_win = timeline_mod.plan_flashback_window(
                        series, feats, info,
                        t0=0.0, t1=fb_t1, origin_i=origin_i,
                        density=eff_density,
                        act_idx=0, act_id="ch-1", title="序幕",
                    )
                    body_outro = float(np.clip(0.1 * (D - fb_t1), 2.4, 4.2))
                    body = timeline_mod.plan_window(
                        series, feats, info,
                        t0=fb_t1, t1=D, i0=origin_i, i1=len(series) - 1,
                        density=eff_density,
                        intro=False, outro=body_outro,
                    )
                    # Prepend flat anchor knot at (0.0, origin_i) so clock stays valid across [0, D].
                    body["clock"]["t"] = [0.0] + list(body["clock"]["t"])
                    body["clock"]["i"] = [float(origin_i)] + list(body["clock"]["i"])
                    body["clock"]["m"] = [0.0] + list(body["clock"]["m"])
                    body["duration"] = D
                    body["camera"] = "follow"
                    body["flashbackWindows"] = [fb_win]
                    body["musicSeams"] = [{
                        "t": fb_t1,
                        "arriveT": fb_win.get("tFreeze", fb_win["tRewind"]),
                        "freezeAt": fb_win.get("tFreeze", fb_win["tRewind"]),
                        "freezeDur": fb_win.get("freezeDur", 0.92),
                        "holdDuration": 0.6,
                        "kind": "rewind",
                        "rewindAt": fb_win["tRewind"],
                        "rewindDur": fb_win["rewindDur"],
                        "isBreakout": False,
                        "act": 0,
                        "actTitle": series.title,
                        "seam": "rewind",
                        "fromTrack": track_id or "",
                        "toTrack": track_id or "",
                        "fromKey": info.get("key"),
                        "toKey": info.get("key"),
                        "period": info.get("period", 0.5),
                    }]
                    plan = body
                    t_arr = round(float(plan.get("tEnd") or D), 6)
                ch0_title = (
                    auto_acts_mod._ranking_chapter_title(series) if is_rk_single
                    else ("序幕" if is_fb_single else (series.title or "全片单章"))
                )
                if is_rk_single:
                    plan["hits"] = []
                    plan["combos"] = []
                    plan["cards"] = []
                    plan["cues"] = []
                    plan["cameraCues"] = []
                    plan["rankingWindows"] = [{
                        "index": 0,
                        "id": "ch-1",
                        "t0": 0.0,
                        "t1": round(float(D), 6),
                        "title": ch0_title,
                    }]
                plan["chapters"] = [{
                    "index": 0,
                    "id": "ch-1",
                    "title": ch0_title,
                    "shortTitle": "榜单" if is_rk_single else ("序幕" if is_fb_single else ch0_title[:8]),
                    "role": "ranking" if is_rk_single else ("flashback" if is_fb_single else "triumph"),
                    "enter": "drop" if is_fb_single else "intro",
                    "exit": "end",
                    "t0": 0.0,
                    "t1": round(float(D), 6),
                    "tArrive": round(float(D), 6) if is_rk_single else t_arr,
                    "holdIn": 0.0,
                    "holdOutro": 0.0 if is_rk_single else round(max(0.0, float(D) - t_arr), 4),
                    "bannerAt": 0.0,
                    "i0": 0,
                    "i1": max(0, len(series) - 1),
                    "fromDate": series.dates[0],
                    "toDate": series.dates[-1],
                    "camera": ch0_cam,
                    "energy": 4 if is_rk_single else 5,
                    "grade": "neutral",
                    "track": track_id or ("upload" if audio is not None else "none"),
                    "srcFrom": src_from,
                    "srcTo": src_to,
                    "seam": "cut",
                }]

        # Composable overlay track layer (decoupled from the narrative+beat spine):
        # enriches regular cards with icon metadata and places Hero Icon Spotlights across the full film.
        from hype import overlays as overlays_mod
        overlays_mod.enrich_cards_with_icons(plan.get("cards"), overlay_series)
        fb_wins = plan.get("flashbackWindows") or ()
        fb_icons_all = []
        for fb in fb_wins:
            overlays_mod.enrich_cards_with_icons(fb.get("cards"), overlay_series)
            fb_end = float(fb.get("tFreeze") or fb.get("tRewind") or fb.get("t1") or 0.0)
            fb_ics = overlays_mod.compose_icon_track(
                overlay_series,
                clock=fb.get("clock"),
                t0=float(fb.get("t0", 0.0)),
                t1=fb_end,
                t_end=fb_end,
                i0=int(fb.get("hookI0", 0)),
                i1=int(fb.get("hookI1", len(overlay_series) - 1)),
                cards=fb.get("cards"),
                beats=info.get("beats"),
            )
            fb["icons"] = fb_ics
            fb_icons_all.extend(fb_ics)
        raw_icons = overlays_mod.compose_icon_track(
            overlay_series,
            clock=plan.get("clock"),
            t0=0.0,
            t1=float(plan.get("duration") or D),
            t_end=float(plan.get("tEnd") or D),
            cards=plan.get("cards"),
            episodes=plan.get("episodes"),
            cues=plan.get("cues"),
            camera_cues=plan.get("cameraCues"),
            goals=plan.get("goals"),
            music_seams=plan.get("musicSeams"),
            beats=info.get("beats"),
            chapters=plan.get("chapters") or plan.get("acts"),
        )
        rk_wins = plan.get("rankingWindows") or ()
        if rk_wins or fb_wins:
            filtered_icons = [
                ic for ic in raw_icons
                if not any(float(rw["t0"]) - 0.15 <= float(ic.get("t", -1)) <= float(rw["t1"]) + 0.15 for rw in rk_wins)
                and not any(float(fb["t0"]) - 0.10 <= float(ic.get("t", -1)) <= float(fb["t1"]) + 0.15 for fb in fb_wins)
            ]
            plan["icons"] = sorted(fb_icons_all + filtered_icons, key=lambda ic: float(ic.get("t", 0.0)))
        else:
            plan["icons"] = raw_icons
        mixed = scratch / "film-audio.m4a"
        html_audio_path = scratch / "film-html-audio.m4a"
        master_alac_path = output_dir / "film-master.m4a"
        sfx_stem_path = output_dir / "film-sfx.m4a"
        sfx_events = []
        sfx_waveform = []
        if mix_samples is None:
            import numpy as np
            mix_samples = np.zeros((int(D * sfx_mod.RATE), 2), dtype="float32")
        mix_report = sfx_mod.master(
            mix_samples, plan, info, mixed, scratch, volume=volume, sfx_palette=sfx_palette,
            sfx_events=sfx_events, sfx_stem=sfx_stem_path, sfx_peaks_out=sfx_waveform,
            sfx_bank_dir=output_dir,
            master_alac_out=master_alac_path, html_aac_out=html_audio_path,
        )
        soundtrack = {
            "mime": "audio/mp4",
            "data": b64encode(mixed.read_bytes()).decode("ascii"),
            "premastered": True,
            "bitrate": "320k",
            "_html_bytes": html_audio_path.read_bytes(),
        }

    theme = normalize_theme(view.get("theme", "classic"))
    show_chapter_bar = bool(view.get("chapter_bar", view.get("showChapterBar", True)))

    meta_payload = {
        "title": series.title, "subtitle": series.subtitle, "unit": series.unit, "decimals": series.decimals,
        "granularity": series.granularity, "source": series.source,
    }
    if series.outro_note:
        meta_payload["outroNote"] = series.outro_note
    payload = {
        "format": "rhythm-chart-hype", "version": 1,
        "meta": meta_payload,
        "view": {
            "aspect": aspect,
            "theme": theme,
            "chart": chart,
            "dynamicBar": dyn_bar_view,
            "showChapterBar": show_chapter_bar,
        },
        "series": _round_series(series),
        "ath": feats["ath"], "pivots": feats["pivots"], "eras": plan.get("eras") or series.eras,
        "peers": series.peers, "leaders": series.leaders,
        "ranking": series.ranking,
        "dynamicBar": series.dynamic_bar if dyn_bar_view["enabled"] else None,
        "icons": overlay_series.icons,
        "beats": [[round(b["at"], 4), 1 if b.get("down") else 0, b.get("energy", .5)] for b in info["beats"]],
        "intensity": info["intensity"], "intensityStep": info["intensityStep"],
        "plan": plan,
        "soundtrack": soundtrack,
    }
    if chart in BAR_AXIS_CHARTS:
        payload["view"]["barAxis"] = bar_axis
    has_metronome = bool(
        (click_timbre and click_timbre != "none")
        or (click_audio is not None and audio is not None and Path(click_audio) != Path(audio))
    )
    if has_metronome:
        payload["view"]["metronome"] = True
    write_player(payload, output_dir / "film.html")
    soundtrack.pop("_html_bytes", None)
    all_report_hits = sorted(
        list(plan["hits"]) + [h for fb in (plan.get("flashbackWindows") or ()) for h in (fb.get("hits") or ())],
        key=lambda h: float(h["t"]),
    )
    all_report_cards = len(plan["cards"]) + sum(len(fb.get("cards") or ()) for fb in (plan.get("flashbackWindows") or ()))
    all_report_combos = len(plan["combos"]) + sum(len(fb.get("combos") or ()) for fb in (plan.get("flashbackWindows") or ()))
    report = {
        "style": "hype", "length": round(D, 3), "silent": audio is None,
        "trackAssign": track_assign, "sfxPalette": sfx_palette,
        "from": series.dates[0], "to": series.dates[-1],
        "sessions": len(series), "periodMode": series.granularity != "day",
        "stats": plan["stats"], "mix": mix_report,
        "hits": [{"at": h["t"], "date": series.dates[h["i"]], "kind": h["kind"], "dir": h["dir"],
                  "tier": h["tier"], "mood": h.get("mood") or "", "label": h["label"], "sub": h.get("sub") or ""}
                 for h in all_report_hits],
        "cards": all_report_cards, "combos": all_report_combos,
        "chapters": plan.get("chapters") or plan.get("acts") or [],
        "acts": plan.get("chapters") or plan.get("acts") or [],
        "episodes": plan.get("episodes") or [],
        "seams": plan.get("musicSeams") or [],
        "cameraCues": plan.get("cameraCues") or [],
        "goals": plan.get("goals") or [],
        "moodSections": info.get("moodSections", []),
        "turningPoints": info.get("turningPoints", []),
        "key": info.get("key"),
        "timeline": _build_timeline_report(
            D, info, plan, audio=audio, mix_samples=mix_samples,
            music_plan=music_plan, track_id=track_id, clip=clip,
            sfx_events=sfx_events, sfx_waveform=sfx_waveform,
            sfx_audio="film-sfx.m4a" if sfx_stem_path.is_file() else None,
            sfx_bank=(output_dir / "film-sfx-bank.json").is_file(),
        ),
    }
    (output_dir / "video.json").write_text(script_json(payload) + "\n", encoding="utf-8")
    (output_dir / "film-story.json").write_text(json.dumps({"style": "hype", "viewOptions": payload["view"]}), encoding="utf-8")
    (output_dir / "film-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if rhythm is not None:
        (output_dir / "film-rhythm.json").write_text(json.dumps(rhythm, ensure_ascii=False, indent=1), encoding="utf-8")
    return report

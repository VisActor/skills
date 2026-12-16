"""Command-line entry for hype films (wired into ``rhythm.py hype``)."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from story import BAR_AXES, CHART_STYLES, CHART_THEMES, read_json, require


def market_extras(market):
    from rhythm_catalogue import market_evidence

    return market_evidence(market)


def song_rhythm(source, beatmap, clip, scratch, *, timbre="classic"):
    """Return ``(clicked_audio, rhythm)`` for ``source`` trimmed to ``clip``."""
    from rhythm_audio import media_duration
    from rhythm_beats import soundtrack_rhythm
    from rhythm_clicks import DEFAULT_CLICK_TIMBRE
    from rhythm_metronome import prepare_song
    try:
        effective = DEFAULT_CLICK_TIMBRE if timbre == "none" else timbre
        clicked, beatmap = prepare_song(source, beatmap, scratch, timbre=effective)
        return (None if timbre == "none" else clicked), soundtrack_rhythm(beatmap, media_duration(source), clip)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print(f"节拍器不可用，改用内置节拍检测：{exc}", file=sys.stderr)
        return None, None


def run(args):
    from market import load_evidenced_prices, load_prices
    from rhythm_catalogue import MARKETS, TRACKS, load_market_inputs, track_beats, track_path

    from hype.build import build_hype

    extras = {}
    if args.market:
        require(args.market in MARKETS, f"未知行情 {args.market}")
        data, extras = load_market_inputs(args.market, args.title)
    else:
        require(args.csv is not None, "请指定 --market 或 --csv")
        if args.evidence:
            extras = read_json(args.evidence)
            data = load_evidenced_prices(args.csv, extras, args.title)
        else:
            data = load_prices(args.csv, args.title or args.csv.stem, args.csv.name, None, "点", 7)
    if args.title:
        extras["title"] = args.title
    clip = {"start": args.clip_start, "duration": args.duration} if args.duration and args.music else None
    view = {"aspect": args.aspect, "theme": args.theme,
            "chart": args.chart, "bar_axis": args.bar_axis,
            "dynamic_bar": not getattr(args, "no_dynamic_bar", False),
            "dynamic_bar_top": getattr(args, "dynamic_bar_top", 5),
            "chapter_bar": not getattr(args, "no_chapter_bar", False)}
    if args.density is not None:
        view["density"] = args.density
    out = Path(args.output)
    with TemporaryDirectory() as folder:
        audio = click_audio = rhythm = None
        track_id = None
        track_ids = None
        if args.music:
            from hype.auto_acts import is_resolvable_track
            parts = [p.strip() for p in str(args.music).split(",") if p.strip()]
            if len(parts) >= 2:
                missing = [p for p in parts if not is_resolvable_track(p, TRACKS)]
                require(not missing, f"找不到音乐：{', '.join(missing)}")
                track_ids = parts
                first = parts[0]
                if first in TRACKS:
                    track_id = first
                    audio = track_path(first)
                    beatmap = track_beats(first)
                else:
                    track_id = None
                    audio = Path(first)
                    beatmap = None
            elif args.music in TRACKS:
                track_id = args.music
                audio = track_path(args.music)
                beatmap = track_beats(args.music)
            else:
                audio = Path(args.music)
                beatmap = None
            require(audio.is_file(), f"找不到音乐 {args.music}")
            click_audio, rhythm = song_rhythm(audio, beatmap, clip, Path(folder), timbre=args.click_timbre)
        from hype.ranking import MIN_RANKING_ENTRIES
        report = build_hype(data, out, extras=extras, audio=audio, click_audio=click_audio, rhythm=rhythm, clip=clip,
                            duration=args.duration or 30, view=view,
                            track_id=track_id,
                            track_ids=track_ids,
                            auto_acts=not args.single_track,
                            click_timbre=args.click_timbre,
                            track_assign=args.track_assign,
                            min_ranking_entries=(MIN_RANKING_ENTRIES if args.csv is not None else None))
    print(f"{out / 'film.html'} · {report['length']:.1f}s · {len(report['hits'])} hits · {report['stats']}")
    if args.mp4:
        from rhythm_env import find_node
        from rhythm_video import resolve_chrome_binary, video_size

        width, height = video_size(view["aspect"], args.resolution)
        command = [find_node(), str(Path(__file__).resolve().parents[1] / "export.mjs"), str(out / "film.html"), str(args.mp4),
                   "--width", str(width), "--height", str(height), "--fps", str(args.fps), "--video-json", str(out / "video.json")]
        chrome = resolve_chrome_binary()
        if chrome:
            command += ["--browser", chrome]
        if args.to:
            command += ["--to", str(args.to)]
        subprocess.run(command, check=True)
        print(args.mp4)


def run_moods(args):
    """Print the song's mood sections and turning points from the unified music analyzer."""
    import json

    from rhythm_catalogue import TRACKS, track_beats, track_path
    from rhythm_music import MOOD_LABELS, TURNING_POINT_META, analyze_file, has_structural_analysis

    if args.music in TRACKS:
        audio, beatmap = track_path(args.music), track_beats(args.music)
    else:
        audio, beatmap = Path(args.music), None
    require(audio.is_file(), f"找不到音乐 {args.music}")
    clip = {"start": args.clip_start, "duration": args.duration} if args.duration else None
    with TemporaryDirectory() as folder:
        _, rhythm = song_rhythm(audio, beatmap, clip, Path(folder), timbre="none")
    if has_structural_analysis(rhythm):
        info = rhythm
    else:
        info = analyze_file(audio, clip=clip, rhythm=rhythm)
    tempos = [s["bpm"] for s in info.get("tempoSections", [])]
    period = info.get("period") or (60.0 / info["bpm"] if info.get("bpm") else 0.5)
    bpm = info.get("bpm")
    if bpm is None and not tempos and period > 0:
        bpm = round(60.0 / period, 2)
    from hype.stitch import extract_landmarks
    result = {
        "duration": round(float(info["duration"]), 3),
        "bpm": bpm,
        "tempoSections": info.get("tempoSections", []),
        "key": info.get("key"),
        "tailFade": info.get("tailFade"),
        "moodSections": info.get("moodSections", []),
        "turningPoints": info.get("turningPoints", []),
    }
    result["landmarks"] = extract_landmarks(result)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    key = result["key"] or {}
    bpm_label = (f"{bpm:.1f} BPM" if bpm else
                 f"{min(tempos):.1f}–{max(tempos):.1f} BPM" if tempos else "—")
    print(f"{audio.name} · {result['duration']:.1f}s · {bpm_label} · {key.get('name', '?')}")
    for s in result["moodSections"]:
        h = s.get("hype", s.get("energy", 0.5))
        print(f"  {s['from']:7.2f}–{s['to']:7.2f}s  {MOOD_LABELS.get(s['mood'], s['mood']):<3}  hype {h:.2f}  {'█' * int(round(h * 24))}")
    for turn in result["turningPoints"]:
        kind = turn["kind"]
        label = turn.get("label") or TURNING_POINT_META.get(kind, ("", kind))[1]
        detail = f" · {turn['detail']}" if turn.get("detail") else ""
        print(f"  ▸ {turn['at']:7.2f}s  {label:<6} [{kind}]  强度 {turn['intensity']:.2f}{detail}")


def add_moods_parser(commands):
    moods = commands.add_parser("moods", help="识别歌曲的情绪区间与转折点（燃点、抬升、回落）")
    moods.add_argument("music", help="曲库 ID 或音频文件路径")
    moods.add_argument("--clip-start", type=float, default=0)
    moods.add_argument("--duration", type=float)
    moods.add_argument("--json", action="store_true", help="输出 JSON")
    return moods


def add_parser(commands):
    hype = commands.add_parser("hype", help="高燃模式：按数据特征自动运镜、自动音效生成影片")
    hype.add_argument("output", type=Path, help="输出目录，写入 film.html、video.json 等")
    hype.add_argument("--market", help="内置行情 ID，例如 ndx、gold-daily")
    hype.add_argument("--csv", type=Path)
    hype.add_argument("--evidence", type=Path)
    hype.add_argument("--title")
    hype.add_argument("--music", help="曲库 ID 或音频文件路径；省略时只有音效")
    hype.add_argument("--clip-start", type=float, default=0)
    hype.add_argument("--duration", type=float)
    from story import FILM_ASPECTS
    hype.add_argument("--aspect", default="3:4", choices=list(FILM_ASPECTS))
    hype.add_argument("--theme", default="classic", choices=[*CHART_THEMES, "cn"])
    hype.add_argument("--chart", default="glow", choices=CHART_STYLES, help="图表样式")
    hype.add_argument("--bar-axis", default="scene", choices=BAR_AXES, help="柱状和条形图的显示基准")
    hype.add_argument("--density", type=float, default=None, help="可选覆盖连击密度（默认由算法自动计算）")
    hype.add_argument("--no-dynamic-bar", action="store_true", help="关闭画面动态条形榜挂件")
    hype.add_argument("--dynamic-bar-top", type=int, default=5, help="动态条形榜展示条数（1–10，默认 5）")
    hype.add_argument("--no-chapter-bar", action="store_true", help="关闭画面顶部章节进度条")
    from rhythm_clicks import CLICK_TIMBRES
    hype.add_argument("--click-timbre", default="none", choices=[*CLICK_TIMBRES, "none"],
                      help="音乐节拍器打拍音色（默认 none 仅原曲与电影音效，可选 classic 等音色开启）")
    hype.add_argument("--single-track", action="store_true", help="关闭长片自动 2–4 幕分段与切段衔接，保持单段连续播放")
    hype.add_argument("--track-assign", default="mood", choices=["mood", "order"],
                      help="多曲分配方式：mood（按章节情绪自动分配）/ order（按选择顺序）")
    hype.add_argument("--mp4", type=Path, help="同时导出 MP4")
    hype.add_argument("--resolution", type=int, default=2160, choices=[480, 720, 1080, 1440, 2160])
    hype.add_argument("--fps", type=int, default=60)
    hype.add_argument("--to", type=float, help="只导出前若干秒（调试用）")
    return hype


def run_features(args):
    """Export factual market events, eras, levels, and top candidate shocks."""
    import json

    from market import load_evidenced_prices, load_prices
    from rhythm_catalogue import MARKETS, load_market_inputs

    from hype import features as feature_mod
    from hype.dataset import series_from_data

    extras = {}
    if args.market:
        require(args.market in MARKETS, f"未知行情 {args.market}")
        data, extras = load_market_inputs(args.market)
    else:
        require(args.csv is not None, "请指定 --market 或 --csv")
        if args.evidence:
            extras = read_json(args.evidence)
            data = load_evidenced_prices(args.csv, extras)
        else:
            data = load_prices(args.csv, args.csv.stem, args.csv.name, None, "点", 7)
    series = series_from_data(data, extras)
    feats = feature_mod.analyse(series, duration=float(args.duration))
    if getattr(args, "story_brief", False):
        brief = feature_mod.story_brief(series, feats, limit=int(args.limit))
        if args.json:
            print(json.dumps(brief, ensure_ascii=False, indent=1))
            return
        sp = brief["hooks"]["span"]
        print(f"{brief['title']} · {sp['from']} — {sp['to']} ({sp['duration']} · {sp['sessions']} 条观测)")
        md = brief["hooks"]["maxDrawdown"]
        if md:
            rec = f" → {md['reclaimDate']} 解套（耗时 {md['waitDuration']}）" if md["reclaimed"] else f"（距顶已过 {md['waitDuration']} 尚未解套）"
            print(f"  最大回撤: {md['peakDate']} ({md['peakClose']}) → {md['troughDate']} ({md['troughClose']}) {md['dropPct']}%{rec}")
        wb, bb = brief["hooks"]["worstBar"], brief["hooks"]["bestBar"]
        if wb and bb:
            u = brief["unit"] if brief["unit"] in feature_mod.ADDITIVE_UNITS else "%"
            print(f"  单期极值: 最大跌幅 {wb['date']} ({wb['delta']:+}{u}) · 最大涨幅 {bb['date']} ({bb['delta']:+}{u}{' [熊市反弹]' if bb.get('bearRally') else ''})")
        print(f"\n硬核结构拐点（共 {len(brief['structuralPivots'])} 个，优先核查一手催化剂）：")
        for p in brief["structuralPivots"][:25]:
            pct_s = f" {p['dayPct']:+.1f}%" if p["dayPct"] is not None else ""
            print(f"  {p['date']}  T{p['tier']}  {p['kind']:<10}  {p['close']}{pct_s}  {p['label']} {p['sub']}")
        if brief["bearRallies"]:
            print(f"\n熊市反弹/疑似死猫跳（{len(brief['bearRallies'])} 个，无明确催化剂建议留白打拍勿贴水文）：")
            for b in brief["bearRallies"][:8]:
                pct_s = f" {b['dayPct']:+.1f}%" if b["dayPct"] is not None else ""
                print(f"  {b['date']}  {b['close']}{pct_s}  (距前高 {b['drawdownFromPeakPct']}%)  {b['label']}")
        cov = brief["coverage"]
        print(f"\n事件覆盖: 共 {cov['eventCount']} 条，近 3 年 {cov['recent3yCount']} 条 ({cov['recent3yRatio']*100:.0f}%)，空白期 {len(cov['gaps'])} 段")
        return
    top_cands = sorted(feats["candidates"], key=lambda c: -c["score"])[: int(args.limit)]
    result = {
        "title": series.title, "subtitle": series.subtitle, "unit": series.unit,
        "from": series.dates[0], "to": series.dates[-1], "sessions": len(series),
        "eras": [{"from": series.dates[e["i0"]], "to": series.dates[e["i1"]], "label": e["label"]} for e in series.eras],
        "events": [{"id": e["id"], "date": e["date"], "tier": e["tier"], "title": e["title"], "summary": e["summary"]}
                   for e in series.events],
        "candidates": [
            {"date": series.dates[c["i"]], "close": round(series.close[c["i"]], series.decimals),
             "kind": c["kind"], "dir": c["dir"], "tier": c["tier"], "score": round(c["score"], 2),
             "label": c["label"], "sub": c.get("sub") or ""}
            for c in top_cands
        ],
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    print(f"{result['title']} · {result['from']} — {result['to']} · {result['sessions']} 条观测 · {len(result['events'])} 条事件")
    for c in result["candidates"][:20]:
        print(f"  {c['date']}  T{c['tier']}  {c['kind']:<16}  {c['label']}  {c['sub']}")


def run_sounds(args):
    """Search or rebuild the key/BPM-indexed sound library under ``assets/sounds/``."""
    import json
    from dataclasses import asdict

    from hype import soundlib

    if args.rebuild:
        entries = soundlib.build_index(write=True)
        print(f"已重建音效索引：{len(entries)} 条 → {soundlib.INDEX_PATH}")
        if not (args.role or args.key or args.mode or args.family or args.bpm):
            return
    matches = soundlib.search(role=args.role, key=args.key, mode=args.mode, family=args.family, bpm=args.bpm)
    if args.json:
        print(json.dumps([asdict(e) for e in matches[: args.limit]], ensure_ascii=False, indent=1))
        return
    print(f"匹配 {len(matches)} 条音效（显示前 {min(len(matches), args.limit)} 条）：")
    for e in matches[: args.limit]:
        bpm_s = f"{e.bpm:.0f}bpm" if e.bpm else "—"
        print(f"  sounds:{e.id:<38}  {e.mode:<5}  key={str(e.key or '—'):<3}  {bpm_s:<6}  {e.seconds:5.1f}s")


def add_utility_parsers(commands):
    feat = commands.add_parser("features", help="导出行情事实事件、时代与候选异动")
    feat.add_argument("--market", help="内置行情 ID，例如 ndx")
    feat.add_argument("--csv", type=Path)
    feat.add_argument("--evidence", type=Path)
    feat.add_argument("--duration", type=float, default=180.0)
    feat.add_argument("--limit", type=int, default=60)
    feat.add_argument("--story-brief", action="store_true", help="输出面向叙事采集的剧作特征简报（算术钩子、硬核拐点、死猫跳标记与空白期）")
    feat.add_argument("--json", action="store_true")

    snd = commands.add_parser("sounds", help="检索或重建按调性/BPM 索引的本地音效库")
    snd.add_argument("--role", choices=["transition", "bed", "sting", "loop", "drum"])
    snd.add_argument("--key")
    snd.add_argument("--mode", choices=["major", "minor", "both"])
    snd.add_argument("--family")
    snd.add_argument("--bpm", type=float)
    snd.add_argument("--limit", type=int, default=30)
    snd.add_argument("--rebuild", action="store_true")
    snd.add_argument("--json", action="store_true")
    return feat, snd

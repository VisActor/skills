#!/usr/bin/env python3
# ruff: noqa: E402
"""Prepare real BGM and narration files, then retime picture holds to real speech."""

import argparse
import asyncio
import copy
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
from audio_contract import check_tracks

ROOT = Path(__file__).resolve().parents[1]


def builtin_music():
    from music_library import bundled_file, require_eligible

    catalog = json.loads((ROOT / "assets/music/catalog.json").read_text())
    track = catalog["tracks"][0]
    require_eligible(track)
    return bundled_file(ROOT, track), track["credit"]


def duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True,
        text=True,
        capture_output=True,
        timeout=30,
    )
    return float(json.loads(result.stdout)["format"]["duration"])


async def synthesize(lines, dest, voice, rate, timeout):
    try:
        import edge_tts
    except ImportError as exc:
        raise ValueError(
            "edge-tts is not installed in this Python; pip install -r requirements-audio.txt, or provide --voice-file"
        ) from exc
    semaphore = asyncio.Semaphore(2)

    async def one(i, text):
        path = dest / f"speech-{i:03d}.mp3"
        async with semaphore:
            await asyncio.wait_for(
                edge_tts.Communicate(text, voice, rate=rate).save(str(path)), timeout=timeout
            )
        if not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"TTS returned no audio for line {i}")
        print(json.dumps({"speech_line": i, "status": "generated"}), flush=True)
        return path

    return await asyncio.gather(*(one(i, text) for i, text in enumerate(lines)))


def saved_lines(manifest, ordered, dest):
    """Import final per-line recordings without guessing their spoken content."""
    manifest = Path(manifest).resolve()
    data = json.loads(manifest.read_text(encoding="utf-8"))
    rows = data.get("lines", [])
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows) or set(by_id) != {c["id"] for c in ordered}:
        raise ValueError("voice-lines must map every caption id exactly once")
    paths = []
    for i, caption in enumerate(ordered):
        row = by_id[caption["id"]]
        if row["text"].replace("\n", "").strip() != caption["text"].replace("\n", "").strip():
            raise ValueError(f"voice-lines text differs from final caption: {caption['id']}")
        source = (manifest.parent / row["path"]).resolve()
        target = dest / f"speech-{i:03d}{source.suffix.lower()}"
        shutil.copyfile(source, target)
        if row.get("raw"):
            raw_source = (manifest.parent / row["raw"]).resolve()
            shutil.copyfile(raw_source, dest / f"speech-{i:03d}-raw.wav")
        paths.append(target)
    if data.get("generation"):
        (dest / "voice-generation.json").write_text(
            json.dumps(data["generation"], ensure_ascii=False, indent=2)
        )
    return paths


def duck_music(music, voice_tracks, assets, stage, total):
    """Bake only the ducked music bus; speech and SFX remain editable tracks."""
    command = ["ffmpeg", "-v", "error", "-i", str(music)]
    filters, labels = [], []
    for i, track in enumerate(voice_tracks, 1):
        command += [
            "-ss",
            str(track.get("source_start", 0)),
            "-t",
            str(track["end"] - track["start"]),
            "-i",
            str(stage / assets[track["asset"]]["path"]),
        ]
        labels.append(f"[v{i}]")
        filters.append(
            f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"volume={track.get('gain', 1)},adelay={round(track['start'] * 1000)}:all=1[v{i}]"
        )
    filters += [
        "".join(labels) + f"amix=inputs={len(labels)}:normalize=0,apad,atrim=duration={total},"
        "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[key]",
        "[0:a]loudnorm=I=-26:TP=-3:LRA=8,aresample=48000,"
        "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo[m]",
        "[m][key]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=300[duck]",
    ]
    target = music.with_name("prepared-bgm-ducked.wav")
    subprocess.run(
        command
        + [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[duck]",
            "-t",
            str(total),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s24le",
            str(target),
        ],
        check=True,
        timeout=120,
    )
    return target


def prepare(args, stage):
    source = args.recipe.resolve()
    recipe = json.loads(source.read_text(encoding="utf-8"))
    old_duration = float(recipe["scenes"][-1]["end"])
    assets = recipe.setdefault("assets", {})
    previous_assets = copy.deepcopy(assets)
    previous_audio = copy.deepcopy(recipe.get("audio", []))
    voice_lines = getattr(args, "voice_lines", None)
    resolved_tts = args.tts
    api_url = getattr(args, "voice_api_url", None)
    if resolved_tts == "auto" and not voice_lines and not args.voice_file and not args.music_only:
        from synthesize_voice import resolve_tts_backend

        resolved_tts = resolve_tts_backend(
            "auto", api_url=api_url, voice_gender=getattr(args, "voice_gender", "female")
        )
    elif resolved_tts == "auto":
        resolved_tts = "none"
    replacing_voice = resolved_tts != "none" or args.voice_file or voice_lines
    old_voice_ids = {a["asset"] for a in previous_audio if a.get("role") == "narration"}
    (stage / "media").mkdir()
    # Keep visual inputs and source metadata portable without touching the old project.
    for i, (aid, row) in enumerate(list(assets.items())):
        if replacing_voice and (
            aid in old_voice_ids or row.get("role") in ("narration", "voice-take")
        ):
            del assets[aid]
            continue
        path = (source.parent / row["path"]).resolve()
        if not path.is_file():
            replaced = row.get("kind") == "audio" and (
                (row.get("role") == "music" and args.bgm is not None)
                or (row.get("role") == "narration" and replacing_voice)
            )
            if replaced:
                del assets[aid]
                continue
            raise ValueError(f"missing source asset: {aid}: {path}")
        target = stage / "media" / f"source-{i}{path.suffix.lower()}"
        shutil.copyfile(path, target)
        row["path"] = target.relative_to(stage).as_posix()
    captions = recipe.get("captions", [])
    changes = []
    voice_tracks = []
    if resolved_tts != "none" or voice_lines:
        if not captions:
            raise ValueError("TTS needs the finalized captions/line text; no text was supplied")
        ordered = sorted(captions, key=lambda c: c["start"])
        for i, c in enumerate(ordered):
            if (
                not isinstance(c.get("text"), str)
                or not c["text"].strip()
                or not 0 <= c["start"] < c["end"] <= old_duration
            ):
                raise ValueError(
                    "each speech line needs nonempty text and a valid original interval"
                )
            if i and c["start"] < ordered[i - 1]["end"]:
                raise ValueError("automatic retiming needs nonoverlapping speech lines")
        if voice_lines:
            paths = saved_lines(voice_lines, ordered, stage / "media")
        elif resolved_tts == "qwen-mlx":
            from synthesize_voice import DEFAULT_PROFILE, generate_lines

            paths = generate_lines(
                [c["text"] for c in ordered],
                stage / "media",
                getattr(args, "profile", None) or DEFAULT_PROFILE,
                getattr(args, "model", None),
                getattr(args, "speed", 1.0),
            )
        elif resolved_tts == "remote":
            from synthesize_voice import generate_remote_lines

            paths = generate_remote_lines(
                [c["text"] for c in ordered],
                stage / "media",
                api_url=api_url,
                speed=getattr(args, "speed", 1.0),
                allow_edge_fallback=(args.tts == "auto"),
            )
        else:
            from synthesize_voice import generate_edge_lines, resolve_edge_voice_params

            v_gender = getattr(args, "voice_gender", "female")
            _, resolved_edge_voice, resolved_edge_rate, resolved_edge_pitch = (
                resolve_edge_voice_params(
                    voice_gender=v_gender,
                    voice=getattr(args, "voice", None),
                    rate=getattr(args, "rate", None),
                    pitch=getattr(args, "pitch", None),
                )
            )
            paths = generate_edge_lines(
                [c["text"] for c in ordered],
                stage / "media",
                resolved_edge_voice,
                resolved_edge_rate,
                resolved_edge_pitch,
                getattr(args, "timeout", 45),
                voice_gender=v_gender,
            )
        measured = [duration(path) for path in paths]
        if resolved_tts == "qwen-mlx" or voice_lines:
            for i in range(len(paths)):
                raw = stage / "media" / f"speech-{i:03d}-raw.wav"
                if not raw.is_file():
                    continue
                assets[f"prepared-raw-{i}"] = {
                    "kind": "audio",
                    "role": "voice-take",
                    "path": raw.relative_to(stage).as_posix(),
                    "source": "raw TTS take before pitch/tempo processing; not a playback track",
                }
        for c, length in zip(ordered, measured):
            changes.append(
                (
                    float(c["start"]),
                    float(c["end"]),
                    max(0, length + 0.26 - (c["end"] - c["start"])),
                )
            )

        def mapped(t):
            shift = 0
            for a, b, delta in changes:
                if t >= b:
                    shift += delta
                elif t > a:
                    return t + shift + delta * (t - a) / (b - a)
                else:
                    break
            return t + shift

        original_scenes = copy.deepcopy(recipe["scenes"])
        for old, new in zip(original_scenes, recipe["scenes"]):
            new["start"], new["end"] = mapped(old["start"]), mapped(old["end"])
            for element in new.get("elements", []):
                a = old["start"] + element.get("start", 0)
                b = old["start"] + element.get("end", old["end"] - old["start"])
                element["start"], element["end"] = (
                    mapped(a) - new["start"],
                    mapped(b) - new["start"],
                )
        for c in captions:
            c["start"], c["end"] = mapped(c["start"]), mapped(c["end"])
        # ordered and captions reference the same dictionaries, now carrying real hold times.
        for i, (c, path, length) in enumerate(zip(ordered, paths, measured)):
            aid = f"prepared-speech-{i}"
            if aid in assets:
                raise ValueError(f"reserved prepared audio asset collision: {aid}")
            edge_voice_label = locals().get("resolved_edge_voice") or (
                "zh-CN-YunxiNeural"
                if getattr(args, "voice_gender", "female") == "male"
                else "en-US-AvaMultilingualNeural"
            )
            provider = (
                "saved approved line recording"
                if voice_lines
                else (
                    "Qwen3-TTS Base low-chat preset (female)"
                    if resolved_tts == "qwen-mlx"
                    else "Remote TTS server"
                    if resolved_tts == "remote"
                    else f"Official Edge Voice ({edge_voice_label})"
                )
            )
            assets[aid] = {
                "kind": "audio",
                "role": "narration",
                "path": path.relative_to(stage).as_posix(),
                "source": provider,
            }
            voice_tracks.append(
                {
                    "id": aid,
                    "asset": aid,
                    "role": "narration",
                    "start": c["start"],
                    "end": c["start"] + length,
                    "gain": 1,
                    "speaker": "narrator",
                    "text": c["text"],
                }
            )
        sfx = []
        for track in previous_audio:
            if track.get("role") == "sfx":
                d = track["end"] - track["start"]
                track["start"] = mapped(track["start"])
                track["end"] = track["start"] + d
                sfx.append(track)
    else:
        sfx = [track for track in previous_audio if track.get("role") == "sfx"]
        voice_tracks = [track for track in previous_audio if track.get("role") == "narration"]
        if args.voice_file:
            path = args.voice_file.resolve()
            length = duration(path)
            start = float(args.voice_start)
            if start < 0 or start + length > old_duration:
                raise ValueError(
                    "provided voice file exceeds the picture timeline; adjust scene holds or give a suitable --voice-start"
                )
            target = stage / "media" / ("provided-voice" + path.suffix.lower())
            shutil.copyfile(path, target)
            assets["provided-voice"] = {
                "kind": "audio",
                "role": "narration",
                "path": target.relative_to(stage).as_posix(),
                "source": "user-provided final narration",
            }
            voice_tracks = [
                {
                    "id": "provided-voice",
                    "asset": "provided-voice",
                    "role": "narration",
                    "start": start,
                    "end": start + length,
                    "gain": 1,
                    "speaker": "narrator",
                }
            ]
    if args.music_only:
        voice_tracks = []
    total = float(recipe["scenes"][-1]["end"])
    old_music = next((t for t in previous_audio if t.get("role") == "music"), None)
    source_offset = 0
    if args.bgm and args.bgm != "builtin":
        music, credit = Path(args.bgm).resolve(), "user-selected BGM; record its source and license"
    elif args.bgm == "builtin" or old_music is None:
        music, credit = builtin_music()
    else:
        original = previous_assets[old_music["asset"]]
        music, credit = (
            (source.parent / original["path"]).resolve(),
            original.get("source", "existing selected BGM"),
        )
        source_offset = old_music.get("source_start", 0)
    if not music.is_file():
        raise ValueError("BGM file is missing")
    target = stage / "media/prepared-bgm.wav"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-stream_loop",
            "-1",
            "-ss",
            str(source_offset),
            "-i",
            str(music),
            "-af",
            f"apad=whole_dur={total},atrim=duration={total}",
            "-t",
            str(total),
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(target),
        ],
        check=True,
        timeout=60,
    )
    ducked = bool(voice_tracks and not getattr(args, "no_duck", False))
    if ducked:
        target = duck_music(target, voice_tracks, assets, stage, total)
    assets["prepared-bgm"] = {
        "kind": "audio",
        "role": "music",
        "path": target.relative_to(stage).as_posix(),
        "source": credit,
    }
    recipe["audio"] = (
        [
            {
                "id": "prepared-bgm",
                "asset": "prepared-bgm",
                "role": "music",
                "start": 0,
                "end": total,
                "gain": 1 if ducked else (0.25 if voice_tracks else 0.85),
                "fade_in": 0.25,
                "fade_out": min(1, total / 4),
            }
        ]
        + voice_tracks
        + sfx
    )
    recipe.update(
        audio_required=True, sound_mode="music_only" if args.music_only else "narrated", markers=[]
    )
    actual_edge_voice = locals().get("resolved_edge_voice") or (
        "zh-CN-YunxiNeural"
        if getattr(args, "voice_gender", "female") == "male"
        else "en-US-AvaMultilingualNeural"
    )
    recipe["audio_preparation"] = {
        "original_duration": old_duration,
        "duration": total,
        "voice_provider": "saved lines"
        if voice_lines
        else resolved_tts
        if resolved_tts != "none"
        else "existing files",
        "voice": "low-chat"
        if resolved_tts in ("qwen-mlx", "remote")
        else actual_edge_voice
        if resolved_tts == "edge"
        else None,
        "speed": getattr(args, "speed", 1.0) if resolved_tts in ("qwen-mlx", "remote") else None,
        "music_ducked": ducked,
        "music_tempo": 1.0,
        "review": "generated/measured; new lines still need pronunciation review",
        "timing": "picture holds extended when needed; speech was not force-sped-up",
    }
    generation = stage / "media/voice-generation.json"
    if generation.is_file():
        recipe["audio_preparation"]["generation"] = json.loads(
            generation.read_text(encoding="utf-8")
        )
    check_tracks(recipe)
    (stage / args.out.name).write_text(
        json.dumps(recipe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (stage / "narration-draft.txt").write_text(
        "\n".join(c["text"] for c in captions) + "\n", encoding="utf-8"
    )
    return {
        "ok": True,
        "sound_mode": recipe["sound_mode"],
        "original_duration": old_duration,
        "duration": total,
        "voice_segments": len(voice_tracks),
        "recipe": str(args.out.resolve()),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("recipe", type=Path)
    p.add_argument(
        "--out", type=Path, required=True, help="recipe inside a new, nonexistent staging directory"
    )
    p.add_argument("--tts", choices=("none", "auto", "remote", "edge", "qwen-mlx"), default="none")
    p.add_argument("--voice-api-url", help="optional remote low-chat synthesis server URL")
    p.add_argument("--voice-lines", type=Path, help="approved per-caption recording manifest")
    p.add_argument(
        "--profile", type=Path, help="Qwen voice preset JSON; default is bundled low-chat"
    )
    p.add_argument("--model", type=Path, help="local Qwen3-TTS Base model directory")
    p.add_argument(
        "--speed", type=float, default=1.0, help="Qwen speech-only tempo; default original speed"
    )
    p.add_argument("--no-duck", action="store_true", help="leave the existing fixed music gain")
    p.add_argument("--voice", default="zh-CN-YunxiNeural")
    p.add_argument("--voice-gender", choices=("female", "male"), default="female")
    p.add_argument("--pitch", default="-4Hz")
    p.add_argument("--rate", default="+0%")
    p.add_argument("--voice-file", type=Path)
    p.add_argument("--voice-start", type=float, default=0)
    p.add_argument(
        "--bgm", help="existing path, builtin, or omit to preserve existing music when available"
    )
    p.add_argument(
        "--music-only",
        action="store_true",
        help="only when the user explicitly selected no narration",
    )
    p.add_argument("--timeout", type=float, default=30)
    args = p.parse_args()
    target = args.out.resolve().parent
    try:
        for command in ("ffmpeg", "ffprobe"):
            if not shutil.which(command):
                raise ValueError(
                    f"{command} is unavailable; load the media toolchain before generating speech"
                )
        if target.exists():
            raise ValueError("audio staging directory already exists; use a new directory")
        if sum(bool(x) for x in (args.tts != "none", args.voice_file, args.voice_lines)) > 1:
            raise ValueError(
                "choose one narration source: TTS, whole recording or per-line recordings"
            )
        if args.music_only and (args.tts != "none" or args.voice_file or args.voice_lines):
            raise ValueError("music-only mode cannot also request narration generation")
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".sound-", dir=target.parent) as temp:
            result = prepare(args, Path(temp))
            shutil.move(temp, target)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {"ok": False, "error": str(exc), "status": "audio_not_ready; no silent fallback"},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())

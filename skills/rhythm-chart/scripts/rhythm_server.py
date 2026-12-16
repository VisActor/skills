"""Local UI for the rhythm candlestick tool."""

import csv
import gzip
import json
import math
import re
import shutil
import subprocess
from collections import OrderedDict
from email import policy
from email.parser import BytesParser
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from market import load_evidenced_prices, load_prices
from rhythm_audio import media_duration, valid_clip, volume_envelope
from rhythm_beats import soundtrack_rhythm
from rhythm_catalogue import (
    CATALOGUE,
    MARKETS,
    TRACKS,
    add_music_credit,
    load_market_inputs,
    market_evidence,
    refresh_catalogue,
    track_beats,
    track_path,
)
from rhythm_clicks import CLICK_TIMBRE_GROUPS, CLICK_TIMBRES, DEFAULT_CLICK_TIMBRE
from rhythm_env import bootstrap_runtime_path, find_node
from rhythm_metronome import prepare_song
from rhythm_video import resolve_chrome_binary, video_size
from story import ASSETS, BAR_AXES, CHART_LABELS, CHART_THEMES, read_json, require

UI = ASSETS/"rhythm"
UI_SCRIPTS = Path(__file__).resolve().parent/"web"/"rhythm"
FILES = {"film.html","film-rhythm.json","film-story.json","film-report.json","film-data.json","film.mp4","film-sfx.m4a",
         "film-master.m4a","video.json"}
ALLOWED_FILES = {name: name for name in FILES}
LIMIT = 128*1024*1024
JSON_BODY_LIMIT = 16*1024*1024
ACTIVE_EXPORT_STATES = {"rendering","cancelling"}


def _resolve_static_asset(name):
    for p in UI_SCRIPTS.glob("*.js"):
        if p.name == name and p.is_file():
            return p, "text/javascript; charset=utf-8"
    for p in UI.glob("*.js"):
        if p.name == name and p.is_file():
            return p, "text/javascript; charset=utf-8"
    for p in UI.glob("*.css"):
        if p.name == name and p.is_file():
            return p, "text/css; charset=utf-8"
    return None, None


def _catalogue_track_id(raw_id, *, allow_sounds=True):
    if not isinstance(raw_id, str):
        return None
    for key in TRACKS:
        if key == raw_id:
            return key
    if allow_sounds and raw_id.startswith("sounds:"):
        from hype import soundlib
        entry = soundlib.get(raw_id.removeprefix("sounds:"))
        if entry is not None:
            return f"sounds:{entry.id}"
    return None


def _catalogue_market_id(raw_id):
    if not isinstance(raw_id, str):
        return None
    if raw_id == "upload":
        return "upload"
    for key in MARKETS:
        if key == raw_id:
            return key
    return None


def text_field(parts, name):
    part=parts.get(name)
    return part.get_payload(decode=True).decode("utf-8").strip() if part is not None else ""


def clip_range(parts, source):
    length=text_field(parts,"clip_duration")
    if not length:
        return None
    start=float(text_field(parts,"clip_start") or 0)
    length=float(length)
    clip={"start":round(start,6),"duration":round(length,6)}
    require(valid_clip(clip,source),"裁剪起点、时长需要落在音频内，且时长至少 2 秒。")
    return clip


def audio_source(parts, track, temp):
    track_id = _catalogue_track_id(track, allow_sounds=False)
    if track_id is not None:
        source=track_path(track_id)
        require(source.is_file(),"找不到所选内置音乐。")
        beatmap=track_beats(track_id)
    else:
        require(track=="upload","请选择内置音乐、上传歌曲或选择无音乐。")
        part=parts.get("audio")
        require(part is not None and part.get_filename(),"请选择要上传的歌曲。")
        beatmap=None
        source=temp/"music"
        source.write_bytes(part.get_payload(decode=True))
    source_duration=media_duration(source)
    require(source_duration>=2,"歌曲须至少 2 秒。")
    return source, beatmap, source_duration


def export_snapshot(job):
    return {key:value for key,value in job.items() if key!="stdin"} if job else None


def render_video(result, job, lock):
    failure=None
    try:
        with TemporaryDirectory(prefix=".video-",dir=result) as scratch:
            pending=Path(scratch)/"film.mp4"
            command=[find_node(),str(Path(__file__).with_name("export.mjs")),str(result/"film.html"),str(pending),
                     "--width",str(job["width"]),"--height",str(job["height"]),"--fps",str(job["fps"]),
                     "--video-quality",str(job.get("videoQuality","ultra")),
                     "--audio-bitrate",str(job.get("audioBitrate","320k")),
                     "--video-json",str(result/"video.json"),"--progress","--cancel-on-stdin-close"]
            master_audio=result/"film-master.m4a"
            if master_audio.is_file():
                command.extend(("--audio-master",str(master_audio)))
            chrome=resolve_chrome_binary()
            if chrome:
                command.extend(("--browser",chrome))
            with lock:
                if job["state"]=="cancelling":
                    return
                process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT,text=True)
                job["stdin"]=process.stdin
            with process:
                diagnostics=[]
                for line in process.stdout:
                    match=re.fullmatch(r"frames (\d+)/(\d+)",line.strip())
                    if match:
                        with lock:
                            job["progress"]=int(match[1])/int(match[2])
                    else:
                        diagnostics.append(line.strip())
                if process.wait():
                    detail=" ".join(diagnostics)[-1500:]
                    if "Cannot find module 'playwright'" in detail:
                        detail="本地缺少 Playwright，请安装后重试。"
                    raise ValueError(detail or "浏览器渲染或 FFmpeg 编码失败。")
            with lock:
                if job["state"]=="rendering":
                    pending.replace(result/"film.mp4")
                    job.update(state="ready",progress=1,url=f"/results/{result.name}/film.mp4")
    except (OSError,ValueError) as exc:
        failure=str(exc)
    finally:
        with lock:
            job.pop("stdin",None)
            if job["state"]=="cancelling":
                job["state"]="cancelled"
            elif failure and job["state"]=="rendering":
                job.update(state="error",error=failure)


def serve(port):
    bootstrap_runtime_path()
    with TemporaryDirectory(prefix="rhythm-chart-") as folder:
        storage = Path(folder)
        outputs = OrderedDict()
        songs = OrderedDict()
        preview_cache = OrderedDict()
        preview_lock = Lock()
        market_cache = OrderedDict()
        market_lock = Lock()
        catalogue_cache = {"mtime": None, "raw": None, "gz": None}
        catalogue_lock = Lock()
        chapters_resp_cache = OrderedDict()
        chapters_resp_lock = Lock()
        build_lock = Lock()
        job_lock = Lock()
        jobs = {}

        def cached_market_data(market_id, title=""):
            with market_lock:
                entry = market_cache.get(market_id)
                if entry is not None:
                    market_cache.move_to_end(market_id)
            if entry is None:
                base_data, base_extras = load_market_inputs(market_id, "")
                entry = (base_data, base_extras)
                with market_lock:
                    market_cache[market_id] = entry
                    market_cache.move_to_end(market_id)
                    while len(market_cache) > 12:
                        market_cache.popitem(last=False)
            base_data, base_extras = entry
            data = dict(base_data)
            if isinstance(base_data.get("credits"), list):
                data["credits"] = list(base_data["credits"])
            if isinstance(base_data.get("source"), dict):
                data["source"] = dict(base_data["source"])
            if title:
                data["title"] = title
            extras = dict(base_extras)
            if title:
                extras["title"] = title
            return data, extras

        def get_catalogue_bytes():
            cat_path = UI / "catalogue.json"
            mtime_ns = cat_path.stat().st_mtime_ns if cat_path.is_file() else 0
            with catalogue_lock:
                if catalogue_cache["mtime"] == mtime_ns and catalogue_cache["raw"] is not None:
                    return catalogue_cache["raw"], catalogue_cache["gz"]
            from hype.auto_acts import CHAPTER_CAMERAS, get_track_sections
            refresh_catalogue()
            enriched_music = {}
            for tid, entry in (CATALOGUE.get("music") or {}).items():
                item = dict(entry)
                if not item.get("sections"):
                    try:
                        item["sections"] = get_track_sections(tid)
                    except Exception:
                        item["sections"] = []
                enriched_music[tid] = item
            enriched_markets = {}
            for mid, entry in (CATALOGUE.get("markets") or {}).items():
                item = dict(entry)
                ev = market_evidence(mid)
                rk = ev.get("ranking") if isinstance(ev, dict) else None
                if isinstance(rk, dict) and isinstance(rk.get("entries"), list):
                    item["rankingCount"] = len(rk["entries"])
                    item["rankingTitle"] = rk.get("title") or ""
                db = ev.get("dynamicBar") if isinstance(ev, dict) else None
                if isinstance(db, dict) and isinstance(db.get("snapshots"), list):
                    item["dynamicBarTitle"] = db.get("title") or ""
                    item["dynamicBarSnapshots"] = len(db["snapshots"])
                enriched_markets[mid] = item
            body = {
                **CATALOGUE,
                "music": enriched_music,
                "markets": enriched_markets,
                "charts": CHART_LABELS,
                "chartThemes": CHART_THEMES,
                "barAxes": BAR_AXES,
                "clickTimbres": CLICK_TIMBRE_GROUPS,
                "chapterCameras": CHAPTER_CAMERAS,
                "trackAssignModes": {"mood": "按情绪分配", "order": "按选择顺序"},
            }
            raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
            gz = gzip.compress(raw, compresslevel=6)
            with catalogue_lock:
                catalogue_cache["mtime"] = mtime_ns
                catalogue_cache["raw"] = raw
                catalogue_cache["gz"] = gz
            return raw, gz

        def cached_preview_series(market_id, *, quotes_bytes=None, quotes_name=None, evidence_bytes=None, ticker="", title=""):
            from hype import auto_acts as auto_acts_mod
            from hype import features as features_mod
            from hype.dataset import series_from_data

            if market_id in MARKETS:
                cache_key = ("builtin", market_id)
            else:
                require(market_id == "upload", "请选择内置行情或上传行情 CSV。")
                require(bool(quotes_bytes), "请选择行情 CSV。")
                digest = sha256(quotes_bytes + b"\0" + (evidence_bytes or b"")).hexdigest()
                cache_key = ("upload", digest)

            with preview_lock:
                cached = preview_cache.get(cache_key)
                if cached is not None:
                    preview_cache.move_to_end(cache_key)
                    return cached

            if market_id in MARKETS:
                data, extras = cached_market_data(market_id, title)
            else:
                with TemporaryDirectory(dir=storage) as temp_dir:
                    csv_path = Path(temp_dir) / "quotes.csv"
                    csv_path.write_bytes(quotes_bytes)
                    name = Path(quotes_name or "quotes.csv").name
                    evidence = None
                    if evidence_bytes:
                        evidence = json.loads(evidence_bytes.decode("utf-8-sig"))
                        data = load_evidenced_prices(csv_path, evidence, title)
                    else:
                        data = load_prices(csv_path, title or Path(name).stem, name, None, "点", 7)
                    extras = dict(evidence or {})
            if title:
                extras = {**extras, "title": title}
            series = series_from_data(data, extras)
            feats = features_mod.analyse(series, duration=180.0)
            c_series, c_feats = auto_acts_mod.prepare_chapter_inputs(series, feats, duration=180.0)
            sparkline = auto_acts_mod.build_sparkline_payload(c_series, c_feats)
            entry = (c_series, c_feats, sparkline)
            with preview_lock:
                preview_cache[cache_key] = entry
                preview_cache.move_to_end(cache_key)
                while len(preview_cache) > 8:
                    preview_cache.popitem(last=False)
            return entry

        def cached_song(source, timbre):
            # Called under build_lock. Every mix of the same source reuses its sample positions.
            digest = sha256()
            with source.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            source_id = digest.hexdigest()
            key = (source_id, timbre)
            if key not in songs:
                grid = next((songs[entry][0].with_name("beats.csv") for entry in reversed(songs)
                             if entry[0] == source_id), None)
                with TemporaryDirectory(dir=storage) as folder:
                    audio, beats = prepare_song(source, None, Path(folder), timbre=timbre, grid=grid)
                    asset_id = sha256(f"{source_id}:{timbre}".encode()).hexdigest()
                    destination = storage/f"song-{asset_id}"
                    audio.parent.rename(destination)
                    songs[key] = (destination/audio.name, beats)
                if len(songs) > 4:
                    _, (stale, _) = songs.popitem(last=False)
                    shutil.rmtree(stale.parent)
            songs.move_to_end(key)
            return songs[key]

        def current_export():
            return next((job for job in jobs.values() if job["state"] in ACTIVE_EXPORT_STATES),None)

        def register_result(key, result):
            with job_lock:
                outputs[key]=result
                if len(outputs)>8:
                    stale=next(k for k in outputs if jobs.get(k,{}).get("state") not in ACTIVE_EXPORT_STATES)
                    shutil.rmtree(outputs.pop(stale))
                    jobs.pop(stale,None)
            return f"/results/{key}/"

        class Handler(BaseHTTPRequestHandler):
            def _accepts_gzip(self):
                return "gzip" in (self.headers.get("Accept-Encoding") or "").lower()

            def send_preencoded_json(self, raw, gz=None, status=200):
                use_gz = bool(gz is not None and self._accepts_gzip())
                payload = gz if use_gz else raw
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                if use_gz:
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Vary", "Accept-Encoding")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(payload)

            def send_json(self, body, status=200):
                raw = json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
                gz = gzip.compress(raw, compresslevel=6) if (len(raw) >= 1024 and self._accepts_gzip()) else None
                self.send_preencoded_json(raw, gz, status=status)

            def send_file(self, path, content_type, *, seekable=False):
                with path.open("rb") as stream:
                    size=path.stat().st_size
                    if (not seekable and size >= 1024 and self._accepts_gzip()
                            and content_type.startswith(("text/", "application/json"))):
                        gz = gzip.compress(stream.read(), compresslevel=6)
                        self.send_response(200)
                        self.send_header("Content-Type", content_type)
                        self.send_header("Content-Encoding", "gzip")
                        self.send_header("Vary", "Accept-Encoding")
                        self.send_header("Content-Length", str(len(gz)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(gz)
                        return
                    start,end=0,size-1
                    requested=re.fullmatch(r"bytes=([0-9]{0,18})-([0-9]{0,18})",
                                           self.headers.get("Range","")) if seekable else None
                    partial=bool(requested and (requested[1] or requested[2]))
                    if partial:
                        if requested[1]:
                            start=int(requested[1])
                            if requested[2]:
                                end=min(end,int(requested[2]))
                        else:
                            start=max(0,size-int(requested[2]))
                        if start>end:
                            self.send_response(416)
                            self.send_header("Content-Range",f"bytes */{size}")
                            self.send_header("Content-Length","0")
                            self.end_headers()
                            return
                    self.send_response(206 if partial else 200)
                    self.send_header("Content-Type",content_type)
                    remaining=end-start+1
                    self.send_header("Content-Length",str(remaining))
                    if seekable:
                        self.send_header("Accept-Ranges","bytes")
                    if partial:
                        self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
                    self.send_header("Cache-Control","no-store")
                    self.end_headers()
                    if not partial:
                        shutil.copyfileobj(stream,self.wfile)
                        return
                    stream.seek(start)
                    while remaining:
                        chunk=stream.read(min(64*1024,remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining-=len(chunk)

            def do_GET(self):
                path=urlsplit(self.path).path
                if path=="/":
                    self.send_file(UI/"index.html","text/html; charset=utf-8")
                    return
                asset=re.fullmatch(r"/([a-z0-9-]+\.(js|css))",path)
                if asset:
                    target, kind = _resolve_static_asset(asset[1])
                    if target is not None:
                        self.send_file(target, kind)
                        return
                if path=="/api/catalogue":
                    raw_cat, gz_cat = get_catalogue_bytes()
                    self.send_preencoded_json(raw_cat, gz_cat)
                    return
                if path=="/api/chapters/preview":
                    self.chapters_preview_get()
                    return
                track=re.fullmatch(r"/music/([a-z-]+)\.m4a",path)
                if track:
                    tid = _catalogue_track_id(track[1], allow_sounds=False)
                    if tid is not None:
                        try:
                            self.send_file(track_path(tid),"audio/mp4",seekable=True)
                        except FileNotFoundError:
                            self.send_error(404)
                        return
                if path=="/api/export":
                    with job_lock:
                        job=export_snapshot(current_export())
                    self.send_json({"job":job})
                    return
                export=re.fullmatch(r"/api/export/([a-f0-9]{32})",path)
                if export:
                    with job_lock:
                        job=export_snapshot(jobs.get(export[1]))
                    self.send_json(job or {"error":"找不到导出任务。"},200 if job else 404)
                    return
                sfx_clip = re.fullmatch(r"/results/([a-f0-9]{32})/sfx/(event|part)/([0-9]+)\.wav", path)
                if sfx_clip:
                    from hype.sfx_bank import render_bank_wav
                    with job_lock:
                        bank_dir = outputs.get(sfx_clip[1])
                    if bank_dir is None or not bank_dir.is_dir():
                        self.send_error(404)
                        return
                    try:
                        kind_s, num_s = sfx_clip[2], int(sfx_clip[3])
                        if kind_s == "part":
                            wav_bytes = render_bank_wav(bank_dir, part_id=num_s)
                        else:
                            qs = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
                            part_ids = None
                            if "parts" in qs:
                                raw_p = (qs["parts"] or [""])[0]
                                part_ids = [int(tok) for tok in raw_p.split(",") if tok.strip().isdigit()]
                            wav_bytes = render_bank_wav(bank_dir, event_id=num_s, part_ids=part_ids)
                        if wav_bytes is None:
                            self.send_error(404)
                            return
                        self.send_response(200)
                        self.send_header("Content-Type", "audio/wav")
                        self.send_header("Content-Length", str(len(wav_bytes)))
                        self.send_header("Cache-Control", "private, max-age=3600")
                        self.end_headers()
                        self.wfile.write(wav_bytes)
                    except (OSError, ValueError):
                        self.send_error(404)
                    return
                match=re.fullmatch(r"/results/([a-f0-9]{32})/([a-z-]+\.(?:html|json|mp4|m4a))",path)
                if match:
                    fname = ALLOWED_FILES.get(match[2])
                    with job_lock:
                        result_dir = outputs.get(match[1])
                    if result_dir is not None and fname is not None:
                        result=result_dir/fname
                        try:
                            kind={".html":"text/html; charset=utf-8",".json":"application/json; charset=utf-8",
                                  ".mp4":"video/mp4",".m4a":"audio/mp4"}[result.suffix]
                            self.send_file(result,kind,seekable=result.suffix in (".mp4",".m4a"))
                        except FileNotFoundError:
                            self.send_error(404)
                        return
                self.send_error(404)

            def do_DELETE(self):
                export=re.fullmatch(r"/api/export/([a-f0-9]{32})/([a-f0-9]{32})",urlsplit(self.path).path)
                if not export:
                    self.send_error(404)
                    return
                with job_lock:
                    job=jobs.get(export[1])
                    if job and job["id"]==export[2]:
                        if job["state"]=="rendering":
                            job["state"]="cancelling"
                            if job.get("stdin") is not None:
                                job["stdin"].close()
                        snapshot=export_snapshot(job)
                    else:
                        snapshot=None
                self.send_json(snapshot or {"error":"找不到导出任务。"},200 if snapshot else 404)

            def form(self):
                length=int(self.headers.get("Content-Length","0"))
                require(0<length<=LIMIT,"上传文件合计需小于 128 MB。")
                kind=self.headers.get("Content-Type","")
                require(kind.startswith("multipart/form-data"),"请选择本地文件。")
                raw=self.rfile.read(length)
                envelope=b"Content-Type: "+kind.encode()+b"\r\nMIME-Version: 1.0\r\n\r\n"
                message=BytesParser(policy=policy.default).parsebytes(envelope+raw)
                require(message.is_multipart(),"无法读取上传内容。")
                return {p.get_param("name",header="content-disposition"):p for p in message.iter_parts()}

            def do_POST(self):
                path=urlsplit(self.path).path
                if path=="/api/chapters/preview":
                    self.chapters_preview_post()
                    return
                export=re.fullmatch(r"/api/export/([a-f0-9]{32})",path)
                if export:
                    try:
                        parts=self.form()
                        resolution=int(text_field(parts,"resolution"))
                        fps=int(text_field(parts,"fps"))
                        video_quality=text_field(parts,"video_quality") or "ultra"
                        audio_bitrate=text_field(parts,"audio_bitrate") or "320k"
                        require(resolution in (480,720,1080,1440,2160) and fps in (24,25,30,50,60),
                                "分辨率或帧率无效。")
                        require(video_quality in ("standard","high","ultra","master"),"视频画质码率档位无效。")
                        require(audio_bitrate in ("192k","256k","320k","alac"),"音频码率档位无效。")
                        key=export[1]
                        with job_lock:
                            result=outputs.get(key)
                            require(result is not None,"这次预览已失效，请重新生成影片。")
                            aspect=read_json(result/"film-story.json").get("viewOptions",{}).get("aspect","3:4")
                            width,height=video_size(aspect,resolution)
                            config={"width":width,"height":height,"fps":fps,
                                    "videoQuality":video_quality,"audioBitrate":audio_bitrate}
                            job=jobs.get(key)
                            active=current_export()
                            if job and job["state"] in ACTIVE_EXPORT_STATES|{"ready"} and all(job[k]==v for k,v in config.items()):
                                snapshot,code=export_snapshot(job),202 if job["state"] in ACTIVE_EXPORT_STATES else 200
                            elif active:
                                snapshot,code={"job":export_snapshot(active)},409
                            else:
                                job={**config,"id":uuid4().hex,"result":key,"state":"rendering","progress":0}
                                jobs[key]=job
                                Thread(target=render_video,args=(result,job,job_lock),daemon=True).start()
                                snapshot,code=export_snapshot(job),202
                        self.send_json(snapshot,code)
                    except (OSError,ValueError) as exc:
                        self.send_json({"error":str(exc)},422)
                    return
                if path!="/api/generate":
                    self.send_error(404)
                    return
                refresh_catalogue()
                try:
                    parts=self.form()
                    with build_lock, TemporaryDirectory() as temp:
                        temp=Path(temp)
                        raw_track=text_field(parts,"music") or "upload"
                        if raw_track in ("none","upload"):
                            track=raw_track
                        else:
                            track=_catalogue_track_id(raw_track) or ""
                        music_tracks_raw=text_field(parts,"music_tracks")
                        music_tracks=None
                        if music_tracks_raw:
                            parsed_tracks=json.loads(music_tracks_raw) if music_tracks_raw.startswith("[") else [
                                item.strip() for item in music_tracks_raw.split(",") if item.strip()
                            ]
                            require(isinstance(parsed_tracks,list) and parsed_tracks,"请选择至少一首音乐。")
                            valid_tracks=[]
                            for tid in parsed_tracks:
                                resolved_tid=_catalogue_track_id(tid)
                                require(resolved_tid is not None,f"找不到所选音乐：{tid}")
                                valid_tracks.append(resolved_tid)
                            music_tracks=valid_tracks
                            if not track and track not in ("none","upload"):
                                track=music_tracks[0]
                            elif track=="upload" and "audio" not in parts:
                                track=music_tracks[0]
                        chapter_plan=None
                        chapter_plan_raw=text_field(parts,"chapter_plan")
                        if chapter_plan_raw:
                            from hype.auto_acts import CHAPTER_CAMERAS, MAX_CHAPTER_COUNT
                            parsed_plan=json.loads(chapter_plan_raw)
                            require(isinstance(parsed_plan,dict),"章节配置格式无效。")
                            if parsed_plan.get("count") is not None:
                                cnt=int(parsed_plan["count"])
                                require(1<=cnt<=MAX_CHAPTER_COUNT,f"章节数量需在 1 到 {MAX_CHAPTER_COUNT} 之间。")
                            ch_list=parsed_plan.get("chapters")
                            if ch_list is not None:
                                require(isinstance(ch_list,list) and 1<=len(ch_list)<=MAX_CHAPTER_COUNT,"章节列表无效。")
                                plan_tracks=[]
                                for ch in ch_list:
                                    require(isinstance(ch,dict),"章节条目格式无效。")
                                    cam=ch.get("camera")
                                    if cam is not None and cam!="":
                                        require(isinstance(cam,str) and cam in CHAPTER_CAMERAS,f"不支持的章节手法：{cam}")
                                    ctid=ch.get("track")
                                    if ctid and track not in ("none","upload"):
                                        resolved_ctid=_catalogue_track_id(ctid)
                                        require(resolved_ctid is not None,f"找不到所选音乐：{ctid}")
                                        ch["track"]=resolved_ctid
                                        plan_tracks.append(resolved_ctid)
                                    s_from,s_to=ch.get("from"),ch.get("to")
                                    if s_from is not None or s_to is not None:
                                        require(isinstance(s_from,(int,float)) and isinstance(s_to,(int,float))
                                                and math.isfinite(s_from) and math.isfinite(s_to)
                                                and s_from>=0 and s_to-s_from>=4.0,"音乐段落起止时间无效（至少 4 秒）。")
                                        ch["from"]=round(float(s_from),3)
                                        ch["to"]=round(float(s_to),3)
                                if plan_tracks and track not in ("none","upload"):
                                    music_tracks=list(dict.fromkeys(plan_tracks))
                                    track=plan_tracks[0]
                            chapter_plan=parsed_plan
                        silent=track=="none"
                        view=json.loads(text_field(parts,"view") or "{}")
                        require(isinstance(view,dict),"影片设置无效。")
                        rhythm=volume=raw_audio=click_audio=clip=None
                        timbre="none"
                        if silent:
                            duration=float(text_field(parts,"duration") or "30")
                        else:
                            volume_spec=text_field(parts,"volume_envelope")
                            raw_audio,beatmap,source_duration=audio_source(parts,track,temp)
                            clip=clip_range(parts,source_duration)
                            raw_timbre=text_field(parts,"click_timbre") or "none"
                            if raw_timbre=="none":
                                timbre="none"
                            else:
                                timbre=next((k for k in CLICK_TIMBRES if k==raw_timbre),None)
                                require(timbre is not None,"请选择有效的节拍器音色。")
                            try:
                                if beatmap is None:
                                    clicked,beatmap=cached_song(raw_audio,DEFAULT_CLICK_TIMBRE if timbre=="none" else timbre)
                                    if timbre!="none":
                                        click_audio=clicked
                                elif timbre!="none":
                                    click_audio=raw_audio
                                rhythm=soundtrack_rhythm(beatmap,source_duration,clip)
                            except (ValueError,OSError,subprocess.CalledProcessError):
                                rhythm=None
                            duration=clip["duration"] if clip else source_duration
                            if volume_spec:
                                volume=volume_envelope(json.loads(volume_spec),duration,
                                                       tail_fade=(rhythm or {}).get("tailFade"))

                        evidence=None
                        ticker=text_field(parts,"ticker")[:20]
                        title=text_field(parts,"title")[:80]
                        market_raw=text_field(parts,"market") or ("upload" if "quotes" in parts else "ndx")
                        market=_catalogue_market_id(market_raw) or ""
                        cached_extras = None
                        if market in MARKETS:
                            data, cached_extras = cached_market_data(market, title)
                            ticker=ticker or MARKETS[market]["ticker"]
                        else:
                            require(market=="upload","请选择内置行情或上传行情 CSV。")
                            quotes=parts.get("quotes")
                            require(quotes is not None and quotes.get_filename(),"请选择行情 CSV。")
                            csv_path=temp/"quotes.csv"
                            csv_path.write_bytes(quotes.get_payload(decode=True))
                            name=Path(quotes.get_filename()).name
                            attachment=parts.get("evidence")
                            if attachment is not None and attachment.get_filename():
                                evidence=json.loads(attachment.get_payload(decode=True).decode("utf-8-sig"))
                                data=load_evidenced_prices(csv_path,evidence,title)
                            else:
                                data=load_prices(csv_path,title or Path(name).stem,name,None,"点",7)
                        if music_tracks and not silent and track in TRACKS:
                            for tid in music_tracks:
                                add_music_credit(data,tid)
                        elif track in TRACKS:
                            add_music_credit(data,track)
                        key=uuid4().hex
                        result=storage/key
                        result.mkdir()
                        try:
                            from hype.auto_acts import DEFAULT_TRACK_ASSIGN, TRACK_ASSIGN_MODES
                            from hype.build import build_hype
                            from hype.cli import market_extras
                            track_assign=text_field(parts,"track_assign") or DEFAULT_TRACK_ASSIGN
                            require(track_assign in TRACK_ASSIGN_MODES,"请选择有效的多曲分配方式。")
                            extras=cached_extras if cached_extras is not None else (market_extras(market) if market in MARKETS else dict(evidence or {}))
                            if title and extras.get("title") != title:
                                extras={**extras,"title":title}
                            from hype.ranking import MIN_RANKING_ENTRIES
                            report=build_hype(data,result,extras=extras,audio=raw_audio,click_audio=click_audio,
                                              rhythm=rhythm,clip=clip,duration=duration,view=view,volume=volume,
                                              track_id=(track if track in TRACKS else None),
                                              track_ids=(music_tracks if (music_tracks and not silent) else None),
                                              click_timbre=timbre,
                                              track_assign=track_assign,
                                              chapter_plan=chapter_plan,
                                              min_ranking_entries=(MIN_RANKING_ENTRIES if market not in MARKETS else None))
                            aspect=view.get("aspect","3:4")
                        except Exception:
                            shutil.rmtree(result)
                            raise
                        url=register_result(key,result)
                        self.send_json({"rhythm":rhythm,"report":report,"url":url,"aspect":aspect})
                except subprocess.CalledProcessError as exc:
                    self.send_json({"error":"FFmpeg 无法解码音频。请检查文件是否可播放。"},422)
                    self.log_error("%s",exc)
                except (OSError,ValueError,KeyError,TypeError,UnicodeError,csv.Error) as exc:
                    self.send_json({"error":str(exc)},422)

            def _parse_preview_list(self, raw):
                if not raw:
                    return None
                if isinstance(raw, list):
                    return raw
                s = str(raw).strip()
                if not s:
                    return None
                if s.startswith("["):
                    return json.loads(s)
                return [item.strip() for item in s.split(",") if item.strip()]

            def chapters_preview_get(self):
                from hype.auto_acts import (
                    DEFAULT_TRACK_ASSIGN,
                    TRACK_ASSIGN_MODES,
                    preview_chapter_plan,
                )
                cat_path = UI / "catalogue.json"
                cat_mtime = cat_path.stat().st_mtime_ns if cat_path.is_file() else 0
                resp_key = (self.path, cat_mtime)
                with chapters_resp_lock:
                    hit = chapters_resp_cache.get(resp_key)
                    if hit is not None:
                        chapters_resp_cache.move_to_end(resp_key)
                if hit is not None:
                    self.send_json(hit)
                    return
                refresh_catalogue()
                try:
                    qs = parse_qs(urlsplit(self.path).query)
                    market = _catalogue_market_id((qs.get("market") or ["ndx"])[0]) or ""
                    count_raw = (qs.get("count") or ["auto"])[0]
                    count = None if count_raw in ("", "auto") else int(count_raw)
                    bounds_raw = self._parse_preview_list((qs.get("boundaries") or [""])[0])
                    boundaries = [int(x) for x in bounds_raw] if bounds_raw else None
                    raw_tracks = self._parse_preview_list((qs.get("tracks") or [""])[0])
                    tracks = ([t for item in raw_tracks if (t := _catalogue_track_id(item)) is not None] or None) if raw_tracks else None
                    cameras = self._parse_preview_list((qs.get("cameras") or [""])[0])
                    track_assign = (qs.get("track_assign") or [DEFAULT_TRACK_ASSIGN])[0]
                    if track_assign not in TRACK_ASSIGN_MODES:
                        track_assign = DEFAULT_TRACK_ASSIGN
                    market = _catalogue_market_id(market) or ""
                    if isinstance(tracks, list):
                        tracks = [t for item in tracks if (t := _catalogue_track_id(item)) is not None] or None
                    else:
                        tracks = None
                    c_series, c_feats, sparkline = cached_preview_series(market)
                    from hype.ranking import MIN_RANKING_ENTRIES
                    plan_preview = preview_chapter_plan(
                        c_series, c_feats, count=count, boundaries=boundaries,
                        selected_tracks=tracks, track_assign=track_assign,
                        sparkline=sparkline, market_id=market, cameras=cameras,
                        min_ranking_entries=(MIN_RANKING_ENTRIES if market == "upload" else None),
                    )
                    with chapters_resp_lock:
                        chapters_resp_cache[resp_key] = plan_preview
                        chapters_resp_cache.move_to_end(resp_key)
                        while len(chapters_resp_cache) > 128:
                            chapters_resp_cache.popitem(last=False)
                    self.send_json(plan_preview)
                except (OSError, ValueError, KeyError, TypeError, UnicodeError, csv.Error) as exc:
                    self.send_json({"error": str(exc)}, 422)

            def chapters_preview_post(self):
                from hype.auto_acts import (
                    DEFAULT_TRACK_ASSIGN,
                    TRACK_ASSIGN_MODES,
                    preview_chapter_plan,
                )
                refresh_catalogue()
                try:
                    ctype = self.headers.get_content_type()
                    quotes_bytes = quotes_name = evidence_bytes = None
                    ticker = title = ""
                    if ctype == "application/json":
                        length = int(self.headers.get("Content-Length", "0"))
                        require(0 < length <= JSON_BODY_LIMIT, "请求体超出限制。")
                        body = json.loads(self.rfile.read(length).decode("utf-8"))
                        require(isinstance(body, dict), "预览参数必须是 JSON 对象。")
                        market = str(body.get("market") or "ndx")
                        count_raw = body.get("count")
                        count = None if count_raw in (None, "", "auto") else int(count_raw)
                        boundaries = body.get("boundaries")
                        tracks = body.get("tracks")
                        cameras = body.get("cameras")
                        track_assign = str(body.get("track_assign") or DEFAULT_TRACK_ASSIGN)
                        title = str(body.get("title") or "")[:80]
                    else:
                        parts = self.form()
                        market = text_field(parts, "market") or ("upload" if "quotes" in parts else "ndx")
                        count_raw = text_field(parts, "count")
                        count = None if count_raw in ("", "auto") else int(count_raw)
                        bounds_raw = self._parse_preview_list(text_field(parts, "boundaries"))
                        boundaries = [int(x) for x in bounds_raw] if bounds_raw else None
                        tracks = self._parse_preview_list(text_field(parts, "tracks"))
                        cameras = self._parse_preview_list(text_field(parts, "cameras"))
                        track_assign = text_field(parts, "track_assign") or DEFAULT_TRACK_ASSIGN
                        ticker = text_field(parts, "ticker")[:20]
                        title = text_field(parts, "title")[:80]
                        if market == "upload":
                            quotes = parts.get("quotes")
                            require(quotes is not None and quotes.get_filename(), "请选择行情 CSV。")
                            quotes_bytes = quotes.get_payload(decode=True)
                            quotes_name = quotes.get_filename()
                            ev = parts.get("evidence")
                            if ev is not None and ev.get_filename():
                                evidence_bytes = ev.get_payload(decode=True)
                    if track_assign not in TRACK_ASSIGN_MODES:
                        track_assign = DEFAULT_TRACK_ASSIGN
                    market = _catalogue_market_id(market) or ""
                    if isinstance(tracks, list):
                        tracks = [t for item in tracks if (t := _catalogue_track_id(item)) is not None] or None
                    else:
                        tracks = None
                    c_series, c_feats, sparkline = cached_preview_series(
                        market, quotes_bytes=quotes_bytes, quotes_name=quotes_name,
                        evidence_bytes=evidence_bytes, ticker=ticker, title=title,
                    )
                    from hype.ranking import MIN_RANKING_ENTRIES
                    plan_preview = preview_chapter_plan(
                        c_series, c_feats, count=count, boundaries=boundaries,
                        selected_tracks=tracks, track_assign=track_assign,
                        sparkline=sparkline, market_id=market, cameras=cameras,
                        min_ranking_entries=(MIN_RANKING_ENTRIES if market == "upload" else None),
                    )
                    self.send_json(plan_preview)
                except (OSError, ValueError, KeyError, TypeError, UnicodeError, csv.Error) as exc:
                    self.send_json({"error": str(exc)}, 422)

        with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
            print(f"节奏K线图 http://127.0.0.1:{server.server_port}",flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass

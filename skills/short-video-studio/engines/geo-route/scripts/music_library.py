#!/usr/bin/env python3
"""List a portable music catalog, fetch an AI-selected segment, and preserve its provenance."""

import argparse
import copy
import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TYPES = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac"}
MAX_BYTES = 128 * 1024 * 1024
USES = {"personal", "commercial", "advertising", "client"}
OPEN_LICENSES = {"CC-BY-4.0", "CC0-1.0"}


def allowed_uses(track):
    license = track["license"]
    if "allowed_uses" in license:
        return set(license["allowed_uses"])
    # Legacy catalogs used standard open licences without a separate use field.
    return set(USES) if license["id"] in OPEN_LICENSES else set()


def eligibility(track, use=None):
    if use is not None and use not in USES:
        raise ValueError("Unknown music use")
    if track.get("availability", "download") == "reference-only":
        return False, track["license"].get(
            "restriction_reason",
            "Reference only: obtain the applicable licence and audio from the official source",
        )
    uses = allowed_uses(track)
    permitted = use in uses if use else USES.issubset(uses)
    if permitted:
        return True, None
    return False, "Music licence does not establish permission for " + (
        use or "an unspecified use"
    ) + "; choose an eligible track or verify a separate licence"


def require_eligible(track, use=None):
    ok, reason = eligibility(track, use)
    if not ok:
        raise ValueError(reason + " (" + track["title"] + ")")


def bundled_file(root, track):
    bundle = track.get("fallback")
    if not bundle or not track["license"].get("redistribution"):
        raise ValueError("No permitted bundled audio")
    root = Path(root).resolve()
    src = (root / bundle["path"]).resolve()
    if not src.is_file():
        # Tracks live once in the studio-level shared library (engines/<engine>/../../assets/music).
        root = root.parents[1]
        src = (root / bundle["path"]).resolve()
    if root not in src.parents or not src.is_file() or digest(src) != bundle["sha256"]:
        raise ValueError("Bundled audio is missing or corrupt")
    return src


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        name = f.name
    os.replace(name, path)


def validate_catalog(catalog):
    if (
        not isinstance(catalog, dict)
        or catalog.get("schema_version") != 1
        or not catalog.get("revision")
        or not isinstance(catalog.get("tracks"), list)
    ):
        raise ValueError("Catalog needs schema_version:1, revision and tracks")
    seen = set()
    for t in catalog["tracks"]:
        if not isinstance(t.get("id"), str) or not t["id"] or t["id"] in seen:
            raise ValueError("Catalog IDs must be unique")
        seen.add(t["id"])
        if any(
            not t.get(k)
            for k in ["title", "artist", "source", "credit", "scenes", "moods", "license"]
        ):
            raise ValueError("Track metadata or provenance missing")
        if not t["license"].get("url") or not t["license"].get("id"):
            raise ValueError("License source is required")
        uses = t["license"].get("allowed_uses")
        if uses is not None and (not isinstance(uses, list) or any(u not in USES for u in uses)):
            raise ValueError("Invalid allowed music uses")
        mode = t.get("availability", "download")
        if mode not in {"download", "bundled", "reference-only"}:
            raise ValueError("Invalid music availability")
        if mode == "reference-only":
            if t.get("audio") or t.get("fallback") or t.get("segments"):
                raise ValueError(
                    "Reference-only music cannot contain downloadable or bundled audio"
                )
            if (
                not t["license"].get("restriction_reason")
                or t["license"].get("redistribution") is not False
            ):
                raise ValueError("Reference-only music needs its restriction and no redistribution")
            continue
        if not t.get("audio") or not t.get("segments"):
            raise ValueError("Playable music needs verified audio and segments")
        a = t["audio"]
        u = urllib.parse.urlparse(a["url"])
        if u.scheme != "https" or not u.hostname or u.username or u.password:
            raise ValueError("Music uses a public HTTPS download URL")
        if len(a.get("sha256", "")) != 64 or any(x not in "0123456789abcdef" for x in a["sha256"]):
            raise ValueError("Music needs a SHA-256 digest")
        if a.get("extension") not in TYPES or not finite(a.get("seconds")) or a["seconds"] <= 0:
            raise ValueError("Invalid music duration or format")
        ids = set()
        for s in t["segments"]:
            if (
                not s.get("id")
                or s["id"] in ids
                or not finite(s.get("offset"))
                or not 0 <= s["offset"] < a["seconds"]
            ):
                raise ValueError("Invalid segment")
            ids.add(s["id"])
        b = t.get("fallback")
        if mode == "bundled" and not b:
            raise ValueError("Bundled music needs a bundled audio file")
        if b and (
            not t["license"].get("redistribution")
            or Path(b["path"]).is_absolute()
            or ".." in Path(b["path"]).parts
            or len(b.get("sha256", "")) != 64
            or not b.get("changes")
            or not finite(b.get("source_offset"))
            or b["source_offset"] < 0
            or not finite(b.get("seconds"))
            or b["seconds"] <= 0
        ):
            raise ValueError(
                "Bundled fallback needs permission, relative path, digest and excerpt provenance"
            )
    return catalog


def fetch(url, path, sha256=None, timeout=15, total_timeout=45):
    u = urllib.parse.urlparse(url)
    if u.scheme != "https" or u.username or u.password:
        raise ValueError("Public HTTPS URL required")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if sha256 and digest(path) != sha256:
            raise ValueError("Cached music hash differs; remove or replace the corrupt cache file")
        return path
    temp = None
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Short-Video-Music-Library/1.0"})
        deadline = time.monotonic() + total_timeout
        with (
            urllib.request.urlopen(req, timeout=timeout) as response,
            tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f,
        ):
            temp = Path(f.name)
            total = 0
            while True:
                if time.monotonic() > deadline:
                    raise OSError("Music download exceeded its total time limit")
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BYTES:
                    raise ValueError("Music download exceeds 128 MB")
                f.write(chunk)
        if sha256 and digest(temp) != sha256:
            raise ValueError("Downloaded music hash differs from the catalog")
        os.replace(temp, path)
        return path
    finally:
        if temp and temp.exists():
            temp.unlink()


def load_catalog(root=ROOT, override=None, remote_url=None, offline=False):
    catalog = validate_catalog(
        json.loads((Path(override) if override else root / "assets/music/catalog.json").read_text())
    )
    catalog = copy.deepcopy(catalog)
    catalog["origin"] = "local-override" if override else "bundled-index"
    catalog["notices"] = []
    if remote_url and not offline:
        # The remote document is data; it cannot alter the local scripts or silently replace bundled audio.
        try:
            with tempfile.TemporaryDirectory() as d:
                f = fetch(remote_url, Path(d) / "catalog.json")
                remote = validate_catalog(json.loads(f.read_text()))
            by_id = {t["id"]: t for t in catalog["tracks"]}
            for t in remote["tracks"]:
                t = copy.deepcopy(t)
                t.pop("fallback", None)
                old = by_id.get(t["id"])
                if (
                    old
                    and old.get("audio", {}).get("sha256")
                    and old["audio"]["sha256"] == t.get("audio", {}).get("sha256")
                    and old.get("fallback")
                    and t["license"].get("redistribution")
                ):
                    t["fallback"] = old["fallback"]
                if t.get("availability") == "bundled" and not t.get("fallback"):
                    t["availability"] = "download"
                by_id[t["id"]] = t
            merged = copy.deepcopy(catalog)
            merged.update(
                revision=remote["revision"], tracks=list(by_id.values()), origin=remote_url
            )
            catalog = validate_catalog(merged)
        except (OSError, ValueError, KeyError) as e:
            catalog["notices"].append("Remote index unavailable; used bundled index: " + str(e))
    return catalog


def feedback(path):
    return json.loads(path.read_text()) if path and path.exists() else {"version": 1, "records": []}


def candidates(
    catalog, scene=None, moods=(), feedback_path=None, use=None, include_restricted=False
):
    records = feedback(feedback_path)["records"]
    last = {(x["track_id"], x.get("segment_id", "main")): x for x in records}
    result = []
    for t in catalog["tracks"]:
        if scene and scene not in t["scenes"]:
            continue
        if moods and not set(moods) & set(t["moods"]):
            continue
        ok, restriction = eligibility(t, use)
        if not ok and not include_restricted:
            continue
        segments = t.get("segments") or [
            dict(id="main", offset=None, reason=t.get("editorial_note"))
        ]
        for s in segments:
            state = last.get((t["id"], s["id"]), {}).get("status", "unreviewed")
            if state == "rejected":
                continue
            result.append(
                dict(
                    track_id=t["id"],
                    title=t["title"],
                    artist=t["artist"],
                    segment_id=s["id"],
                    offset=s["offset"],
                    available_seconds=s.get("available_seconds"),
                    moods=t["moods"],
                    energy=t.get("energy"),
                    bpm=t.get("bpm"),
                    vocals=t.get("vocals"),
                    note=s.get("reason"),
                    user_feedback=state,
                    bundled=bool(t.get("fallback")),
                    source=t["source"],
                    availability=t.get("availability", "download"),
                    eligible=ok,
                    restriction=restriction,
                    use=use or "unspecified",
                    allowed_uses=sorted(allowed_uses(t)),
                    license=t["license"]["id"],
                    license_url=t["license"]["url"],
                )
            )
    return sorted(result, key=lambda x: x["user_feedback"] != "approved")


def audio_seconds(path):
    executable = shutil.which("ffprobe")
    if not executable:
        raise ValueError("ffprobe required to verify downloaded music")
    value = json.loads(
        subprocess.check_output(
            [executable, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
            stderr=subprocess.PIPE,
        )
    )
    if not any(x.get("codec_type") == "audio" for x in value.get("streams", [])):
        raise ValueError("The downloaded file contains no audio")
    length = float(value["format"]["duration"])
    if not math.isfinite(length) or length <= 0:
        raise ValueError("Invalid decoded audio length")
    return length


def export_credits(data, output):
    rows = []
    for track in data.get("audio", []):
        if track.get("role") != "bgm":
            continue
        rows.append(
            "\n".join(
                str(track[k]) for k in ["credit", "source", "licenseUrl", "changes"] if track.get(k)
            )
        )
    if rows:
        (Path(output) / "music-credits.txt").write_text("\n\n".join(rows) + "\n", encoding="utf-8")


def resolve(
    plan_file,
    out,
    track_id,
    segment_id="main",
    reason=None,
    root=ROOT,
    catalog=None,
    cache=None,
    offline=False,
    fallback_track=None,
    replace_bgm=False,
    feedback_path=None,
    use=None,
):
    plan_file, out = Path(plan_file).resolve(), Path(out).resolve()
    if out == plan_file or out.exists():
        raise ValueError("Use a new output plan; the authored source is preserved")
    if out.parent != plan_file.parent:
        raise ValueError(
            "Write the resolved plan beside its source to preserve photo and map paths"
        )
    if not reason:
        raise ValueError("The AI must explain why this music segment fits the movie")
    canonical = json.loads(plan_file.read_text())
    is_structured = canonical.get("version") == 2 and "global" in canonical
    plan = copy.deepcopy(canonical)
    if is_structured:
        music = plan["global"]["music"]
        plan["audio"] = copy.deepcopy(music.get("tracks", []))
        plan["soundtrack"] = copy.deepcopy(music.get("soundtrack", {}))
    original = copy.deepcopy(plan)
    length = (
        sum(s["duration"] for s in plan["shots"]) if plan.get("shots") else plan.get("duration")
    )
    if not finite(length) or length <= 0:
        raise ValueError("The video needs a positive duration")
    if any(t.get("role") not in {"bgm", "voice", "sfx"} for t in plan.get("audio", [])):
        raise ValueError("Label existing audio as bgm, voice or sfx before replacing it")
    if any(t.get("role") == "bgm" for t in plan.get("audio", [])) and not replace_bgm:
        raise ValueError("Existing BGM is preserved; pass --replace-bgm for an intentional change")
    catalog = validate_catalog(catalog) if catalog else load_catalog(root)
    lookup = {t["id"]: t for t in catalog["tracks"]}
    if track_id not in lookup:
        raise ValueError("Unknown track ID")
    requested = lookup[track_id]
    require_eligible(requested, use)
    segment = next((s for s in requested["segments"] if s["id"] == segment_id), None)
    if not segment:
        raise ValueError("Unknown segment ID")
    actual = requested
    offset = segment["offset"]
    method = "download"
    failure = None
    cache = Path(cache) if cache else out.parent / ".music-cache"
    if actual.get("availability") == "bundled":
        src = bundled_file(root, actual)
        offset -= actual["fallback"]["source_offset"]
        method = "bundled-audio"
        if offset < 0:
            raise ValueError("Selected segment starts before bundled audio")
    else:
        try:
            if offline:
                raise OSError("Offline mode")
            src = fetch(
                actual["audio"]["url"],
                cache / (actual["audio"]["sha256"] + actual["audio"]["extension"]),
                actual["audio"]["sha256"],
            )
        except (OSError, ValueError) as e:
            failure = str(e)
            actual = lookup.get(fallback_track or track_id)
            if not actual or not actual.get("fallback"):
                raise ValueError(
                    "Music retrieval failed; select an explicit compatible bundled fallback. "
                    + failure
                ) from e
            require_eligible(actual, use)
            if not set(actual["scenes"]) & set(requested["scenes"]):
                raise ValueError("Fallback has no compatible scene; choose another track")
            if not set(actual["moods"]) & set(requested["moods"]):
                raise ValueError("Fallback has no compatible mood; choose another track")
            src = bundled_file(root, actual)
            offset = 0
            method = "bundled-fallback"
    available = audio_seconds(src) - offset
    if length > available + 0.04:
        raise ValueError(
            f"Music has {available:.2f}s available, shorter than {length}s; select a longer track, do not silently loop or add silence"
        )
    sha = digest(src)
    dest = out.parent / "assets/music" / (sha[:20] + src.suffix.lower())
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and digest(dest) != sha:
        raise ValueError("Destination music hash mismatch")
    if src != dest:
        shutil.copy2(src, dest)
    source_offset = (
        actual["fallback"]["source_offset"] + offset
        if method in {"bundled-fallback", "bundled-audio"}
        else offset
    )
    changes = f"原曲{source_offset:g}秒起取用{length:g}秒；编码时淡入淡出与响度调整"
    if method in {"bundled-fallback", "bundled-audio"}:
        changes = actual["fallback"]["changes"] + "；" + changes
    has_voice = any(t["role"] == "voice" for t in plan.get("audio", []))
    track = dict(
        src=dest.relative_to(out.parent).as_posix(),
        role="bgm",
        start=0,
        offset=offset,
        duration=length,
        volume=0.18 if has_voice else 0.85,
        title=actual["title"],
        source=actual["source"],
        credit=actual["credit"],
        license=actual["license"]["id"],
        licenseUrl=actual["license"]["url"],
        changes=changes,
        sha256=sha,
    )
    plan["audio"] = [t for t in plan.get("audio", []) if t["role"] != "bgm"] + [track]
    soundtrack = plan.setdefault("soundtrack", {})
    soundtrack.update(mode="music", reason=reason)
    soundtrack.setdefault(
        "mix",
        dict(
            role="voice-led" if any(t["role"] == "voice" for t in plan["audio"]) else "music-led",
            targetLUFS=-17,
            truePeakDbTP=-1.5,
            loudnessRange=8,
        ),
    )
    selection = dict(
        method=method,
        catalog_revision=catalog["revision"],
        track_id=actual["id"],
        segment_id=segment_id if method == "download" else "bundled-main",
        title=actual["title"],
        bpm=actual.get("bpm"),
        bpmSource=actual.get("bpm_source"),
        reason=reason,
        requested_track=track_id,
        requested_segment=segment_id,
        retrieval_notice=failure,
        user_approved=actual.get("review", {}).get("user_approved", False),
    )
    if method == "bundled-audio":
        selection["segment_id"] = segment_id
    selection["use"] = use or "unspecified"
    selection["license_scope"] = sorted(allowed_uses(actual))
    records = [
        x
        for x in feedback(feedback_path)["records"]
        if x["track_id"] == actual["id"]
        and x.get("segment_id", "main") == ("main" if method == "bundled-fallback" else segment_id)
    ]
    if records:
        selection["user_approved"] = records[-1]["status"] == "approved"
    soundtrack["selection"] = selection
    # Music is the only mutable part of this operation.
    assert {k: v for k, v in plan.items() if k not in {"audio", "soundtrack"}} == {
        k: v for k, v in original.items() if k not in {"audio", "soundtrack"}
    }
    if is_structured:
        result = copy.deepcopy(canonical)
        music = result["global"]["music"]
        track.setdefault("id", "bgm-main")
        music["tracks"] = plan["audio"]
        music["soundtrack"] = plan["soundtrack"]
        music["needsBeatReview"] = bool(
            music.get("beatMaps")
            or any(c.get("sync") == "beat" for c in music.get("transitions", []))
        )
        plan = result
    write_json(out, plan)
    report = dict(
        selection=selection,
        source_plan_sha256=digest(plan_file),
        audio_sha256=sha,
        audio_seconds=audio_seconds(src),
        video_seconds=length,
        catalog_notices=catalog.get("notices", []),
    )
    write_json(out.with_suffix(".music.json"), report)
    out.with_suffix(".music-credits.txt").write_text(
        actual["credit"]
        + "\n"
        + actual["source"]
        + "\n"
        + actual["license"]["url"]
        + "\n"
        + changes
        + "\n",
        encoding="utf-8",
    )
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path)
    p.add_argument("--catalog-url", default=os.environ.get("SHORT_VIDEO_MUSIC_CATALOG_URL"))
    p.add_argument("--offline", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)
    q = sub.add_parser("list")
    q.add_argument("--scene", choices=["outfit", "travel", "food", "emotion"])
    q.add_argument("--mood", action="append", default=[])
    q.add_argument("--feedback", type=Path)
    q.add_argument("--limit", type=int, default=16)
    q.add_argument("--use", choices=sorted(USES))
    q.add_argument("--include-restricted", action="store_true")
    q = sub.add_parser("resolve")
    q.add_argument("plan", type=Path)
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--track", required=True)
    q.add_argument("--segment", default="main")
    q.add_argument("--reason", required=True)
    q.add_argument("--cache", type=Path)
    q.add_argument("--fallback-track")
    q.add_argument("--replace-bgm", action="store_true")
    q.add_argument("--feedback", type=Path)
    q.add_argument("--use", choices=sorted(USES))
    q = sub.add_parser("feedback")
    q.add_argument("--file", type=Path, required=True)
    q.add_argument("--track", required=True)
    q.add_argument("--segment", default="main")
    q.add_argument("--status", choices=["approved", "rejected"], required=True)
    q.add_argument("--reason", required=True)
    a = p.parse_args()
    catalog = load_catalog(override=a.catalog, remote_url=a.catalog_url, offline=a.offline)
    if a.command == "list":
        result = dict(
            revision=catalog["revision"],
            notices=catalog["notices"],
            candidates=candidates(
                catalog, a.scene, a.mood, a.feedback, a.use, a.include_restricted
            )[: a.limit],
        )
    elif a.command == "resolve":
        result = resolve(
            a.plan,
            a.out,
            a.track,
            a.segment,
            a.reason,
            catalog=catalog,
            cache=a.cache,
            offline=a.offline,
            fallback_track=a.fallback_track,
            replace_bgm=a.replace_bgm,
            feedback_path=a.feedback,
            use=a.use,
        )
    else:
        if not any(
            t["id"] == a.track
            and any(s["id"] == a.segment for s in t.get("segments") or [dict(id="main")])
            for t in catalog["tracks"]
        ):
            raise ValueError("Feedback must identify a real track and segment")
        result = feedback(a.file)
        result["records"].append(
            dict(track_id=a.track, segment_id=a.segment, status=a.status, reason=a.reason)
        )
        write_json(a.file, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as e:
        raise SystemExit(str(e))

"""Key- and BPM-indexed sound library facade over ``assets/sounds/``.

Scans audio files (WAV / FLAC / Opus) once into ``assets/sounds/index.json`` (lightweight metadata,
~100 KB). Runtime selection is deterministic (seeded) and picks in-key assets
with relative major/minor fallback so transitions, cue stingers, pad beds, and
bridge loops sit cleanly with the surrounding BGM.
"""

import hashlib
import json
import re
import subprocess
import wave
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

SOUNDS_DIR = Path(__file__).resolve().parents[2] / "assets" / "sounds"
INDEX_PATH = SOUNDS_DIR / "index.json"
CACHE_DIR = Path.home() / ".cache" / "rhythm-chart" / "sounds"
RATE = 44100

CANONICAL_KEYS = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
_ENHARMONIC = {
    "C": "C", "C#": "C#", "DB": "C#", "C#_DB": "C#",
    "D": "D",
    "D#": "Eb", "EB": "Eb", "D#_EB": "Eb",
    "E": "E",
    "F": "F",
    "F#": "F#", "GB": "F#", "F#_GB": "F#",
    "G": "G",
    "G#": "Ab", "AB": "Ab", "G#_AB": "Ab",
    "A": "A",
    "A#": "Bb", "BB": "Bb", "A#_BB": "Bb",
    "B": "B",
}

_BPM_RE = re.compile(r"(\d{2,3})\s*bpm", re.IGNORECASE)


@dataclass(frozen=True)
class SoundEntry:
    id: str
    role: str            # transition | bed | sting | loop | drum
    family: str          # slug e.g. "vocal-cadence", "reverse-piano", "thumping-pulse"
    mode: str            # major | minor | both
    key: str | None      # normalized to CANONICAL_KEYS or None
    bpm: float | None
    seconds: float
    path: str            # relative POSIX path under SOUNDS_DIR


def normalize_key(raw):
    """Normalize a key token like ``A#_Bb``, ``A#m_Bbm``, ``Am``, or ``Eb`` into ``CANONICAL_KEYS``."""
    if not raw:
        return None
    cleaned = str(raw).strip().replace("♭", "b").replace("♯", "#")
    token = cleaned.split()[0]
    if token.upper() in _ENHARMONIC:
        return _ENHARMONIC[token.upper()]
    # Handle minor suffixes ("Am", "F#m_Gbm") and reversed enharmonic pairs ("Bb_A#").
    parts = [re.sub(r"m$", "", p, flags=re.IGNORECASE).upper() for p in token.split("_")]
    for part in parts:
        if part in _ENHARMONIC:
            return _ENHARMONIC[part]
    return None


def relative_key(key, mode):
    """Return ``(rel_key, rel_mode)`` for relative major/minor (e.g. G major <-> E minor)."""
    norm = normalize_key(key)
    if norm not in CANONICAL_KEYS:
        return None, mode
    idx = CANONICAL_KEYS.index(norm)
    if mode == "major":
        return CANONICAL_KEYS[(idx - 3) % 12], "minor"
    if mode == "minor":
        return CANONICAL_KEYS[(idx + 3) % 12], "major"
    return norm, mode


def _slug(text):
    # Strip Chinese parenthetical annotations and leading numbering like "7. "
    base = re.sub(r"（[^）]*）", "", text)
    base = re.split(r"\s+-\s+", base)[0]
    base = re.sub(r"^\d+\.\s*", "", base)
    base = re.sub(r"\((?:Major_Minor|Major|Minor|Major Drone|\d+bpm)\)", "", base, flags=re.IGNORECASE)
    base = re.sub(r"\b(?:Major_Minor|Major|Minor|TRANSITION|DRONE|MELODY|\d+bpm)\b", "", base, flags=re.IGNORECASE)
    base = re.sub(r"[^a-zA-Z0-9]+", "-", base).strip("-").lower()
    return base or "sound"


def _infer_role(rel_parts):
    top = rel_parts[0]
    low = top.lower()
    if "transition" in low or "ping boom" in low or "piano pings" in low:
        return "transition"
    if "pads_drones" in low or "drone" in low or "atlantic" in low or "forest" in low or "in between" in low or "into the fog" in low or "second guess" in low:
        return "bed"
    if "riffs_melodies" in low or "melody" in low:
        return "sting"
    if "rhythms" in low:
        return "loop"
    if "drums" in low:
        return "drum"
    return "bed"


def _infer_mode(text):
    low = text.lower()
    if "major_minor" in low or "大小调" in text:
        return "both"
    has_maj = "major" in low or "大调" in text
    has_min = "minor" in low or "小调" in text
    if has_maj and has_min:
        return "both"
    if has_min:
        return "minor"
    if has_maj:
        return "major"
    return "both"


def _extract_key(filename):
    stem = Path(filename).stem
    # Strip Chinese suffix in full-width parentheses
    stem_clean = re.sub(r"（[^）]*）", "", stem).strip()
    # First look for explicit parenthesized key like "(A#_Bb)" or "(G)"
    for m in re.finditer(r"\(([^)]+)\)", stem_clean):
        k = normalize_key(m.group(1))
        if k:
            return k
    # Fallback: last standalone note token at end of stem
    tokens = re.findall(r"[A-Za-z#]+(?:_[A-Za-z#]+)?", stem_clean)
    for tok in reversed(tokens):
        k = normalize_key(tok)
        if k:
            return k
    return None


def _extract_bpm(text):
    m = _BPM_RE.search(text)
    return float(m.group(1)) if m else None


def _wav_duration(path):
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return round(frames / rate, 3) if rate > 0 else 0.0
    except (OSError, wave.Error):
        try:
            from rhythm_env import find_ffprobe

            out = subprocess.run(
                [find_ffprobe(), "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            return round(float(out), 3) if out else 0.0
        except (OSError, ValueError, subprocess.CalledProcessError):
            return 0.0


AUDIO_EXTS = {".wav", ".flac", ".opus"}


def build_index(root=SOUNDS_DIR, write=True):
    """Scan ``root`` for audio assets (WAV / FLAC / Opus) and return list of ``SoundEntry``."""
    root = Path(root)
    if not root.is_dir():
        return []
    entries = []
    seen_ids = {}
    audio_files = sorted(
        p for p in root.rglob("*")
        if p.is_file() and p.suffix.lower() in AUDIO_EXTS
    )
    for wav in audio_files:
        rel = wav.relative_to(root)
        parts = rel.parts
        role = _infer_role(parts)
        family_src = parts[1] if len(parts) >= 3 else parts[0]
        family = _slug(family_src)
        joined = "/".join(parts)
        mode = _infer_mode(joined)
        key = _extract_key(wav.name)
        bpm = _extract_bpm(joined)
        seconds = _wav_duration(wav)
        if seconds <= 0:
            continue
        suffix = key or _slug(wav.stem)
        base_id = f"{role}/{family}/{suffix}"
        count = seen_ids.get(base_id, 0)
        seen_ids[base_id] = count + 1
        entry_id = base_id if count == 0 else f"{base_id}-{count + 1}"
        entries.append(SoundEntry(
            id=entry_id, role=role, family=family, mode=mode,
            key=key, bpm=bpm, seconds=seconds, path=rel.as_posix(),
        ))
    if write:
        payload = {"version": 1, "count": len(entries), "entries": [asdict(e) for e in entries]}
        (root / "index.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return entries


_INDEX_CACHE = None
_INDEX_BY_ID = None
_INDEX_BY_ROLE = None
_PCM_CACHE = {}
_CACHE_DIR_READY = False


def load_index(root=SOUNDS_DIR):
    """Load ``SoundEntry`` list from ``index.json`` (building it automatically if missing)."""
    global _INDEX_CACHE, _INDEX_BY_ID, _INDEX_BY_ROLE
    root = Path(root)
    if root == SOUNDS_DIR and _INDEX_CACHE is not None:
        return _INDEX_CACHE
    idx_file = root / "index.json"
    if not idx_file.is_file():
        entries = build_index(root, write=root.is_dir())
    else:
        raw = json.loads(idx_file.read_text(encoding="utf-8"))
        entries = [SoundEntry(**item) for item in raw.get("entries", [])]
    if root == SOUNDS_DIR:
        _INDEX_CACHE = entries
        _INDEX_BY_ID = {e.id: e for e in entries}
        by_role = {}
        for e in entries:
            by_role.setdefault(e.role, []).append(e)
        _INDEX_BY_ROLE = by_role
    return entries


def get(sound_id, *, root=SOUNDS_DIR):
    """Look up a ``SoundEntry`` by exact id (accepting optional ``sounds:`` prefix)."""
    clean = str(sound_id or "").removeprefix("sounds:")
    if Path(root) == SOUNDS_DIR:
        load_index(root)
        return _INDEX_BY_ID.get(clean)
    for entry in load_index(root):
        if entry.id == clean:
            return entry
    return None


def search(*, role=None, key=None, mode=None, family=None, bpm=None, root=SOUNDS_DIR):
    """Filter index entries by optional role, normalized key, mode, family, and BPM."""
    norm_key = normalize_key(key) if key else None
    if Path(root) == SOUNDS_DIR and role:
        load_index(root)
        pool = _INDEX_BY_ROLE.get(role, ())
    else:
        pool = load_index(root)
    out = []
    for e in pool:
        if role and e.role != role:
            continue
        if family and family.lower() not in e.family.lower():
            continue
        if norm_key and e.key != norm_key:
            continue
        if mode and e.mode not in (mode, "both"):
            continue
        if bpm is not None and (e.bpm is None or abs(e.bpm - float(bpm)) > 5.0):
            continue
        out.append(e)
    return out


def pick(role, key=None, mode="major", *, family=None, seed=0, root=SOUNDS_DIR):
    """Deterministically pick an asset matching ``role`` and ``key``/``mode`` with musical fallback."""
    if Path(root) == SOUNDS_DIR:
        load_index(root)
        entries = list(_INDEX_BY_ROLE.get(role, ()))
    else:
        entries = [e for e in load_index(root) if e.role == role]
    if not entries:
        return None
    norm_key = normalize_key(key)
    mode = "minor" if str(mode or "").lower() == "minor" else "major"
    rel_k, rel_m = relative_key(norm_key, mode) if norm_key else (None, mode)

    def _choose(pool):
        if not pool:
            return None
        digest = hashlib.sha256(f"{role}:{norm_key}:{mode}:{family}:{seed}".encode()).digest()
        idx = int.from_bytes(digest[:4], "big") % len(pool)
        return pool[idx]

    fam_pools = ([e for e in entries if family and family.lower() in e.family.lower()], entries) if family else (entries,)
    for base in fam_pools:
        if not base:
            continue
        tiers = []
        if norm_key:
            tiers.append([e for e in base if e.key == norm_key and e.mode == mode])
            tiers.append([e for e in base if e.key == norm_key and e.mode == "both"])
        if rel_k:
            tiers.append([e for e in base if e.key == rel_k and e.mode == rel_m])
            tiers.append([e for e in base if e.key == rel_k and e.mode == "both"])
        tiers.append([e for e in base if e.mode in (mode, "both")])
        tiers.append(base)
        for pool in tiers:
            chosen = _choose(pool)
            if chosen is not None:
                return chosen
    return None


def load(entry, *, rate=RATE, start=0.0, seconds=None, root=SOUNDS_DIR):
    """Decode ``entry`` to float32 stereo ``(N, 2)`` at ``rate``, cached on disk & in memory."""
    global _CACHE_DIR_READY
    if isinstance(entry, str):
        found = get(entry, root=root)
        if found is None:
            raise ValueError(f"找不到音效素材：{entry}")
        entry = found
    wav_path = Path(root) / entry.path
    if not wav_path.is_file():
        raise FileNotFoundError(f"音效文件不存在：{wav_path}")
    cache_key = hashlib.sha256(f"{entry.id}:{rate}:{start:.4f}:{seconds}".encode()).hexdigest()[:20]
    mem = _PCM_CACHE.get(cache_key)
    if mem is not None:
        return mem
    if not _CACHE_DIR_READY:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _CACHE_DIR_READY = True
    cache_file = CACHE_DIR / f"{cache_key}.f32"
    if cache_file.is_file():
        arr = np.fromfile(cache_file, dtype="<f4").reshape(-1, 2)
    else:
        from rhythm_env import find_ffmpeg

        cmd = [find_ffmpeg(), "-nostdin", "-v", "error"]
        if start > 0:
            cmd += ["-ss", f"{float(start):.4f}"]
        cmd += ["-i", str(wav_path)]
        if seconds is not None:
            cmd += ["-t", f"{float(seconds):.4f}"]
        cmd += ["-ac", "2", "-ar", str(rate), "-f", "f32le", "-"]
        raw = subprocess.run(cmd, check=True, capture_output=True).stdout
        arr = np.frombuffer(raw, dtype="<f4").copy().reshape(-1, 2)
        try:
            arr.tofile(cache_file)
        except OSError:
            pass
    if len(_PCM_CACHE) >= 64:
        _PCM_CACHE.pop(next(iter(_PCM_CACHE)))
    _PCM_CACHE[cache_key] = arr
    return arr

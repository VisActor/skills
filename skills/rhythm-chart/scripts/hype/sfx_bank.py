"""Per-event and per-component isolated SFX bank for zero-overlap NLE audition."""

import hashlib
import json
import math
import struct
from collections import OrderedDict
from pathlib import Path
from threading import Lock

import numpy as np

from hype.audio_dsp import RATE, db, soft_clip, waveform_peaks

BANK_BIN_NAME = "film-sfx-bank.bin"
BANK_INDEX_NAME = "film-sfx-bank.json"

# Tag -> (Chinese display label, semantic role: pre | transient | body | sub | tail)
SFX_PART_META = {
    # Pre / risers / whooshes
    "reverse_cymbal": ("反向镲片吸气", "pre"),
    "reverse_piano_riser": ("反向钢琴爬升", "pre"),
    "cathartic_riser": ("高潮气浪爬升", "pre"),
    "crown_riser": ("加冕气浪爬升", "pre"),
    "riser": ("噪声爬升", "pre"),
    "reverse_swell": ("反向混响涌入", "pre"),
    "dark_suckback": ("暗黑真空吸气", "pre"),
    "downlifter": ("下坠气流扫频", "pre"),
    "stereo_whoosh": ("立体声破空", "pre"),
    "whoosh": ("气流扫过", "pre"),
    "chrono_freeze_whoosh": ("时停破空", "pre"),
    "rewind_brake_whoosh": ("倒带制动气流", "pre"),
    "rewind_arrival_whoosh": ("倒带抵达破空", "pre"),
    "crown_entry_whoosh": ("榜单入场破空", "pre"),
    "crown_whoosh": ("加冕破空", "pre"),
    # Transients / metallic / mechanical
    "metal-effect": ("金属瞬态击打", "transient"),
    "ladder_metal": ("阈值金属脆响", "transient"),
    "thread_tick": ("计数机械脆响", "transient"),
    "chrono_tick": ("怀表定格滴答", "transient"),
    "rewind_shuttle_ticks": ("磁带高速倒卷", "pre"),
    "rewind_air_stop": ("倒带刹停气浪", "pre"),
    "blade_zing": ("金属刃锋划过", "transient"),
    "crackle": ("电弧噼啪", "transient"),
    "zap": ("电流冲击", "transient"),
    "glitch": ("故障切片", "transient"),
    "crunch": ("碎裂质感", "transient"),
    # Body / drums / impacts
    "war-drums": ("史诗战鼓主击", "body"),
    "war-drums-2": ("连击战鼓", "body"),
    "battle-drums": ("军鼓齐击", "body"),
    "battle_drum": ("战鼓重锤", "body"),
    "big-toms": ("低音通鼓", "body"),
    "orchestral-drums": ("管弦定音鼓", "body"),
    "punch_kick": ("紧实拳击底鼓", "body"),
    "industrial_hit": ("工业金属撞击", "body"),
    "distortion_hit": ("失真重锤", "body"),
    "percussive_hit": ("打击乐重锤", "body"),
    "summit_impact": ("峰值重锤", "body"),
    "trough_distortion_hit": ("谷底失真重锤", "body"),
    "chrono_freeze_hit": ("时停定格重击", "body"),
    "tape_brake": ("磁带急刹闷响", "body"),
    "crown_entry_impact": ("榜单登场重击", "body"),
    "crown_impact": ("王者加冕重击", "body"),
    "ladder_tom": ("阈值通鼓", "body"),
    "thread_drum": ("计数战鼓", "body"),
    "thread_kick": ("计数底鼓", "body"),
    "kick": ("合成底鼓", "body"),
    "punch": ("拳击瞬态", "body"),
    "reverb_kick": ("混响大鼓", "body"),
    # Sub / bass weight
    "ping-boom-sub": ("超低频共振", "sub"),
    "ping_boom_full": ("全频重炮冲击", "sub"),
    "ping-boom": ("重炮余震", "sub"),
    "sub_boom": ("超低频轰鸣", "sub"),
    "origin_sub_drop": ("起点低频落锚", "sub"),
    "sub_drop": ("次低音下潜", "sub"),
    "sub_impact": ("低频重击", "sub"),
    "ladder_sub": ("阈值低频重击", "sub"),
    "payoff_sub": ("结算超低音下潜", "sub"),
    "rumble": ("低频震颤", "sub"),
    # Tail / harmonic / chime / strings
    "piano_ping": ("大钢琴清音", "tail"),
    "summit_chime": ("高点水晶和弦", "tail"),
    "crown_chime": ("加冕水晶和弦", "tail"),
    "cathartic_bloom": ("释然和声绽放", "tail"),
    "strings_minor": ("小调弦乐铺底", "tail"),
    "low_haunting": ("暗黑低音氛围", "tail"),
    "shimmer": ("高频空气泛音", "tail"),
    "shimmer_glass": ("碎裂泛音余韵", "tail"),
    "glass": ("玻璃碎裂", "tail"),
    "aside_ping": ("伏笔清脆点音", "tail"),
    "icon_ping": ("徽章晶莹点音", "tail"),
    "ping": ("调性点音", "tail"),
    "chord": ("预告片铜管和弦", "tail"),
    "thread_stab": ("张力和声点刺", "tail"),
}


def part_meta(tag):
    """Return ``(zh_label, role)`` for a raw SFX layer tag."""
    key = str(tag or "").strip()
    if not key:
        return "音效层", "body"
    hit = SFX_PART_META.get(key)
    if hit is not None:
        return hit
    if key.startswith("impact(") and key.endswith(")"):
        inner = key[7:-1]
        inner_lbl = SFX_PART_META.get(inner, (inner, "body"))[0]
        return f"电影重锤 · {inner_lbl}", "body"
    if "whoosh" in key or "riser" in key or "reverse" in key or "suck" in key or "downlift" in key:
        return key, "pre"
    if "tick" in key or "metal" in key or "crackle" in key or "zap" in key or "crunch" in key:
        return key, "transient"
    if "sub" in key or "boom" in key or "rumble" in key:
        return key, "sub"
    if "chime" in key or "ping" in key or "bloom" in key or "string" in key or "shimmer" in key or "haunt" in key:
        return key, "tail"
    return key, "body"


def _encode_wav_bytes(stereo_f32, rate=RATE):
    """Encode a stereo float32 array in [-1, 1] into standard 16-bit PCM WAV bytes."""
    arr = np.asarray(stereo_f32, dtype=np.float32)
    if arr.ndim == 1:
        arr = np.stack([arr, arr], axis=1)
    pcm = np.clip(np.round(arr * 32767.0), -32768, 32767).astype("<i2")
    raw = pcm.tobytes()
    n_channels = 2
    bits = 16
    byte_rate = rate * n_channels * (bits // 8)
    block_align = n_channels * (bits // 8)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(raw),
        b"WAVE",
        b"fmt ",
        16,
        1,
        n_channels,
        rate,
        byte_rate,
        block_align,
        bits,
        b"data",
        len(raw),
    )
    return header + raw


class SfxBankWriter:
    """Deduplicated int16 PCM store for every constituent SFX layer in a film."""

    def __init__(self, rate=RATE):
        self.rate = int(rate)
        self._chunks = []
        self._offset = 0
        self._dedup = {}

    def register_blob(self, signal, n_keep=None):
        """Trim, normalize to int16, deduplicate, and return blob descriptor dict."""
        arr = np.asarray(signal, dtype=np.float32)
        if n_keep is not None and 0 < n_keep < len(arr):
            arr = arr[:n_keep]
        if len(arr) == 0:
            return None
        peak = float(np.max(np.abs(arr)))
        if peak <= 1e-6:
            return None
        channels = 2 if arr.ndim == 2 else 1
        step = max(1, len(arr) // 512)
        sig_hash = hashlib.blake2b(
            np.ascontiguousarray(arr[::step]).tobytes(),
            digest_size=12,
        ).hexdigest()
        key = (arr.shape, round(peak, 6), sig_hash)
        cached = self._dedup.get(key)
        if cached is not None:
            return cached

        scale = peak / 32767.0
        inv = 32767.0 / peak
        pcm = np.clip(np.round(arr * inv), -32768, 32767).astype("<i2")
        raw = pcm.tobytes()
        desc = {
            "offset": self._offset,
            "frames": int(len(arr)),
            "channels": channels,
            "scale": round(scale, 9),
        }
        self._chunks.append(raw)
        self._offset += len(raw)
        self._dedup[key] = desc
        return desc

    def write(self, bin_path, index_path, events):
        """Flush binary PCM bank and JSON event/part index to disk."""
        bin_path = Path(bin_path)
        index_path = Path(index_path)
        with bin_path.open("wb") as stream:
            for chunk in self._chunks:
                stream.write(chunk)
        ev_map = {}
        part_map = {}
        for ev in events:
            eid = str(ev["id"])
            part_ids = []
            for p in ev.get("parts") or ():
                pid = str(p["pid"])
                part_ids.append(p["pid"])
                bank_rec = p.get("_bank")
                if bank_rec is not None:
                    part_map[pid] = bank_rec
            ev_entry = {
                "from": ev["from"],
                "to": ev["to"],
                "parts": part_ids,
            }
            if ev.get("_mixBank") is not None:
                ev_entry["mixPart"] = ev["_mixBank"]
            ev_map[eid] = ev_entry
        payload = {"rate": self.rate, "events": ev_map, "parts": part_map}
        index_path.write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )


def mini_part_waveform(signal, bins=28):
    """Return compact 0..100 integer waveform peaks for a single SFX part."""
    if signal is None or len(signal) == 0:
        return []
    return waveform_peaks(signal, bins=min(bins, max(1, len(signal))))


_INDEX_CACHE = OrderedDict()
_INDEX_LOCK = Lock()


def _load_bank_index(bank_dir):
    idx_path = Path(bank_dir) / BANK_INDEX_NAME
    if not idx_path.is_file():
        return None
    mtime = idx_path.stat().st_mtime_ns
    key = (str(idx_path), mtime)
    with _INDEX_LOCK:
        cached = _INDEX_CACHE.get(key)
        if cached is not None:
            _INDEX_CACHE.move_to_end(key)
            return cached
    data = json.loads(idx_path.read_text(encoding="utf-8"))
    with _INDEX_LOCK:
        _INDEX_CACHE[key] = data
        _INDEX_CACHE.move_to_end(key)
        while len(_INDEX_CACHE) > 12:
            _INDEX_CACHE.popitem(last=False)
    return data


def _read_part_stereo(bin_stream, rec):
    """Read one part record from ``bin_stream`` and apply gain + stereo pan."""
    frames = int(rec["frames"])
    channels = int(rec["channels"])
    scale = float(rec["scale"])
    gain = float(rec.get("gain", 1.0))
    pan = float(rec.get("pan", 0.0))
    bin_stream.seek(int(rec["offset"]))
    raw = bin_stream.read(frames * channels * 2)
    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) * (scale * gain)
    if channels == 2:
        return arr.reshape((-1, 2))
    left = math.cos((pan + 1.0) * math.pi / 4.0) * 1.414
    right = math.sin((pan + 1.0) * math.pi / 4.0) * 1.414
    return np.stack([arr * left, arr * right], axis=1)


def render_bank_wav(bank_dir, *, event_id=None, part_id=None, part_ids=None):
    """Render an isolated single SFX event (or custom layer subset) or single part as WAV bytes."""
    bank_dir = Path(bank_dir)
    bin_path = bank_dir / BANK_BIN_NAME
    index = _load_bank_index(bank_dir)
    if index is None or not bin_path.is_file():
        return None
    rate = int(index.get("rate") or RATE)
    stem_gain = db(0.5)

    with bin_path.open("rb") as bin_stream:
        if part_id is not None:
            rec = (index.get("parts") or {}).get(str(part_id))
            if rec is None:
                return None
            stereo = _read_part_stereo(bin_stream, rec)
            out = soft_clip(stereo * stem_gain)
            return _encode_wav_bytes(out, rate=rate)

        if event_id is not None:
            ev = (index.get("events") or {}).get(str(event_id))
            if ev is None:
                return None
            # When playing the full unmodified event and an exact pre-mixed nonlinear buffer exists (e.g. cascade), use it.
            if part_ids is None and ev.get("mixPart") is not None:
                stereo = _read_part_stereo(bin_stream, ev["mixPart"])
                out = soft_clip(stereo * stem_gain)
                return _encode_wav_bytes(out, rate=rate)

            all_pids = list(ev.get("parts") or ())
            if part_ids is not None:
                allowed = {int(pid) for pid in part_ids}
                chosen_pids = [pid for pid in all_pids if int(pid) in allowed]
            else:
                chosen_pids = all_pids
            parts_map = index.get("parts") or {}
            recs = [parts_map[str(pid)] for pid in chosen_pids if str(pid) in parts_map]
            if not recs:
                # Return a tiny 50ms silence WAV so muted-all playback degrades gracefully.
                return _encode_wav_bytes(np.zeros((int(0.05 * rate), 2), dtype=np.float32), rate=rate)

            base_t = float(ev["from"])
            end_t = max(float(ev["to"]), max(float(r["at"]) + int(r["frames"]) / rate for r in recs))
            n_total = max(int(0.05 * rate), int(math.ceil((end_t - base_t) * rate)) + 64)
            buf = np.zeros((n_total, 2), dtype=np.float32)
            for rec in recs:
                stereo = _read_part_stereo(bin_stream, rec)
                start = int(round((float(rec["at"]) - base_t) * rate))
                if start < 0:
                    stereo = stereo[-start:]
                    start = 0
                end = min(n_total, start + len(stereo))
                if end > start:
                    buf[start:end] += stereo[: end - start]
            out = soft_clip(buf * stem_gain)
            return _encode_wav_bytes(out, rate=rate)
    return None

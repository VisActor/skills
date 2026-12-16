"""Compact deterministic offline HTML packer for Hype films.

Shrinks standalone offline HTML artifacts by ~60–65% without losing a single feature:
  1. HTML-safe Base122 (1.143x overhead vs Base64 1.333x; forbids <, \\0, \\r, \\n, ", \\).
  2. Lossless delta-day & scaled-integer delta OHLC series compaction + sparse synthetic flags.
  3. Deterministic gzip-9 (mtime=0) compression of non-audio JSON payload & JS runtime.
  4. Safe CSS/HTML whitespace minification on the player template.
"""

import datetime
import gzip
import json
import re
from base64 import b64decode
from functools import lru_cache

import numpy as np

# 6 forbidden 7-bit ASCII values: \0, \n, \r, ", <, \
# Escaping '<' makes '</script>' impossible; escaping '\r' and '\n' prevents HTML5 newline normalization.
ILLEGAL = (0, 10, 13, 34, 60, 92)
_ILL_MAP = np.full(128, -1, dtype=np.int16)
for _i, _v in enumerate(ILLEGAL):
    _ILL_MAP[_v] = _i
_POW7 = np.array([64, 32, 16, 8, 4, 2, 1], dtype=np.uint8)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATA_IMG_RE = re.compile(r"^data:image/([a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)$")
_EPOCH_ORD = datetime.date(1970, 1, 1).toordinal()

# ~460-byte inline bootstrapper: exposes window.__hypePack = {b122, gz}, decompresses #runtime & executes it.
_BOOTSTRAP_JS = (
    "(()=>{"
    "const I=[0,10,13,34,60,92];"
    "const b122=s=>{"
    "const n=s.length,o=new Uint8Array(Math.ceil(n*7/4)+2);"
    "let a=0,b=0,k=0;"
    "const p=v=>{a=(a<<7)|v;b+=7;if(b>=8){b-=8;o[k++]=(a>>b)&255;}};"
    "for(let i=0;i<n;i++){const c=s.charCodeAt(i);if(c<128)p(c);else{const v=c-256,x=v>>7,l=v&127;if(x===6)p(I[l]);else{p(I[x]);p(l);}}}"
    "return o.subarray(0,k);};"
    "const gz=async u=>new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream('gzip'))).text();"
    "window.__hypePack={b122,gz};"
    "const r=document.getElementById('runtime');"
    "if(r)gz(b122(r.textContent)).then(js=>{const s=document.createElement('script');s.textContent=js;document.body.append(s);})"
    ".catch(e=>{const m=document.getElementById('message');if(m){m.hidden=false;m.textContent='高燃影片初始化失败：'+e.message;}});"
    "})();"
)


def b122_encode(data: bytes) -> str:
    """Encode arbitrary ``bytes`` into HTML-safe UTF-8 Base122 (exact 1.143x byte ratio)."""
    if not data:
        return ""
    arr = np.frombuffer(data, dtype=np.uint8)
    n_bytes = len(arr)
    full_groups = n_bytes // 7
    rem_bytes = n_bytes - full_groups * 7

    if full_groups:
        g = arr[:full_groups * 7].reshape(full_groups, 7)
        c_full = np.empty((full_groups, 8), dtype=np.uint8)
        c_full[:, 0] = g[:, 0] >> 1
        c_full[:, 1] = ((g[:, 0] & 0x01) << 6) | (g[:, 1] >> 2)
        c_full[:, 2] = ((g[:, 1] & 0x03) << 5) | (g[:, 2] >> 3)
        c_full[:, 3] = ((g[:, 2] & 0x07) << 4) | (g[:, 3] >> 4)
        c_full[:, 4] = ((g[:, 3] & 0x0F) << 3) | (g[:, 4] >> 5)
        c_full[:, 5] = ((g[:, 4] & 0x1F) << 2) | (g[:, 5] >> 6)
        c_full[:, 6] = ((g[:, 5] & 0x3F) << 1) | (g[:, 6] >> 7)
        c_full[:, 7] = g[:, 6] & 0x7F
        chunks = c_full.ravel()
    else:
        chunks = None

    if rem_bytes:
        tail_bits = np.unpackbits(arr[full_groups * 7:])
        pad_rem = len(tail_bits) % 7
        if pad_rem:
            tail_bits = np.concatenate([tail_bits, np.zeros(7 - pad_rem, dtype=np.uint8)])
        tail_chunks = (tail_bits.reshape(-1, 7) * _POW7).sum(axis=1, dtype=np.uint8)
        chunks = tail_chunks if chunks is None else np.concatenate([chunks, tail_chunks])

    ill_idx = _ILL_MAP[chunks]
    bad = np.flatnonzero(ill_idx >= 0)
    raw_bytes = chunks.tobytes()
    if len(bad) == 0:
        return raw_bytes.decode("ascii")
    parts = []
    pos = 0
    n = len(chunks)
    for b in bad.tolist():
        if b < pos:
            continue
        if b > pos:
            parts.append(raw_bytes[pos:b].decode("ascii"))
        idx = int(ill_idx[b])
        if b + 1 < n:
            parts.append(chr(256 + (idx << 7) + int(chunks[b + 1])))
            pos = b + 2
        else:
            parts.append(chr(256 + (6 << 7) + idx))
            pos = b + 1
    if pos < n:
        parts.append(raw_bytes[pos:].decode("ascii"))
    return "".join(parts)


def _infer_scale(arrays):
    """Find smallest power-of-10 integer scale (up to 10^6) that round-trips every float losslessly."""
    for p in (2, 3, 4, 5, 6):
        q = 10 ** p
        ok = True
        for arr in arrays:
            for v in arr:
                if abs(round(v * q) / q - v) > 1e-9:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            return q
    return None


def pack_series(raw, decimals=None):
    """Losslessly compact a rounded OHLC series dict into delta-days + integer-delta OHLC + sparse ``s``."""
    if not isinstance(raw, dict) or raw.get("v") == 2:
        return raw
    c = raw.get("c")
    if not isinstance(c, list) or len(c) < 16:
        return raw
    o, h, lows, d = raw.get("o"), raw.get("h"), raw.get("l"), raw.get("d")
    n = len(c)
    if not (isinstance(o, list) and isinstance(h, list) and isinstance(lows, list) and isinstance(d, list)):
        return raw
    if not (len(o) == len(h) == len(lows) == len(d) == n):
        return raw
    if isinstance(decimals, int) and 2 <= decimals <= 5:
        min_nz = min((abs(v) for v in c if v), default=0.0)
        if min_nz >= 1.0:
            o = [round(v, decimals) for v in o]
            h = [round(v, decimals) for v in h]
            lows = [round(v, decimals) for v in lows]
            c = [round(v, decimals) for v in c]
    q = _infer_scale((o, h, lows, c))
    if q is None:
        return raw

    packed = {k: v for k, v in raw.items() if k not in ("d", "o", "h", "l", "c", "s")}
    packed["v"] = 2
    packed["q"] = q

    if all(isinstance(s, str) and _ISO_DATE_RE.match(s) for s in d):
        ords = [datetime.date.fromisoformat(s).toordinal() - _EPOCH_ORD for s in d]
        packed["dd"] = [ords[0]] + [ords[i] - ords[i - 1] for i in range(1, n)]
    else:
        packed["d"] = d

    ci = [round(v * q) for v in c]
    oi = [round(v * q) for v in o]
    hi = [round(v * q) for v in h]
    li = [round(v * q) for v in lows]
    packed["c"] = [ci[0]] + [ci[i] - ci[i - 1] for i in range(1, n)]
    packed["o"] = [oi[0] - ci[0]] + [oi[i] - ci[i - 1] for i in range(1, n)]
    packed["h"] = [hi[i] - max(oi[i], ci[i]) for i in range(n)]
    packed["l"] = [min(oi[i], ci[i]) - li[i] for i in range(n)]

    syn = raw.get("s")
    if isinstance(syn, list):
        ones = [i for i, flag in enumerate(syn) if flag]
        if ones:
            packed["s"] = ones
    return packed


def _compact_clock(clock):
    if not isinstance(clock, dict):
        return clock
    out = dict(clock)
    if isinstance(out.get("t"), list):
        out["t"] = [round(float(v), 4) for v in out["t"]]
    if isinstance(out.get("i"), list):
        out["i"] = [round(float(v), 3) for v in out["i"]]
    if isinstance(out.get("m"), list):
        out["m"] = [round(float(v), 3) for v in out["m"]]
    return out


def _resolve_dynbar_view(view):
    raw = (view or {}).get("dynamicBar") if isinstance(view, dict) else None
    enabled = True
    top = 5
    if isinstance(raw, bool):
        enabled = raw
    elif isinstance(raw, dict):
        if raw.get("enabled") is False:
            enabled = False
        try:
            top = max(1, min(10, int(round(float(raw.get("top", 5))))))
        except (TypeError, ValueError):
            top = 5
    return enabled, top


def _compact_dynbar_snapshots(dynamic_bar, keep_n):
    raw_snaps = dynamic_bar.get("snapshots")
    if not isinstance(raw_snaps, list) or not raw_snaps:
        return raw_snaps, None
    asc = dynamic_bar.get("order") == "asc"
    dec_raw = dynamic_bar.get("decimals")
    val_dec = max(2, min(4, int(dec_raw))) if isinstance(dec_raw, int) else 2
    used_codes = set()
    pruned_snaps = []
    for snap in raw_snaps:
        if not isinstance(snap, dict) or not isinstance(snap.get("rows"), list):
            continue
        parsed = []
        for r in snap["rows"]:
            if not isinstance(r, (list, tuple)) or len(r) < 2:
                continue
            try:
                val = float(r[1])
            except (TypeError, ValueError):
                continue
            code = str(r[0])
            chg = None
            if len(r) >= 3 and r[2] is not None:
                try:
                    chg = round(float(r[2]), 2)
                except (TypeError, ValueError):
                    chg = None
            qt = None
            if len(r) >= 4 and r[3] is not None:
                try:
                    qt = round(float(r[3]), 2)
                except (TypeError, ValueError):
                    qt = None
            parsed.append((val if asc else -val, code, round(val, val_dec), chg, qt))
        parsed.sort(key=lambda item: (item[0], item[1]))
        kept = []
        for _, code, val_r, chg, qt in parsed[:keep_n]:
            used_codes.add(code)
            if qt is not None:
                kept.append([code, val_r, chg, qt])
            elif chg is not None:
                kept.append([code, val_r, chg])
            else:
                kept.append([code, val_r])
        if kept:
            pruned_snaps.append({"date": snap.get("date"), "rows": kept})
    return pruned_snaps, used_codes


def _collect_needed_icons(payload, *, has_rk: bool, dyn_enabled: bool):
    needed = set()
    rk = payload.get("ranking") if has_rk else None
    if isinstance(rk, dict):
        for e in rk.get("entries") or ():
            if isinstance(e, dict):
                k = e.get("icon") or e.get("logo")
                if k:
                    needed.add(k)
    db = payload.get("dynamicBar") if dyn_enabled else None
    if isinstance(db, dict):
        for ent in (db.get("entities") or {}).values():
            if isinstance(ent, dict):
                k = ent.get("icon") or ent.get("logo")
                if k:
                    needed.add(k)
    plan = payload.get("plan")
    if isinstance(plan, dict):
        for lst_key in ("icons", "cards"):
            for item in plan.get(lst_key) or ():
                if isinstance(item, dict) and item.get("icon"):
                    needed.add(item["icon"])
        for fb in plan.get("flashbackWindows") or ():
            if isinstance(fb, dict):
                for lst_key in ("icons", "cards"):
                    for item in fb.get(lst_key) or ():
                        if isinstance(item, dict) and item.get("icon"):
                            needed.add(item["icon"])
        for ep in plan.get("episodes") or ():
            if isinstance(ep, dict):
                for aside in ep.get("aside") or ():
                    if isinstance(aside, dict) and aside.get("icon"):
                        needed.add(aside["icon"])
    for sec in payload.get("sections") or ():
        if isinstance(sec, dict):
            for lst_key in ("icons", "cards"):
                for item in sec.get(lst_key) or ():
                    if isinstance(item, dict) and item.get("icon"):
                        needed.add(item["icon"])
    return needed


def _compact_ranking_and_dynbar(ranking, dynamic_bar, *, has_ranking_scene: bool, dyn_enabled: bool = True, dyn_top: int = 5):
    """Prune unused ranking, trim dynamicBar snapshots/entities to active Top-N+buffer, and deduplicate logoData."""
    rk_logos = (ranking.get("logoData") or {}) if isinstance(ranking, dict) else {}
    new_rk = None
    kept_rk_logos = {}

    if has_ranking_scene and isinstance(ranking, dict):
        needed_rk = {
            e.get("logo")
            for e in (ranking.get("entries") or ())
            if isinstance(e, dict) and e.get("logo")
        }
        kept_rk_logos = {k: v for k, v in rk_logos.items() if k in needed_rk}
        new_rk = dict(ranking)
        new_rk["logoData"] = kept_rk_logos

    new_db = None
    if dyn_enabled and isinstance(dynamic_bar, dict):
        keep_n = max(8, int(dyn_top or 5) + 3)
        pruned_snaps, used_codes = _compact_dynbar_snapshots(dynamic_bar, keep_n)
        raw_entities = dynamic_bar.get("entities") or {}
        if used_codes is not None and isinstance(raw_entities, dict):
            kept_entities = {k: v for k, v in raw_entities.items() if k in used_codes}
        else:
            kept_entities = raw_entities

        db_logos = dynamic_bar.get("logoData") or {}
        needed_db = {
            ent.get("logo")
            for ent in (kept_entities or {}).values()
            if isinstance(ent, dict) and ent.get("logo")
        }
        pruned_db_logos = {}
        for k in needed_db:
            if k in kept_rk_logos:
                # dynamic-bar.mjs merges series.ranking.logoData + dynamicBar.logoData; skip duplicate!
                continue
            val = db_logos.get(k) or rk_logos.get(k)
            if val is not None:
                pruned_db_logos[k] = val
        new_db = dict(dynamic_bar)
        if pruned_snaps is not None:
            new_db["snapshots"] = pruned_snaps
        if isinstance(raw_entities, dict):
            new_db["entities"] = kept_entities
        new_db["logoData"] = pruned_db_logos

    return new_rk, new_db


def _compact_payload(payload):
    """Return a non-mutating compact payload with series/logos/floats compacted and soundtrack extracted."""
    out = dict(payload)
    soundtrack = out.pop("soundtrack", None)
    is_v2 = out.get("version", 1) >= 2
    dyn_enabled, dyn_top = _resolve_dynbar_view(out.get("view"))

    if isinstance(out.get("intensity"), list):
        out["intensity"] = [round(float(v), 4) for v in out["intensity"]]
    if isinstance(out.get("beats"), list):
        out["beats"] = [
            [round(float(b[0]), 4), int(b[1]), round(float(b[2]), 3)] if isinstance(b, (list, tuple)) and len(b) >= 3 else b
            for b in out["beats"]
        ]

    if is_v2 and isinstance(out.get("series"), dict):
        sections = out.get("sections") or ()
        ranking_series_ids = {
            (s.get("series") or "main")
            for s in sections
            if isinstance(s, dict) and s.get("mode") == "ranking"
        }
        packed_series = {}
        for k, v in out["series"].items():
            dec = ((v.get("meta") or {}).get("decimals") if isinstance(v, dict) else None)
            pv = pack_series(v, decimals=dec)
            if isinstance(pv, dict) and (pv.get("ranking") or pv.get("dynamicBar")):
                pv = dict(pv)
                new_rk, new_db = _compact_ranking_and_dynbar(
                    pv.get("ranking"), pv.get("dynamicBar"),
                    has_ranking_scene=(k in ranking_series_ids),
                    dyn_enabled=dyn_enabled,
                    dyn_top=dyn_top,
                )
                pv["ranking"] = new_rk
                pv["dynamicBar"] = new_db
            packed_series[k] = pv
        out["series"] = packed_series
        if isinstance(sections, list):
            out["sections"] = [
                ({**s, "clock": _compact_clock(s["clock"])} if isinstance(s, dict) and "clock" in s else s)
                for s in sections
            ]
    else:
        if isinstance(out.get("series"), dict):
            dec = (out.get("meta") or {}).get("decimals") if isinstance(out.get("meta"), dict) else None
            out["series"] = pack_series(out["series"], decimals=dec)
        plan = out.get("plan")
        has_rk = bool(isinstance(plan, dict) and plan.get("rankingWindows"))
        if out.get("ranking") is not None or out.get("dynamicBar") is not None:
            new_rk, new_db = _compact_ranking_and_dynbar(
                out.get("ranking"), out.get("dynamicBar"),
                has_ranking_scene=has_rk,
                dyn_enabled=dyn_enabled,
                dyn_top=dyn_top,
            )
            out["ranking"] = new_rk
            out["dynamicBar"] = new_db
        if isinstance(out.get("icons"), dict):
            needed_icons = _collect_needed_icons(out, has_rk=has_rk, dyn_enabled=dyn_enabled)
            out["icons"] = {k: v for k, v in out["icons"].items() if k in needed_icons}
        if isinstance(plan, dict):
            p_copy = dict(plan)
            if "clock" in p_copy:
                p_copy["clock"] = _compact_clock(p_copy["clock"])
            if isinstance(p_copy.get("flashbackWindows"), list):
                p_copy["flashbackWindows"] = [
                    ({**fb, "clock": _compact_clock(fb["clock"])} if isinstance(fb, dict) and "clock" in fb else fb)
                    for fb in p_copy["flashbackWindows"]
                ]
            out["plan"] = p_copy
    return out, soundtrack


def _extract_binary_logos(compact):
    """Pull base64 image data URIs out of JSON into a deduplicated raw-binary table for direct Base122 embedding."""
    seen = {}
    index = []
    chunks = []

    def strip_map(ld):
        if not isinstance(ld, dict) or not ld:
            return ld
        bin_keys = []
        inline = {}
        for k, v in ld.items():
            if not isinstance(v, str):
                inline[k] = v
                continue
            m = _DATA_IMG_RE.match(v)
            if not m:
                inline[k] = v
                continue
            if k not in seen:
                try:
                    raw = b64decode(m.group(2))
                except Exception:
                    inline[k] = v
                    continue
                seen[k] = len(index)
                index.append([k, m.group(1), len(raw)])
                chunks.append(raw)
            bin_keys.append(k)
        if not bin_keys:
            return ld
        new_ld = dict(inline)
        new_ld["_bin"] = bin_keys
        return new_ld

    def strip_holder(holder):
        if not isinstance(holder, dict):
            return holder
        ld = holder.get("logoData")
        if not isinstance(ld, dict) or not ld:
            return holder
        new_ld = strip_map(ld)
        if new_ld is ld:
            return holder
        out_h = dict(holder)
        out_h["logoData"] = new_ld
        return out_h

    if isinstance(compact.get("icons"), dict) and compact["icons"]:
        compact["icons"] = strip_map(compact["icons"])

    is_v2 = compact.get("version", 1) >= 2
    if is_v2 and isinstance(compact.get("series"), dict):
        new_series = {}
        for k, v in compact["series"].items():
            if isinstance(v, dict) and (v.get("ranking") or v.get("dynamicBar") or v.get("icons")):
                nv = dict(v)
                if nv.get("icons"):
                    nv["icons"] = strip_map(nv["icons"])
                if nv.get("ranking"):
                    nv["ranking"] = strip_holder(nv["ranking"])
                if nv.get("dynamicBar"):
                    nv["dynamicBar"] = strip_holder(nv["dynamicBar"])
                new_series[k] = nv
            else:
                new_series[k] = v
        compact["series"] = new_series
    else:
        if compact.get("ranking"):
            compact["ranking"] = strip_holder(compact["ranking"])
        if compact.get("dynamicBar"):
            compact["dynamicBar"] = strip_holder(compact["dynamicBar"])
    return index, b"".join(chunks)


def _minify_css(css: str) -> str:
    css = re.sub(r"/\*[\s\S]*?\*/", "", css)
    css = re.sub(r"\s+", " ", css)
    css = re.sub(r"\s*([{};:,>~])\s*", r"\1", css)
    css = css.replace(";}", "}")
    return css.strip()


def _minify_html_head_body(html: str) -> str:
    html = re.sub(r"<style>([\s\S]*?)</style>", lambda m: f"<style>{_minify_css(m.group(1))}</style>", html)
    html = re.sub(r"<!--(?!\s*HYPE_PAYLOAD\s*-->)[\s\S]*?-->", "", html)
    lines = [line.strip() for line in html.splitlines() if line.strip()]
    return "".join(lines)


@lru_cache(maxsize=4)
def _cached_template_parts(template_path_str, mtime_ns):
    from pathlib import Path
    raw = Path(template_path_str).read_text(encoding="utf-8")
    payload_tag = '<script id="payload" type="application/json"><!-- HYPE_PAYLOAD --></script>'
    runtime_tag = "<script>/* HYPE_RUNTIME */</script>"
    before_p, rest = raw.split(payload_tag, 1)
    between, after_r = rest.split(runtime_tag, 1)
    return _minify_html_head_body(before_p), _minify_html_head_body(between), _minify_html_head_body(after_r)


@lru_cache(maxsize=4)
def _cached_runtime_gz122(runtime_path_str, mtime_ns):
    from pathlib import Path
    raw = Path(runtime_path_str).read_bytes()
    return b122_encode(gzip.compress(raw, compresslevel=9, mtime=0))


def build_packed_html(template_path, runtime_path, payload):
    """Build deterministic, minified, Base122+gzip-9 packed standalone HTML string."""
    t_stat = template_path.stat()
    r_stat = runtime_path.stat()
    before_p, between, after_r = _cached_template_parts(str(template_path), t_stat.st_mtime_ns)
    runtime_gz122 = _cached_runtime_gz122(str(runtime_path), r_stat.st_mtime_ns)

    compact, soundtrack = _compact_payload(payload)
    logo_index, logo_bytes = _extract_binary_logos(compact)
    json_bytes = json.dumps(compact, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    payload_gz122 = b122_encode(gzip.compress(json_bytes, compresslevel=9, mtime=0))

    parts = [
        before_p,
        f'<script id="payload" type="application/octet-stream" data-enc="gz122">{payload_gz122}</script>',
    ]
    if logo_index and logo_bytes:
        idx_json = json.dumps(logo_index, ensure_ascii=False, separators=(",", ":")).replace("'", "&#39;")
        parts.append(f"<script id=\"logos\" type=\"application/octet-stream\" data-index='{idx_json}'>{b122_encode(logo_bytes)}</script>")
    if isinstance(soundtrack, dict) and (soundtrack.get("_html_bytes") or soundtrack.get("data")):
        mime = str(soundtrack.get("mime") or "audio/mp4").replace('"', "")
        pre = ' data-premastered="1"' if soundtrack.get("premastered") else ""
        audio_raw = soundtrack["_html_bytes"] if soundtrack.get("_html_bytes") else b64decode(soundtrack["data"])
        audio_b122 = b122_encode(audio_raw)
        parts.append(f'<script id="soundtrack" type="application/octet-stream" data-mime="{mime}"{pre}>{audio_b122}</script>')
    parts.append(between)
    parts.append(f'<script id="runtime" type="application/octet-stream">{runtime_gz122}</script>')
    parts.append(f"<script>{_BOOTSTRAP_JS}</script>")
    parts.append(after_r)
    return "".join(parts)

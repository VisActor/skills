"""Automatic 2–4 chapter narrative planner for continuous multi-BGM rhythm charts.

Given any price series, its factual features, and a primary track:
  - Short clips (explicit clip or <= 65 s) or short series (< 80 bars): 1 continuous act.
  - Long full-length films: 2 to 4 unified chapters (max 4), split on genuine market
    structural turns (deepest drawdown trough, landmark peak reclaim, major crisis crash),
    paired with phrase-driven BGM arcs (buildup -> sustained climax -> breakdown hold) of
    cohesive tempo/energy, distinct chart-narrative camera modes, and boundary climax holds.
"""

import math
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace as dc_replace
from datetime import date
from itertools import product
from pathlib import Path

from hype import episodes as episodes_mod
from hype import features as features_mod
from hype import stitch as stitch_mod
from hype.dataset import normalize_threads
from hype.features import _years_months
from hype.icons import is_brand_icon, resolve_event_icon
from hype.ranking import validate_ranking_entries

DEFAULT_TRACK_ASSIGN = "mood"
TRACK_ASSIGN_MODES = ("mood", "order")
MAX_CHAPTER_COUNT = 6

CHAPTER_CAMERAS = OrderedDict([
    ("flashback", "倒叙开场"),
    ("macro", "宏观全景"),
    ("quest", "悬顶回望"),
    ("follow", "近景追击"),
    ("close", "高压特写"),
    ("climb", "中景推进"),
    ("breakout", "主升突破"),
    ("pullback", "拉远回望"),
    ("ranking", "榜单落幕"),
])

ROLE_PREF = {
    "flashback": ("phonk", "edm", "outro"),
    "crash": ("phonk", "edm"),
    "rebuild": ("edm", "phonk"),
    "rise": ("edm", "phonk"),
    "triumph": ("edm", "phonk"),
    "ranking": ("outro", "edm", "phonk"),
}

HYPE_OUTRO_TRACKS = ("mortals", "royalty", "heroes-tonight", "invincible", "symbolism")


def _default_ranking_section(tid):
    """Return the signature climax/crown section for a ranking-outro track."""
    if not isinstance(tid, str) or not tid:
        return None
    from rhythm_catalogue import CATALOGUE
    secs = (CATALOGUE.get("music") or {}).get(tid, {}).get("sections") or []
    if not isinstance(secs, list) or not secs:
        return None
    for sec in secs:
        if isinstance(sec, dict) and sec.get("crown"):
            return sec
    climaxes = [s for s in secs if isinstance(s, dict) and s.get("mood") == "climax"]
    if climaxes:
        return max(climaxes, key=lambda s: float(s.get("energy") or 0.0))
    return secs[-1] if isinstance(secs[-1], dict) else None


def _pick_default_outro_track(used_tracks=()):
    """Choose an energetic NCS climax anthem for ranking-outro slots."""
    from rhythm_catalogue import CATALOGUE, TRACKS
    used = {t for t in (used_tracks or ()) if isinstance(t, str) and t}
    for tid in HYPE_OUTRO_TRACKS:
        if tid in TRACKS and tid not in used:
            return tid
    for tid in HYPE_OUTRO_TRACKS:
        if tid in TRACKS:
            return tid
    for tid, entry in (CATALOGUE.get("music") or {}).items():
        if tid in TRACKS and entry.get("category") == "outro":
            return tid
    return None


def _ranking_summary(series):
    rk = getattr(series, "ranking", None)
    if not isinstance(rk, dict) or not rk.get("entries"):
        return None
    return {
        "title": rk.get("title") or series.title,
        "metric": rk.get("metric") or "",
        "scope": rk.get("scope") or "",
        "unit": rk.get("unit") or "",
        "count": len(rk["entries"]),
        "tiers": list(rk.get("tiers") or ()),
    }


def prepare_chapter_inputs(series, feats, *, duration=170.0):
    """Enrich a shallow copy of ``series`` with optional ``chapters`` milestones from evidence JSON.

    Leaves the caller's ``series`` and ``feats`` untouched so legacy single-track plans
    stay byte-for-byte identical.
    """
    overlay = getattr(series, "chapters", None)
    if not isinstance(overlay, dict) or not (overlay.get("events") or overlay.get("promotions")):
        return series, feats
    promotions = overlay.get("promotions") or {}
    events = [dict(ev) for ev in (series.events or ())]
    existing_ids = set()
    for ev in events:
        eid = ev.get("id")
        if eid:
            existing_ids.add(eid)
        promo = promotions.get(eid)
        if promo:
            if "tier" in promo:
                ev["tier"] = int(promo["tier"])
            if "weight" in promo:
                ev["weight"] = float(promo["weight"])
            if "title" in promo:
                ev["title"] = str(promo["title"])[:28]
            if "summary" in promo:
                ev["summary"] = str(promo["summary"])[:68]
            if "icon" in promo and is_brand_icon(promo["icon"], getattr(series, "icons", None)):
                ev["icon"] = str(promo["icon"])[:32]
            if "brand" in promo:
                ev["brand"] = str(promo["brand"])[:24]
            if "iconColor" in promo:
                ev["iconColor"] = str(promo["iconColor"])[:16]
    first_day, last_day = series.dates[0], series.dates[-1]
    for raw in overlay.get("events") or ():
        eid = raw.get("id")
        day = raw.get("time")
        if not eid or eid in existing_ids or not day or day < first_day or day > last_day:
            continue
        item = {
            "id": eid,
            "i": series.index_of(day),
            "date": day,
            "title": str(raw.get("title", ""))[:28],
            "summary": str(raw.get("summary", ""))[:68],
            "tier": max(1, min(3, int(raw.get("tier", 3)))),
        }
        resolved_icon = resolve_event_icon(
            {
                "title": item["title"],
                "summary": item["summary"],
                "icon": raw.get("icon"),
                "brand": raw.get("brand"),
                "iconColor": raw.get("iconColor"),
            },
            available_icons=getattr(series, "icons", None),
        )
        if resolved_icon["icon"]:
            item["icon"] = resolved_icon["icon"]
        if resolved_icon["brand"]:
            item["brand"] = resolved_icon["brand"]
        if raw.get("iconColor"):
            item["iconColor"] = str(raw["iconColor"]).strip()[:16]
        if "weight" in raw:
            item["weight"] = float(raw["weight"])
        events.append(item)
        existing_ids.add(eid)
    threads = list(getattr(series, "threads", None) or ())
    if not threads and overlay.get("threads"):
        threads = normalize_threads(overlay.get("threads"), series)
    enriched = dc_replace(series, events=events, threads=threads)
    enriched_feats = features_mod.analyse(enriched, duration=float(duration or 170.0))
    return enriched, enriched_feats


def _chase_chapter_count(series, total_duration=None, primary_clip=None):
    n_bars = len(series)
    if primary_clip is not None:
        return 1
    if total_duration is not None and total_duration <= 65.0:
        return 1
    if n_bars < 280:
        return 1
    if n_bars < 1150:
        return 2
    if n_bars < 2800:
        return 3
    return 4


def _target_chapter_count(series, total_duration=None, primary_clip=None, *, include_bookends=True):
    n_bars = len(series)
    if primary_clip is not None:
        return 1
    if total_duration is not None and total_duration <= 65.0:
        return 1
    if n_bars < 24:
        return 1
    c_cnt = _chase_chapter_count(series, total_duration=total_duration, primary_clip=primary_clip)
    if not include_bookends:
        return c_cnt
    return min(MAX_CHAPTER_COUNT, c_cnt + 2)


def _default_camera_hints(series, chapter_count, *, include_bookends=True, custom_bounds=None):
    """Return default per-chapter camera hints with opening ``flashback`` and closing ``ranking`` bookends."""
    if not include_bookends or chapter_count <= 1:
        return [None] * chapter_count
    if custom_bounds and len(custom_bounds) == chapter_count + 1:
        raw_b = [int(round(float(v))) for v in custom_bounds]
        if all(b > a for a, b in zip(raw_b, raw_b[1:])):
            return [None] * chapter_count
    hints = [None] * chapter_count
    if len(series) >= 24:
        hints[0] = "flashback"
    if chapter_count >= 3:
        hints[-1] = "ranking"
    return hints


def _chapter_target_duration(ch_bars, total_bars, slot_role, total_acts):
    """Return an ideal chapter duration (seconds) scaled to data volume, or ``None`` for mega-series."""
    if total_bars >= 2800:
        return None
    # Scale comfortably from ~19s (tiny ~150-bar chapter) to ~32s (~900-bar chapter),
    # keeping close-up readability (~10–22 bars/s) instead of stretching small data to 2+ minutes.
    base = 17.5 + 15.0 * min(1.0, max(0.0, (ch_bars - 120) / 760.0))
    if slot_role == "finale":
        base += 4.5
    elif slot_role == "open":
        base += 1.5
    if total_acts == 2:
        base = min(33.0, max(20.0, base))
    elif total_acts == 3:
        base = min(34.0, max(21.0, base))
    return round(float(base), 2)


def _find_structural_turns(series, feats, count):
    """Pick ``count`` well-spaced, high-impact market turning points (bar indices) to split chapters.

    Prioritizes:
      1. Deepest historical drawdown trough (with its peak index for pullback & peak-hold framing)
      2. First landmark peak recovery after a deep drawdown (for a cross-chapter ceiling goal line)
      3. Major crisis crash trough (downward cascade snapped to local close minimum, e.g. 2020-03)
      4. Secondary bear bottoms; passive era boundaries are only last-resort fallbacks.
    """
    n = len(series)
    if count <= 0 or n < 60:
        return []
    # For a 2-chapter split (count == 1), keep the pivot comfortably balanced inside [24%, 76%]
    # so neither chapter is starved nor bloated.
    i_min = max(12, int(n * (0.24 if count == 1 else 0.14)))
    i_max = min(n - 15, int(n * (0.76 if count == 1 else 0.90)))
    min_sep = max(18, int(n * 0.095))

    # Calibrate drawdown thresholds to the series' own structural scale on shorter / calmer datasets
    # while leaving large multi-decade series (>= 2800 bars or >= 30% drawdown) completely unchanged.
    ep_depths = [
        float(ep.get("depth") or 0.0)
        for ep in (feats.get("episodes") or ())
        if i_min <= int(ep.get("trough", -1)) <= i_max
    ]
    max_local_dd = max(ep_depths) if ep_depths else 0.0
    if n < 2800 and 0.0 < max_local_dd < 0.30:
        min_bot_dd = max(0.08, min(0.25, max_local_dd * 0.58))
        min_crash_dd = max(0.06, min(0.16, max_local_dd * 0.45))
    else:
        min_bot_dd = 0.25
        min_crash_dd = 0.16

    # Track major cascade spans so a 2-chapter boundary avoids slicing right ahead of an iconic burst.
    big_cascades = [
        (int(c["i"]) - int(c.get("cascadeTotal", 5)) + 1, int(c["i"]))
        for c in (feats.get("candidates") or ())
        if c.get("kind") == "cascade_finisher" and int(c.get("tier", 1)) >= 4
    ]

    def _balance_bonus(idx):
        if count != 1:
            return 0.0
        frac = idx / max(1, n)
        # Reward balanced mid-series structural pivots (peak around 0.42–0.58); gently penalize near-edge cuts
        # or cuts landing right before a major cascade start.
        dist_mid = abs(frac - 0.50)
        bonus = max(-35.0, 28.0 - dist_mid * 180.0)
        for c_lo, c_hi in big_cascades:
            if 0 <= c_lo - idx <= 12:
                bonus -= 45.0
            elif c_lo < idx < c_hi:
                bonus -= 60.0
        return bonus

    pool = []
    for c in feats.get("candidates") or ():
        idx = int(c["i"])
        if not (i_min <= idx <= i_max):
            continue
        kind = c.get("kind")
        base_i = c.get("base")
        if kind == "bottom" and c.get("tier", 1) >= 4:
            depth = (1.0 - series.close[idx] / series.close[base_i]) if (base_i is not None and series.close[base_i] > 0) else 0.3
            if depth < min_bot_dd:
                continue
            score = 260.0 + depth * 120.0 + c.get("tier", 4) * 15.0 + _balance_bonus(idx)
            role = "bottom"
        elif kind == "recover" and c.get("tier", 1) >= 3:
            span = (idx - base_i) / max(1, n) if base_i is not None else 0.1
            depth = 0.0
            # For a 2-chapter split (count == 1), a recovery whose peak sits inside Chapter 1
            # cannot form a cross-chapter ceiling quest; prefer real crash/bottom pivots instead.
            intra_pen = -90.0 if (count == 1 and (base_i is None or base_i > max(12, int(n * 0.08)))) else 0.0
            score = 230.0 + span * 140.0 + c.get("tier", 3) * 15.0 + _balance_bonus(idx) + intra_pen
            role = "recover"
        elif kind == "cascade_finisher" and c.get("dir") == "down" and c.get("tier", 1) >= 4:
            # Snap downward crash cascade forward within ~15 bars to the true local close trough.
            win_hi = min(n - 12, idx + 15)
            trough_i = min(range(idx, win_hi), key=lambda k: series.close[k])
            if not (i_min <= trough_i <= i_max):
                trough_i = idx
            peak_lo = max(0, trough_i - 260)
            ref_i = max(range(peak_lo, trough_i + 1), key=lambda k: series.close[k])
            peak_p = series.close[ref_i]
            depth = (1.0 - series.close[trough_i] / peak_p) if peak_p > 0 else 0.0
            if depth < min_crash_dd:
                continue
            idx = trough_i
            base_i = ref_i
            score = 215.0 + depth * 130.0 + c.get("tier", 4) * 12.0 + _balance_bonus(idx)
            role = "crash"
        elif kind == "bottom" and c.get("tier", 1) == 3:
            depth = (1.0 - series.close[idx] / series.close[base_i]) if (base_i is not None and series.close[base_i] > 0) else 0.2
            if depth < min_bot_dd:
                continue
            score = 170.0 + depth * 90.0 + _balance_bonus(idx)
            role = "bottom"
        elif n < 2800 and kind == "crash" and c.get("dir") == "down" and c.get("tier", 1) >= 3:
            # On shorter datasets, an acute single-day shock trough (e.g. tariff shock -7.3%)
            # is often the cleanest dramatic pivot between chapters.
            win_hi = min(n - 10, idx + 8)
            trough_i = min(range(idx, win_hi), key=lambda k: series.close[k])
            if not (i_min <= trough_i <= i_max):
                trough_i = idx
            peak_lo = max(0, trough_i - min(180, n // 2))
            ref_i = max(range(peak_lo, trough_i + 1), key=lambda k: series.close[k])
            peak_p = series.close[ref_i]
            depth = (1.0 - series.close[trough_i] / peak_p) if peak_p > 0 else 0.0
            if depth < min_crash_dd:
                continue
            idx = trough_i
            base_i = ref_i
            score = 205.0 + depth * 140.0 + c.get("tier", 3) * 12.0 + _balance_bonus(idx)
            role = "crash"
        else:
            continue
        pool.append({
            "i": idx, "role": role, "score": score, "depth": depth,
            "base": base_i, "label": c.get("label", ""), "dir": c.get("dir", "down"),
        })

    # Demoted passive era boundaries as last-resort fallbacks only when no major market turns exist.
    for era in (series.eras or ())[1:]:
        idx = int(era["i0"])
        if i_min <= idx <= i_max:
            pool.append({"i": idx, "role": "era", "score": 35.0, "depth": 0.0,
                         "base": None, "label": era["label"], "dir": "up"})

    pool.sort(key=lambda x: -x["score"])

    def _recovery_spans(items):
        spans = []
        for r in items:
            if r["role"] != "recover":
                continue
            r_base = r.get("base")
            for b in items:
                if b["role"] in ("bottom", "crash") and b["i"] < r["i"]:
                    if r_base is None or r_base <= b["i"]:
                        spans.append((b["i"], r["i"]))
        return spans

    chosen = []
    for cand in pool:
        if any(lo < cand["i"] < hi for lo, hi in _recovery_spans(chosen)):
            continue
        if cand["role"] == "recover":
            r_base = cand.get("base")
            # Keep a drawdown bottom -> peak recovery quest unbroken as ONE chapter:
            # evict any intermediate turn sitting strictly inside (bottom_i, recover_i).
            for b in list(chosen):
                if b["role"] in ("bottom", "crash") and b["i"] < cand["i"] and (r_base is None or r_base <= b["i"]):
                    chosen = [x for x in chosen if not (b["i"] < x["i"] < cand["i"])]
        if all(abs(cand["i"] - prev["i"]) >= min_sep for prev in chosen):
            chosen.append(cand)
        if len(chosen) >= count:
            break

    while len(chosen) < count:
        k = len(chosen) + 1
        target_i = int(round(n * k / (count + 1)))
        target_i = max(i_min, min(i_max, target_i))
        if all(abs(target_i - prev["i"]) >= max(10, min_sep // 2) for prev in chosen):
            chosen.append({"i": target_i, "role": "split", "score": 10.0, "depth": 0.0,
                           "base": None, "label": "", "dir": "up"})
        else:
            break

    min_gap_fb = max(10, min_sep // 2)
    while len(chosen) < count:
        pts = [max(0, int(n * 0.02))] + sorted(x["i"] for x in chosen) + [n - 1]
        gaps = [(pts[j + 1] - pts[j], pts[j], pts[j + 1]) for j in range(len(pts) - 1)]
        span, g_lo, g_hi = max(gaps, key=lambda g: g[0])
        if span < min_gap_fb * 2:
            break
        mid = (g_lo + g_hi) // 2
        lo_c = max(i_min, g_lo + min_gap_fb)
        hi_c = min(i_max, g_hi - min_gap_fb)
        if lo_c > hi_c:
            break
        in_gap = [
            c for c in pool
            if lo_c <= c["i"] <= hi_c and all(abs(c["i"] - p["i"]) >= min_gap_fb for p in chosen)
        ]
        if in_gap:
            best_c = max(in_gap, key=lambda c: c["score"] - abs(c["i"] - mid) * 0.02)
            chosen.append(dict(best_c))
        else:
            target_i = max(lo_c, min(hi_c, mid))
            chosen.append({"i": target_i, "role": "split", "score": 10.0, "depth": 0.0,
                           "base": None, "label": "", "dir": "up"})

    chosen.sort(key=lambda x: x["i"])
    return chosen


def _find_intra_chapter_focus(series, feats, i0, i1):
    """Find the deepest intermediate crisis drawdown inside a long wide chapter for local camera focus."""
    if i1 - i0 < 900:
        return None
    closes = series.close
    if series.unit in features_mod.ADDITIVE_UNITS or any(v <= 0 for v in closes[i0:i1 + 1]):
        return None
    scan_lo = i0 + 160
    scan_hi = i1 - 180
    if scan_hi <= scan_lo + 40:
        return None
    best_dd = 0.0
    best_pk = i0 + 60
    best_tr = scan_lo
    run_pk = i0 + 60
    for k in range(i0 + 60, scan_hi):
        if closes[k] > closes[run_pk]:
            run_pk = k
        if k >= scan_lo and closes[run_pk] > 0:
            dd = 1.0 - closes[k] / closes[run_pk]
            if dd > best_dd:
                best_dd = dd
                best_pk = run_pk
                best_tr = k
    if best_dd < 0.30:
        return None

    # Locate the acute crash onset within ~95 bars before the trough (e.g. 2008-09-15 Lehman).
    onset_lo = max(best_pk, best_tr - 95)
    onset_cands = [
        int(c["i"]) for c in (feats.get("candidates") or ())
        if onset_lo <= int(c["i"]) <= best_tr
        and c.get("dir") == "down"
        and (c.get("tier", 1) >= 4 or (c.get("kind") == "event" and c.get("tier", 1) >= 3))
    ]
    onset_i = min(onset_cands) if onset_cands else max(best_pk, best_tr - 60)
    focus_i0 = max(i0 + 80, onset_i - 18)
    focus_i1 = min(i1 - 90, best_tr + 16)
    if focus_i1 <= focus_i0 + 12:
        return None
    yr = series.dates[best_tr][:4]
    non_invest = series.unit in features_mod.NON_INVEST_UNITS
    return {
        "i0": int(focus_i0),
        "i1": int(focus_i1),
        "peakI": int(best_pk),
        "troughI": int(best_tr),
        "depth": round(float(best_dd), 4),
        "label": f"{yr} 阶段聚焦 · 回落 -{best_dd * 100:.1f}%" if non_invest else f"{yr} 危机聚焦 · 回撤 -{best_dd * 100:.1f}%",
    }


def _format_span(series, i0, i1):
    y0, y1 = series.dates[i0][:4], series.dates[i1][:4]
    if y0 != y1:
        return f"{y0}—{y1}"
    m0, m1 = series.dates[i0][5:7], series.dates[i1][5:7]
    if m0 and m1 and m0 != m1:
        return f"{y0}.{m0}—{m1}"
    return y0


def _ranking_chapter_title(series):
    rk = getattr(series, "ranking", None) or {}
    raw = str(rk.get("title") or "").strip()
    s_title = (series.title or "").strip()
    if raw and raw != s_title:
        return raw[:36]
    return f"{s_title} · 榜单"[:36] if s_title else "榜单"


def _chapter_titles(series, i0, i1, act_idx, total_acts, turn_in=None, turn_out=None):
    """Derive crisp, documentary-style ``(title, short_title)`` from date span and era."""
    eras = series.eras or ()
    dom_era = None
    best_overlap = 0
    end_era = None
    span_bars = max(1, i1 - i0)
    for era in eras:
        ov = min(i1, era["i1"]) - max(i0, era["i0"])
        if ov > best_overlap:
            best_overlap = ov
            dom_era = era["label"]
        if era["i0"] <= i1 - 1 <= era["i1"] and ov >= max(24, span_bars * 0.22):
            end_era = era["label"]

    span = _format_span(series, i0, i1)

    # Prefer the culminating era for finale or crash-ending chapters (e.g. 1985—2002 "互联网浪潮" or 2022—2026 "AI 时代").
    is_last = (act_idx == total_acts - 1)
    prefer_end = is_last or (turn_out and turn_out["role"] in ("bottom", "crash"))
    anchor_era = end_era if (prefer_end and end_era) else (dom_era or end_era)

    if anchor_era:
        label = str(anchor_era).strip()
        title = label if (span in label or series.dates[i0][:4] in label) else f"{span} · {label}"
        return title[:36], label[:8]
    return span, span[:8]


def _key_affinity(k1, k2):
    """Harmonic compatibility score between two key dicts (same / relative / parallel / fifth)."""
    if not isinstance(k1, dict) or not isinstance(k2, dict):
        return 0.0
    t1, m1 = k1.get("tonic"), k1.get("mode")
    t2, m2 = k2.get("tonic"), k2.get("mode")
    if t1 is None or t2 is None:
        return 0.0
    if t1 == t2 and m1 == m2:
        return 12.0
    # Relative major/minor: major tonic - 3 == minor tonic (mod 12), e.g. Bb major (10) <-> G minor (7)
    if m1 == "major" and m2 == "minor" and (t1 - 3) % 12 == t2:
        return 10.0
    if m1 == "minor" and m2 == "major" and (t2 - 3) % 12 == t1:
        return 10.0
    if t1 == t2:
        return 7.0
    if (t1 - t2) % 12 in (5, 7):
        return 5.0
    return 0.0


def is_resolvable_track(tid, tracks=None):
    """Return True if ``tid`` is a built-in catalogue track, ``sounds:`` id, or existing local audio file."""
    if not isinstance(tid, str) or not tid.strip():
        return False
    if tracks is None:
        from rhythm_catalogue import TRACKS
        tracks = TRACKS
    if tid in tracks or tid.startswith("sounds:"):
        return True
    try:
        return Path(tid).is_file()
    except OSError:
        return False


def _infer_track_category(tid, info, catalogue_music):
    """Return curated catalogue category when present, else infer a compatible style from audio features."""
    cat = (catalogue_music.get(tid) or {}).get("category")
    if cat:
        return cat
    if not isinstance(info, dict):
        return "edm"
    bpm = float(info.get("bpm") or 120.0)
    key_mode = (info.get("key") or {}).get("mode") or ""
    moods = info.get("moodSections") or ()
    peak_hype = max((float(m.get("hype", m.get("energy", 0.5))) for m in moods), default=0.5)
    if bpm >= 132.0 and (key_mode == "minor" or peak_hype >= 0.78):
        return "phonk"
    if key_mode == "major" and bpm <= 130.0 and peak_hype >= 0.68:
        return "outro"
    return "edm"


def _assign_tracks_by_mood(valid_selected, chapter_roles, track_infos, *, fast_meta=False):
    """Assign selected tracks to chapters by emotional ``role`` using ``ROLE_PREF``.

    When all selected tracks share one style category, preserves the user's exact selection order.
    Otherwise finds the optimal assignment matching category mood, avoiding adjacent duplicates,
    and keeping adjacent BPM / key transitions cohesive.
    """
    from rhythm_catalogue import CATALOGUE

    act_count = len(chapter_roles)
    if act_count <= 0:
        return []
    cat_music = CATALOGUE.get("music") or {}
    for tid in valid_selected:
        if tid not in track_infos:
            if fast_meta:
                entry = cat_music.get(tid) or {}
                track_infos[tid] = {
                    "bpm": float(entry.get("bpm") or 120.0),
                    "key": None,
                    "moodSections": [],
                }
            else:
                track_infos[tid] = stitch_mod.analyze_track(tid)

    def _order_fallback():
        if len(valid_selected) >= act_count:
            return list(valid_selected[:act_count])
        return [valid_selected[i % len(valid_selected)] for i in range(act_count)]

    cats = {
        tid: (cat_music.get(tid) or {}).get("category") or ("edm" if fast_meta else _infer_track_category(tid, track_infos.get(tid), cat_music))
        for tid in valid_selected
    }
    if len(set(cats.values())) <= 1:
        return _order_fallback()

    pool_limit = 4 if act_count >= 6 else (5 if act_count == 5 else 6)
    pool = list(dict.fromkeys(valid_selected))[:pool_limit]
    pos_index = {tid: i for i, tid in enumerate(pool)}

    def _role_score(tid, role):
        pref = ROLE_PREF.get(role, ("epic", "edm", "phonk", "dark"))
        cat = cats.get(tid, "edm")
        if cat == pref[0]:
            s = 36.0
        elif len(pref) > 1 and cat == pref[1]:
            s = 18.0
        elif len(pref) > 2 and cat == pref[2]:
            s = 8.0
        else:
            s = 0.0
        info = track_infos[tid]
        if any(ms.get("mood") == "climax" and (float(ms["to"]) - float(ms["from"])) >= 12.0
               for ms in (info.get("moodSections") or ())):
            s += 4.0
        return s

    best_seq = None
    best_score = -1e18
    unique_target = min(len(pool), act_count)
    for combo in product(pool, repeat=act_count):
        if len(set(combo)) < unique_target:
            continue
        if len(pool) >= 2 and any(a == b for a, b in zip(combo, combo[1:])):
            continue
        score = sum(_role_score(tid, role) for tid, role in zip(combo, chapter_roles))
        # Reward smooth adjacent BPM / harmonic affinity and slight preference for user's initial order on ties.
        for a, b in zip(combo, combo[1:]):
            bpm_a = float(track_infos[a].get("bpm") or 120.0)
            bpm_b = float(track_infos[b].get("bpm") or 120.0)
            score -= abs(bpm_a - bpm_b) * 0.18
            score += _key_affinity(track_infos[a].get("key"), track_infos[b].get("key")) * 0.4
        score -= sum(pos_index[tid] * 0.05 * (idx + 1) for idx, tid in enumerate(combo))
        if score > best_score:
            best_score = score
            best_seq = list(combo)
    return best_seq or _order_fallback()


def _pick_track_sequence(primary_track, act_count, track_infos, selected_tracks=None, *,
                         chapter_roles=None, track_assign=DEFAULT_TRACK_ASSIGN):
    """Choose a 1..4 chapter track sequence strictly from the user's selected track(s).

    Never injects unselected catalogue songs:
      - When 1 track is selected, every chapter uses that exact track (later sliced into
        distinct, non-contiguous musical arcs with seamless chapter transitions).
      - When 2+ tracks are selected:
          * ``track_assign == "mood"`` assigns selected tracks to chapters by emotional role,
            preserving user selection order when all selected tracks share a category.
          * ``track_assign == "order"`` cycles through the user's exact selection order.
    """
    from rhythm_catalogue import TRACKS

    valid_selected = [tid for tid in (selected_tracks or ()) if is_resolvable_track(tid, TRACKS)]
    if not valid_selected and is_resolvable_track(primary_track, TRACKS):
        valid_selected = [primary_track]

    if not valid_selected:
        return [primary_track] * act_count

    for tid in dict.fromkeys(valid_selected):
        if tid not in track_infos:
            track_infos[tid] = stitch_mod.analyze_track(tid)

    if len(valid_selected) == 1 or act_count <= 1:
        return [valid_selected[0]] * act_count

    if track_assign == "mood" and chapter_roles and len(chapter_roles) == act_count:
        return _assign_tracks_by_mood(valid_selected, chapter_roles, track_infos)

    return [valid_selected[i % len(valid_selected)] for i in range(act_count)]


def _snap_near_beat(track_info, target_s, lo_s, hi_s):
    """Snap ``target_s`` to the nearest beat (preferring downbeats) strictly inside ``[lo_s, hi_s]``."""
    beats = track_info.get("beats") or ()
    downs = [float(b["at"]) for b in beats if lo_s <= float(b["at"]) <= hi_s and b.get("down")]
    if downs:
        return round(min(downs, key=lambda x: abs(x - target_s)), 6)
    any_b = [float(b["at"]) for b in beats if lo_s <= float(b["at"]) <= hi_s]
    if any_b:
        return round(min(any_b, key=lambda x: abs(x - target_s)), 6)
    return round(max(lo_s, min(hi_s, target_s)), 6)


def _snap_phrase_cut(track_info, anchor_t, target_t, lo_t, hi_t, tps=(), *, prefer_bars=8):
    """Snap a split point inside ``[lo_t, hi_t]`` to an 8-bar (or 4-bar) phrase grid anchored at ``anchor_t``.

    Prevents arbitrary mid-phrase cuts (e.g. bar 7 turnaround fills) while still preferring phrase
    boundaries that coincide with real musical turning points.
    """
    period = float(track_info.get("period") or 0.5)
    bar_s = 4.0 * period
    lo_t = float(lo_t)
    hi_t = float(hi_t)
    if hi_t <= lo_t:
        return round(stitch_mod._snap_downbeat(track_info, max(lo_t, min(hi_t, float(target_t)))), 6)

    tp_times = [
        float(tp["at"]) for tp in (tps or ())
        if tp.get("kind") in ("drop", "rhythm_shift", "mood_shift", "reentry")
    ]

    for step_bars in (prefer_bars, 4):
        step_s = step_bars * bar_s
        if step_s <= 0.5:
            continue
        k_lo = max(1, int(math.floor((lo_t - anchor_t) / step_s)) - 1)
        k_hi = max(k_lo, int(math.ceil((hi_t - anchor_t) / step_s)) + 1)
        grid_cands = []
        for k in range(k_lo, k_hi + 1):
            raw = anchor_t + k * step_s
            snapped = float(stitch_mod._snap_downbeat(track_info, raw))
            if lo_t - 0.15 <= snapped <= hi_t + 0.15:
                near_tp = any(abs(snapped - t) <= 0.45 * bar_s for t in tp_times)
                grid_cands.append((snapped, near_tp))
        if grid_cands:
            best = min(
                grid_cands,
                key=lambda item: abs(item[0] - float(target_t)) - (2.8 if item[1] else 0.0),
            )
            return round(best[0], 6)

    tp_in = [t for t in tp_times if lo_t <= t <= hi_t]
    if tp_in:
        return round(float(stitch_mod._snap_downbeat(track_info, min(tp_in, key=lambda x: abs(x - target_t)))), 6)
    return round(float(stitch_mod._snap_downbeat(track_info, max(lo_t, min(hi_t, float(target_t))))), 6)


def _extract_musical_arcs(track_info):
    """Extract self-contained high-energy climax arcs with zero mid-arc calm holes."""
    dur = float(track_info["duration"])
    period = float(track_info.get("period") or 0.5)
    bar_s = 4.0 * period
    moods = list(track_info.get("moodSections") or ())
    tps = list(track_info.get("turningPoints") or ())
    beats = list(track_info.get("beats") or ())
    drop_times = [float(tp["at"]) for tp in tps if tp.get("kind") == "drop"]

    def _arc_metrics(c0, c1, fallback_energy):
        seg_b = [b for b in beats if c0 - 0.05 <= float(b["at"]) < c1 - 0.05]
        if seg_b:
            e_mean = sum(float(b.get("energy", fallback_energy)) for b in seg_b) / len(seg_b)
            h_mean = sum(float(b.get("hype", fallback_energy)) for b in seg_b) / len(seg_b)
        else:
            e_mean = float(fallback_energy)
            h_mean = float(fallback_energy)
        starts_on_drop = any(abs(dt - c0) <= max(1.6, 3.2 * period) for dt in drop_times)
        if not starts_on_drop and beats:
            pre_b = [b for b in beats if c0 - 2.0 * bar_s - 0.05 <= float(b["at"]) < c0 - 0.05]
            post_b = [b for b in beats if c0 - 0.05 <= float(b["at"]) < c0 + 2.0 * bar_s - 0.05]
            if pre_b and post_b:
                pre_e = sum(float(b.get("energy", 0.5)) for b in pre_b) / len(pre_b)
                post_e = sum(float(b.get("energy", 0.5)) for b in post_b) / len(post_b)
                pre_h = sum(float(b.get("hype", 0.5)) for b in pre_b) / len(pre_b)
                post_h = sum(float(b.get("hype", 0.5)) for b in post_b) / len(post_b)
                if (post_e - pre_e >= 0.045 and post_e >= 0.86) or (post_h - pre_h >= 0.06 and post_h >= 0.76):
                    starts_on_drop = True
        return round(e_mean, 4), round(h_mean, 4), bool(starts_on_drop)

    # 1. Identify contiguous high-energy climax stretches (merging short energetic fills <= 4.5s).
    runs = []
    for idx, ms in enumerate(moods):
        a, b = float(ms["from"]), float(ms["to"])
        m_kind = ms.get("mood")
        energy = float(ms.get("energy") or 0.0)
        is_hot = (m_kind == "climax") or (energy >= 0.68 and b - a >= 13.5)
        if not is_hot:
            continue
        if runs and a - runs[-1]["c1"] <= 4.5:
            gap_energy = 0.0
            if idx > 0:
                gap_energy = float(moods[idx - 1].get("energy") or 0.0)
            if gap_energy >= 0.38 and (b - runs[-1]["c0"]) <= 50.0:
                runs[-1]["c1"] = b
                runs[-1]["end_idx"] = idx
                runs[-1]["energies"].append(energy)
                continue
        runs.append({"c0": a, "c1": b, "start_idx": idx, "end_idx": idx, "energies": [energy]})

    # 2. Convert each climax run into brisk musical phrase arcs (~15–46s climax body).
    arcs = []
    def _add_arc(s0_open, c0, c1, *, has_buildup, has_nat_break, energy, buildup_from=None, has_lead=False):
        if c1 - c0 < 13.5:
            return
        for ex in arcs:
            if abs(ex["c0"] - c0) < 1.5 and abs(ex["c1"] - c1) < 1.5 and abs(ex["s0_open"] - s0_open) < 1.5:
                return
        sub_e, sub_h, starts_on_drop = _arc_metrics(c0, c1, energy)
        arcs.append({
            "s0_open": max(0.0, s0_open),
            "buildup_from": max(0.0, buildup_from if buildup_from is not None else s0_open),
            "c0": c0,
            "c1": c1,
            "has_buildup": has_buildup,
            "has_lead": bool(has_lead),
            "has_nat_break": has_nat_break,
            "energy": sub_e,
            "hype": sub_h,
            "starts_on_drop": starts_on_drop,
        })

    for run in runs:
        c0, c1 = run["c0"], run["c1"]
        span = c1 - c0
        if span < 13.5:
            continue

        prev_ms = moods[run["start_idx"] - 1] if run["start_idx"] > 0 else None
        next_ms = moods[run["end_idx"] + 1] if run["end_idx"] + 1 < len(moods) else None
        prev_energy = float(prev_ms.get("energy") or 0.0) if prev_ms else 0.0
        has_buildup = (
            prev_ms is not None
            and prev_ms.get("mood") == "buildup"
            and (c0 - float(prev_ms["from"])) >= 2.0
            and prev_energy >= 0.14
        )
        buildup_start = float(prev_ms["from"]) if has_buildup else c0
        # 2-bar musical buildup lead (clamped to [4.5, 6.5]s within the real buildup section).
        lead_cap = min(6.5, max(4.5, 8.0 * period))
        lead = min(lead_cap, c0 - buildup_start) if has_buildup else 0.0
        has_nat_break = (
            next_ms is None
            or (
                (float(next_ms["to"]) - float(next_ms["from"])) >= 2.5
                and float(next_ms.get("energy") or 0.0) < 0.48
            )
            or next_ms.get("mood") == "outro"
        )
        avg_e = sum(run["energies"]) / max(1, len(run["energies"]))

        if span <= 46.0:
            _add_arc(c0 - lead, c0, c1, has_buildup=has_buildup, has_nat_break=has_nat_break, energy=avg_e, buildup_from=buildup_start)
        else:
            # Standard 2-phrase split aligned to 8-bar (or 4-bar) hypermeter from c0.
            front_c1 = _snap_phrase_cut(
                track_info, c0, c0 + 36.0, c0 + 24.0, min(c1 - 14.0, c0 + 42.0), tps, prefer_bars=8,
            )
            _add_arc(c0 - lead, c0, min(c1, front_c1), has_buildup=has_buildup, has_nat_break=False, energy=avg_e, buildup_from=buildup_start)

            tail_c0 = _snap_phrase_cut(
                track_info, c0, max(c0 + 14.0, c1 - 36.0), max(c0 + 14.0, c1 - 42.0), c1 - 22.0, tps, prefer_bars=8,
            )
            # Expose a 2-bar pre-escalation lead-in (for aftermath filter blooms) alongside direct c0 entry.
            tail_lead = min(lead_cap, 2.0 * bar_s) if (tail_c0 - c0 >= 2.0 * bar_s - 0.3) else 0.0
            tail_s0 = max(c0, tail_c0 - tail_lead) if tail_lead >= 2.5 else tail_c0
            _add_arc(
                tail_s0, tail_c0, c1,
                has_buildup=False, has_nat_break=has_nat_break, energy=avg_e,
                buildup_from=tail_s0, has_lead=(tail_s0 < tail_c0 - 1.5),
            )

            # For very long climax plateaus (> 58s, e.g. Unity 73s / Monody 69s), also expose
            # 3-way phrase cuts aligned to 8-bar/4-bar phrase boundaries so 1-song 4-chapter films
            # can play 4 completely non-overlapping, non-contiguous sections.
            if span > 58.0:
                t_a = _snap_phrase_cut(
                    track_info, c0, c0 + span / 3.0, c0 + 16.0, c1 - 32.0, tps, prefer_bars=8,
                )
                t_b = _snap_phrase_cut(
                    track_info, c0, c0 + 2.0 * span / 3.0, max(t_a + 15.0, c0 + 32.0), c1 - 16.0, tps, prefer_bars=8,
                )
                if t_a - c0 >= 15.0:
                    _add_arc(c0 - lead, c0, t_a, has_buildup=has_buildup, has_nat_break=False, energy=avg_e, buildup_from=buildup_start)
                if t_b - t_a >= 15.0:
                    _add_arc(t_a, t_a, t_b, has_buildup=False, has_nat_break=False, energy=avg_e)
                if c1 - t_b >= 15.0:
                    _add_arc(t_b, t_b, c1, has_buildup=False, has_nat_break=has_nat_break, energy=avg_e)

    # Short dedicated outro/cue tracks (<= 48s, e.g. Within Our Nature 37.2s):
    # expose the full dramatic cue as top-scoring for single/tail slots AND two cleanly
    # separated (>= 1.2s gap, zero overlap) >= 15.5s sub-arcs so multi-chapter single-song
    # cuts never collide or become contiguous.
    if dur <= 48.0:
        end_full = max(14.0, dur - 0.3)
        arcs = []
        _add_arc(0.0, 0.0, end_full, has_buildup=True, has_nat_break=True, energy=0.90)
        if dur >= 34.0:
            mid_a = round(min(dur * 0.47, (dur - 1.6) * 0.5), 2)
            mid_b = round(max(mid_a + 1.6, dur * 0.52), 2)
            if mid_a >= 15.0:
                _add_arc(0.0, 0.0, mid_a, has_buildup=True, has_nat_break=False, energy=0.74)
            if end_full - mid_b >= 15.0:
                _add_arc(mid_b, mid_b, end_full, has_buildup=False, has_nat_break=True, energy=0.84)
        return arcs

    # Fallback for custom/uploaded songs lacking moodSections climax tags: extract well-spaced
    # high-energy windows across the track so even untagged tracks cut cleanly across chapters.
    if not arcs:
        step = float(track_info.get("intensityStep") or 0.25)
        inten = list(track_info.get("intensity") or ())
        usable_dur = max(12.0, dur - 2.0)
        if usable_dur >= 52.0:
            n_win = 4 if usable_dur >= 100.0 else (3 if usable_dur >= 72.0 else 2)
            win_s = min(34.0, max(16.0, usable_dur / n_win - 2.0))
            stride = (usable_dur - win_s) / max(1, n_win - 1)
            for k in range(n_win):
                c0 = max(0.0, k * stride)
                c1 = min(usable_dur, c0 + win_s)
                if c1 - c0 >= 14.0:
                    _add_arc(c0, c0, c1, has_buildup=False, has_nat_break=(k == n_win - 1), energy=0.72)
        else:
            win_s = min(38.0, max(16.0, dur * 0.45))
            win_k = max(1, int(round(win_s / step)))
            if len(inten) > win_k:
                best_k = max(range(0, len(inten) - win_k, max(1, win_k // 4)),
                             key=lambda k: sum(inten[k:k + win_k]))
                c0 = best_k * step
                c1 = min(dur - 2.0, c0 + win_s)
            else:
                c0, c1 = 0.0, max(10.0, dur - 2.0)
            arcs.append({"s0_open": c0, "c0": c0, "c1": c1, "has_buildup": False, "has_nat_break": False, "energy": 0.7})
    return arcs


def get_track_sections(track_id, track_info=None):
    """Return 1–5 selectable, chronological, beat-snapped musical sections for ``track_id``.

    Each entry has ``id``, ``index`` (1-based), ``label``, ``mood``, ``from``, ``to``,
    ``duration``, and ``energy``, suitable for UI section pickers and audio audition.
    """
    if track_info is None:
        track_info = stitch_mod.analyze_track(track_id)
    dur = float(track_info["duration"])
    if dur <= 0:
        return []

    # Dedicated curated sections for short outro cues (<= 48s)
    if dur <= 48.0:
        end_full = round(max(10.0, dur - 0.2), 2)
        secs = [{
            "id": "sec-1",
            "index": 1,
            "label": "全段 · 钢琴弦乐落幕" if track_id == "within-our-nature" else "全段落幕",
            "mood": "outro",
            "from": 0.0,
            "to": end_full,
            "duration": round(end_full, 2),
            "energy": 0.90,
        }]
        if dur >= 34.0:
            mid_a = round(stitch_mod._snap_downbeat(track_info, min(dur * 0.47, (dur - 1.6) * 0.5)), 2)
            mid_b = round(stitch_mod._snap_downbeat(track_info, max(mid_a + 1.6, dur * 0.52)), 2)
            if mid_a >= 14.0:
                secs.append({
                    "id": "sec-2",
                    "index": 2,
                    "label": "前半 · 钢琴铺垫",
                    "mood": "intro",
                    "from": 0.0,
                    "to": mid_a,
                    "duration": round(mid_a, 2),
                    "energy": 0.72,
                })
            if end_full - mid_b >= 14.0:
                secs.append({
                    "id": f"sec-{len(secs) + 1}",
                    "index": len(secs) + 1,
                    "label": "后半 · 弦乐爆发",
                    "mood": "climax",
                    "from": mid_b,
                    "to": end_full,
                    "duration": round(end_full - mid_b, 2),
                    "energy": 0.86,
                })
        return secs

    arcs = _extract_musical_arcs(track_info)
    raw = []
    for arc in arcs:
        s0 = stitch_mod._snap_downbeat(track_info, arc["s0_open"] if arc.get("has_buildup") else arc["c0"])
        s1 = stitch_mod._snap_downbeat(track_info, min(dur, arc["c1"]))
        if arc.get("has_nat_break") and s1 >= dur * 0.72 and dur - s1 <= 12.0:
            s1 = min(dur, s1 + min(6.5, dur - s1))
        s0 = max(0.0, min(dur - 8.0, float(s0)))
        s1 = max(s0 + 8.0, min(dur, float(s1)))
        if s1 - s0 < 12.0:
            continue
        raw.append({
            "from": round(s0, 2),
            "to": round(s1, 2),
            "energy": round(float(arc.get("energy") or 0.7), 3),
            "has_buildup": bool(arc.get("has_buildup")),
            "has_nat_break": bool(arc.get("has_nat_break")),
        })

    # Ensure Filaments includes the iconic 04:10–04:48 (250.8–288.0s) ranking-outro crescendo.
    if track_id == "filaments" and dur >= 285.0:
        raw = [r for r in raw if r["to"] < 248.0]
        raw.append({
            "from": 250.8,
            "to": round(dur, 2),
            "energy": 0.94,
            "has_buildup": True,
            "has_nat_break": True,
            "custom_label": "终章落幕渐强",
            "custom_mood": "outro",
        })

    # Deduplicate heavily overlapping arcs (ov_ratio > 0.55), keeping the higher-energy/cleaner arc.
    raw.sort(key=lambda x: (-(1 if x.get("custom_label") else 0), -x["energy"], -(x["to"] - x["from"])))
    kept = []
    for cand in raw:
        c_span = max(1.0, cand["to"] - cand["from"])
        conflict = False
        for ex in kept:
            ov = max(0.0, min(cand["to"], ex["to"]) - max(cand["from"], ex["from"]))
            min_span = max(1.0, min(c_span, ex["to"] - ex["from"]))
            if ov / min_span > 0.55:
                conflict = True
                break
        if not conflict:
            kept.append(cand)
        if len(kept) >= 5:
            break

    # If a long track still collapsed to <= 1 section, expose 2–3 evenly spaced downbeat-snapped windows.
    if len(kept) <= 1 and dur >= 60.0:
        kept = []
        n_win = 3 if dur >= 100.0 else 2
        win_s = min(36.0, max(18.0, (dur - 4.0) / n_win - 1.5))
        stride = (dur - 2.0 - win_s) / max(1, n_win - 1)
        for k in range(n_win):
            s0 = stitch_mod._snap_downbeat(track_info, max(0.0, k * stride))
            s1 = stitch_mod._snap_downbeat(track_info, min(dur, s0 + win_s))
            if s1 - s0 >= 12.0:
                kept.append({
                    "from": round(float(s0), 2),
                    "to": round(float(s1), 2),
                    "energy": round(0.68 + 0.08 * k, 3),
                    "has_buildup": k == 0,
                    "has_nat_break": k == n_win - 1,
                })

    kept.sort(key=lambda x: x["from"])
    total = len(kept)
    sections = []
    for idx, item in enumerate(kept, start=1):
        frac_mid = 0.5 * (item["from"] + item["to"]) / max(1.0, dur)
        if item.get("custom_label"):
            label = item["custom_label"]
            mood = item.get("custom_mood") or "outro"
        elif total == 1:
            label = "核心高潮段"
            mood = "climax"
        elif idx == 1 and (frac_mid < 0.38 or item["has_buildup"]):
            label = "前奏起势" if item["has_buildup"] else "开篇推进"
            mood = "intro" if frac_mid < 0.30 else "buildup"
        elif idx == total and (item["has_nat_break"] or item["to"] >= dur * 0.78):
            label = "终章收尾" if item["to"] >= dur * 0.85 else "尾声冲刺"
            mood = "outro"
        elif item["energy"] >= 0.80:
            label = "主高潮爆发" if idx > 1 else "强拍推进"
            mood = "climax"
        elif item["has_buildup"]:
            label = "蓄力转折"
            mood = "buildup"
        else:
            label = "中段推进" if frac_mid < 0.65 else "二次冲刺"
            mood = "climax"
        sections.append({
            "id": f"sec-{idx}",
            "index": idx,
            "label": label,
            "mood": mood,
            "from": round(float(item["from"]), 2),
            "to": round(float(item["to"]), 2),
            "duration": round(float(item["to"]) - float(item["from"]), 2),
            "energy": round(float(item["energy"]), 3),
        })
    return sections


def _arc_candidates_for_slot(track_info, *, slot_role="mid", enter="drop", target_dur=None,
                             followed_by_ranking=False, prev_exit=None, next_exit=None):
    """Build scored candidate musical cuts for one chapter slot on ``track_info``."""
    dur = float(track_info["duration"])
    period = float(track_info.get("period") or 0.5)
    lm = track_info.get("landmarks") or {}
    tps = list(track_info.get("turningPoints") or ())
    moods = list(track_info.get("moodSections") or ())
    arcs = _extract_musical_arcs(track_info)
    use_intro = (enter == "intro") or (slot_role == "open")
    aftermath_in = (prev_exit == "aftermath")
    ignite_in = (prev_exit == "ignite")
    ignite_out = (next_exit == "ignite")
    max_arc_e = max((float(a.get("energy") or 0.0) for a in arcs), default=0.7)
    max_arc_h = max((float(a.get("hype", a.get("energy", 0.0))) for a in arcs), default=0.7)

    # Tight 6–8 bar (~10.8–12.8s) high-energy climax-drop cuts for cold-open flashback hooks.
    if slot_role == "flashback":
        ideal = float(target_dur or 11.8)
        bar_s = 4.0 * period
        fb_cands = []
        # Gather drop/climax downbeat anchor starts across all extracted climax arcs and turning points.
        starts = []
        for arc in arcs:
            starts.append((float(arc["c0"]), float(arc.get("energy") or 0.78), float(arc["c1"])))
            if float(arc["c1"]) - float(arc["c0"]) >= 24.0:
                mid_s = float(arc["c0"]) + max(12.0, 0.45 * (float(arc["c1"]) - float(arc["c0"])))
                starts.append((mid_s, float(arc.get("energy") or 0.75) * 0.96, float(arc["c1"])))
        for tp in tps:
            if tp.get("kind") == "drop":
                starts.append((float(tp["at"]), 0.90, dur))
        if not starts:
            starts.append((0.0, 0.75, dur))

        for raw_s0, energy, cap_c1 in starts:
            s0 = stitch_mod._snap_downbeat(track_info, max(0.0, min(dur - 9.6, raw_s0)))
            want_span = max(10.8, min(12.8, round(28.0 * period, 2)))
            want_s1 = min(dur, s0 + want_span)
            s1 = stitch_mod._snap_downbeat(track_info, want_s1)
            if s1 < s0 + 9.6:
                s1 = stitch_mod._snap_downbeat(track_info, min(dur, s0 + want_span + bar_s))
            if s1 < s0 + 9.6:
                s1 = min(dur, max(s0 + 9.6, want_s1))
            if s1 > s0 + 13.6:
                alt = stitch_mod._snap_downbeat(track_info, max(s0 + 10.2, want_s1 - bar_s))
                if s0 + 9.6 <= alt <= s0 + 13.4:
                    s1 = alt
            span = s1 - s0
            if span < 8.5:
                continue
            sc = energy * 45.0 - abs(span - ideal) * 2.4
            if s1 <= cap_c1 + 1.5:
                sc += 6.0
            fb_cands.append({
                "score": sc,
                "s0": round(s0, 6),
                "s1": round(s1, 6),
                "c0": round(s0, 6),
                "c1": round(s1, 6),
                "used_buildup": False,
            })

        fb_cands.sort(key=lambda x: -x["score"])
        dedup_fb = []
        for cand in fb_cands:
            if any(abs(cand["s0"] - ex["s0"]) < 1.2 and abs(cand["s1"] - ex["s1"]) < 1.2 for ex in dedup_fb):
                continue
            dedup_fb.append(cand)
            if len(dedup_fb) >= 8:
                break
        if not dedup_fb:
            s0 = 0.0
            s1 = min(dur, max(9.6, min(12.0, dur)))
            dedup_fb.append({
                "score": 0.0, "s0": round(s0, 6), "s1": round(s1, 6),
                "c0": round(s0, 6), "c1": round(s1, 6), "used_buildup": False,
            })
        return dedup_fb

    raw_cands = []

    def _make(arc, raw_s0, used_buildup, *, custom_c1=None, trimmed=False):
        if used_buildup and arc.get("has_buildup"):
            lo_b = min(arc["c0"], float(arc.get("buildup_from", raw_s0)) + 0.55)
            s0 = _snap_near_beat(track_info, max(raw_s0, lo_b), lo_b, arc["c0"])
        else:
            s0 = stitch_mod._snap_downbeat(track_info, raw_s0)
        raw_c1 = arc["c1"] if custom_c1 is None else float(custom_c1)
        if followed_by_ranking and moods:
            # Avoid riding a beatless low-energy outro/calm tail right before a closing ranking anthem!
            for ms in moods:
                m_from = float(ms.get("from", 0.0))
                m_to = float(ms.get("to", 0.0))
                if (ms.get("mood") in ("outro", "calm", "breakdown")
                        and float(ms.get("energy") or 0.0) < 0.55
                        and s0 + 14.5 <= m_from < raw_c1 <= m_to + 1.5):
                    raw_c1 = m_from
                    break
        c1 = stitch_mod._snap_downbeat(track_info, raw_c1)
        min_body = 11.5 if target_dur is not None else 13.0
        if c1 <= s0 + min_body:
            return None

        if slot_role == "finale":
            fade_t = float(lm["fade:1"]) if "fade:1" in lm and float(lm["fade:1"]) > c1 else None
            outro_cap = 7.0 if (target_dur is not None and target_dur <= 34.0) else 10.0
            outro_def = 5.5 if (target_dur is not None and target_dur <= 34.0) else 8.0
            if fade_t is not None:
                s1 = min(dur, max(c1 + 4.5, min(fade_t + 4.0, c1 + outro_cap)))
            else:
                s1 = min(dur, c1 + outro_def)
            if dur - s1 < 1.5:
                s1 = dur
            else:
                s1 = _snap_near_beat(track_info, s1, max(c1 + 3.5, s1 - 1.5), min(dur, s1 + 1.5))
        else:
            s1 = min(dur, c1)

        total_len = s1 - s0
        if total_len < (13.0 if target_dur is not None else 14.5):
            return None

        arc_e = float(arc.get("energy") or 0.7)
        arc_h = float(arc.get("hype", arc_e))
        score = arc_e * 30.0 + arc_h * 18.0
        # Reward genuine track-peak climax arcs so weaker secondary reprises don't beat the song's true peak.
        if arc_e >= max_arc_e - 0.025 and arc_h >= max_arc_h - 0.018 and max_arc_e >= 0.75:
            score += 12.0
        if arc["has_nat_break"] and not followed_by_ranking and not (trimmed and slot_role != "finale"):
            score += 24.0 if slot_role == "finale" else (16.0 if ignite_out else 14.0)
        if aftermath_in:
            # Aftermath seam already creates ~4.8s of silence + low-pass bloom in stitch.py:
            # a 2-bar lead-in (real buildup OR pre-climax escalation bars) lands cleanly on the drop
            # without letting a weaker reprise's buildup tag override the track's true peak climax.
            if used_buildup and (arc["has_buildup"] or arc.get("has_lead")):
                score += 10.0
            elif not used_buildup and arc["has_buildup"]:
                score -= 2.0
        elif use_intro:
            if arc["has_buildup"] and used_buildup:
                score += 22.0
            elif not used_buildup and arc["has_buildup"]:
                score -= 8.0
        if ignite_in and not used_buildup:
            # Coming out of a dramatic ignite breakout (slow-mo + riser + hit), land on a genuine Drop
            # rather than cutting cold into the middle of an existing plateau.
            if arc.get("starts_on_drop"):
                score += 18.0
            else:
                score -= 10.0
        elif enter == "drop" and not use_intro and not used_buildup and arc.get("starts_on_drop"):
            score += 6.0
        if slot_role == "open":
            if arc["has_buildup"] and used_buildup:
                score += 18.0
            if s0 < dur * 0.32:
                score += 36.0
            elif s0 < dur * 0.45:
                score += 24.0
            elif s0 >= dur * 0.65:
                score -= 55.0
        elif slot_role == "finale":
            if c1 >= dur * 0.60:
                score += 45.0
            if c1 >= dur * 0.78:
                score += 14.0
        if target_dur is not None:
            ideal = float(target_dur)
            score -= abs(total_len - ideal) * 1.55
            if trimmed:
                score -= 2.0
        else:
            ideal = 42.0 if slot_role == "finale" else (38.0 if use_intro else 34.0)
            score -= abs(total_len - ideal) * 0.65
        return {
            "score": score,
            "s0": round(s0, 6),
            "s1": round(s1, 6),
            "c0": round(float(arc["c0"]), 6),
            "c1": round(float(c1), 6),
            "used_buildup": bool(used_buildup),
        }

    def _add_with_trim(arc, raw_s0, used_buildup):
        cand = _make(arc, raw_s0, used_buildup)
        if cand is not None:
            raw_cands.append(cand)
        if target_dur is None or cand is None:
            return
        cur_len = cand["s1"] - cand["s0"]
        if cur_len <= float(target_dur) + 3.2:
            return
        # Offer a clean downbeat-snapped phrase cut matching the smaller data-scaled target duration.
        bar_s = 4.0 * period
        if slot_role == "finale":
            # Preserve the song's true climax ending & fade-out, trimming entry forward onto a downbeat.
            want_s0 = cand["s1"] - float(target_dur)
            lo_s0 = max(arc["c0"], cand["s0"] + bar_s)
            hi_s0 = cand["c1"] - 12.0
            if lo_s0 < hi_s0:
                tp_hits = [float(tp["at"]) for tp in tps if lo_s0 <= float(tp["at"]) <= hi_s0]
                near_tp = min(tp_hits, key=lambda x: abs(x - want_s0)) if tp_hits else None
                trim_s0 = near_tp if (near_tp is not None and abs(near_tp - want_s0) <= 3.5) else want_s0
                trim_s0 = max(lo_s0, min(hi_s0, trim_s0))
                c_trim = _make(arc, trim_s0, False, trimmed=True)
                if c_trim is not None:
                    raw_cands.append(c_trim)
        else:
            # Preserve the opening buildup -> drop entry, trimming exit onto a clean phrase downbeat.
            want_c1 = cand["s0"] + float(target_dur)
            lo_c1 = max(cand["s0"] + 13.0, arc["c0"] + 10.0)
            hi_c1 = cand["c1"] - bar_s
            if lo_c1 < hi_c1:
                tp_hits = [float(tp["at"]) for tp in tps if lo_c1 <= float(tp["at"]) <= hi_c1]
                near_tp = min(tp_hits, key=lambda x: abs(x - want_c1)) if tp_hits else None
                trim_c1 = near_tp if (near_tp is not None and abs(near_tp - want_c1) <= 3.5) else want_c1
                trim_c1 = max(lo_c1, min(hi_c1, trim_c1))
                c_trim = _make(arc, raw_s0, used_buildup, custom_c1=trim_c1, trimmed=True)
                if c_trim is not None:
                    raw_cands.append(c_trim)

    for arc in arcs:
        if use_intro:
            allow_open_lead = arc["has_buildup"] or (aftermath_in and arc.get("has_lead"))
            if allow_open_lead and arc["s0_open"] < arc["c0"] - 1.0:
                _add_with_trim(arc, arc["s0_open"], True)
                # Also allow direct-drop entry as a secondary option if lead-in would collide or touch.
                _add_with_trim(arc, arc["c0"], False)
            else:
                _add_with_trim(arc, arc["c0"], False)
        else:
            _add_with_trim(arc, arc["c0"], False)

    # Deduplicate near-identical (s0, s1) candidates, keeping the highest unary score.
    raw_cands.sort(key=lambda x: -x["score"])
    dedup = []
    for cand in raw_cands:
        if any(abs(cand["s0"] - ex["s0"]) < 0.6 and abs(cand["s1"] - ex["s1"]) < 0.6 for ex in dedup):
            continue
        dedup.append(cand)
        if len(dedup) >= 10:
            break

    if not dedup:
        best_arc = max(arcs, key=lambda a: a["energy"])
        s0 = stitch_mod._snap_downbeat(track_info, best_arc["c0"])
        s1 = stitch_mod._snap_downbeat(track_info, min(dur, best_arc["c1"]))
        if s1 <= s0 + 6.0:
            s0, s1 = 0.0, min(dur, max(12.0, dur))
        dedup.append({
            "score": 0.0,
            "s0": round(s0, 6),
            "s1": round(s1, 6),
            "c0": round(s0, 6),
            "c1": round(s1, 6),
            "used_buildup": False,
        })
    return dedup


def _plan_chapter_arcs(track_seq, track_infos, chapter_slots, locked_ranges=None):
    """Jointly choose musical cuts ``[(s0, s1, hold_outro), ...]`` across all 2–6 chapters.

    Guarantees that chapters sharing a track:
      1. NEVER play continuously across a chapter seam (``abs(next_s0 - prev_s1) >= 1.5s``).
      2. NEVER repeat the same or heavily overlapping segment back-to-back.
      3. Maximize whole-film section variety and reserve the song's true ending for the finale.
    When ``locked_ranges[idx]`` is a ``(s0, s1)`` pair, locks that slot to the exact requested slice.
    """
    k = len(chapter_slots)
    max_per_slot = 10 if k <= 4 else (5 if k == 5 else 4)
    locked_flags = [False] * k
    slot_cands = []
    for idx in range(k):
        tid = track_seq[idx]
        if tid and tid in track_infos:
            info = track_infos[tid]
            dur = float(info["duration"])
            slot = chapter_slots[idx]
            slot_role, enter = slot[0], slot[1]
            target_dur = slot[2] if len(slot) >= 3 else None
            followed_by_rk = bool(slot[3]) if len(slot) >= 4 else False
            prev_ex = slot[4] if len(slot) >= 5 else None
            next_ex = slot[5] if len(slot) >= 6 else None
            lr = locked_ranges[idx] if (locked_ranges and idx < len(locked_ranges)) else None
            if lr is not None and len(lr) == 2:
                ls0 = max(0.0, min(dur - 4.0, float(lr[0])))
                ls1 = max(ls0 + 4.0, min(dur, float(lr[1])))
                # Keep cold-open flashback hooks crisp (~10s hook + ~2s rewind) even when a long section is selected.
                if slot_role == "flashback" and (ls1 - ls0) > 14.5:
                    snapped_end = stitch_mod._snap_downbeat(info, min(dur, ls0 + 12.0))
                    ls1 = max(ls0 + 9.6, min(ls1, snapped_end if snapped_end >= ls0 + 9.6 else (ls0 + 12.0)))
                if ls1 - ls0 >= 4.0:
                    locked_flags[idx] = True
                    slot_cands.append([{
                        "score": 1e6,
                        "s0": round(ls0, 6),
                        "s1": round(ls1, 6),
                        "c0": round(ls0, 6),
                        "c1": round(ls1, 6),
                        "used_buildup": False,
                    }])
                    continue
            if slot_role == "ranking":
                cands = _arc_candidates_for_slot(
                    info, slot_role="finale", enter="drop", target_dur=(target_dur or 35.0),
                )[:max_per_slot]
                crown_sec = _default_ranking_section(tid)
                if crown_sec is not None:
                    cs0 = max(0.0, float(crown_sec.get("from", 0.0)))
                    cs1 = min(dur, float(crown_sec.get("to", dur)))
                    if cs1 - cs0 >= 8.0:
                        cands.insert(0, {
                            "score": 500.0,
                            "s0": round(cs0, 6),
                            "s1": round(cs1, 6),
                            "c0": round(cs0, 6),
                            "c1": round(cs1, 6),
                            "used_buildup": True,
                        })
                slot_cands.append(cands[:max_per_slot])
            else:
                slot_cands.append(_arc_candidates_for_slot(
                    info, slot_role=slot_role, enter=enter, target_dur=target_dur,
                    followed_by_ranking=followed_by_rk, prev_exit=prev_ex, next_exit=next_ex,
                )[:max_per_slot])
        else:
            slot_cands.append([None])

    best_combo = None
    best_total = -1e18

    for combo in product(*slot_cands):
        total = 0.0
        for c in combo:
            if c is not None:
                total += c["score"]

        # Adjacent same-track seam constraints (never contiguous, never back-to-back repeat).
        for i in range(k - 1):
            if not track_seq[i] or track_seq[i] != track_seq[i + 1]:
                continue
            a, b = combo[i], combo[i + 1]
            if a is None or b is None:
                continue
            gap = abs(b["s0"] - a["s1"])
            if gap < 0.8:
                total -= 10000.0
            elif gap < 2.0:
                total -= 18.0
            ov = max(0.0, min(a["s1"], b["s1"]) - max(a["s0"], b["s0"]))
            ov_ratio = ov / max(1.0, min(a["s1"] - a["s0"], b["s1"] - b["s0"]))
            if ov > 4.0 or ov_ratio > 0.25:
                total -= 2200.0 * ov_ratio + 450.0
            elif ov > 0.5:
                total -= 180.0 + 40.0 * ov
            elif b["s0"] > a["s1"] + 1.5:
                # Mild preference for forward progression when cutting to a fresh section.
                total += 4.0

        # Non-adjacent same-track variety (prefer zero overlap across the whole film; if a short
        # 2-drop song must alternate, reward distinct entry framing such as buildup vs direct drop).
        for i in range(k):
            for j in range(i + 2, k):
                if not track_seq[i] or track_seq[i] != track_seq[j]:
                    continue
                a, b = combo[i], combo[j]
                if a is None or b is None:
                    continue
                ov = max(0.0, min(a["s1"], b["s1"]) - max(a["s0"], b["s0"]))
                if ov > 4.0:
                    ov_ratio = ov / max(1.0, min(a["s1"] - a["s0"], b["s1"] - b["s0"]))
                    total -= 140.0 * ov_ratio
                    if abs(a["s0"] - b["s0"]) >= 2.0:
                        total += 18.0
                elif ov > 0.8:
                    total -= 45.0 + 15.0 * ov

        # Reward natural macro journey when opening and finale share the same track.
        if k >= 2 and track_seq[0] and track_seq[0] == track_seq[-1] and combo[0] and combo[-1]:
            if combo[-1]["c1"] > combo[0]["c1"] + 5.0:
                total += 12.0

        if total > best_total:
            best_total = total
            best_combo = combo

    chosen = [
        (c["s0"], c["s1"], 0.0) if c is not None else None
        for c in (best_combo or [None] * k)
    ]

    # Safety post-check: guarantee no adjacent same-track pair ever collapses into a `continue` seam
    # (respecting any user-locked explicit musical section slice).
    for i in range(k - 1):
        if not track_seq[i] or track_seq[i] != track_seq[i + 1]:
            continue
        if chosen[i] is None or chosen[i + 1] is None:
            continue
        if locked_flags[i] and locked_flags[i + 1]:
            continue
        a0, a1, ha = chosen[i]
        b0, b1, hb = chosen[i + 1]
        if abs(b0 - a1) < 0.5:
            info = track_infos[track_seq[i]]
            period = float(info.get("period") or 0.5)
            bar_s = 4.0 * period
            if not locked_flags[i] and a1 - a0 >= 14.5 + bar_s:
                new_a1 = stitch_mod._snap_downbeat(info, a1 - bar_s)
                if new_a1 > a0 + 13.0 and abs(b0 - new_a1) >= 0.5:
                    chosen[i] = (a0, round(new_a1, 6), ha)
                    continue
            if not locked_flags[i + 1] and b1 - b0 >= 14.5 + bar_s:
                new_b0 = stitch_mod._snap_downbeat(info, b0 + bar_s)
                if b1 > new_b0 + 13.0 and abs(new_b0 - a1) >= 0.5:
                    chosen[i + 1] = (round(new_b0, 6), b1, hb)
    return chosen


def _derive_chapter_arc_meta(turns, actual_chapters):
    """Deterministically derive ``(role, enter, exit)`` for each chapter from structural turns."""
    exits = []
    for idx in range(actual_chapters):
        if idx == actual_chapters - 1:
            exits.append("end")
        else:
            t_out = turns[idx]
            if t_out and t_out["role"] in ("bottom", "crash"):
                exits.append("aftermath")
            elif t_out and t_out["role"] == "recover":
                exits.append("ignite")
            else:
                exits.append("pivot")

    enters = []
    roles = []
    for idx in range(actual_chapters):
        if idx == 0:
            enters.append("intro")
        elif exits[idx - 1] == "aftermath":
            enters.append("intro")
        else:
            enters.append("drop")

        ex = exits[idx]
        if ex == "aftermath":
            roles.append("crash")
        elif ex == "ignite" or (idx > 0 and exits[idx - 1] == "aftermath"):
            roles.append("rebuild")
        elif idx == actual_chapters - 1:
            roles.append("triumph")
        else:
            roles.append("rise")
    return roles, enters, exits


def _default_chapter_presets(actual_chapters):
    """Return ``(default_cameras, energy_cycle, grade_cycle)`` for 1..6 chapters."""
    cameras = {
        1: ["follow"],
        2: ["follow", "breakout"],
        3: ["follow", "quest", "breakout"],
        4: ["follow", "quest", "climb", "breakout"],
        5: ["macro", "quest", "follow", "climb", "breakout"],
        6: ["macro", "quest", "follow", "close", "climb", "breakout"],
    }
    grades = {
        1: ["neutral"],
        2: ["nostalgia", "euphoria"],
        3: ["nostalgia", "cold", "euphoria"],
        4: ["nostalgia", "cold", "danger", "euphoria"],
        5: ["nostalgia", "cold", "neutral", "danger", "euphoria"],
        6: ["nostalgia", "cold", "danger", "cold", "danger", "euphoria"],
    }
    k = max(1, min(MAX_CHAPTER_COUNT, int(actual_chapters)))
    return cameras[k], ([5] if k == 1 else [4] * (k - 1) + [5]), grades[k]


def _default_single_camera(series):
    n = len(series)
    if n < 520:
        return "close"
    if n > 2600:
        return "macro"
    return "follow"


def resolve_turns_from_boundaries(series, feats, boundaries, *, expected_count=None):
    """Validate user-provided chapter boundaries and enrich each interior split with turn context.

    Accepts either full boundaries ``[i0, i1, ..., ik]`` (length ``k + 1``) or interior splits
    ``[i1, ..., i_{k-1}]`` (length ``k - 1``). Returns ``(boundaries_full, turns)``.
    """
    n = len(series)
    i_start = int(min(n - 2, max(3, n // 220)))
    raw = [int(round(float(v))) for v in (boundaries or ())]
    if expected_count is not None:
        k = max(1, min(MAX_CHAPTER_COUNT, int(expected_count)))
        if len(raw) == k + 1:
            interior = raw[1:-1]
            start_i = max(0, min(n - 2, raw[0]))
            end_i = max(start_i + 1, min(n - 1, raw[-1]))
        elif len(raw) == k - 1:
            interior = raw
            start_i, end_i = i_start, n - 1
        else:
            # Fallback to automatic turns if length does not match expected_count.
            turns = _find_structural_turns(series, feats, k - 1)
            return [i_start] + [t["i"] for t in turns] + [n - 1], turns
    else:
        if len(raw) >= 3 and raw[0] <= i_start + 15 and raw[-1] >= n - 15:
            start_i = max(0, min(n - 2, raw[0]))
            end_i = max(start_i + 1, min(n - 1, raw[-1]))
            interior = raw[1:-1]
        else:
            start_i, end_i = i_start, n - 1
            interior = raw
        k = len(interior) + 1

    if k <= 1:
        return [0, n - 1], []

    min_gap = max(6, min(18, max(1, (end_i - start_i) // (k * 4))))
    clamped = []
    for idx, split_i in enumerate(sorted(interior)):
        lo = (clamped[-1] + min_gap) if clamped else (start_i + min_gap)
        rem = len(interior) - 1 - idx
        hi = end_i - min_gap * (rem + 1)
        if hi < lo:
            hi = lo
        clamped.append(max(lo, min(hi, int(split_i))))

    full = [start_i] + clamped + [end_i]
    tol = max(2, min(12, n // 400))
    cands = feats.get("candidates") or ()
    turns = []
    for j, split_i in enumerate(clamped):
        prev_i = full[j]
        matched = None
        best_dist = tol + 1
        for c in cands:
            kind = c.get("kind")
            if kind not in ("bottom", "recover", "crash", "cascade_finisher"):
                continue
            ci = int(c["i"])
            dist = abs(ci - split_i)
            if dist <= tol and dist < best_dist:
                role = "crash" if kind == "cascade_finisher" and c.get("dir") == "down" else kind
                if role == "cascade_finisher":
                    continue
                base_i = c.get("base")
                depth = 0.0
                if role in ("bottom", "crash"):
                    if base_i is not None and 0 <= base_i < split_i and series.close[base_i] > 0:
                        depth = max(0.0, 1.0 - series.close[split_i] / series.close[base_i])
                    else:
                        win = series.close[prev_i:split_i + 1]
                        if win:
                            pk_i = prev_i + max(range(len(win)), key=lambda m: win[m])
                            if series.close[pk_i] > 0:
                                depth = max(0.0, 1.0 - series.close[split_i] / series.close[pk_i])
                                base_i = pk_i
                matched = {
                    "i": int(split_i), "role": role, "score": 200.0, "depth": depth,
                    "base": base_i, "label": c.get("label", ""), "dir": c.get("dir", "down"),
                }
                best_dist = dist

        if matched is None:
            win = series.close[prev_i:split_i + 1]
            pk_i = prev_i + max(range(len(win)), key=lambda m: win[m]) if win else prev_i
            pk_p = series.close[pk_i] if win else 0.0
            dd = (1.0 - series.close[split_i] / pk_p) if pk_p > 0 else 0.0
            if dd >= 0.22 and split_i >= pk_i + 6:
                matched = {
                    "i": int(split_i), "role": "bottom" if dd >= 0.35 else "crash",
                    "score": 120.0, "depth": dd, "base": pk_i, "label": "", "dir": "down",
                }
            else:
                prior_pk = max(range(0, prev_i + 1), key=lambda m: series.close[m]) if prev_i > 10 else None
                if (prior_pk is not None and series.close[prior_pk] > 0
                        and series.close[prev_i] < series.close[prior_pk] * 0.85
                        and series.close[split_i] >= series.close[prior_pk] * 0.995):
                    matched = {
                        "i": int(split_i), "role": "recover", "score": 120.0, "depth": 0.0,
                        "base": prior_pk, "label": "", "dir": "up",
                    }
                else:
                    matched = {
                        "i": int(split_i), "role": "split", "score": 10.0, "depth": 0.0,
                        "base": None, "label": "", "dir": "up",
                    }
        turns.append(matched)
    return full, turns


def _partition_chapters_with_ranking(series, feats, chapter_count, cam_hints, custom_bounds, i_start):
    """Partition ``[i_start .. n - 1]`` strictly across non-special (chase) chapters.

    Both ``ranking`` (outro credits) and ``flashback`` (cold-open hook + rewind) chapters do not
    consume chronological K-line bars from ``[i_start .. n - 1]``.

    Returns ``(slot_ranges, slot_turns_in, slot_turns_out, full_boundaries, chase_turns)`` where:
      - ``slot_ranges[idx] = (i0, i1)`` for each chapter ``0..chapter_count-1``
      - leading flashback chapters anchor at ``chase_bounds[0]`` (or upcoming chase start)
      - trailing ranking chapters hold at the preceding chase chapter's ``i1`` (or ``n - 1``)
      - ``full_boundaries`` has length ``chapter_count + 1`` (for UI sparkline / serialization)
    """
    n = len(series)
    special_cams = ("ranking", "flashback")
    chase_slots = [
        idx for idx in range(chapter_count)
        if (cam_hints[idx] if idx < len(cam_hints) else None) not in special_cams
    ]
    n_chase = len(chase_slots)

    if n_chase == 0:
        slot_ranges = [(0, max(0, n - 1)) for _ in range(chapter_count)]
        return slot_ranges, [None] * chapter_count, [None] * chapter_count, [0] + [max(0, n - 1)] * chapter_count, []

    if n_chase == 1:
        chase_bounds = [0 if chapter_count == 1 else i_start, max(0, n - 1)]
        chase_turns = []
    else:
        # Accept custom boundaries matching either chase_count or full chapter_count (stripping repeated special anchors).
        usable_bounds = None
        if custom_bounds:
            raw_b = [int(round(float(v))) for v in custom_bounds]
            if len(raw_b) in (n_chase + 1, n_chase - 1):
                usable_bounds = raw_b
            elif len(raw_b) == chapter_count + 1:
                # Extract unique strictly increasing interior cuts up to n_chase - 1.
                interior = []
                for idx in range(1, len(raw_b) - 1):
                    v = raw_b[idx]
                    if v > raw_b[0] and v < raw_b[-1] and (not interior or v > interior[-1]):
                        interior.append(v)
                if len(interior) == n_chase - 1:
                    usable_bounds = [raw_b[0]] + interior + [raw_b[-1]]
        if usable_bounds:
            chase_bounds, chase_turns = resolve_turns_from_boundaries(
                series, feats, usable_bounds, expected_count=n_chase,
            )
        else:
            chase_turns = _find_structural_turns(series, feats, n_chase - 1)
            chase_bounds = [i_start] + [t["i"] for t in chase_turns] + [max(0, n - 1)]

    slot_ranges = []
    slot_turns_in = []
    slot_turns_out = []
    c_pos = 0
    last_i1 = max(0, n - 1)
    for idx in range(chapter_count):
        if idx in chase_slots:
            i0, i1 = int(chase_bounds[c_pos]), int(chase_bounds[c_pos + 1])
            slot_ranges.append((i0, i1))
            slot_turns_in.append(chase_turns[c_pos - 1] if c_pos > 0 else None)
            slot_turns_out.append(chase_turns[c_pos] if c_pos < len(chase_turns) else None)
            last_i1 = i1
            c_pos += 1
        else:
            cam_i = cam_hints[idx] if idx < len(cam_hints) else None
            if cam_i == "flashback":
                anchor = int(chase_bounds[min(c_pos, len(chase_bounds) - 1)])
            else:
                anchor = last_i1 if c_pos > 0 else int(chase_bounds[0])
            slot_ranges.append((anchor, anchor))
            slot_turns_in.append(None)
            slot_turns_out.append(None)

    full_boundaries = [slot_ranges[0][0]] + [r[1] for r in slot_ranges]
    return slot_ranges, slot_turns_in, slot_turns_out, full_boundaries, chase_turns


def build_auto_acts(series, feats, *, total_duration=None, primary_track=None, primary_audio=None,
                    primary_clip=None, allow_multi_bgm=True, selected_tracks=None,
                    track_assign=DEFAULT_TRACK_ASSIGN, chapter_plan=None, include_bookends=True,
                    min_ranking_entries=None):
    """Automatically design 2–6 unified continuous chronicle chapters with phrase-driven BGM & focus cues.

    By default (``include_bookends=True`` and no explicit per-chapter cameras), prefixes an opening
    ``flashback`` cold-open hook + rewind chapter and appends a closing ``ranking`` outro chapter
    around the chronological K-line chronicle.

    When ``chapter_plan`` is provided (from the pre-render 3-step workbench UI), honors explicit
    chapter count, split boundaries, per-chapter camera technique (``camera``, including ``flashback``
    and ``ranking``), per-chapter music ``track`` assignments, and explicit per-chapter ``from`` / ``to``
    musical sections.

    Returns a dict ``{"title", "trackAssign", "chapters", "acts", "trackInfos"}`` ready for ``plan_acts()``.
    """
    from rhythm_catalogue import TRACKS

    track_assign = track_assign if track_assign in TRACK_ASSIGN_MODES else DEFAULT_TRACK_ASSIGN

    n = len(series)
    i_start = int(min(n - 2, max(3, n // 220)))
    plan_chapters = []
    if isinstance(chapter_plan, dict):
        req_count = chapter_plan.get("count")
        if req_count is not None:
            chapter_count = max(1, min(MAX_CHAPTER_COUNT, int(req_count)))
        elif chapter_plan.get("chapters"):
            chapter_count = max(1, min(MAX_CHAPTER_COUNT, len(chapter_plan["chapters"])))
        else:
            chapter_count = _target_chapter_count(
                series, total_duration=total_duration, primary_clip=primary_clip,
                include_bookends=include_bookends,
            )
        plan_chapters = list(chapter_plan.get("chapters") or ())
    else:
        chapter_count = _target_chapter_count(
            series, total_duration=total_duration, primary_clip=primary_clip,
            include_bookends=include_bookends,
        )

    if chapter_count == 1:
        return None

    custom_bounds = chapter_plan.get("boundaries") if isinstance(chapter_plan, dict) else None
    if plan_chapters:
        cam_hints = [
            (
                plan_chapters[i].get("camera")
                if i < len(plan_chapters) and isinstance(plan_chapters[i], dict)
                and plan_chapters[i].get("camera") in CHAPTER_CAMERAS
                else None
            )
            for i in range(chapter_count)
        ]
    else:
        cam_hints = _default_camera_hints(
            series, chapter_count, include_bookends=include_bookends, custom_bounds=custom_bounds,
        )
    if "ranking" in cam_hints:
        validate_ranking_entries(getattr(series, "ranking", None), min_entries=min_ranking_entries)
    has_special = any(c in ("ranking", "flashback") for c in cam_hints)
    if has_special:
        slot_ranges, slot_turns_in, slot_turns_out, boundaries, chase_turns = _partition_chapters_with_ranking(
            series, feats, chapter_count, cam_hints, custom_bounds, i_start,
        )
        actual_chapters = chapter_count
        chase_slots = [idx for idx in range(actual_chapters) if cam_hints[idx] not in ("ranking", "flashback")]
        c_roles, c_enters, c_exits = _derive_chapter_arc_meta(chase_turns, len(chase_slots)) if chase_slots else ([], [], [])
        chapter_roles, chapter_enters, chapter_exits = [], [], []
        c_pos = 0
        for idx in range(actual_chapters):
            if cam_hints[idx] == "ranking":
                chapter_roles.append("ranking")
                chapter_enters.append("drop")
                chapter_exits.append("end" if idx == actual_chapters - 1 else "pivot")
            elif cam_hints[idx] == "flashback":
                chapter_roles.append("flashback")
                chapter_enters.append("drop")
                chapter_exits.append("rewind" if idx < actual_chapters - 1 else "end")
            else:
                chapter_roles.append(c_roles[c_pos])
                # Right after a flashback rewind & Day-1 breathing pocket, enter gently on the narrative intro!
                ent = "intro" if (idx > 0 and cam_hints[idx - 1] == "flashback") else c_enters[c_pos]
                chapter_enters.append(ent)
                # Ignite into an explosive drop when launching into a closing ranking outro;
                # otherwise exit cleanly via pivot instead of end.
                ex = c_exits[c_pos]
                if idx + 1 < actual_chapters and cam_hints[idx + 1] == "ranking":
                    ex = "ignite"
                elif idx < actual_chapters - 1 and ex == "end":
                    ex = "pivot"
                chapter_exits.append(ex)
                c_pos += 1
    else:
        if custom_bounds:
            boundaries, turns = resolve_turns_from_boundaries(
                series, feats, custom_bounds, expected_count=chapter_count,
            )
        else:
            turns = _find_structural_turns(series, feats, chapter_count - 1)
            boundaries = [i_start] + [t["i"] for t in turns] + [n - 1]
        actual_chapters = len(boundaries) - 1
        if actual_chapters < 2:
            return None
        slot_ranges = [(boundaries[i], boundaries[i + 1]) for i in range(actual_chapters)]
        slot_turns_in = [turns[i - 1] if i > 0 else None for i in range(actual_chapters)]
        slot_turns_out = [turns[i] if i < len(turns) else None for i in range(actual_chapters)]
        chapter_roles, chapter_enters, chapter_exits = _derive_chapter_arc_meta(turns, actual_chapters)

    # Strictly use only the user's selected track(s) (1 track -> same-track chapter cuts;
    # 2+ tracks -> mood-assigned or ordered chapter cuts across the selected tracks only).
    track_infos = {}
    if selected_tracks and allow_multi_bgm:
        track_seq = _pick_track_sequence(
            primary_track, actual_chapters, track_infos,
            selected_tracks=selected_tracks, chapter_roles=chapter_roles, track_assign=track_assign,
        )
    elif primary_track:
        track_seq = _pick_track_sequence(
            primary_track, actual_chapters, track_infos,
            selected_tracks=[primary_track],
            chapter_roles=chapter_roles, track_assign=track_assign,
        )
    elif primary_audio is not None:
        track_seq = [str(primary_audio)] * actual_chapters
        track_infos[str(primary_audio)] = stitch_mod.analyze_track(str(primary_audio))
    else:
        track_seq = [None] * actual_chapters

    # Apply explicit per-chapter track overrides (built-in catalogue IDs or local audio files).
    if plan_chapters and allow_multi_bgm and (primary_track is not None or primary_audio is not None):
        for idx in range(min(actual_chapters, len(plan_chapters))):
            ov_tid = (plan_chapters[idx] or {}).get("track")
            if is_resolvable_track(ov_tid, TRACKS):
                track_seq[idx] = ov_tid
    elif not plan_chapters and not selected_tracks and allow_multi_bgm and primary_track is not None:
        for idx in range(actual_chapters):
            if cam_hints[idx] == "ranking":
                outro_tid = _pick_default_outro_track(used_tracks=track_seq)
                if outro_tid:
                    track_seq[idx] = outro_tid

    missing_tids = list(dict.fromkeys(tid for tid in track_seq if tid and tid not in track_infos))
    if len(missing_tids) == 1:
        track_infos[missing_tids[0]] = stitch_mod.analyze_track(missing_tids[0])
    elif len(missing_tids) > 1:
        with ThreadPoolExecutor(max_workers=min(6, len(missing_tids))) as pool:
            futs = {pool.submit(stitch_mod.analyze_track, tid): tid for tid in missing_tids}
            for fut, tid in futs.items():
                track_infos[tid] = fut.result()

    # Extract optional explicit per-chapter [from, to] musical section locks.
    locked_ranges = []
    for idx in range(actual_chapters):
        ch_spec = plan_chapters[idx] if idx < len(plan_chapters) and isinstance(plan_chapters[idx], dict) else {}
        s_from = ch_spec.get("from")
        s_to = ch_spec.get("to")
        if isinstance(s_from, (int, float)) and isinstance(s_to, (int, float)) and float(s_to) > float(s_from) + 3.9:
            locked_ranges.append((float(s_from), float(s_to)))
        else:
            locked_ranges.append(None)

    # Distinct contrasting visual presets per chronological chase chapter (epic chronicle flow).
    n_chase_total = max(1, sum(1 for c in cam_hints[:actual_chapters] if c not in ("ranking", "flashback")))
    default_cameras, energy_cycle, grade_cycle = _default_chapter_presets(n_chase_total)

    chapter_slots = []
    slot_chase_pos = 0
    for idx in range(actual_chapters):
        is_rk = (cam_hints[idx] == "ranking")
        is_fb = (cam_hints[idx] == "flashback")
        if is_rk:
            chapter_slots.append(("ranking", "drop", 35.0, False, chapter_exits[idx - 1] if idx > 0 else None, chapter_exits[idx]))
        elif is_fb:
            chapter_slots.append(("flashback", "drop", 12.2, False, None, chapter_exits[idx]))
        else:
            slot_role = (
                "open" if (slot_chase_pos == 0 and idx == 0)
                else ("finale" if (slot_chase_pos == n_chase_total - 1 and idx == actual_chapters - 1) else "mid")
            )
            followed_by_rk = (idx + 1 < actual_chapters and cam_hints[idx + 1] == "ranking")
            ch_bars_est = max(1, slot_ranges[idx][1] - slot_ranges[idx][0])
            t_dur = _chapter_target_duration(ch_bars_est, n, slot_role, n_chase_total)
            prev_ex = chapter_exits[idx - 1] if idx > 0 else None
            next_ex = chapter_exits[idx]
            chapter_slots.append((slot_role, chapter_enters[idx], t_dur, followed_by_rk, prev_ex, next_ex))
            slot_chase_pos += 1
    planned_arcs = _plan_chapter_arcs(track_seq, track_infos, chapter_slots, locked_ranges=locked_ranges)

    used_shorts = set()
    chapters = []
    chase_pos = 0

    for idx in range(actual_chapters):
        i0, i1 = slot_ranges[idx]
        turn_in = slot_turns_in[idx]
        turn_out = slot_turns_out[idx]
        tid = track_seq[idx]
        ch_role = chapter_roles[idx]
        ch_enter = chapter_enters[idx]
        ch_exit = chapter_exits[idx]
        ch_spec = plan_chapters[idx] if idx < len(plan_chapters) and isinstance(plan_chapters[idx], dict) else {}
        explicit_cam = ch_spec.get("camera") if ch_spec else cam_hints[idx]
        cam_locked = isinstance(explicit_cam, str) and explicit_cam in CHAPTER_CAMERAS

        music_spec = None
        hold_outro = 0.0
        seg_dur = round(float(total_duration or 38.0 * actual_chapters) / actual_chapters, 3) if not tid else 38.0
        arc_pick = planned_arcs[idx]
        if tid and tid in track_infos and arc_pick is not None:
            s0, s1, hold_outro = arc_pick
            seg_dur = round(s1 - s0, 3)
            music_spec = {"track": tid, "from": s0, "to": s1}

        cam = explicit_cam if cam_locked else default_cameras[min(chase_pos, len(default_cameras) - 1)]
        if cam == "flashback":
            fb_title = "序幕"
            rw_dur = round(min(1.25, max(0.98, seg_dur * 0.10)), 4)
            freeze_dur = round(min(1.42, max(1.22, (seg_dur - rw_dur) * 0.13)), 4)
            chapters.append({
                "id": f"ch-{idx + 1}",
                "title": fb_title,
                "shortTitle": "序幕",
                "role": "flashback",
                "enter": "drop",
                "exit": "rewind" if idx < actual_chapters - 1 else "end",
                "range": [series.dates[i0], series.dates[i1]],
                "i0": int(i0),
                "i1": int(i1),
                "targetDuration": seg_dur,
                "holdOutro": 0.0,
                "rewindDur": rw_dur,
                "freezeDur": freeze_dur,
                "camera": "flashback",
                "energy": 5,
                "grade": "danger",
                "music": music_spec,
            })
            continue
        if cam == "ranking":
            rk_title = _ranking_chapter_title(series)
            chapters.append({
                "id": f"ch-{idx + 1}",
                "title": rk_title,
                "shortTitle": "榜单",
                "role": "ranking",
                "enter": "drop",
                "exit": "end" if idx == actual_chapters - 1 else "pivot",
                "range": [series.dates[i0], series.dates[i1]],
                "i0": int(i0),
                "i1": int(i1),
                "targetDuration": seg_dur,
                "holdOutro": 0.0,
                "camera": "ranking",
                "energy": 5,
                "grade": "neutral",
                "music": music_spec,
            })
            continue
        c_idx = min(chase_pos, n_chase_total - 1)
        is_last_chase = (chase_pos == n_chase_total - 1)
        energy = 5 if is_last_chase else energy_cycle[c_idx]
        grade = grade_cycle[c_idx]
        ch_bars = max(1, i1 - i0)
        est_active = max(8.0, seg_dur - (3.5 if chase_pos > 0 else 1.5))
        est_spd = ch_bars / est_active
        close_friendly = (est_spd <= 82.0 and ch_bars <= 2200)
        intimate_closeup = (n < 1600 and est_spd <= 24.0 and ch_bars <= 520)

        # Data-density-aware camera selection (skipped when user explicitly chose a chapter camera).
        if not cam_locked:
            if cam in ("follow", "close") and not close_friendly:
                cam = "macro" if (ch_bars > 2600 or est_spd > 110.0) else "climb"
            elif cam == "climb" and close_friendly and (chase_pos == 0 or chapters[idx - 1]["camera"] != "follow"):
                cam = "follow"
            elif intimate_closeup:
                if chase_pos == 0 and cam == "follow":
                    cam = "close"
                elif cam == "quest" and not (turn_out and turn_out["role"] == "recover"):
                    cam = "follow"

        # Dramatic pullback framing peak -> bottom on crash/trough chapter endings + intra-chapter summit hold!
        pullback = None
        peak_hold = None
        recovery_math = None
        if turn_out and turn_out["role"] in ("bottom", "crash"):
            ref_i = turn_out.get("base")
            win = series.close[i0:turn_out["i"]]
            if win:
                macro_peak = i0 + max(range(len(win)), key=lambda k: win[k])
                if (ref_i is None or ref_i >= turn_out["i"] or ref_i < i0
                        or (turn_out["i"] - ref_i < 25 and macro_peak < turn_out["i"] - 10)):
                    ref_i = macro_peak
            if ref_i is not None and ref_i < turn_out["i"] - 5:
                peak_p, low_p = series.close[ref_i], series.close[turn_out["i"]]
                non_invest = series.unit in features_mod.NON_INVEST_UNITS
                is_additive = (series.unit in features_mod.ADDITIVE_UNITS) or low_p <= 0 or peak_p <= 0
                days = (date.fromisoformat(series.dates[turn_out["i"]][:10]) -
                        date.fromisoformat(series.dates[ref_i][:10])).days
                ref_ym = series.dates[ref_i][:7].replace('-', '.')
                at_ym = series.dates[turn_out['i']][:7].replace('-', '.')
                dec = max(0, int(getattr(series, "decimals", 2)))
                if is_additive:
                    drop_val = max(0.0, peak_p - low_p)
                    pb_sub = f"{ref_ym} → {at_ym} · 回落至 {low_p:+.{dec}f} {series.unit}".strip()
                    pullback = {
                        "at": series.dates[turn_out["i"]],
                        "ref": series.dates[ref_i],
                        "atI": int(turn_out["i"]),
                        "refI": int(ref_i),
                        "label": f"阶段回落 −{drop_val:.{dec}f} {series.unit}".strip(),
                        "sub": pb_sub,
                    }
                    dd_frac = 0.0
                    dd_pct = 0.0
                else:
                    dd_frac = max(0.0, 1.0 - (low_p / peak_p)) if peak_p > 0 else 0.0
                    dd_pct = -dd_frac * 100.0
                    pb_sub = f"{ref_ym} → {at_ym} · {days} 天"
                    if non_invest:
                        pb_sub = f"{ref_ym} → {at_ym} · 降至 {low_p:,.{dec}f} {series.unit}".strip()
                    elif 0.35 <= dd_frac < 0.995:
                        need_pct = (1.0 / (1.0 - dd_frac) - 1.0) * 100.0
                        pb_sub = f"{ref_ym} → {at_ym} · 跌至 {low_p:,.{dec}f} · 需涨 +{need_pct:.0f}% 回本"
                        if dd_frac >= 0.65:
                            recovery_math = {
                                "ddPct": round(dd_frac * 100.0, 1),
                                "needPct": round(need_pct, 0),
                                "atI": int(turn_out["i"]),
                                "refI": int(ref_i),
                                "title": f"跌 {dd_frac * 100.0:.0f}% · 需涨 +{need_pct:.0f}% 回本",
                                "sub": f"自 {ref_ym} 高点 {peak_p:,.{dec}f} 跌至 {low_p:,.{dec}f}",
                            }
                    pullback = {
                        "at": series.dates[turn_out["i"]],
                        "ref": series.dates[ref_i],
                        "atI": int(turn_out["i"]),
                        "refI": int(ref_i),
                        "label": f"阶段回落 {dd_pct:.1f}%" if non_invest else f"最大回撤 {dd_pct:.1f}%",
                        "sub": pb_sub,
                    }
                if i0 + 25 < ref_i < turn_out["i"] - 25 and abs(dd_pct) >= 35.0:
                    peak_hold = {
                        "i": int(ref_i),
                        "hold": 1.65,
                        "label": "阶段峰值" if non_invest else "阶段高点",
                    }
                if idx > 0 and turn_out["role"] == "crash":
                    grade = "danger"

        # Persistent ceiling-locked goal line when chapter climbs back to reclaim a PRIOR chapter's historic peak!
        # Note: in camera.mjs, any active goal forces wide `isQuest` framing. So when the user explicitly
        # overrides a recovery chapter to a non-quest camera (e.g. `close`/`follow`), omit the goal lock
        # so the requested camera technique genuinely takes effect.
        goal = None
        if turn_out and turn_out["role"] == "recover":
            ref_i = turn_out.get("base")
            if ref_i is not None and 0 <= ref_i <= i0 + 15 and ref_i < turn_out["i"]:
                if not cam_locked or cam in ("quest", "horizon"):
                    peak_p = series.close[ref_i]
                    span_ym = _years_months(series.dates[ref_i], series.dates[turn_out["i"]])
                    goal = {
                        "level": round(float(peak_p), max(2, series.decimals)),
                        "label": f"{series.dates[ref_i][:4]} 年前高",
                        "refI": int(ref_i),
                        "crossI": int(turn_out["i"]),
                        "crossLabel": f"历时 {span_ym} 收复前高",
                        "siegeHud": True,
                    }
                    if not cam_locked:
                        cam = "quest"
                    grade = "cold"
        elif cam_locked and cam in ("quest", "horizon") and i0 > 10:
            ref_i = max(range(0, i0 + 1), key=lambda m: series.close[m])
            peak_p = series.close[ref_i]
            if peak_p > 0 and series.close[i0] < peak_p * 0.96:
                cross_i = next((k for k in range(i0 + 1, i1 + 1) if series.close[k] >= peak_p * 0.995), None)
                if cross_i is not None:
                    span_ym = _years_months(series.dates[ref_i], series.dates[cross_i])
                    goal = {
                        "level": round(float(peak_p), max(2, series.decimals)),
                        "label": f"{series.dates[ref_i][:4]} 年前高",
                        "refI": int(ref_i),
                        "crossI": int(cross_i),
                        "crossLabel": f"历时 {span_ym} 收复前高",
                        "siegeHud": True,
                    }

        # Guarantee adjacent chapters never share the same camera framing mode (unless explicitly locked).
        if not cam_locked and idx > 0 and cam == chapters[idx - 1]["camera"]:
            if cam in ("follow", "close"):
                cam = "macro" if ch_bars > 2200 else ("breakout" if intimate_closeup else "climb")
            else:
                cam = "follow" if close_friendly else ("climb" if cam != "climb" else "macro")

        # Detect major intra-chapter crisis (e.g. 2008 GFC inside 2002->2015 quest) for local zoom focus!
        focus_window = (
            _find_intra_chapter_focus(series, feats, i0, i1)
            if (cam in ("quest", "macro") and not pullback)
            else None
        )
        # For close-up chapters (`follow`/`close`), identify a sharp climax battle window
        # (e.g. COVID 2020 plunge) so the dual-speed clock slows to ~12-28 bars/s for readable
        # close-up storytelling while gliding wide across quieter lead-in years.
        battle_window = None
        if cam in ("follow", "close") and pullback:
            bw_span = int(pullback["atI"]) - int(pullback["refI"])
            if 12 <= bw_span <= 280 and int(pullback["refI"]) > i0 + 25:
                battle_window = {
                    "i0": int(max(i0 + 1, int(pullback["refI"]) - min(18, max(8, bw_span // 3)))),
                    "i1": int(pullback["atI"]),
                }

        title, short_title = _chapter_titles(series, i0, i1, chase_pos, n_chase_total, turn_in, turn_out)
        if short_title in used_shorts:
            alt_short = title.split("·")[0].strip()[:9]
            short_title = alt_short if (alt_short and alt_short not in used_shorts) else f"第{idx + 1}章"
        used_shorts.add(short_title)

        chapter = {
            "id": f"ch-{idx + 1}",
            "title": title,
            "shortTitle": short_title,
            "role": ch_role,
            "enter": ch_enter,
            "exit": ch_exit,
            "range": [series.dates[i0], series.dates[i1]],
            "i0": int(i0),
            "i1": int(i1),
            "targetDuration": seg_dur,
            "holdOutro": hold_outro,
            "camera": cam,
            "energy": energy,
            "grade": grade,
            "music": music_spec,
        }
        if pullback:
            chapter["pullback"] = pullback
        if peak_hold:
            chapter["peakHold"] = peak_hold
        if recovery_math:
            chapter["recoveryMath"] = recovery_math
        if goal:
            chapter["goal"] = goal
        if focus_window:
            chapter["focusWindow"] = focus_window
        if battle_window:
            chapter["battleWindow"] = battle_window
        if is_last_chase:
            chapter["outroCamera"] = "overview"
        chapters.append(chapter)
        chase_pos += 1

    episodes_mod.attach_chapter_episodes(series, chapters)

    return {
        "title": series.title,
        "trackAssign": track_assign,
        "chapters": chapters,
        "acts": chapters,
        "trackInfos": track_infos,
    }


def pick_compact_single_arc(series, *, total_duration=None, primary_track=None, primary_audio=None):
    """For compact series (< 280 bars) paired with a long unclipped song, select ONE tight
    high-energy musical arc (buildup -> climax -> natural outro, ~22–44s) so the film stays
    punchy and close-up instead of stretching 100–250 bars across a 3-minute track.
    """
    n_bars = len(series)
    if n_bars < 20 or n_bars >= 280:
        return None
    if total_duration is not None and float(total_duration) <= 52.0:
        return None
    tid = primary_track or (str(primary_audio) if primary_audio is not None else None)
    if not tid:
        return None
    info = stitch_mod.analyze_track(tid)
    dur = float(info.get("duration") or 0.0)
    if dur <= 52.0:
        return None
    target_dur = round(float(max(20.0, min(42.0, 16.0 + n_bars / 10.5))), 2)
    cands = _arc_candidates_for_slot(info, slot_role="finale", enter="intro", target_dur=target_dur)
    if not cands or (float(cands[0]["s1"]) - float(cands[0]["s0"])) > target_dur + 5.5:
        open_cands = _arc_candidates_for_slot(info, slot_role="open", enter="intro", target_dur=target_dur)
        if open_cands:
            cands = sorted(cands + open_cands, key=lambda c: abs((c["s1"] - c["s0"]) - target_dur) - 0.05 * c["score"])
    if not cands:
        return None
    best = cands[0]
    s0, s1 = float(best["s0"]), float(best["s1"])
    if s1 - s0 < 15.0 or s1 - s0 >= dur - 6.0:
        return None
    return {
        "track": tid,
        "from": round(s0, 6),
        "to": round(s1, 6),
        "duration": round(s1 - s0, 3),
        "trackInfos": {tid: info},
    }


def _turn_hint_label(series, turn):
    role = turn.get("role")
    if role == "recover":
        ref_i = turn.get("base")
        yrs = 0
        if ref_i is not None and 0 <= ref_i < turn["i"]:
            d0 = date.fromisoformat(series.dates[ref_i][:10])
            d1 = date.fromisoformat(series.dates[turn["i"]][:10])
            yrs = max(0, int((d1 - d0).days // 365.25))
        return f"{yrs}年收复前高" if yrs >= 3 else "收复前高"
    if role in ("bottom", "crash"):
        depth = float(turn.get("depth") or 0.0)
        if depth >= 0.40:
            return f"深度回撤 -{depth * 100:.0f}%"
        if depth >= 0.12:
            return f"阶段回调 -{depth * 100:.0f}%"
        return "阶段低点"
    if turn.get("label"):
        return str(turn["label"])[:14]
    return "章节分界"


def build_sparkline_payload(series, feats, *, samples=180):
    """Build a compact normalized price sparkline + structural turn snap points for Step 2 UI."""
    n = len(series)
    if n <= 0:
        return {"indices": [], "dates": [], "values": [], "turns": [], "eras": []}
    k = min(n, max(2, int(samples)))
    if k == n:
        idxs = list(range(n))
    else:
        idxs = sorted({int(round(j * (n - 1) / (k - 1))) for j in range(k)})
    raw_closes = [float(series.close[i]) for i in idxs]
    all_pos = all(v > 0 for v in raw_closes)
    vals = [math.log(v) for v in raw_closes] if all_pos else raw_closes
    lo, hi = min(vals), max(vals)
    span = (hi - lo) if hi > lo else 1.0
    norm = [round((v - lo) / span, 4) for v in vals]

    # Expose top well-spaced structural turning points so dragging a divider snaps cleanly.
    snap_turns = []
    if n >= 60:
        for t in _find_structural_turns(series, feats, min(8, max(3, n // 120))):
            if t.get("role") == "split":
                continue
            ti = int(t["i"])
            snap_turns.append({
                "i": ti,
                "date": series.dates[ti],
                "role": t["role"],
                "label": _turn_hint_label(series, t),
            })

    eras = [
        {"i0": int(e["i0"]), "i1": int(e["i1"]), "label": str(e["label"])}
        for e in (series.eras or ())
    ]
    return {
        "indices": idxs,
        "dates": [series.dates[i] for i in idxs],
        "values": norm,
        "turns": snap_turns,
        "eras": eras,
    }


def preview_chapter_plan(series, feats, *, count=None, boundaries=None, selected_tracks=None,
                         track_assign=DEFAULT_TRACK_ASSIGN, sparkline=None, market_id=None,
                         cameras=None, include_bookends=True, min_ranking_entries=None):
    """Fast (< 15 ms, zero audio decoding) chapter preview for the pre-render 3-step workbench UI."""
    from rhythm_catalogue import CATALOGUE, TRACKS

    track_assign = track_assign if track_assign in TRACK_ASSIGN_MODES else DEFAULT_TRACK_ASSIGN
    n = len(series)
    i_start = int(min(n - 2, max(3, n // 220))) if n > 4 else 0
    rec_count = _target_chapter_count(
        series, total_duration=180.0, primary_clip=None, include_bookends=include_bookends,
    )
    max_count = min(MAX_CHAPTER_COUNT, max(3 if (include_bookends and n >= 24) else 1, n // 20 + (2 if include_bookends else 0)))
    if count is None or str(count).lower() == "auto":
        actual_count = max(1, min(max_count, rec_count))
    else:
        actual_count = max(1, min(max_count, int(count)))

    if cameras is None:
        cam_hints = _default_camera_hints(
            series, actual_count, include_bookends=include_bookends, custom_bounds=boundaries,
        )
    else:
        cam_hints = [
            (cameras[i] if i < len(cameras) and cameras[i] in CHAPTER_CAMERAS else None)
            for i in range(actual_count)
        ]

    # Default track pool for fast recommendations (prefer non-outro tracks for chase chapters
    # unless explicitly supplied, while reserving outro tracks like filaments for ranking slots).
    valid_pool = [tid for tid in (selected_tracks or ()) if is_resolvable_track(tid, TRACKS)]
    if not valid_pool:
        rec_music = [
            tid for tid, entry in (CATALOGUE.get("music") or {}).items()
            if tid in TRACKS and entry.get("recommended") and entry.get("category") != "outro"
        ]
        if not rec_music:
            rec_music = [tid for tid in (CATALOGUE.get("music") or {}) if tid in TRACKS]
        valid_pool = rec_music[:max(4, actual_count)]

    if sparkline is None:
        sparkline = build_sparkline_payload(series, feats)

    ranking_summary = _ranking_summary(series)
    if "ranking" in cam_hints:
        validate_ranking_entries(getattr(series, "ranking", None), min_entries=min_ranking_entries)

    if actual_count == 1:
        is_rk = (cam_hints[0] == "ranking")
        is_fb = (cam_hints[0] == "flashback")
        cam = "ranking" if is_rk else ("flashback" if is_fb else _default_single_camera(series))
        if is_rk:
            tid = _pick_default_outro_track() or (valid_pool[0] if valid_pool else None)
        elif is_fb and "xenogenesis" in TRACKS:
            tid = "xenogenesis"
        else:
            tid = valid_pool[0] if valid_pool else None
        if is_rk:
            ch0_title = _ranking_chapter_title(series)
        elif is_fb:
            ch0_title = "序幕"
        else:
            ch0_title = series.title or "全片单章"
        ch0_item = {
            "index": 0,
            "id": "ch-1",
            "i0": 0,
            "i1": max(0, n - 1),
            "fromDate": series.dates[0] if n else "",
            "toDate": series.dates[-1] if n else "",
            "title": ch0_title,
            "shortTitle": "榜单" if is_rk else ("序幕" if is_fb else ch0_title[:8]),
            "role": "ranking" if is_rk else ("flashback" if is_fb else "triumph"),
            "camera": cam,
            "cameraLabel": CHAPTER_CAMERAS.get(cam, cam),
            "track": tid,
            "isRanking": is_rk,
            "isFlashback": is_fb,
        }
        if is_rk and tid:
            rk_sec = _default_ranking_section(tid)
            if rk_sec is not None:
                ch0_item.update({
                    "sectionId": rk_sec.get("id", ""),
                    "srcFrom": float(rk_sec.get("from", 0.0)),
                    "srcTo": float(rk_sec.get("to", 0.0)),
                })
        return {
            "market": market_id,
            "title": series.title,
            "observations": n,
            "from": series.dates[0] if n else "",
            "to": series.dates[-1] if n else "",
            "iStart": 0,
            "recommendedCount": min(max_count, rec_count),
            "maxCount": max_count,
            "count": 1,
            "boundaries": [0, max(0, n - 1)],
            "chapters": [ch0_item],
            "sparkline": sparkline,
            "rankingSummary": ranking_summary,
        }

    has_special = any(c in ("ranking", "flashback") for c in cam_hints)
    if has_special:
        slot_ranges, slot_turns_in, slot_turns_out, full_bounds, chase_turns = _partition_chapters_with_ranking(
            series, feats, actual_count, cam_hints, boundaries, i_start,
        )
        actual_chapters = actual_count
        chase_slots = [idx for idx in range(actual_chapters) if cam_hints[idx] not in ("ranking", "flashback")]
        c_roles, c_enters, _c_exits = _derive_chapter_arc_meta(chase_turns, len(chase_slots)) if chase_slots else ([], [], [])
        chapter_roles, chapter_enters = [], []
        c_pos = 0
        for idx in range(actual_chapters):
            if cam_hints[idx] == "ranking":
                chapter_roles.append("ranking")
                chapter_enters.append("drop")
            elif cam_hints[idx] == "flashback":
                chapter_roles.append("flashback")
                chapter_enters.append("drop")
            else:
                chapter_roles.append(c_roles[c_pos])
                chapter_enters.append("intro" if (idx > 0 and cam_hints[idx - 1] == "flashback") else c_enters[c_pos])
                c_pos += 1
    else:
        if boundaries:
            full_bounds, turns = resolve_turns_from_boundaries(series, feats, boundaries, expected_count=actual_count)
        else:
            turns = _find_structural_turns(series, feats, actual_count - 1)
            full_bounds = [i_start] + [t["i"] for t in turns] + [n - 1]
        actual_chapters = len(full_bounds) - 1
        slot_ranges = [(full_bounds[i], full_bounds[i + 1]) for i in range(actual_chapters)]
        slot_turns_in = [turns[i - 1] if i > 0 else None for i in range(actual_chapters)]
        slot_turns_out = [turns[i] if i < len(turns) else None for i in range(actual_chapters)]
        chapter_roles, chapter_enters, _chapter_exits = _derive_chapter_arc_meta(turns, actual_chapters)

    fast_infos = {}
    if len(valid_pool) == 1:
        track_seq = [valid_pool[0]] * actual_chapters
    elif valid_pool:
        if track_assign == "mood":
            track_seq = _assign_tracks_by_mood(valid_pool, chapter_roles, fast_infos, fast_meta=True)
        else:
            track_seq = [valid_pool[i % len(valid_pool)] for i in range(actual_chapters)]
    else:
        track_seq = [None] * actual_chapters

    # Default ranking slots to a high-energy NCS climax anthem and flashback slots to a punchy drop track
    # that contrasts with the immediately following chronological chapter.
    if not selected_tracks:
        for idx in range(actual_chapters):
            if cam_hints[idx] == "ranking":
                outro_default = _pick_default_outro_track(used_tracks=track_seq)
                if outro_default:
                    track_seq[idx] = outro_default
            elif cam_hints[idx] == "flashback":
                next_tid = track_seq[idx + 1] if idx + 1 < actual_chapters else None
                if next_tid == "xenogenesis" and "passo-funk" in TRACKS:
                    track_seq[idx] = "passo-funk"
                elif "xenogenesis" in TRACKS:
                    track_seq[idx] = "xenogenesis"
                elif "passo-funk" in TRACKS:
                    track_seq[idx] = "passo-funk"

    n_chase_total = max(1, sum(1 for c in cam_hints[:actual_chapters] if c not in ("ranking", "flashback")))
    default_cameras, _energy_cycle, _grade_cycle = _default_chapter_presets(n_chase_total)
    used_shorts = set()
    chapters_out = []
    chase_pos = 0
    for idx in range(actual_chapters):
        i0, i1 = slot_ranges[idx]
        if cam_hints[idx] == "flashback":
            fb_title = "序幕"
            chapters_out.append({
                "index": idx,
                "id": f"ch-{idx + 1}",
                "i0": int(i0),
                "i1": int(i1),
                "fromDate": series.dates[i0],
                "toDate": series.dates[i1],
                "title": fb_title,
                "shortTitle": "序幕",
                "role": "flashback",
                "camera": "flashback",
                "cameraLabel": CHAPTER_CAMERAS["flashback"],
                "track": track_seq[idx],
                "isRanking": False,
                "isFlashback": True,
            })
            continue
        if cam_hints[idx] == "ranking":
            rk_title = _ranking_chapter_title(series)
            tid = track_seq[idx]
            item = {
                "index": idx,
                "id": f"ch-{idx + 1}",
                "i0": int(i0),
                "i1": int(i1),
                "fromDate": series.dates[i0],
                "toDate": series.dates[i1],
                "title": rk_title,
                "shortTitle": "榜单",
                "role": "ranking",
                "camera": "ranking",
                "cameraLabel": CHAPTER_CAMERAS["ranking"],
                "track": tid,
                "isRanking": True,
                "isFlashback": False,
            }
            if tid:
                rk_sec = _default_ranking_section(tid)
                if rk_sec is not None:
                    item.update({
                        "sectionId": rk_sec.get("id", ""),
                        "srcFrom": float(rk_sec.get("from", 0.0)),
                        "srcTo": float(rk_sec.get("to", 0.0)),
                    })
            chapters_out.append(item)
            continue

        turn_in = slot_turns_in[idx]
        turn_out = slot_turns_out[idx]
        slot_role = "open" if chase_pos == 0 else ("finale" if chase_pos == n_chase_total - 1 else "mid")
        ch_bars = max(1, i1 - i0)
        est_dur = _chapter_target_duration(ch_bars, n, slot_role, n_chase_total) or (
            42.0 if slot_role == "finale" else (38.0 if chapter_enters[idx] == "intro" else 34.0)
        )
        est_active = max(8.0, est_dur - (3.5 if chase_pos > 0 else 1.5))
        est_spd = ch_bars / est_active
        close_friendly = (est_spd <= 82.0 and ch_bars <= 2200)
        intimate_closeup = (n < 1600 and est_spd <= 24.0 and ch_bars <= 520)

        cam = cam_hints[idx] if cam_hints[idx] in CHAPTER_CAMERAS else default_cameras[min(chase_pos, len(default_cameras) - 1)]
        cam_explicit = cam_hints[idx] in CHAPTER_CAMERAS
        if not cam_explicit:
            if cam in ("follow", "close") and not close_friendly:
                cam = "macro" if (ch_bars > 2600 or est_spd > 110.0) else "climb"
            elif cam == "climb" and close_friendly and (chase_pos == 0 or chapters_out[idx - 1]["camera"] != "follow"):
                cam = "follow"
            elif intimate_closeup:
                if chase_pos == 0 and cam == "follow":
                    cam = "close"
                elif cam == "quest" and not (turn_out and turn_out["role"] == "recover"):
                    cam = "follow"
            if turn_out and turn_out["role"] == "recover":
                ref_i = turn_out.get("base")
                if ref_i is not None and 0 <= ref_i <= i0 + 15 and ref_i < turn_out["i"]:
                    cam = "quest"
            if idx > 0 and chapters_out[idx - 1]["camera"] not in ("ranking", "flashback") and cam == chapters_out[idx - 1]["camera"]:
                if cam in ("follow", "close"):
                    cam = "macro" if ch_bars > 2200 else ("breakout" if intimate_closeup else "climb")
                else:
                    cam = "follow" if close_friendly else ("climb" if cam != "climb" else "macro")

        title, short_title = _chapter_titles(series, i0, i1, chase_pos, n_chase_total, turn_in, turn_out)
        if short_title in used_shorts:
            alt_short = title.split("·")[0].strip()[:9]
            short_title = alt_short if (alt_short and alt_short not in used_shorts) else f"第{idx + 1}章"
        used_shorts.add(short_title)

        chapters_out.append({
            "index": idx,
            "id": f"ch-{idx + 1}",
            "i0": int(i0),
            "i1": int(i1),
            "fromDate": series.dates[i0],
            "toDate": series.dates[i1],
            "title": title,
            "shortTitle": short_title,
            "role": chapter_roles[idx],
            "camera": cam,
            "cameraLabel": CHAPTER_CAMERAS.get(cam, cam),
            "track": track_seq[idx],
            "isRanking": False,
            "isFlashback": False,
        })
        chase_pos += 1

    return {
        "market": market_id,
        "title": series.title,
        "observations": n,
        "from": series.dates[0],
        "to": series.dates[-1],
        "iStart": i_start,
        "recommendedCount": min(max_count, rec_count),
        "maxCount": max_count,
        "count": actual_chapters,
        "boundaries": [int(b) for b in full_bounds],
        "chapters": chapters_out,
        "sparkline": sparkline,
        "rankingSummary": ranking_summary,
    }

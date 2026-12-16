"""Composable timeline overlay track planner (divide-and-conquer layer).

The main narrative spine (``timeline.py`` / ``auto_acts.py`` / ``stitch.py``)
computes the beat-locked clock, chapters, hits, combos, and camera cues.
This module operates cleanly on top of that spine to compose pluggable overlay
tracks — starting with the full-film **Icon Spotlight Track** (``icons``) —
from verified data-source brand milestones.
"""

from __future__ import annotations

import re

from hype.icons import is_brand_icon, resolve_event_icon
from hype.timeline import _clock_time_of

# Mechanical / purely technical price-action labels that should NOT become Hero Icon Spotlights
# (they remain regular chart hits or bottom cards).
_NOISE_TITLE_RE = re.compile(
    r"(?:单日(?:上涨|下挫|大跌|急跌|急弹|暴跌|反弹)|"
    r"[二三四五]连[涨跌]|"
    r"(?:三|五|十|二十|20)\s*日(?:上行|下挫|反弹|回撤|累计|高位|低位)|"
    r"月线(?:走强|回撤)|"
    r"\d+\s*月(?:收涨|收跌|波段|低点|高点|急跌|五日|三日)|"
    r"刷新近|跌破近|波段(?:低点|高点)|"
    r"收复\s*\d{4}\s*年\s*\d+\s*月|"
    r"反弹遇阻|收官|第二年继续|一季度回升|发布首年|十月收盘)"
)


def _is_spotlight_worthy(title: str, icon_id: str, tier: int, explicit_icon: bool, available_icons=None) -> bool:
    """Return True ONLY when an event has a valid icon from the dataset's ``icons`` map."""
    t = (title or "").strip()
    if not t:
        return False
    if _NOISE_TITLE_RE.search(t):
        return False
    return is_brand_icon(icon_id, available_icons)


def _snap_near_beat(t: float, beats, max_delta: float = 0.26) -> float:
    if not beats:
        return round(float(t), 4)
    best = t
    best_d = max_delta
    for b in beats:
        bt = float(b["at"] if isinstance(b, dict) else b[0])
        d = abs(bt - t)
        if d < best_d:
            best_d = d
            best = bt
    return round(float(best), 4)


def _blocked_windows(episodes, cues, camera_cues, goals, music_seams, t_end: float) -> list[tuple[float, float]]:
    """Collect time spans where another full-stage overlay owns the screen."""
    spans: list[tuple[float, float]] = []
    for ep in episodes or ():
        t0 = float(ep.get("t0", 0.0))
        t1 = float(ep.get("t1", t0))
        spans.append((t0 - 0.35, t1 + 0.25))
    for cue in cues or ():
        ctype = cue.get("type")
        if ctype in ("alert", "stat"):
            spans.append((float(cue["t"]) - 0.25, float(cue.get("until", cue["t"] + 2.2)) + 0.20))
        elif ctype == "goal" and cue.get("cross"):
            ct = float(cue["cross"]["t"])
            spans.append((ct - 0.25, ct + 2.25))
    for gc in goals or ():
        if gc.get("cross"):
            ct = float(gc["cross"]["t"])
            spans.append((ct - 0.25, ct + 2.25))
    for cc in camera_cues or ():
        if cc.get("kind") == "pullback" and cc.get("label"):
            ct = float(cc["t"])
            until = float(cc.get("bannerUntil") if cc.get("bannerUntil") is not None else (ct + float(cc.get("hold") or 2.0)))
            spans.append((ct - 0.25, until + 0.15))
    for ms in music_seams or ():
        st = float(ms.get("t", -99.0))
        spans.append((st - 0.28, st + 0.35))
    spans.append((t_end - 0.45, t_end + 99.0))
    return spans


def _hits_blocked(t0: float, t1: float, blocked: list[tuple[float, float]]) -> bool:
    for b0, b1 in blocked:
        if t0 < b1 and t1 > b0:
            return True
    return False


def _clip_against_blocked(t0: float, t1: float, blocked: list[tuple[float, float]]) -> float:
    out = t1
    for b0, b1 in blocked:
        if b0 > t0 + 0.25 and b0 < out:
            out = min(out, b0 - 0.08)
    return out


def _score_candidate(ev: dict, icon_info: dict, *, has_card: bool = False) -> float:
    score = float(ev.get("tier", 2)) * 8.0 + float(ev.get("weight", 5.0)) * 3.0 + 48.0
    if icon_info.get("explicit"):
        score += 8.0
    if has_card:
        score += 9.0
    return score


def enrich_cards_with_icons(cards, series) -> None:
    """Attach ``icon``, ``brand``, and optional ``iconColor`` onto scheduled cards in-place."""
    if not cards:
        return
    available_icons = getattr(series, "icons", None) or {}
    by_date_title = {}
    by_date = {}
    for ev in getattr(series, "events", None) or ():
        d = ev.get("date")
        t = ev.get("title")
        if d and t:
            by_date_title[(d, t)] = ev
        if d and d not in by_date:
            by_date[d] = ev
    for card in cards:
        if card.get("icon") and not is_brand_icon(card.get("icon"), available_icons):
            card.pop("icon", None)
        if card.get("icon"):
            continue
        raw_ev = by_date_title.get((card.get("date"), card.get("title"))) or by_date.get(card.get("date"))
        src = {
            "title": card.get("title") or "",
            "summary": card.get("sub") or (raw_ev.get("summary", "") if raw_ev else ""),
            "icon": (raw_ev.get("icon") if raw_ev else "") or "",
            "brand": (raw_ev.get("brand") if raw_ev else "") or "",
            "iconColor": (raw_ev.get("iconColor") if raw_ev else "") or "",
            "dir": card.get("dir") or "",
        }
        res = resolve_event_icon(src, available_icons=available_icons)
        if res["icon"]:
            card["icon"] = res["icon"]
            if res["brand"]:
                card["brand"] = res["brand"]
            if res["color"] and src["iconColor"]:
                card["iconColor"] = res["color"]


def compose_icon_track(
    series,
    *,
    clock: dict,
    t0: float = 0.0,
    t1: float = 0.0,
    t_end: float | None = None,
    i0: int = 0,
    i1: int | None = None,
    cards=None,
    episodes=None,
    cues=None,
    camera_cues=None,
    goals=None,
    music_seams=None,
    beats=None,
    chapters=None,
) -> list[dict]:
    """Compose a full-film, collision-free **Icon Spotlight Track** on top of the timeline spine.

    Merges:
      1. Explicit AI-authored ``type == "icon"`` cues (highest priority, never dropped)
      2. Iconic brand & milestone events from ``series.events`` / ``cards`` distributed across
         every chapter so icons shine throughout the entire film (not just one episode).
    """
    if not clock or not clock.get("t"):
        return []
    ts, vs, slopes = clock["t"], clock["i"], clock["m"]
    end_limit = float(t_end if t_end is not None else t1)
    span = max(0.1, end_limit - t0)
    bar_hi = (len(series) - 1) if i1 is None else min(len(series) - 1, int(i1))
    bar_lo = max(0, int(i0))

    blocked = _blocked_windows(episodes, cues, camera_cues, goals, music_seams, end_limit)
    # Track dates already featured inside episode aside cards so we never double-show them.
    aside_dates = {
        as_ev.get("date")
        for ep in (episodes or ())
        for as_ev in (ep.get("aside") or ())
        if as_ev.get("date")
    }

    placed: list[dict] = []
    used_dates: set[str] = set(aside_dates)
    used_titles: set[str] = set()

    available_icons = getattr(series, "icons", None) or {}

    # 1. Place explicit AI-authored `type: "icon"` cues first (only if backed by dataset icons).
    for cue in cues or ():
        if cue.get("type") != "icon":
            continue
        res = resolve_event_icon(cue, available_icons=available_icons)
        resolved_logo = res["icon"]
        if not resolved_logo:
            continue
        item = {
            "t": round(float(cue["t"]), 4),
            "until": round(float(cue.get("until", cue["t"] + 2.35)), 4),
            "i": int(cue.get("i", bar_lo)),
            "date": str(cue.get("date") or ""),
            "title": str(cue.get("title") or ""),
            "brand": str(cue.get("brand") or res["brand"] or ""),
            "icon": resolved_logo,
            "anchor": str(cue.get("anchor") or "auto"),
            "source": "cue",
        }
        if cue.get("iconColor") or cue.get("color"):
            item["color"] = str(cue.get("iconColor") or cue.get("color"))
        if cue.get("eventId"):
            item["eventId"] = cue["eventId"]
        placed.append(item)
        if item["date"]:
            used_dates.add(item["date"])
        if item["title"]:
            used_titles.add(item["title"])

    # Index scheduled cards by (date, title) and date so spotlight timing stays lock-step with cards.
    card_by_key = {}
    card_by_date = {}
    for c in cards or ():
        d = c.get("date")
        tt = c.get("title")
        if d and tt:
            card_by_key[(d, tt)] = c
        if d and d not in card_by_date:
            card_by_date[d] = c

    # 2. Gather candidate iconic events across the full bar window [bar_lo, bar_hi].
    candidates = []
    seen_keys = set()
    start_guard = t0 + (1.15 if span >= 20.0 else 0.28)
    end_guard = end_limit - (1.35 if span >= 20.0 else 0.35)

    def _add_candidate(ev_dict, *, t_override=None, has_card=False):
        bi = int(ev_dict.get("i", -1))
        if bi <= bar_lo or bi >= bar_hi:
            return
        d = str(ev_dict.get("date") or "")
        title = str(ev_dict.get("title") or "").strip()
        if not title or d in used_dates or title in used_titles:
            return
        key = (d, title)
        if key in seen_keys:
            return
        tier = int(ev_dict.get("tier", 2))
        res = resolve_event_icon(ev_dict, available_icons=available_icons)
        if not res["icon"]:
            return
        if not _is_spotlight_worthy(title, res["icon"], tier, res["explicit"], available_icons=available_icons):
            return
        t_ev = float(t_override) if t_override is not None else _clock_time_of(ts, vs, slopes, float(bi))
        if t_ev < start_guard or t_ev > end_guard:
            return
        if not has_card:
            t_ev = _snap_near_beat(t_ev, beats)
        if _hits_blocked(t_ev, t_ev + 0.95, blocked):
            return
        seen_keys.add(key)
        candidates.append({
            "t": round(t_ev, 4),
            "i": bi,
            "date": d,
            "title": title,
            "brand": res["brand"],
            "icon": res["icon"],
            "color": str(ev_dict.get("iconColor") or ""),
            "eventId": ev_dict.get("id") or "",
            "tier": tier,
            "score": _score_candidate(ev_dict, res, has_card=has_card),
        })

    for ev in getattr(series, "events", None) or ():
        matched_card = card_by_key.get((ev.get("date"), ev.get("title"))) or card_by_date.get(ev.get("date"))
        if matched_card and matched_card.get("title") == ev.get("title"):
            _add_candidate(ev, t_override=matched_card["t"], has_card=True)
        else:
            _add_candidate(ev, has_card=False)

    # Also consider high-value cards (e.g. structural milestone cards like "指数突破 1,000 点").
    for c in cards or ():
        if c.get("finale") or c.get("items"):
            continue
        c_date = c.get("date") or ""
        if not c_date or c_date in used_dates:
            continue
        ci = series.index_of(c_date)
        _add_candidate({
            "id": "",
            "i": ci,
            "date": c_date,
            "title": c.get("title", ""),
            "summary": c.get("sub", ""),
            "tier": int(c.get("tier", 2)),
            "weight": 6.0,
            "icon": c.get("icon", ""),
            "brand": c.get("brand", ""),
            "iconColor": c.get("iconColor", ""),
        }, t_override=c["t"], has_card=True)

    # 3. Distributed selection across chapters (or evenly across the film) so icons cover the whole arc!
    min_sep = 4.2 if span >= 55.0 else (3.1 if span >= 25.0 else 2.2)
    target_total = max(2, min(18, int(round(span / (8.5 if span >= 55.0 else 5.8)))))
    default_dur = 2.35 if span >= 45.0 else 2.05

    # Build time buckets (one per chapter if multi-act, else 3–4 even narrative buckets).
    if chapters and len(chapters) >= 2:
        buckets = [(float(ch["t0"]), float(ch["t1"])) for ch in chapters]
    else:
        n_b = 4 if span >= 32.0 else (3 if span >= 16.0 else 2)
        step_b = span / n_b
        buckets = [(t0 + k * step_b, t0 + (k + 1) * step_b) for k in range(n_b)]

    def _try_place(cand) -> bool:
        ct = cand["t"]
        if cand["date"] in used_dates or cand["title"] in used_titles:
            return False
        if any(abs(ct - ex["t"]) < min_sep for ex in placed):
            return False
        until = min(end_limit - (0.12 if span < 14.0 else 0.30), ct + default_dur)
        until = _clip_against_blocked(ct, until, blocked)
        for ex in placed:
            if ex["t"] > ct:
                until = min(until, ex["t"] - 0.20)
        if until - ct < (0.95 if span < 14.0 else 1.25):
            return False
        entry = {
            "t": round(ct, 4),
            "until": round(until, 4),
            "i": cand["i"],
            "date": cand["date"],
            "title": cand["title"],
            "brand": cand["brand"],
            "icon": cand["icon"],
            "anchor": "auto",
            "source": "data",
        }
        if cand["color"]:
            entry["color"] = cand["color"]
        if cand["eventId"]:
            entry["eventId"] = cand["eventId"]
        placed.append(entry)
        used_dates.add(cand["date"])
        used_titles.add(cand["title"])
        return True

    # Round 1: guarantee every chapter/bucket gets its top iconic moments (diversity across full film).
    per_bucket = max(1, (target_total + len(buckets) - 1) // len(buckets))
    for _pass in range(per_bucket):
        for b0, b1 in buckets:
            if len(placed) >= target_total:
                break
            b_cands = [c for c in candidates if b0 <= c["t"] < b1 and c["date"] not in used_dates]
            b_cands.sort(key=lambda c: (-c["score"], c["t"]))
            for cand in b_cands:
                if _try_place(cand):
                    break

    # Round 2: fill any remaining budget globally by highest editorial score.
    if len(placed) < target_total:
        for cand in sorted(candidates, key=lambda c: (-c["score"], c["t"])):
            if len(placed) >= target_total:
                break
            _try_place(cand)

    placed.sort(key=lambda it: it["t"])
    # Final clip against subsequent icon starts to guarantee zero overlap.
    for k in range(len(placed) - 1):
        max_u = placed[k + 1]["t"] - 0.18
        if placed[k]["until"] > max_u:
            placed[k]["until"] = round(max(placed[k]["t"] + 1.15, max_u), 4)
    return placed

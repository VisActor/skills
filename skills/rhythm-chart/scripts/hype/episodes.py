"""Algorithmic intra-chapter Episode detector & beat-budget planner.

An Episode turns a continuous multi-month drawdown inside a chapter into a
countable, rhythmic sequence inspired by data-story short-video choreography:
  1. Peak lock (HUD switches reference to the episode's prior high)
  2. Pre-drawn threshold ladder (-10% / -15% / -20%) breached one by one with a live ledger
  3. Optional recurring macro/policy series thread (e.g. "加息 · 第N次" with live rate counter & dots)
  4. Optional aside foreshadow card with brand vector icon (e.g. "ChatGPT 发布")
  5. Pull-back payoff reveal (full peak->trough bracket + hero drawdown % + bottom date)
"""

from __future__ import annotations

from hype.icons import is_brand_icon

_CN_DIGITS = ("零", "一", "二", "三", "四", "五", "六", "七", "八", "九")


def ordinal_cn(n: int) -> str:
    """Format 1..99 as '第一次', '第二次', ..., '第十二次', '第二十三次'."""
    n = int(n)
    if n <= 0:
        return f"第{n}次"
    if n < 10:
        body = _CN_DIGITS[n]
    elif n == 10:
        body = "十"
    elif n < 20:
        body = "十" + _CN_DIGITS[n % 10]
    elif n < 100:
        tens, ones = divmod(n, 10)
        body = _CN_DIGITS[tens] + "十" + (_CN_DIGITS[ones] if ones else "")
    else:
        body = str(n)
    return f"第{body}次"


def _find_best_drawdown_in_slice(closes, lo_peak: int, lo_trough: int, hi_trough: int):
    """Return ``(depth, peak_i, trough_i)`` of the deepest drawdown inside ``[lo_peak..hi_trough]``."""
    if hi_trough <= lo_trough + 15 or lo_trough <= lo_peak:
        return None
    best_dd = 0.0
    best_pk = lo_peak
    best_tr = lo_trough
    run_pk = lo_peak
    for k in range(lo_peak, hi_trough + 1):
        if closes[k] >= closes[run_pk]:
            run_pk = k
        if k >= lo_trough and k - run_pk >= 22 and closes[run_pk] > 0:
            dd = 1.0 - closes[k] / closes[run_pk]
            if dd > best_dd:
                best_dd = dd
                best_pk = run_pk
                best_tr = k
    if best_dd <= 0.0:
        return None
    return best_dd, int(best_pk), int(best_tr)


def _match_best_thread(series, peak_i: int, trough_i: int):
    """Find the strongest monotonic macro thread overlapping ``[peak_i, trough_i]`` (>= 3 steps)."""
    threads = getattr(series, "threads", None) or ()
    best = None
    best_score = -1.0
    for th in threads:
        by_cycle = {}
        for it in th.get("items") or ():
            bi = int(it["i"])
            if peak_i - 3 <= bi <= trough_i - 2:
                by_cycle.setdefault(it["cycleId"], []).append(it)
        for cyc_id, raw_list in by_cycle.items():
            # Enforce strictly increasing bar index inside (peak_i, trough_i)
            dedup = []
            last_i = peak_i
            for it in sorted(raw_list, key=lambda x: (int(x["i"]), str(x["date"]))):
                bi = int(it["i"])
                if bi <= last_i or bi >= trough_i - 1:
                    continue
                dedup.append(it)
                last_i = bi
            if len(dedup) < 3:
                continue
            d_dir = dedup[0]["dir"]
            # Tightening hikes into a bear drawdown carry direct causal narrative tension.
            causal_mul = 1.45 if d_dir == "up" else 0.78
            score = len(dedup) * 14.0 * causal_mul
            if score > best_score:
                best_score = score
                label = th["labelUp"] if d_dir == "up" else th["labelDown"]
                total_in_ep = len(dedup)
                items_out = []
                for idx_k, it in enumerate(dedup, start=1):
                    step_num = int(it.get("cycleStep") or idx_k)
                    items_out.append({
                        "i": int(it["i"]),
                        "date": it["date"],
                        "value": round(float(it["value"]), 4),
                        "delta": round(float(it["delta"]), 4),
                        "dir": d_dir,
                        "n": idx_k,
                        "cycleStep": step_num,
                        "ordinal": ordinal_cn(step_num),
                        "source": it["source"],
                    })
                best = {
                    "id": th["id"],
                    "cycleId": cyc_id,
                    "dir": d_dir,
                    "label": label,
                    "sub": th.get("sub") or "",
                    "unit": th.get("unit") or "%",
                    "deltaUnit": th.get("deltaUnit") or "",
                    "sourceLabel": th.get("sourceLabel") or "",
                    "total": total_in_ep,
                    "items": items_out,
                    "_score": score,
                }
    return best


def _extract_aside_events(series, peak_i: int, trough_i: int, thread):
    """Pick up to 1–2 iconic non-thread milestone events (especially brand/tech inflection points)."""
    thread_bars = {int(it["i"]) for it in (thread.get("items") if thread else ())}
    is_fed_thread = bool(thread and "fed" in str(thread.get("id") or ""))
    noise_terms = ("单日", "低点", "高点", "回撤", "波段", "五日", "三日", "月线", "三连", "累计", "VIX")
    cands = []
    span = max(1, trough_i - peak_i)
    for ev in getattr(series, "events", None) or ():
        bi = int(ev["i"])
        if not (peak_i + 6 <= bi <= trough_i + 3):
            continue
        if int(ev.get("tier", 1)) < 3:
            continue
        title = str(ev.get("title") or "").strip()
        if not title or any(nt in title for nt in noise_terms):
            continue
        if any(abs(bi - tb) <= 2 for tb in thread_bars):
            continue
        if is_fed_thread and (ev.get("icon") == "fed" or "加息" in title or "降息" in title or "利率" in title):
            continue
        if not is_brand_icon(ev.get("icon"), getattr(series, "icons", None)):
            continue
        prog = (bi - peak_i) / span
        weight = float(ev.get("weight", 6.0))
        # Favor iconic brand/product catalysts near the late-stage trough (foreshadowing the next era!)
        score = 45.0 + weight * 3.5 + (14.0 if prog >= 0.62 else 0.0)
        cands.append((score, bi, ev))
    cands.sort(key=lambda x: (-x[0], x[1]))
    chosen = []
    for _, bi, ev in cands:
        if any(abs(bi - int(prev["i"])) < max(18, span // 4) for prev in chosen):
            continue
        chosen.append({
            "id": ev.get("id") or "",
            "i": bi,
            "date": ev["date"],
            "title": ev["title"],
            "sub": ev.get("summary") or "",
            "icon": ev.get("icon") or "",
            "brand": ev.get("brand") or "",
        })
        if len(chosen) >= 1:
            break
    chosen.sort(key=lambda x: x["i"])
    return chosen


def attach_chapter_episodes(series, chapters, *, min_depth=0.20):
    """Detect and attach up to 1 Thread-Episode (+ at most 1 Ladder-Only Episode) onto ``chapters``."""
    if not chapters:
        return chapters
    closes = series.close
    raw_candidates = []
    for idx, ch in enumerate(chapters):
        i0, i1 = int(ch["i0"]), int(ch["i1"])
        ch_bars = i1 - i0
        if ch_bars < 140:
            continue
        pad_pk = max(18, int(ch_bars * 0.04))
        pad_in = max(36, int(ch_bars * 0.07))
        pad_out = max(48, int(ch_bars * 0.09))
        res = _find_best_drawdown_in_slice(closes, i0 + pad_pk, i0 + pad_in, i1 - pad_out)
        if res is None:
            continue
        depth, peak_i, trough_i = res
        if depth < min_depth:
            continue
        # Skip if identical to chapter-exit pullback or peakHold already featured in this chapter.
        pb = ch.get("pullback")
        if pb and (abs(int(pb["atI"]) - trough_i) <= 35 or abs(int(pb["refI"]) - peak_i) <= 25):
            continue

        thread = _match_best_thread(series, peak_i, trough_i)
        # Compute threshold ladder crossings strictly inside (peak_i, trough_i)
        levels = (0.10, 0.15, 0.20) if thread else ((0.10, 0.15, 0.20, 0.30) if depth >= 0.34 else (0.10, 0.15, 0.20))
        first_thread_i = int(thread["items"][0]["i"]) if thread else (trough_i + 1)
        peak_p = float(closes[peak_i])
        ladder = []
        last_li = peak_i
        for lv in levels:
            if lv >= depth - 0.015:
                continue
            thr_p = peak_p * (1.0 - lv)
            cross_i = next((k for k in range(last_li + 1, trough_i) if closes[k] <= thr_p), None)
            if cross_i is None or cross_i >= first_thread_i:
                continue
            ladder.append({
                "pct": -round(float(lv), 4),
                "label": f"-{int(round(lv * 100))}%",
                "level": round(thr_p, 4),
                "i": int(cross_i),
                "date": series.dates[cross_i],
            })
            last_li = cross_i

        if len(ladder) < 2 and not thread:
            continue

        aside = _extract_aside_events(series, peak_i, trough_i, thread)
        trough_p = float(closes[trough_i])
        dd_exact = (trough_p / peak_p - 1.0) if peak_p > 0 else -depth
        # Prefer non-quest chapters so quest chapters retain their signature ceiling siege.
        quest_pen = 0.55 if ch.get("goal") else 1.0
        total_score = (depth * 100.0 + (thread["_score"] if thread else 0.0) + (12.0 if aside else 0.0)) * quest_pen
        if thread:
            thread = {k: v for k, v in thread.items() if not k.startswith("_")}
        raw_candidates.append({
            "chapterIdx": idx,
            "score": round(total_score, 3),
            "hasThread": bool(thread),
            "episode": {
                "peakI": peak_i,
                "peakDate": series.dates[peak_i],
                "peakPrice": round(peak_p, 4),
                "troughI": trough_i,
                "troughDate": series.dates[trough_i],
                "troughPrice": round(trough_p, 4),
                "depth": round(float(depth), 5),
                "pct": round(float(dd_exact), 5),
                "ladder": ladder,
                "thread": thread,
                "aside": aside,
            },
        })

    # Budget: at most 1 Thread-Episode across the whole film (+ optionally 1 Ladder-Only in a clean chapter).
    thread_cands = sorted([c for c in raw_candidates if c["hasThread"]], key=lambda c: -c["score"])
    used_chapters = set()
    if thread_cands:
        win = thread_cands[0]
        ch = chapters[win["chapterIdx"]]
        ch["episode"] = win["episode"]
        ch.pop("focusWindow", None)
        used_chapters.add(win["chapterIdx"])

    ladder_cands = sorted(
        [c for c in raw_candidates if not c["hasThread"] and c["chapterIdx"] not in used_chapters],
        key=lambda c: -c["score"],
    )
    for lc in ladder_cands:
        ch = chapters[lc["chapterIdx"]]
        if ch.get("pullback") or ch.get("goal") or ch.get("focusWindow"):
            continue
        if lc["episode"]["depth"] >= 0.28:
            ch["episode"] = lc["episode"]
            break
    return chapters


def episode_duration_budget(ep: dict, period: float, chapter_span: float) -> float:
    """Compute target time allocation (in seconds, excluding post-trough hold) for ``[peakI, troughI]``."""
    period = max(0.30, min(0.70, float(period or 0.45)))
    n_lad = len(ep.get("ladder") or ())
    n_thr = len(((ep.get("thread") or {}).get("items")) or ())
    beats_needed = 2.0 * n_lad + 2.35 * n_thr + 3.0
    raw = beats_needed * period
    lo = min(5.2, chapter_span * 0.20)
    hi = min(13.2, chapter_span * 0.39)
    return float(max(lo, min(hi, raw)))

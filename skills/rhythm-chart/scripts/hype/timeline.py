"""Beat-locked film clock.

The film never stops: every frame advances the market. Time is distributed
over bars by volatility and by how interesting each stretch is, then the
chosen hits are pulled onto real beats of the song. A monotone cubic
(Fritsch–Carlson) through those anchors gives a smooth clock that the player
evaluates per frame.
"""

import datetime
import re

import numpy as np

_HAS_STAT_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|美元|亿美元|万亿美元|元|点|基点|万桶|千吨|倍|交易日|年)")
_STREAK_ID_RE = re.compile(r"-(?:four|five|six|seven|eight|nine|ten|twelve|thirteen)-(?:up|down)$")


def _parse_iso_days(date_str):
    try:
        parts = [int(p) for p in str(date_str or "").split("-")[:3]]
        while len(parts) < 3:
            parts.append(1)
        return datetime.date(parts[0], parts[1], parts[2]).toordinal()
    except (ValueError, TypeError):
        return None


def _era_label_at(eras, bar_i):
    label = ""
    for era in eras or ():
        if bar_i >= era["i0"]:
            label = era.get("label", "")
        else:
            break
    return label


def _clean_card_sub(ev, title, sub):
    """Keep only concrete stat-backed sublines so mobile cards stay punchy and clutter-free."""
    text = (sub or "").strip()
    if not text:
        return ""
    norm_t = re.sub(r"[\s·，。,.：:！!]+", "", title or "")
    norm_s = re.sub(r"[\s·，。,.：:！!]+", "", text)
    if norm_s == norm_t or (norm_t and norm_s in norm_t):
        return ""
    if not _HAS_STAT_RE.search(text):
        return ""
    return text


def _format_date_span(dates):
    ordered = sorted(d for d in dates if d)
    if not ordered:
        return ""
    a, b = ordered[0], ordered[-1]
    if a[:7] == b[:7]:
        return a[:7].replace("-", ".")
    if a[:4] == b[:4]:
        return f"{a[:7].replace('-', '.')} — {b[5:7]}"
    return f"{a[:7].replace('-', '.')} — {b[:7].replace('-', '.')}"


def _too_similar_title(a, b):
    ca = {ch for ch in (a or "") if "\u4e00" <= ch <= "\u9fff"}
    cb = {ch for ch in (b or "") if "\u4e00" <= ch <= "\u9fff"}
    if not ca or not cb:
        return False
    return len(ca & cb) / min(len(ca), len(cb)) >= 0.55


def monotone_slopes(ts, xs):
    n = len(ts)
    if n < 2:
        return [0.0] * n
    h = np.diff(ts)
    dx = np.diff(xs)
    delta = np.divide(dx, h, out=np.zeros_like(dx, dtype=np.float64), where=h > 1e-12)
    m = np.zeros(n)
    m[0], m[-1] = delta[0], delta[-1]
    for k in range(1, n - 1):
        if delta[k - 1] * delta[k] <= 0:
            m[k] = 0
        else:
            w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / delta[k - 1] + w2 / delta[k])
    for k in range(n - 1):
        if delta[k] == 0:
            m[k] = m[k + 1] = 0
    return m.tolist()


def _clock_time_of(ts, vs, slopes, target_i):
    """Invert the monotone Hermite clock to find the exact film time for bar ``target_i``."""
    if not ts or target_i <= vs[0]:
        return 0.0
    if target_i >= vs[-1]:
        k = len(vs) - 1
        while k > 0 and vs[k - 1] >= vs[-1] - 1e-9:
            k -= 1
        return float(ts[k])
    k = int(np.searchsorted(vs, target_i, side="right")) - 1
    k = max(0, min(len(ts) - 2, k))
    t0, t1 = float(ts[k]), float(ts[k + 1])
    y0, y1 = float(vs[k]), float(vs[k + 1])
    m0, m1 = float(slopes[k]), float(slopes[k + 1])
    h = t1 - t0
    if h <= 1e-9 or y1 <= y0:
        return t0
    lo, hi = 0.0, 1.0
    for _ in range(28):
        s = 0.5 * (lo + hi)
        s2 = s * s
        s3 = s2 * s
        val = (2 * s3 - 3 * s2 + 1) * y0 + (s3 - 2 * s2 + s) * h * m0 + (-2 * s3 + 3 * s2) * y1 + (s3 - s2) * h * m1
        if val < target_i:
            lo = s
        else:
            hi = s
    return round(t0 + 0.5 * (lo + hi) * h, 6)


def _pair_gap(a, b, mood="calm", compact=False):
    if a.get("group") and a.get("group") == b.get("group"):
        if a.get("cascade") or b.get("cascade") or a.get("pulse") or b.get("pulse"):
            return 0.0
        return 0.28 if compact else 0.30
    scale = 0.85 if mood in ("climax", "buildup") else 1.0
    if a["kind"] == "event" and b["kind"] == "event":
        return 1.15 if compact else 1.55
    if a["kind"] == "event" or b["kind"] == "event":
        if compact:
            return (0.62 if max(a["tier"], b["tier"]) >= 3 else 0.38) * scale
        return (0.95 if max(a["tier"], b["tier"]) >= 3 else 0.5) * scale
    if max(a["tier"], b["tier"]) >= 4:
        return (0.68 if compact else 0.82) * scale
    return (0.35 if compact else 0.40) * scale


def _mood_at(sections, t):
    for sec in sections:
        if sec["from"] <= t < sec["to"]:
            return sec["mood"]
    return sections[-1]["mood"] if sections else "calm"


def _macro_warp(natural, candidates, turning_points, i0, n, t_end, *, t0=0.0, i1=None):
    """Elastically warp natural pacing so top market shocks land on major music drops."""
    if i1 is None:
        i1 = n - 1
    span = t_end - t0
    if not turning_points or span < 15.0:
        return natural, 0
    drops = [tp for tp in turning_points if tp.get("kind") == "drop" and t0 + 0.08 * span <= tp["at"] <= t0 + 0.90 * span]
    if not drops:
        return natural, 0
    # Pick top well-spaced drops.
    drops.sort(key=lambda d: -d.get("intensity", 0.5))
    max_anchors = min(5, max(1, int(span // 42.0)))
    min_drop_sep = max(12.0, span * 0.14)
    chosen_drops = []
    for d in drops:
        if all(abs(d["at"] - prev["at"]) >= min_drop_sep for prev in chosen_drops):
            chosen_drops.append(d)
        if len(chosen_drops) >= max_anchors:
            break
    chosen_drops.sort(key=lambda d: d["at"])

    # Pick epic market anchors (tier >= 4, prioritising bottoms, cascades, crashes, recovers).
    epics = [c for c in candidates
             if i0 + 5 < c["i"] < i1 - 4
             and (c["tier"] >= 4 or c["kind"] == "cascade_finisher")
             and c["kind"] in ("bottom", "cascade_finisher", "crash", "recover", "gain", "event")]
    epics.sort(key=lambda c: -(c["score"] + (35.0 if c["kind"] in ("bottom", "cascade_finisher") else 0.0)))
    min_bar_sep = max(25, (i1 + 1 - i0) // (max_anchors * 3 + 2))
    dedup_epics = []
    for cand in epics:
        if all(abs(cand["i"] - prev["i"]) >= min_bar_sep for prev in dedup_epics):
            dedup_epics.append(cand)
    dedup_epics.sort(key=lambda c: c["i"])

    # Greedy monotone matching within a reasonable elastic stretch window.
    max_shift = max(9.0, 0.22 * span)
    anchors = [(t0, i0)]
    used_idx = set()
    for d in chosen_drops:
        td = float(d["at"])
        t_prev, i_prev = anchors[-1]
        best = None
        for idx, cand in enumerate(dedup_epics):
            if idx in used_idx or cand["i"] <= i_prev + 10:
                continue
            tc = float(natural[cand["i"]])
            if abs(tc - td) > max_shift:
                continue
            dt_nat = max(tc - float(natural[i_prev]), 1e-6)
            dt_new = td - t_prev
            stretch = dt_new / dt_nat
            if stretch < 0.38 or stretch > 2.6:
                continue
            match_score = cand["score"] - 4.0 * abs(tc - td)
            if best is None or match_score > best[0]:
                best = (match_score, idx, cand["i"])
        if best is not None:
            _, idx, bar_i = best
            used_idx.add(idx)
            anchors.append((td, bar_i))

    if len(anchors) <= 1:
        return natural, 0
    # Verify final segment stretch is sane.
    while len(anchors) > 1:
        t_last, i_last = anchors[-1]
        dt_nat = max(t_end - float(natural[i_last]), 1e-6)
        dt_new = t_end - t_last
        if 0.35 <= dt_new / dt_nat <= 2.8:
            break
        anchors.pop()
    if len(anchors) <= 1:
        return natural, 0
    anchors.append((t_end, i1))

    warped = natural.copy()
    for (ta, ia), (tb, ib) in zip(anchors, anchors[1:]):
        seg_nat = natural[ia:ib + 1]
        span_nat = float(seg_nat[-1] - seg_nat[0])
        if span_nat > 1e-9:
            warped[ia:ib + 1] = ta + (seg_nat - seg_nat[0]) / span_nat * (tb - ta)
        else:
            warped[ia:ib + 1] = np.linspace(ta, tb, ib - ia + 1)
    return warped, len(anchors) - 2


def _warp_with_peak(natural, i0, i1, t0, t_end, peak_i, peak_t):
    """Elastically warp natural pacing so bar ``peak_i`` lands exactly at ``peak_t``."""
    if not (i0 < peak_i < i1 and t0 + 0.25 < peak_t < t_end - 0.15):
        return natural, 0
    warped = natural.copy()
    for (ta, ia), (tb, ib) in (((t0, i0), (peak_t, peak_i)), ((peak_t, peak_i), (t_end, i1))):
        seg_nat = natural[ia:ib + 1]
        span_nat = float(seg_nat[-1] - seg_nat[0])
        if span_nat > 1e-9:
            warped[ia:ib + 1] = ta + (seg_nat - seg_nat[0]) / span_nat * (tb - ta)
        else:
            warped[ia:ib + 1] = np.linspace(ta, tb, ib - ia + 1)
    return warped, 1


def _snap_cascade_to_onsets(k_len, onsets, beats, fin_t0, min_t, max_t, prev_beat=-1):
    """Snap an odd-length rapid cascade onto an exact half-beat (8th-note) metrical grid.

    Uses ``onsets`` solely to verify that the bar carries genuine double-time percussive
    activity (including offbeat ``&`` subdivisions), while outputting **strictly quantized**
    beat and exact half-beat midpoint timestamps (0 ms jitter) that start ON a main beat
    and hard-prioritize resolving ``cascade_finisher`` onto a bar downbeat or drop.
    """
    if not onsets or not beats or len(beats) < 3 or k_len < 3:
        return None
    # Require odd k_len (e.g. 5: Beat 3 -> 3& -> Beat 4 -> 4& -> DOWNBEAT) so the cascade
    # starts cleanly ON a main beat and resolves ON a main beat with zero offbeat jump-start.
    if k_len % 2 != 1:
        return None

    beat_ts = np.asarray([float(b["at"]) for b in beats], dtype=np.float64)
    med_period = float(np.median(np.diff(beat_ts)))
    half_period = 0.5 * med_period
    # Keep 8th-note rolls in the crisp musical sweet spot (83-176 BPM).
    if not (0.17 <= half_period <= 0.36):
        return None

    half_slots = k_len - 1
    beat_span = half_slots // 2
    win_s = max(2.65, 4.6 * med_period)
    lo_t = max(float(min_t), float(fin_t0) - win_s)
    hi_t = min(float(max_t), float(fin_t0) + win_s)

    onset_ts = np.asarray([float(o["at"]) for o in onsets], dtype=np.float64)
    onset_ks = np.asarray([float(o.get("k", 0.0)) for o in onsets], dtype=np.float64)
    onset_ss = np.asarray([float(o.get("s", 0.0)) for o in onsets], dtype=np.float64)
    if len(onset_ts) == 0:
        return None
    order = np.argsort(onset_ts)
    onset_ts = onset_ts[order]
    onset_ks = onset_ks[order]
    onset_ss = onset_ss[order]

    tol = min(0.088, 0.21 * med_period)
    n_odd = half_slots // 2

    def _nearest_onset(t_val):
        j = int(np.searchsorted(onset_ts, t_val))
        best_j = -1
        best_d = tol + 1.0
        for cand_j in (j - 1, j):
            if 0 <= cand_j < len(onset_ts):
                d = abs(float(onset_ts[cand_j]) - t_val)
                if d <= tol and d < best_d:
                    best_d = d
                    best_j = cand_j
        if best_j < 0:
            return 0.0, 0.0
        return float(onset_ks[best_j]), float(onset_ss[best_j])

    def _eval_candidates(k_indices):
        best_chain = None
        best_score = -1e9
        for k_end in k_indices:
            k_start = k_end - beat_span
            if k_start < 0 or k_start <= prev_beat:
                continue
            s0 = 2 * k_start
            s1 = 2 * k_end
            grid_ts = []
            for s in range(s0, s1 + 1):
                bi = s // 2
                if s % 2 == 0:
                    grid_ts.append(float(beat_ts[bi]))
                else:
                    grid_ts.append(0.5 * (float(beat_ts[bi]) + float(beat_ts[bi + 1])))
            if grid_ts[0] < float(min_t) or grid_ts[-1] > float(max_t):
                continue
            span_c = grid_ts[-1] - grid_ts[0]
            if not (0.50 <= span_c <= 1.65):
                continue

            ks_slot = []
            ss_slot = []
            offbeat_ok = 0
            kick_ok = 0
            for idx_s, t_g in enumerate(grid_ts):
                ok, os_val = _nearest_onset(t_g)
                is_odd = (idx_s % 2 == 1)
                if not is_odd:
                    b_here = beats[k_start + idx_s // 2]
                    bk_val = float(b_here.get("kick", 0.0))
                    bs_val = float(b_here.get("strength", 0.0))
                    ok = max(ok, bk_val)
                    os_val = max(os_val, bs_val)
                else:
                    if ok >= 0.20 or os_val >= 0.48:
                        offbeat_ok += 1
                if ok >= 0.20:
                    kick_ok += 1
                ks_slot.append(ok)
                ss_slot.append(os_val)

            # Must have genuine double-time percussive backing (including offbeat & hits)
            # and a heavy kick on the finisher beat.
            if offbeat_ok < max(1, (n_odd + 1) // 2):
                continue
            if kick_ok < max(3, k_len - 1):
                continue
            mean_k = sum(ks_slot) / k_len
            if mean_k < 0.42 or ks_slot[-1] < 0.35:
                continue

            beat_end = beats[k_end]
            mean_s = sum(ss_slot) / k_len
            score = (
                2.2 * mean_k
                + 0.8 * mean_s
                + 0.7 * (offbeat_ok / max(1, n_odd))
                - abs(grid_ts[-1] - float(fin_t0)) / max(0.95, 2.0 * med_period)
            )
            if beat_end.get("drop"):
                score += 2.2
            if beat_end.get("mood") == "climax":
                score += 0.65
            elif beat_end.get("mood") == "buildup":
                score += 0.35
            if score > best_score:
                best_score = score
                best_chain = grid_ts
        return best_chain

    valid_k = [
        k for k in range(beat_span, len(beats))
        if lo_t <= float(beat_ts[k]) <= hi_t
    ]
    if not valid_k:
        return None

    # Tier 1: Hard-prioritize resolving cascade_finisher onto a bar DOWNBEAT or DROP.
    down_k = [k for k in valid_k if beats[k].get("down") or beats[k].get("drop")]
    chosen = _eval_candidates(down_k)
    if chosen is not None:
        return chosen

    # Tier 2: Only allow non-downbeat double-time if the track has NO downbeats in the window.
    if not down_k:
        return _eval_candidates(valid_k)
    return None


def _build_structural_card(series, cand, closes, t_ev, card_base_dur):
    """Format a factual structural feature candidate into a concise documentary card for sparse chapters."""
    ci = int(cand["i"])
    kind = cand.get("kind")
    label = str(cand.get("label") or "").strip()
    sub_raw = str(cand.get("sub") or "").strip()
    unit = series.unit or "点"
    px_str = f"{closes[ci]:,.2f}"
    if kind == "milestone":
        title = f"指数{label}" if label else f"站上 {px_str} {unit}"
        sub = f"收盘报 {px_str} {unit}，迈入全新整数关口。"
        rank = 56.0 + float(cand.get("score", 30.0)) * 0.25
    elif kind == "gain":
        title = f"累计涨幅达 {label}" if label else "阶段大幅上行"
        sub = f"{sub_raw}，收盘报 {px_str} {unit}。" if sub_raw else f"收盘报 {px_str} {unit}。"
        rank = 54.0 + float(cand.get("score", 30.0)) * 0.15
    elif kind == "recover":
        title = "强势收复前期高点"
        sub = f"{sub_raw}，指数重返上升通道。" if sub_raw else f"收盘报 {px_str} {unit}，重返上升通道。"
        rank = 55.0 + float(cand.get("score", 30.0)) * 0.20
    elif kind == "bottom":
        title = f"{label} · 阶段企稳" if label else "阶段回调见底"
        sub = f"{sub_raw}，探底 {px_str} {unit} 后止跌企稳。" if sub_raw else f"探底 {px_str} {unit} 后止跌企稳。"
        rank = 52.0 + float(cand.get("score", 30.0)) * 0.20
    elif kind == "drawdown":
        title = f"阶段深幅调整 · {label}" if label else "阶段深幅回调"
        sub = f"{sub_raw}，回落至 {px_str} {unit}。" if sub_raw else f"回落至 {px_str} {unit}。"
        rank = 50.0 + float(cand.get("score", 30.0)) * 0.18
    elif kind == "ath":
        title = "刷新历史收盘新高"
        sub = f"收盘报 {px_str} {unit}，{sub_raw}。" if sub_raw else f"收盘报 {px_str} {unit}。"
        rank = 48.0 + float(cand.get("score", 30.0)) * 0.18
    elif kind == "crash":
        title = f"单日巨震 {label}" if label else "单日剧烈下挫"
        sub = f"收盘报 {px_str} {unit}，市场波动显著放大。"
        rank = 53.0 + float(cand.get("score", 30.0)) * 0.15
    elif kind == "surge":
        title = f"单日飙升 {label}" if label else "单日强势拉升"
        sub = f"收盘报 {px_str} {unit}，买盘动能集中释放。"
        rank = 51.0 + float(cand.get("score", 30.0)) * 0.15
    else:
        return None
    tier = max(2, min(3, int(cand.get("tier", 2))))
    return {
        "t": round(float(t_ev), 6),
        "until": round(float(t_ev) + card_base_dur + 0.25 * tier, 6),
        "title": title[:28],
        "sub": sub[:68],
        "date": series.dates[ci],
        "tier": tier,
        "dir": str(cand.get("dir") or "up"),
        "era": _era_label_at(series.eras, ci),
        "_rank": rank,
        "_i": ci,
        "_id": f"auto-struct-{kind}-{ci}",
    }


def _plan_episode_anchors(episode, beats, times, period, t_ep0, t_ep1, series, mood_sections):
    """Snap an Episode's ordered anchors (peak -> ladder -> thread -> payoff) onto exact musical beats via DP."""
    ep_i0 = int(episode["peakI"])
    ep_i1 = int(episode["troughI"])
    mid_by_bar = {}
    for lad_idx, lad in enumerate(episode.get("ladder") or (), start=1):
        bi = int(lad["i"])
        if ep_i0 < bi < ep_i1:
            mid_by_bar[bi] = {"role": "ladder", "i": bi, "w": 2.0, "lad": lad, "step": lad_idx}
    thread = episode.get("thread")
    t_total = int(thread["total"]) if thread else 0
    for thr in (thread.get("items") if thread else ()) or ():
        bi = int(thr["i"])
        if ep_i0 < bi < ep_i1:
            # Thread supersedes ladder if both ever land on the exact same bar.
            mid_by_bar[bi] = {"role": "thread", "i": bi, "w": 2.35, "thr": thr, "step": int(thr["n"]), "total": t_total}

    anchors = (
        [{"role": "peak", "i": ep_i0, "w": 0.0}]
        + [mid_by_bar[bi] for bi in sorted(mid_by_bar)]
        + [{"role": "payoff", "i": ep_i1, "w": 2.0}]
    )
    m_cnt = len(anchors)
    cum_w = np.cumsum([a["w"] for a in anchors], dtype=float)
    tot_w = max(1e-6, float(cum_w[-1]))
    ideal_ts = [t_ep0 + (cw / tot_w) * (t_ep1 - t_ep0) for cw in cum_w]

    chosen_beats = None
    if len(times) >= m_cnt:
        lo_b = int(np.searchsorted(times, t_ep0 - 0.32))
        hi_b = int(np.searchsorted(times, t_ep1 + 0.32))
        cand_b = list(range(max(0, lo_b), min(len(times), hi_b)))
        if len(cand_b) >= m_cnt:
            min_step = 2 if len(cand_b) >= 2 * (m_cnt - 1) + 1 else 1
            n_b = len(cand_b)
            dp = np.full((m_cnt, n_b), -1e12, dtype=float)
            parent = np.full((m_cnt, n_b), -1, dtype=int)
            for j, bk in enumerate(cand_b):
                b = beats[bk]
                dp[0, j] = (
                    -abs(float(times[bk]) - ideal_ts[0]) / 0.42
                    + (1.05 if b.get("down") else 0.0)
                    + 0.35 * float(b.get("energy", 0.5))
                )
            for m in range(1, m_cnt):
                is_end = (m == m_cnt - 1)
                for j in range(m, n_b):
                    bk = cand_b[j]
                    b = beats[bk]
                    node_sc = (
                        -abs(float(times[bk]) - ideal_ts[m]) / 0.48
                        + ((1.10 if is_end else 0.45) if b.get("down") else 0.0)
                        + 0.40 * float(b.get("kick", 0.6))
                        + 0.25 * float(b.get("energy", 0.5))
                    )
                    best_prev_sc = -1e12
                    best_p = -1
                    for p in range(m - 1, j):
                        b_diff = bk - cand_b[p]
                        if b_diff < min_step:
                            continue
                        # Gentle regularity bonus around 2–3 beats spacing
                        reg_pen = -0.18 * max(0, b_diff - 4)
                        cand_sc = dp[m - 1, p] + reg_pen
                        if cand_sc > best_prev_sc:
                            best_prev_sc = cand_sc
                            best_p = p
                    if best_p >= 0:
                        dp[m, j] = best_prev_sc + node_sc
                        parent[m, j] = best_p
            best_last = int(np.argmax(dp[m_cnt - 1]))
            if dp[m_cnt - 1, best_last] > -1e9:
                chain_j = [0] * m_cnt
                cur_j = best_last
                for m in range(m_cnt - 1, -1, -1):
                    chain_j[m] = cand_b[cur_j]
                    cur_j = parent[m, cur_j]
                chosen_beats = chain_j

    ep_hits = []
    for m, anc in enumerate(anchors):
        if chosen_beats is not None:
            bk = int(chosen_beats[m])
            ht = round(float(times[bk]), 6)
            mood = beats[bk].get("mood", _mood_at(mood_sections, ht))
        else:
            bk = -1
            ht = round(float(ideal_ts[m]), 6)
            mood = _mood_at(mood_sections, ht)
        role = anc["role"]
        bi = anc["i"]
        if role == "peak":
            ep_hits.append({
                "i": bi, "t": ht, "t0": ht, "beat": bk,
                "kind": "ath", "dir": "up", "tier": 4, "score": 960.0,
                "label": "阶段前高", "sub": series.dates[bi],
                "mood": mood, "_pinned": True, "_ep_anchor": True,
            })
        elif role == "ladder":
            lad = anc["lad"]
            ep_hits.append({
                "i": bi, "t": ht, "t0": ht, "beat": bk,
                "kind": "ladder", "dir": "down", "tier": 3, "score": 940.0,
                "label": f"跌破 {lad['label']}", "sub": lad["date"],
                "level": lad["level"], "step": anc["step"],
                "mood": mood, "_pinned": True, "_ep_anchor": True,
            })
        elif role == "thread":
            thr = anc["thr"]
            th_label = episode["thread"]["label"]
            ep_hits.append({
                "i": bi, "t": ht, "t0": ht, "beat": bk,
                "kind": "thread", "dir": "down", "tier": 3, "score": 950.0,
                "label": f"{th_label} {thr['ordinal']}", "sub": f"{thr['value']:.2f}%",
                "level": thr["value"], "step": anc["step"], "cascadeTotal": anc["total"],
                "mood": mood, "_pinned": True, "_ep_anchor": True,
            })
        else:
            ep_hits.append({
                "i": bi, "t": ht, "t0": ht, "beat": bk,
                "kind": "ep_payoff", "dir": "down", "tier": 5, "score": 990.0,
                "label": f"累计回撤 {episode['pct'] * 100:.2f}%", "sub": f"{episode['troughDate']} 见底",
                "level": episode["troughPrice"], "step": 1,
                "mood": mood, "_pinned": True, "_ep_anchor": True,
            })
    return anchors, ep_hits


def compute_auto_density(series, feats, music, *, i0, i1, span, camera_mode="follow", role="rise"):
    """Algorithmically compute optimal hit/combo density in [0.86, 1.34] from tempo, groove, bar pace, and event richness."""
    span_s = max(1.0, float(span))
    bars = max(1, int(i1) - int(i0))
    bps = bars / span_s
    period = float((music or {}).get("period") or 0.5)
    bpm = 60.0 / max(0.25, min(1.0, period))
    tempo_adj = float(np.clip((bpm - 118.0) / 190.0, -0.08, 0.14))

    beats = (music or {}).get("beats") or ()
    if beats:
        drives = [
            0.5 * float(b.get("energy", 0.6)) + 0.5 * float(b.get("kick", b.get("strength", 0.65)))
            for b in beats
        ]
        avg_drive = sum(drives) / len(drives)
    else:
        avg_drive = 0.65
    drive_adj = float(np.clip((avg_drive - 0.62) * 0.28, -0.06, 0.10))

    cam = str(camera_mode or "follow")
    if cam in ("close", "follow", "breakout") or bps <= 24.0:
        cam_adj = 0.12 if bps <= 20.0 else 0.07
    elif cam in ("macro", "pullback", "quest") and bps > 85.0:
        cam_adj = -0.05
    else:
        cam_adj = 0.02

    rich = sum(
        1 for c in ((feats or {}).get("candidates") or ())
        if i0 < int(c["i"]) < i1 and (int(c.get("tier", 1)) >= 3 or c.get("cascade"))
    )
    rich_rate = rich / max(1.0, span_s / 10.0)
    rich_adj = float(np.clip((rich_rate - 2.2) * 0.03, -0.06, 0.09))

    role_adj = (
        0.14 if role == "flashback"
        else (0.06 if role in ("triumph", "crash") else (-0.03 if role == "rebuild" else 0.0))
    )
    return round(float(np.clip(1.0 + tempo_adj + drive_adj + cam_adj + rich_adj + role_adj, 0.86, 1.34)), 3)


def plan_window(series, feats, music, *, t0, t1, i0, i1, density=None,
                peak=None, holds=(), pinned_peaks=(), intro=False, outro=0.0,
                chapter_mode=False, focus_window=None, episode=None,
                camera_mode=None, battle_window=None, approach_sec=0.0):
    """Plan one section window: clock, hits, combos, cards in ABSOLUTE film time ``[t0, t1]``.

    ``feats`` is computed once on the FULL series so drawdowns/ATH remain factual.
    """
    n = len(series)
    t0 = float(t0)
    t1 = float(t1)
    span_total = max(0.2, t1 - t0)
    outro = float(max(0.0, min(outro, span_total * 0.5)))
    t_end = t1 - outro
    span = max(0.2, t_end - t0)
    i0 = int(max(0, min(n - 2, i0)))
    i1 = int(max(i0 + 1, min(n - 1, i1)))
    full_tail = (i1 == n - 1)
    n_win = i1 + 1
    if density is None:
        density = compute_auto_density(series, feats, music, i0=i0, i1=i1, span=span, camera_mode=camera_mode)
    else:
        density = float(density)

    raw_beats = music["beats"]
    if intro and t0 == 0.0:
        beats = raw_beats
    else:
        beats = [b for b in raw_beats if t0 - 1e-6 <= b["at"] < t1 + 1e-6]
    period = float(music.get("period") or 0.5)
    mood_sections = music.get("moodSections") or []
    turning_points = music.get("turningPoints") or []
    onsets = music.get("onsets") or []

    # ---- 1. natural pacing + macro drop alignment --------------------------
    is_closeup_cam = bool(chapter_mode and camera_mode in ("follow", "close"))
    if chapter_mode:
        vol_raw = np.clip(np.asarray(feats["volatility"]), 0.35, 3.0)
        vol = vol_raw ** (1.05 if is_closeup_cam else 0.78)
        win_v = vol[i0:n_win]
        v_med = float(np.median(win_v)) if len(win_v) else 1.0
        vol = np.clip(vol / max(v_med, 1e-6), 0.42 if is_closeup_cam else 0.70, 3.20 if is_closeup_cam else 2.25)
    else:
        vol = np.clip(np.asarray(feats["volatility"]), 0.35, 3.0) ** 0.55
    weight = vol.copy()
    if intro and i1 == n - 1:
        candidates = sorted(feats["candidates"], key=lambda c: -c["score"])
    else:
        raw_cands = [dict(c) for c in feats["candidates"] if i0 < c["i"] <= i1]
        if chapter_mode:
            for c in raw_cands:
                if c.get("kind") == "milestone" and int(c.get("tier", 1)) >= 2:
                    c["score"] = float(c["score"]) + 14.0
        candidates = sorted(raw_cands, key=lambda c: -c["score"])
    bars_per_second = (i1 - i0) / max(span, 1.0)
    sigma = max(1.5, bars_per_second * 0.45)
    xs = np.arange(n)
    for cand in candidates[: int(6 * span_total)]:
        if cand.get("pulse"):
            continue
        amp = 0.35 + 0.28 * cand["tier"]
        local_sigma = sigma
        if chapter_mode and cand["kind"] == "event" and cand["tier"] >= 3:
            amp *= (3.2 if is_closeup_cam else 2.5)
            local_sigma = max(2.5, bars_per_second * (0.42 if is_closeup_cam else 0.55))
        elif is_closeup_cam and cand["tier"] >= 4 and cand["kind"] in ("crash", "bottom", "cascade_finisher", "surge"):
            amp *= 2.1
            local_sigma = max(2.2, min(sigma, bars_per_second * 0.38))
        if full_tail and cand["kind"] == "event" and cand["tier"] >= 3 and cand["i"] >= int(n * 0.96):
            amp *= 4.0
            local_sigma = max(1.5, min(sigma, max(3.0, (n - cand["i"]) * 0.6)))
        elif full_tail and cand["kind"] == "event" and cand["tier"] >= 3 and cand["i"] >= int(n * 0.90):
            amp *= 2.0
        lo, hi = max(0, int(cand["i"] - 4 * local_sigma)), min(n, int(cand["i"] + 4 * local_sigma) + 1)
        weight[lo:hi] += amp * np.exp(-0.5 * ((xs[lo:hi] - cand["i"]) / local_sigma) ** 2)
    if chapter_mode:
        # Give post-summit crash stretches (e.g. 2000->2002 dot-com bust + 9/11) readable pacing room.
        for pp in pinned_peaks or ():
            pk_i = int(pp["i"])
            if i0 + 25 < pk_i < i1 - 25:
                weight[pk_i:n_win] *= 2.6
        # Slow down markedly across intra-chapter crisis focus windows (e.g. 2008 GFC inside 2002->2015).
        if focus_window:
            fw_lo = max(i0 + 1, int(focus_window["i0"]))
            fw_hi = min(n_win, int(focus_window["i1"]) + 1)
            if fw_hi > fw_lo:
                weight[fw_lo:fw_hi] *= 5.8
        # Dual-speed close-up narrative: give sharp climax battles (e.g. COVID 2020 crash)
        # generous slow-mo budget (~12-28 bars/s) so every shock candle reads clearly while
        # quieter lead-in years glide smoothly wider (Douyin 0-16s dual-speed law).
        if battle_window:
            bw_lo = max(i0 + 1, int(battle_window["i0"]))
            bw_hi = min(n_win, int(battle_window["i1"]) + 1)
            bw_bars = max(1, bw_hi - bw_lo)
            rem_bars = max(1, (n_win - (i0 + 1)) - bw_bars)
            if bw_bars >= 10 and rem_bars >= 25:
                # Target ~13-18 bars/s (Douyin close-up battle pace) without over-squeezing the lead-in.
                target_bw_sec = float(np.clip(bw_bars / 14.0, min(2.4, span * 0.14), span * 0.34))
                target_frac = float(np.clip(target_bw_sec / max(span, 1.0), 0.12, 0.34))
                cur_bw_w = float(np.sum(weight[bw_lo:bw_hi]))
                cur_other_w = float(np.sum(weight[i0 + 1:n_win]) - cur_bw_w)
                if cur_bw_w > 1e-6 and cur_other_w > 1e-6:
                    boost = (target_frac / max(1e-6, 1.0 - target_frac)) * (cur_other_w / cur_bw_w)
                    weight[bw_lo:bw_hi] *= float(np.clip(boost, 1.4, 14.0))
        # Give early post-seam bars breathing room so early macro events clear the chapter banner.
        if not intro:
            cush_hi = min(n_win, i0 + max(20, int((i1 - i0) * 0.045)))
            if cush_hi > i0 + 1:
                weight[i0 + 1:cush_hi] *= 2.2
    med = float(np.median(weight[i0:n_win]))
    if is_closeup_cam or battle_window:
        weight = np.clip(weight, 0.22 * med, 18.0 * med)
    elif chapter_mode and focus_window:
        weight = np.clip(weight, 0.35 * med, 12.0 * med)
    else:
        weight = np.clip(weight, 0.45 * med, (8.0 if chapter_mode else 5.0) * med)
    cum = np.concatenate([[0], np.cumsum(weight[i0 + 1:n_win])])
    natural = np.full(n, t0)
    if cum[-1] > 0:
        natural[i0:n_win] = t0 + cum / cum[-1] * span
    else:
        natural[i0:n_win] = np.linspace(t0, t_end, n_win - i0)
    if peak is not None:
        peak_i, peak_t = int(peak[0]), float(peak[1])
        natural, macro_aligned = _warp_with_peak(natural, i0, i1, t0, t_end, peak_i, peak_t)
    else:
        natural, macro_aligned = _macro_warp(natural, candidates, turning_points, i0, n, t_end, t0=t0, i1=i1)

    # Piecewise time re-allocation for intra-chapter Episode (gives ladder + series counter rhythmic room).
    ep_active = None
    ep_payoff_hold = 1.45
    if chapter_mode and episode and i0 + 15 < int(episode["peakI"]) < int(episode["troughI"]) < i1 - 20 and span >= 12.0:
        from hype.episodes import episode_duration_budget
        ep_i0 = int(episode["peakI"])
        ep_i1 = int(episode["troughI"])
        ep_dur = episode_duration_budget(episode, period, span)
        rem_span = max(3.6, span - ep_dur - ep_payoff_hold)
        ep_dur = max(4.2, span - rem_span - ep_payoff_hold)
        nat_u = (natural[i0:n_win] - t0) / max(span, 1e-6)
        u0 = float(np.clip(nat_u[ep_i0 - i0], 0.04, 0.88))
        u1 = float(np.clip(nat_u[ep_i1 - i0], u0 + 0.02, 0.96))
        out_u = max(1e-6, u0 + (1.0 - u1))
        dt_pre = max(1.4, rem_span * (u0 / out_u))
        dt_post = max(1.8, span - dt_pre - ep_dur)
        ep_dur = max(4.0, span - dt_pre - dt_post)
        t_ep0 = t0 + dt_pre
        t_ep1 = t_ep0 + ep_dur

        # Remap [i0..ep_i0], [ep_i0..ep_i1], [ep_i1..i1] strictly monotonically.
        new_nat = natural.copy()
        pre_slice = nat_u[:ep_i0 - i0 + 1]
        if pre_slice[-1] > pre_slice[0] + 1e-9:
            new_nat[i0:ep_i0 + 1] = t0 + ((pre_slice - pre_slice[0]) / (pre_slice[-1] - pre_slice[0])) * dt_pre
        else:
            new_nat[i0:ep_i0 + 1] = np.linspace(t0, t_ep0, ep_i0 - i0 + 1)

        # Blend uniform bar progression (65%) with natural volatility weight (35%) across [ep_i0..ep_i1]
        ep_len = ep_i1 - ep_i0
        ep_u = nat_u[ep_i0 - i0:ep_i1 - i0 + 1]
        ep_norm = (ep_u - ep_u[0]) / max(1e-9, ep_u[-1] - ep_u[0])
        lin_norm = np.linspace(0.0, 1.0, ep_len + 1)
        new_nat[ep_i0:ep_i1 + 1] = t_ep0 + (0.65 * lin_norm + 0.35 * ep_norm) * ep_dur

        post_slice = nat_u[ep_i1 - i0:]
        if post_slice[-1] > post_slice[0] + 1e-9:
            new_nat[ep_i1:n_win] = t_ep1 + ((post_slice - post_slice[0]) / (post_slice[-1] - post_slice[0])) * dt_post
        else:
            new_nat[ep_i1:n_win] = np.linspace(t_ep1, t_end, n_win - ep_i1)
        natural = new_nat
        ep_active = (ep_i0, ep_i1, t_ep0, t_ep1)
        holds = list(holds or ()) + [(ep_i1, ep_payoff_hold)]

    # Pre-seam approach slow-mo (ignite breakouts): dilate the final ``approach_sec`` before
    # ``t_end`` to ~32% bar velocity BEFORE selecting/snapping hits so every hit, combo, card,
    # and overlay stays 100% locked to the final clock (``clock(hit["t"]) == hit["i"]``).
    approach_knot = None
    if approach_sec > 0.25 and span > max(4.5, float(approach_sec) + 1.5) and (i1 - i0) > 6:
        t_app = t_end - float(approach_sec)
        i_nat = float(np.interp(t_app, natural[i0:n_win], np.arange(i0, n_win, dtype=float)))
        nat_span = max(0.0, float(i1) - i_nat)
        if nat_span > 3.0 and i_nat > float(i0) + 2.0:
            slow_span = max(2.0, nat_span * 0.32)
            i_app = int(round(max(i_nat, float(i1) - slow_span)))
            i_app = max(i0 + 2, min(i1 - 2, i_app))
            if ep_active is not None:
                _, ep_i1, _, t_ep1 = ep_active
                if t_app > t_ep1 + 1.0 and i_app > ep_i1 + 4:
                    new_nat = natural.copy()
                    mid_u = natural[ep_i1:i_app + 1]
                    if mid_u[-1] > mid_u[0] + 1e-9:
                        new_nat[ep_i1:i_app + 1] = t_ep1 + ((mid_u - mid_u[0]) / (mid_u[-1] - mid_u[0])) * (t_app - t_ep1)
                    else:
                        new_nat[ep_i1:i_app + 1] = np.linspace(t_ep1, t_app, i_app - ep_i1 + 1)
                    post_u = natural[i_app:n_win]
                    if post_u[-1] > post_u[0] + 1e-9:
                        new_nat[i_app:n_win] = t_app + ((post_u - post_u[0]) / (post_u[-1] - post_u[0])) * (t_end - t_app)
                    else:
                        new_nat[i_app:n_win] = np.linspace(t_app, t_end, n_win - i_app)
                    natural = new_nat
                    approach_knot = (t_app, float(i_app))
            else:
                new_nat = natural.copy()
                pre_u = natural[i0:i_app + 1]
                if pre_u[-1] > pre_u[0] + 1e-9:
                    new_nat[i0:i_app + 1] = t0 + ((pre_u - pre_u[0]) / (pre_u[-1] - pre_u[0])) * (t_app - t0)
                else:
                    new_nat[i0:i_app + 1] = np.linspace(t0, t_app, i_app - i0 + 1)
                post_u = natural[i_app:n_win]
                if post_u[-1] > post_u[0] + 1e-9:
                    new_nat[i_app:n_win] = t_app + ((post_u - post_u[0]) / (post_u[-1] - post_u[0])) * (t_end - t_app)
                else:
                    new_nat[i_app:n_win] = np.linspace(t_app, t_end, n_win - i_app)
                natural = new_nat
                approach_knot = (t_app, float(i_app))

    hit_t_end = (approach_knot[0] - 0.08) if approach_knot is not None else t_end
    hit_i_end = int(approach_knot[1]) if approach_knot is not None else n_win

    def t_natural(i):
        return float(natural[max(i0, min(i1, i))])

    # ---- 2. choose hits ---------------------------------------------------------
    # Pass A: headline moments & full cascade clusters.
    # Pass B: extend combos that already have a member (so crashes/rallies read as chains).
    # Pass C: fill the rest (including L1 pulse micro-combos so tracks stay hyped).
    small_pace = (bars_per_second <= 26.0 and n < 2500)
    budget_pad = 0.8 if intro else 0.35
    budget_div = 0.78 if small_pace else 0.92
    budget = max(3 if intro else 1, int(round(max(0.4, span - budget_pad) / budget_div * density)))
    accepted = []
    by_bar = {}
    groups = set()
    cascade_by_group = {}
    pulse_by_group = {}
    for cand in candidates:
        g = cand.get("group")
        if g and cand.get("cascade"):
            cascade_by_group.setdefault(g, []).append(cand)
        elif g and cand.get("pulse"):
            pulse_by_group.setdefault(g, []).append(cand)

    start_guard = 0.85 if intro else 0.25
    cluster_guard = (0.70 if intro else 0.20) if small_pace else (1.2 if intro else 0.35)

    def _in_ep_bars(bar_idx):
        return ep_active is not None and (ep_active[0] - 6 <= bar_idx <= ep_active[1] + 10)

    def consider(cand, enforce_budget):
        if cand["i"] <= i0 or cand["i"] >= hit_i_end or cand.get("_taken") or _in_ep_bars(cand["i"]):
            return False
        t_cand = t_natural(cand["i"])
        tail_margin = 0.05 if (cand["kind"] == "event" and cand["tier"] >= 3) else 0.25
        if t_cand < t0 + start_guard or t_cand > hit_t_end - tail_margin:
            return False
        twin = by_bar.get(cand["i"])
        if twin is not None:
            # Attach curated event metadata onto a coinciding shock/cascade hit so its event card still renders.
            if cand["kind"] == "event" and cand.get("event"):
                if not twin.get("event") or cand["tier"] > twin.get("eventTier", 0):
                    twin["event"] = cand["event"]
                    twin["eventTier"] = cand["tier"]
            if cand["kind"] in ("milestone", "event") and not twin.get("also"):
                twin["also"] = cand["label"]
                if cand["kind"] == "milestone":
                    twin["level"] = cand.get("level")
            cand["_taken"] = True
            return False
        mood = _mood_at(mood_sections, t_cand)
        if any(abs(t_cand - other["t0"]) < _pair_gap(cand, other, mood, compact=small_pace) for other in accepted):
            return False
        if enforce_budget and len(accepted) >= budget:
            return False
        item = {**cand, "t0": t_cand}
        cand["_taken"] = True
        accepted.append(item)
        by_bar[cand["i"]] = item
        if cand.get("group"):
            groups.add(cand["group"])
        return True

    def consider_cluster(members, enforce_budget, allow_over_budget=False):
        members = sorted(members, key=lambda m: m["i"])
        if len(members) < 2:
            return False
        if any(m["i"] <= i0 or m["i"] >= hit_i_end or m.get("_taken") or _in_ep_bars(m["i"]) for m in members):
            return False
        # In compact close-up mode, allow a pulse/cascade to absorb a coinciding pure-event hit
        # (preserving its event metadata for the card track) rather than discarding the entire combo.
        absorbable = []
        for m in members:
            ex = by_bar.get(m["i"])
            if ex is not None:
                if small_pace and ex["kind"] == "event" and not ex.get("_pinned"):
                    absorbable.append((m["i"], ex))
                else:
                    return False
        t_first, t_last = t_natural(members[0]["i"]), t_natural(members[-1]["i"])
        tail_guard = 0.15 if (small_pace and members[-1].get("cascade")) else 0.4
        if t_first < t0 + cluster_guard or t_last > hit_t_end - tail_guard:
            return False
        if enforce_budget and not allow_over_budget and len(accepted) - len(absorbable) + len(members) > budget:
            return False
        # Check spacing against existing hits outside this cluster.
        gap_need = (0.55 if small_pace else 0.75) if members[-1].get("cascade") else (0.38 if small_pace else 0.55)
        abs_ids = {id(ex) for _, ex in absorbable}
        if any(id(o) not in abs_ids and (min(abs(t_first - o["t0"]), abs(t_last - o["t0"])) < gap_need
               or (t_first <= o["t0"] <= t_last)) for o in accepted):
            return False
        absorbed_by_bar = {}
        for bar_i, ex in absorbable:
            accepted.remove(ex)
            by_bar.pop(bar_i, None)
            absorbed_by_bar[bar_i] = ex
        for m in members:
            item = {**m, "t0": t_natural(m["i"])}
            ex = absorbed_by_bar.get(m["i"])
            if ex is not None and ex.get("event"):
                item["event"] = ex["event"]
                item["eventTier"] = ex.get("eventTier", ex["tier"])
                if not item.get("also"):
                    item["also"] = ex.get("label")
            m["_taken"] = True
            accepted.append(item)
            by_bar[m["i"]] = item
        groups.add(members[0]["group"])
        return True

    # Pass A1: Lock full cascade clusters ("五连击") first so they stay intact.
    cascade_groups = sorted(
        cascade_by_group.values(),
        key=lambda grp: -max(m["score"] for m in grp),
    )
    for grp in cascade_groups:
        consider_cluster(grp, enforce_budget=False, allow_over_budget=True)

    # Pass A2: Headline single moments (tier >= 4 or tier 3 historical events).
    # In small_pace mode, lock tier >= 4 price shocks first and reserve room for 3-hit wave pulses
    # so routine tier-3 events (which still render on the card track) don't crowd out combos.
    if small_pace:
        for cand in candidates:
            if cand.get("cascade") or cand.get("pulse"):
                continue
            if cand["tier"] >= 4:
                consider(cand, False)
        ev_a2_cap = max(3, int(round(span / 2.8)))
        ev_a2_used = 0
        for cand in candidates:
            if cand.get("cascade") or cand.get("pulse"):
                continue
            if cand["kind"] == "event" and cand["tier"] >= 3 and ev_a2_used < ev_a2_cap:
                if consider(cand, False):
                    ev_a2_used += 1
    else:
        for cand in candidates:
            if cand.get("cascade") or cand.get("pulse"):
                continue
            if cand["tier"] >= 4 or (cand["kind"] == "event" and cand["tier"] >= 3):
                consider(cand, False)

    # Pass B: Extend active combos (drawdowns / rallies).
    for cand in candidates:
        if cand.get("cascade") or cand.get("pulse"):
            continue
        if cand.get("group") in groups and cand["tier"] >= 2:
            consider(cand, True)

    pulse_groups = sorted(
        pulse_by_group.values(),
        key=lambda grp: -(max(m["score"] for m in grp) * (1.2 if _mood_at(mood_sections, t_natural(grp[-1]["i"])) in ("climax", "buildup") else 1.0)),
    )
    if small_pace:
        # Place 3-hit micro-combos BEFORE loose single-hit fill so close-up charts deliver continuous combos.
        for grp in pulse_groups:
            if len(accepted) >= budget:
                break
            consider_cluster(grp, enforce_budget=True)

    # Pass C1: Fill remaining non-pulse candidates (mood-boosted in climax/buildup).
    rem = [c for c in candidates if not c.get("_taken") and not c.get("cascade") and not c.get("pulse")]
    rem.sort(key=lambda c: -(c["score"] * (1.15 if _mood_at(mood_sections, t_natural(c["i"])) in ("climax", "buildup") else 1.0)))
    for cand in rem:
        consider(cand, True)

    if not small_pace:
        # Pass C2: Fill remaining gaps with L1 pulse 3-hit micro-combos so long tracks never go dry.
        for grp in pulse_groups:
            if len(accepted) >= budget:
                break
            consider_cluster(grp, enforce_budget=True)

    # Pass C3 (close-up continuity backfill): on small datasets, eliminate long silent voids (> 1.7–2.3s)
    # by surfacing the real largest single-bar move inside each empty stretch so visible K-lines stay beat-driven.
    if small_pace and len(accepted) < budget:
        closes_w = np.asarray(series.close, dtype=float)
        win_rets = np.abs(np.diff(closes_w[i0:n_win]) / np.maximum(closes_w[i0:n_win - 1], 1e-9)) if (n_win - i0) > 2 else np.array([0.01])
        med_ret_w = float(np.median(win_rets)) if len(win_rets) else 0.008
        min_fill_ret = max(0.0055, 1.05 * med_ret_w)
        hold_bars = {int(hi) for hi, hs in (holds or ()) if float(hs) >= 0.8}
        for _ in range(max(0, budget - len(accepted))):
            accepted.sort(key=lambda c: c["i"])
            anchors_g = [(t0 + start_guard, i0)] + [(h["t0"], h["i"]) for h in accepted] + [(hit_t_end - 0.35, min(i1, hit_i_end - 1))]
            best_fill = None
            best_gap = 0.0
            for (ta_g, ia_g), (tb_g, ib_g) in zip(anchors_g, anchors_g[1:]):
                gap_s = tb_g - ta_g
                mood_g = _mood_at(mood_sections, 0.5 * (ta_g + tb_g))
                max_g = 1.65 if mood_g in ("climax", "buildup") else 2.25
                if gap_s <= max_g or ib_g - ia_g < 3:
                    continue
                if any(ia_g <= hb <= ib_g for hb in hold_bars):
                    continue
                # Search strictly inside the middle 72% of the gap for the strongest real bar move.
                t_lo_g = ta_g + 0.18 * gap_s
                t_hi_g = tb_g - 0.18 * gap_s
                cand_bi = None
                cand_abs = 0.0
                for bi in range(ia_g + 1, ib_g):
                    if bi in by_bar or _in_ep_bars(bi):
                        continue
                    tb_i = t_natural(bi)
                    if not (t_lo_g <= tb_i <= t_hi_g):
                        continue
                    prev_p = closes_w[bi - 1]
                    if prev_p <= 0:
                        continue
                    r_val = abs(closes_w[bi] / prev_p - 1.0)
                    if r_val >= min_fill_ret and r_val > cand_abs:
                        cand_abs = r_val
                        cand_bi = bi
                if cand_bi is not None and gap_s > best_gap:
                    best_gap = gap_s
                    best_fill = cand_bi
            if best_fill is None:
                break
            bi = best_fill
            r_signed = (closes_w[bi] / closes_w[bi - 1] - 1.0)
            down = r_signed < 0
            tier_f = 2 if abs(r_signed) >= max(0.015, 2.2 * med_ret_w) else 1
            item = {
                "i": bi, "kind": "crash" if down else "surge", "dir": "down" if down else "up",
                "tier": tier_f, "label": f"{r_signed * 100:+.1f}%",
                "sub": "单日急跌" if down else "单日拉升",
                "metric": "day", "base": bi - 1, "group": None,
                "score": 8.0 + 120.0 * abs(r_signed), "t0": t_natural(bi),
            }
            accepted.append(item)
            by_bar[bi] = item

    for cand in candidates:
        cand.pop("_taken", None)
    accepted.sort(key=lambda c: c["i"])

    # ---- 3. snap to beats (consecutive-beat clusters for cascades & pulses) -
    times = np.array([b["at"] for b in beats]) if beats else np.zeros(0)
    min_gap = max(0.22, 0.45 * period)
    snapped = []
    previous = t0 + (0.55 if intro else 0.10)
    prev_beat = -1
    combo_step = period

    idx = 0
    while idx < len(accepted):
        hit = accepted[idx]
        # Group consecutive accepted hits belonging to the same cascade or pulse cluster.
        if (hit.get("cascade") or hit.get("pulse")) and hit.get("group"):
            cluster = [hit]
            j = idx + 1
            while j < len(accepted) and accepted[j].get("group") == hit["group"]:
                cluster.append(accepted[j])
                j += 1
            idx = j
            k_len = len(cluster)
            if k_len >= 2:
                fin = cluster[-1]
                # Prefer locking rapid cascades onto an exact half-beat (8th-note) grid
                # starting ON a main beat and resolving onto a bar downbeat/drop.
                if fin.get("cascade") and onsets:
                    burst_ts = _snap_cascade_to_onsets(
                        k_len, onsets, beats, fin["t0"],
                        min_t=previous + min_gap,
                        max_t=hit_t_end - 0.15,
                        prev_beat=prev_beat,
                    )
                    if burst_ts is not None:
                        for member, bt in zip(cluster, burst_ts):
                            bk = int(np.searchsorted(times, bt + 1e-4)) - 1 if len(times) else -1
                            bk = min(max(0, bk), len(beats) - 1) if len(beats) else -1
                            member["t"] = round(float(bt), 6)
                            member["beat"] = bk
                            member["mood"] = beats[bk].get("mood", _mood_at(mood_sections, bt)) if bk >= 0 else _mood_at(mood_sections, bt)
                            snapped.append(member)
                        previous = float(burst_ts[-1])
                        if len(times):
                            pb_idx = int(np.searchsorted(times, previous + 1e-4)) - 1
                            prev_beat = max(prev_beat, pb_idx)
                        continue
            if len(times) >= k_len and k_len >= 2:
                fin = cluster[-1]
                is_cas = bool(fin.get("cascade"))
                window_s = max(2.65, 4.6 * period) if is_cas else (max(1.45, 3.2 * period) if small_pace else 0.95)
                lo = int(np.searchsorted(times, fin["t0"] - window_s))
                hi = int(np.searchsorted(times, fin["t0"] + window_s))
                cand_ends = [
                    k_end for k_end in range(max(k_len - 1, lo), min(len(times), hi))
                    if (k_end - (k_len - 1)) > prev_beat
                    and times[k_end - (k_len - 1)] > previous + min_gap
                    and times[k_end] < hit_t_end - 0.15
                ]
                # If a high-priority early cascade sits right after t0, extend search slightly forward
                # rather than silently dropping the entire cluster.
                if not cand_ends and is_cas and small_pace:
                    hi_ext = int(np.searchsorted(times, fin["t0"] + max(4.2, 8.0 * period)))
                    cand_ends = [
                        k_end for k_end in range(max(k_len - 1, lo), min(len(times), hi_ext))
                        if (k_end - (k_len - 1)) > prev_beat
                        and times[k_end - (k_len - 1)] > previous + min_gap
                        and times[k_end] < hit_t_end - 0.15
                    ]
                # For cascades, hard-prioritize landing cascade_finisher on a bar DOWNBEAT or DROP
                # so a 5-hit cluster plays Beat 1 -> 2 -> 3 -> 4 -> Next Bar DOWNBEAT (0 ms jitter).
                if is_cas:
                    down_ends = [k for k in cand_ends if beats[k].get("down") or beats[k].get("drop")]
                    search_passes = (down_ends, cand_ends) if down_ends else (cand_ends,)
                else:
                    search_passes = (cand_ends,)
                best_end, best_score = None, -1e9
                for pass_ends in search_passes:
                    for k_end in pass_ends:
                        k_start = k_end - (k_len - 1)
                        beat = beats[k_end]
                        prox_scale = max(0.85, 1.8 * period) if is_cas else 0.42
                        score = -abs(float(times[k_end]) - fin["t0"]) / prox_scale
                        if beat.get("down"):
                            score += 1.25
                        if beat.get("drop"):
                            score += 2.2
                        if beat.get("mood") == "climax":
                            score += 0.60
                        elif beat.get("mood") == "buildup":
                            score += 0.35
                        score += 0.4 * beat.get("energy", 0.5) + 0.25 * beat.get("strength", 0.7)
                        if "kick" in beat:
                            k_vals = [float(beats[bk].get("kick", 0.7)) for bk in range(k_start, k_end + 1)]
                            score += 1.15 * (sum(k_vals) / len(k_vals))
                            if min(k_vals) < 0.16:
                                score -= 2.2
                        if score > best_score:
                            best_end, best_score = k_end, score
                    if best_end is not None:
                        break
                if best_end is not None:
                    for offset, member in enumerate(cluster):
                        bk = best_end - (k_len - 1) + offset
                        member["t"] = round(float(times[bk]), 6)
                        member["beat"] = int(bk)
                        member["mood"] = beats[bk].get("mood", "calm")
                        snapped.append(member)
                    previous = float(times[best_end])
                    prev_beat = int(best_end)
            continue

        idx += 1
        last = snapped[-1] if snapped else None
        if last and hit.get("group") and hit["group"] == last.get("group") and hit["t0"] - last["t"] < 3.0:
            # Chain members land on consecutive beats: the market sprints between strikes.
            hit["t0"] = min(hit["t0"], last["t"] + combo_step)
        best, best_score = None, -1e9
        if len(times):
            lo, hi = np.searchsorted(times, hit["t0"] - 0.75), np.searchsorted(times, hit["t0"] + 0.75)
            for k in range(lo, hi):
                t = times[k]
                if k <= prev_beat or t <= previous + min_gap or t >= hit_t_end - 0.1:
                    continue
                beat = beats[k]
                score = -abs(t - hit["t0"]) / 0.32
                if beat.get("down") and hit["tier"] >= 3:
                    score += 0.55 + 0.1 * hit["tier"]
                if beat.get("drop") and hit["tier"] >= 4:
                    score += 1.6
                if beat.get("mood") == "climax" and hit["tier"] >= 3:
                    score += 0.35
                score += 0.35 * beat.get("energy", .5) * hit["tier"] / 5 + 0.2 * beat.get("strength", .7)
                if "kick" in beat and hit["tier"] >= 3:
                    score += 0.45 * float(beat.get("kick", 0.5))
                if score > best_score:
                    best, best_score = (t, k), score
        if best is None:
            if hit["tier"] < 4 or len(times):
                continue
            best = (max(previous + min_gap, hit["t0"]), -1)
        hit["t"], hit["beat"] = round(float(best[0]), 6), int(best[1])
        hit["mood"] = beats[best[1]].get("mood", "calm") if 0 <= best[1] < len(beats) else _mood_at(mood_sections, hit["t"])
        previous = hit["t"]
        prev_beat = int(best[1]) if best[1] >= 0 else prev_beat
        snapped.append(hit)

    # Pin explicit peak anchor if requested by a storyboard section.
    if peak is not None:
        peak_i, peak_t = int(peak[0]), float(peak[1])
        if i0 < peak_i < i1 and t0 + 0.15 < peak_t < t_end - 0.1:
            snapped = [h for h in snapped if abs(h["t"] - peak_t) > 0.25 and h["i"] != peak_i
                       and not ((h["i"] < peak_i) != (h["t"] < peak_t))]
            day_chg = series.close[peak_i] - series.close[max(0, peak_i - 1)]
            peak_dir = "down" if day_chg < 0 else "up"
            snapped.append({
                "i": peak_i, "t": round(peak_t, 6), "t0": peak_t, "beat": -1,
                "kind": "ath" if peak_dir == "up" else "bottom",
                "dir": peak_dir, "tier": 5, "score": 999.0,
                "label": "高点爆发" if peak_dir == "up" else "至暗低点",
                "sub": series.dates[peak_i], "mood": "climax", "_pinned": True,
            })
            snapped.sort(key=lambda h: h["t"])

    # Pin intra-chapter historic summit anchors (e.g. 2000-03-27 dot-com peak) onto a real beat.
    if pinned_peaks:
        for pp in pinned_peaks:
            pk_i = int(pp["i"])
            if not (i0 + 8 < pk_i < i1 - 8):
                continue
            existing = next((h for h in snapped if h["i"] == pk_i), None)
            if existing is not None:
                existing["_pinned"] = True
                existing["tier"] = max(existing["tier"], 5)
                continue
            t_nat = t_natural(pk_i)
            t_pk = None
            if len(times):
                cand_beats = [b for b in beats if t0 + 0.8 <= b["at"] <= t_end - 2.0 and abs(b["at"] - t_nat) <= 1.2]
                downs = [b for b in cand_beats if b.get("down")]
                pool_b = downs or cand_beats
                if pool_b:
                    best_b = min(pool_b, key=lambda b: abs(b["at"] - t_nat))
                    t_pk = round(float(best_b["at"]), 6)
            if t_pk is None:
                if not (t0 + 0.8 <= t_nat <= t_end - 2.0):
                    continue
                t_pk = round(float(t_nat), 6)
            snapped = [
                h for h in snapped
                if abs(h["t"] - t_pk) > 0.35 and h["i"] != pk_i
                and not ((h["i"] < pk_i) != (h["t"] < t_pk))
            ]
            pk_val = series.close[pk_i]
            if series.unit == "美元/股" and pk_val >= 10000:
                pk_str = f"{pk_val / 10000:.2f} 万美元/股"
            elif series.unit == "亿美元" and pk_val >= 10000:
                pk_str = f"{pk_val / 10000:.2f} 万亿美元"
            else:
                dec = max(0, int(series.decimals))
                pk_str = f"{pk_val:,.{dec}f}" + (f" {series.unit}" if series.unit else "")
            snapped.append({
                "i": pk_i, "t": t_pk, "t0": t_pk, "beat": -1,
                "kind": "ath", "dir": "up", "tier": 5, "score": 980.0,
                "label": str(pp.get("label") or "阶段高点"),
                "sub": f"{series.dates[pk_i].replace('-', '.')} · {pk_str}",
                "mood": "climax", "_pinned": True,
            })
            snapped.sort(key=lambda h: h["t"])

    # Splice DP-snapped Episode anchors (peak -> ladder -> thread -> payoff) cleanly into snapped hits.
    ep_snapped_hits = []
    if ep_active is not None:
        ep_i0, ep_i1, t_ep0, t_ep1 = ep_active
        _, ep_snapped_hits = _plan_episode_anchors(episode, beats, times, period, t_ep0, t_ep1, series, mood_sections)
        t_first_ep = ep_snapped_hits[0]["t"]
        t_last_ep = ep_snapped_hits[-1]["t"]
        snapped = [
            h for h in snapped
            if ((h["i"] < ep_i0 - 5 and h["t"] < t_first_ep - 0.38)
                or (h["i"] > ep_i1 + 8 and h["t"] > t_last_ep + ep_payoff_hold + 0.35))
        ]
        snapped.extend(ep_snapped_hits)
        snapped.sort(key=lambda h: h["t"])

    # ---- 4. keep the clock sane (no reversals, bounded speed) ---------------
    avg = (i1 - i0) / span

    def is_rapid_pair(ha, hb):
        return (ha is not None and hb is not None
                and ha.get("group") and ha.get("group") == hb.get("group")
                and (ha.get("cascade") or ha.get("pulse")))

    def is_ep_pair(ha, hb):
        return (ha is not None and ha.get("_ep_anchor")) or (hb is not None and hb.get("_ep_anchor"))

    def violations(items):
        tail_anchor = (approach_knot[0], int(approach_knot[1]), None) if approach_knot is not None else (t_end, i1, None)
        anchors = [(t0, i0, None)] + [(h["t"], h["i"], h) for h in items] + [tail_anchor]
        for (ta, ia, ha), (tb, ib, hb) in zip(anchors, anchors[1:]):
            if ib <= ia or tb <= ta:
                return ha, hb
            if is_ep_pair(ha, hb):
                continue
            speed = (ib - ia) / max(tb - ta, 1e-6)
            max_speed_mul = 55 if (chapter_mode and is_rapid_pair(ha, hb)) else (26 if chapter_mode else 18)
            min_speed_div = 36 if small_pace else (24 if chapter_mode else 14)
            if speed > max_speed_mul * avg:
                return ha, hb
            if speed < avg / min_speed_div and not is_rapid_pair(ha, hb):
                return ha, hb
        return None

    for _ in range(len(snapped)):
        bad = violations(snapped)
        if not bad:
            break
        pair = [h for h in bad if h is not None]
        if not pair:
            break
        # Prefer preserving pinned peaks and cascade clusters over loose hits.
        victim = min(pair, key=lambda h: (2 if h.get("_pinned") else 0, 1 if h.get("cascade") else 0, h["score"]))
        if victim.get("cascade") or victim.get("pulse"):
            g = victim.get("group")
            snapped = [h for h in snapped if h.get("group") != g]
        else:
            snapped.remove(victim)

    # Merge explicit cue reading-pause holds into clock knots alongside hit holds.
    hold_map = {int(hi): float(hs) for hi, hs in (holds or ()) if i0 < int(hi) < min(i1, hit_i_end) and float(hs) > 0.08}
    # For strong dramatic summit holds (>= 1.0 s), clear competing minor hits right after the summit
    # so the chart visibly pauses without adjacent minor strikes cutting the hold short.
    if any(hs >= 1.0 for hs in hold_map.values()):
        cleared = []
        block_until = -1.0
        for hit in snapped:
            if hit["t"] <= block_until and not hit.get("_pinned") and hit["i"] not in hold_map:
                continue
            cleared.append(hit)
            req = hold_map.get(hit["i"], 0.0)
            if req >= 1.0:
                block_until = max(block_until, hit["t"] + req + 0.30)
        snapped = cleared

    dramatic_holds = []
    t_tail = approach_knot[0] if approach_knot is not None else t_end
    i_tail = int(approach_knot[1]) if approach_knot is not None else i1
    knots = [(t0, float(i0))]
    for k, hit in enumerate(snapped):
        knots.append((hit["t"], float(hit["i"])))
        req_hold = hold_map.pop(hit["i"], 0.0)
        if req_hold > 0 or (hit["tier"] >= 4 and not (hit.get("cascade") and hit["kind"] != "cascade_finisher")):
            following = snapped[k + 1] if k + 1 < len(snapped) else None
            t_next = following["t"] if following else t_tail
            i_next = following["i"] if following else i_tail
            if req_hold >= 1.0:
                hold = min(req_hold, 0.78 * (t_next - hit["t"]))
                if hold > 0.12 and i_next - hit["i"] > 1:
                    step = min(0.03 * (i_next - hit["i"]), 0.45)
                    knots.append((hit["t"] + hold, hit["i"] + step))
                    dramatic_holds.append((hit["i"], hit["t"], hit["t"] + hold))
            else:
                if req_hold > 0:
                    max_hold = req_hold
                else:
                    max_hold = 0.48 if (hit["tier"] >= 5 or hit.get("mood") == "breakdown") else 0.30
                hold = min(max_hold, 0.45 * (t_next - hit["t"]))
                if hold > 0.12 and i_next - hit["i"] > 1:
                    local = (i_next - hit["i"]) / (t_next - hit["t"])
                    step = min(0.16 * local * hold, 0.28 * (i_next - hit["i"]))
                    knots.append((hit["t"] + hold, hit["i"] + step))
    if approach_knot is not None and approach_knot[0] > knots[-1][0] + 1e-4 and approach_knot[1] > knots[-1][1]:
        knots.append(approach_knot)
    knots.append((t_end, float(i1)))
    if t1 > t_end + 1e-6:
        knots.append((t1, float(i1)))
    elif intro and t1 > knots[-1][0] + 1e-6:
        knots.append((t1, float(i1)))

    ts = [k[0] for k in knots]
    vs = [k[1] for k in knots]
    slopes = monotone_slopes(ts, vs)

    # Second pass for cue holds whose bar wasn't already a snapped hit.
    if hold_map:
        extra = []
        for hi_bar, hold_s in sorted(hold_map.items()):
            th = _clock_time_of(ts, vs, slopes, float(hi_bar))
            if t0 + 0.15 < th < hit_t_end - 0.35:
                extra.append((th, float(hi_bar), hold_s))
        if extra:
            base_knots = list(zip(ts, vs))
            for th, fi, hold_s in extra:
                # Only insert if it doesn't collide with existing knots.
                idx_ins = int(np.searchsorted([k[0] for k in base_knots], th))
                if idx_ins <= 0 or idx_ins >= len(base_knots):
                    continue
                t_prev_k, i_prev_k = base_knots[idx_ins - 1]
                t_next_k, i_next_k = base_knots[idx_ins]
                if th - t_prev_k < 0.15 or t_next_k - th < 0.35:
                    continue
                if not (i_prev_k < fi < i_next_k):
                    continue
                hold = min(hold_s, 0.42 * (t_next_k - th))
                if hold > 0.12 and i_next_k - fi > 1:
                    local = (i_next_k - fi) / (t_next_k - th)
                    step = min(0.15 * local * hold, 0.25 * (i_next_k - fi))
                    base_knots.insert(idx_ins, (th + hold, fi + step))
                    base_knots.insert(idx_ins, (th, fi))
            ts = [k[0] for k in base_knots]
            vs = [k[1] for k in base_knots]
            slopes = monotone_slopes(ts, vs)

    # ---- 5. combos, cards and milestone labels ----------------------------------------------
    steps = {}
    combos = []
    for hit in snapped:
        group = hit.get("group")
        if group:
            steps[group] = steps.get(group, 0) + 1
            hit["step"] = steps[group]
        else:
            hit["step"] = 1
    for hit in snapped:
        if hit.get("metric") in ("dd", "gain") and hit.get("base") is not None:
            last = combos[-1] if combos else None
            if last and last["group"] == hit.get("group") and hit["t"] - last["to"] < 3.4:
                last["to"] = hit["t"] + (2.1 if hit["kind"] == "cascade_finisher" else 1.8)
                last["hits"].append(hit["t"])
                last["tier"] = max(last["tier"], hit["tier"])
                if hit.get("cascade"):
                    last["cascade"] = True
            else:
                combos.append({"group": hit.get("group"), "metric": hit["metric"], "base": hit["base"],
                               "from": hit["t"] - 0.15,
                               "to": hit["t"] + (2.1 if hit["kind"] == "cascade_finisher" else 1.8),
                               "hits": [hit["t"]], "tier": hit["tier"],
                               "cascade": bool(hit.get("cascade")), "pulse": bool(hit.get("pulse"))})
    for a, b in zip(combos, combos[1:]):
        a["to"] = min(a["to"], b["from"] - 0.05)
    # A different headline strike ends the running combo display.
    for combo in combos:
        for hit in snapped:
            if hit["t"] > combo["hits"][-1] + 1e-6 and hit.get("group") != combo["group"] and \
                    (hit["tier"] >= 3 or hit["kind"] == "event"):
                combo["to"] = min(combo["to"], hit["t"] - 0.04)
                break

    # Build narrative event cards ranked by editorial + shock impact.
    closes = series.close
    card_pool = {}
    _macro_kw = (
        "加息", "降息", "9·11", "雷曼", "救市", "救助", "量化宽松", "QE", "熔断",
        "CARES", "贝尔斯登", "AIG", "黑色星期一", "泡沫", "ChatGPT", "DeepSeek",
        "关税", "大流行", "黄仁勋", "巴菲特", "逝世", "辞世",
    )

    ultra_dense = getattr(series, "card_density", "normal") == "ultra"

    def _chapter_rank_delta(ev):
        if not chapter_mode:
            return 0.0
        t_str = ev.get("title") or ""
        if any(kw in t_str for kw in _macro_kw):
            return 16.0
        if not ultra_dense and "上市" in t_str:
            return -8.0
        return 0.0

    card_base_dur = (1.55 if chapter_mode else 1.35) if ultra_dense else (2.15 if chapter_mode else 1.7)
    for hit in snapped:
        ev = hit.get("event")
        if not ev:
            continue
        ev_id = ev.get("id") or (ev["date"], ev["title"])
        ev_tier = int(hit.get("eventTier") or hit["tier"])
        rank = float(ev.get("score", 25.0 + 10.0 * ev_tier)) + 4.0 + _chapter_rank_delta(ev)
        prev = card_pool.get(ev_id)
        if prev is None or rank > prev["_rank"]:
            sub = _clean_card_sub(ev, ev["title"], ev["summary"])
            card_pool[ev_id] = {
                "t": hit["t"], "until": hit["t"] + card_base_dur + 0.25 * ev_tier,
                "title": ev["title"], "sub": sub, "date": ev["date"],
                "tier": ev_tier, "dir": hit["dir"],
                "era": _era_label_at(series.eras, int(ev["i"])),
                "_rank": rank, "_i": int(ev["i"]), "_id": str(ev_id),
            }

    card_start_pad = (0.45 if intro else (0.95 if chapter_mode else 0.25)) if ultra_dense else (0.95 if intro else (1.95 if chapter_mode else 0.25))
    for ev in (series.events or []):
        if ev.get("tier", 1) < 3:
            continue
        ev_id = ev.get("id") or (ev["date"], ev["title"])
        if ev_id in card_pool or ev["i"] <= i0 or ev["i"] >= n_win:
            continue
        t_ev = _clock_time_of(ts, vs, slopes, float(ev["i"]))
        if t_ev < t0 + card_start_pad or t_ev > t_end + 1e-6:
            continue
        is_finale = False
        if t_ev > t_end - 0.02:
            if (t_end - t0) < 6.0 or not full_tail:
                continue
            lead = 0.85 if (t1 - t_end) >= 3.0 else 0.55
            t_ev = max(t0 + card_start_pad, t_end - lead)
            is_finale = True
        ahead = closes[min(n - 1, ev["i"] + 5)] - closes[ev["i"]]
        day_chg = closes[ev["i"]] - closes[max(0, ev["i"] - 1)]
        direction = "down" if (day_chg < 0 and abs(day_chg) > abs(ahead) * 0.5) or ahead < 0 else "up"
        sub = _clean_card_sub(ev, ev["title"], ev["summary"])
        card_entry = {
            "t": round(t_ev, 6), "until": t1 if is_finale else (t_ev + card_base_dur + 0.25 * ev["tier"]),
            "title": ev["title"], "sub": sub, "date": ev["date"],
            "tier": ev["tier"], "dir": direction,
            "era": _era_label_at(series.eras, int(ev["i"])),
            "_rank": float(ev.get("score", 55.0)) + _chapter_rank_delta(ev) + (40.0 if is_finale else 0.0),
            "_i": int(ev["i"]), "_id": str(ev_id),
        }
        if is_finale:
            card_entry["finale"] = True
        card_pool[ev_id] = card_entry

    ranked_cards = sorted(card_pool.values(), key=lambda c: (-c["_rank"], -c["tier"], -c["_i"]))
    cards = []
    deferred = []
    for cand in ranked_cards:
        idx_bar = cand["_i"]
        if ultra_dense:
            min_card_sep = 0.85 if chapter_mode else 0.80
        else:
            min_card_sep = 0.95 if (full_tail and idx_bar >= int(n * 0.95)) else (1.20 if (full_tail and idx_bar >= int(n * 0.90)) else 1.35)
        if any(abs(cand["t"] - existing["t"]) < min_card_sep for existing in cards):
            deferred.append(cand)
            continue
        cards.append(cand)

    # Adaptive gap-filling backfill in chapter_mode so sparse chapters (any market) never go barren.
    if chapter_mode:
        win_start = t0 + card_start_pad
        win_end = max(win_start + 1.0, t_end - 0.85)
        win_span = win_end - win_start
        target_cards = max(4, int(round(win_span / 3.3)))
        max_gap = 4.6
        backfill_cands = []
        seen_bf_ids = set(card_pool.keys())
        for ev in (series.events or []):
            if ev.get("tier", 1) != 2:
                continue
            ev_id = ev.get("id") or (ev["date"], ev["title"])
            if ev_id in seen_bf_ids or ev["i"] <= i0 or ev["i"] >= n_win:
                continue
            t_ev = _clock_time_of(ts, vs, slopes, float(ev["i"]))
            if t_ev < win_start or t_ev > win_end:
                continue
            ahead = closes[min(n - 1, ev["i"] + 5)] - closes[ev["i"]]
            day_chg = closes[ev["i"]] - closes[max(0, ev["i"] - 1)]
            direction = "down" if (day_chg < 0 and abs(day_chg) > abs(ahead) * 0.5) or ahead < 0 else "up"
            sub = _clean_card_sub(ev, ev["title"], ev["summary"])
            rank_bf = float(ev.get("score", 48.0)) + _chapter_rank_delta(ev)
            if "上市" in (ev.get("title") or ""):
                rank_bf -= 15.0
            backfill_cands.append({
                "t": round(t_ev, 6), "until": round(t_ev + card_base_dur + 0.5, 6),
                "title": ev["title"], "sub": sub, "date": ev["date"],
                "tier": 2, "dir": direction,
                "era": _era_label_at(series.eras, int(ev["i"])),
                "_rank": rank_bf, "_i": int(ev["i"]), "_id": str(ev_id),
            })
            seen_bf_ids.add(ev_id)
        for cand in (feats.get("candidates") or ()):
            if cand.get("kind") not in ("milestone", "recover", "gain", "bottom", "ath", "drawdown", "crash", "surge"):
                continue
            if int(cand.get("tier", 1)) < 2 or float(cand.get("score", 0.0)) < 30.0:
                continue
            ci = int(cand["i"])
            if ci <= i0 or ci >= n_win:
                continue
            t_ev = _clock_time_of(ts, vs, slopes, float(ci))
            if t_ev < win_start or t_ev > win_end:
                continue
            sc = _build_structural_card(series, cand, closes, t_ev, card_base_dur)
            if sc is not None:
                backfill_cands.append(sc)

        for _ in range(10):
            cards.sort(key=lambda c: c["t"])
            pts = [win_start] + [c["t"] for c in cards] + [win_end]
            gaps = [(pts[k], pts[k + 1], pts[k + 1] - pts[k]) for k in range(len(pts) - 1)]
            widest_a, widest_b, widest_g = max(gaps, key=lambda g: g[2]) if gaps else (win_start, win_end, 0.0)
            if len(cards) >= target_cards and widest_g <= max_gap:
                break
            best_bf = None
            best_bf_score = -1e9
            for cand in backfill_cands:
                if cand.get("_used"):
                    continue
                ct = cand["t"]
                if any(abs(ct - ex["t"]) < 1.85 for ex in cards):
                    continue
                in_large = next(((ga, gb, gg) for ga, gb, gg in gaps if ga <= ct <= gb and gg > max_gap), None)
                sc_val = float(cand["_rank"])
                if in_large is not None:
                    ga, gb, gg = in_large
                    mid = 0.5 * (ga + gb)
                    center_closeness = max(0.0, 1.0 - abs(ct - mid) / max(0.5 * gg, 0.5))
                    sc_val += 22.0 + 10.0 * center_closeness
                    if ga == widest_a and gb == widest_b:
                        sc_val += 8.0
                if sc_val > best_bf_score:
                    best_bf_score = sc_val
                    best_bf = cand
            if best_bf is None:
                break
            best_bf["_used"] = True
            cards.append({k: v for k, v in best_bf.items() if k != "_used"})

    max_merge_days = 32 if ultra_dense else (365 if series.granularity in ("month", "quarter", "year") else (300 if n > 11000 else 210))
    min_merge_rank = 50.0 if ultra_dense else 72.0
    for cand in deferred:
        if cand["tier"] < 3 or cand["_rank"] < min_merge_rank:
            continue
        if _STREAK_ID_RE.search(cand["_id"]):
            continue
        idx_bar = cand["_i"]
        if ultra_dense:
            min_card_sep = 0.85 if chapter_mode else 0.80
        else:
            min_card_sep = 0.95 if (full_tail and idx_bar >= int(n * 0.95)) else (1.20 if (full_tail and idx_bar >= int(n * 0.90)) else 1.35)
        host = min(cards, key=lambda c: abs(c["t"] - cand["t"]), default=None)
        if host is None or abs(host["t"] - cand["t"]) >= min_card_sep:
            continue
        if host.get("finale") or cand.get("finale"):
            continue
        if host.get("items") and len(host["items"]) >= 2:
            continue
        if _STREAK_ID_RE.search(host["_id"]) or _too_similar_title(host["title"], cand["title"]):
            continue
        d_host, d_cand = _parse_iso_days(host["date"]), _parse_iso_days(cand["date"])
        if d_host is None or d_cand is None or abs(d_host - d_cand) > max_merge_days:
            continue
        first_item = {"title": host["title"], "date": host["date"], "dir": host["dir"], "sub": host["sub"]}
        second_item = {"title": cand["title"], "date": cand["date"], "dir": cand["dir"], "sub": cand["sub"]}
        pair = sorted([first_item, second_item], key=lambda it: it["date"])
        host["items"] = [{"title": it["title"], "date": it["date"], "dir": it["dir"]} for it in pair]
        host["dateSpan"] = _format_date_span([it["date"] for it in pair])
        cand_subs = [s for s in (host["sub"], cand["sub"]) if s and len(s) <= 28 and _HAS_STAT_RE.search(s)]
        host["sub"] = cand_subs[0] if cand_subs else ""
        host["until"] = max(host["until"], host["t"] + 2.35 + 0.2 * host["tier"])

    cards.sort(key=lambda c: c["t"])
    if dramatic_holds:
        filtered_cards = []
        for card in cards:
            ci = card.get("_i", -1)
            skip = False
            for h_bar, ht0, ht1 in dramatic_holds:
                if ci > h_bar + 2 and card["t"] < ht1:
                    skip = True
                    break
            if not skip:
                filtered_cards.append(card)
        cards = filtered_cards

    # Compile finalized Episode timeline & suppress overlapping regular cards inside the Episode stage.
    compiled_episode = None
    if ep_active is not None and ep_snapped_hits:
        ep_i0, ep_i1, _, _ = ep_active
        ep_hit_by_bar = {int(h["i"]): h for h in ep_snapped_hits}
        t_ep_peak = float(ep_snapped_hits[0]["t"])
        t_ep_payoff = float(ep_snapped_hits[-1]["t"])
        # Actual hold duration realized on ep_i1 inside dramatic_holds
        realized_hold = next((ht1 - ht0 for h_bar, ht0, ht1 in dramatic_holds if h_bar == ep_i1), ep_payoff_hold * 0.85)
        t_ep_end = round(min(t_end - 0.1, t_ep_payoff + max(0.95, realized_hold)), 4)

        cards = [
            c for c in cards
            if not (ep_i0 - 4 <= int(c.get("_i", -1)) <= ep_i1 + 5
                    or (t_ep_peak - 0.25 <= float(c["t"]) <= t_ep_end + 0.10))
        ]
        for c in cards:
            if float(c["t"]) < t_ep_peak - 0.25:
                c["until"] = min(c["until"], t_ep_peak - 0.12)

        ladder_out = []
        for lad in episode.get("ladder") or ():
            lh = ep_hit_by_bar.get(int(lad["i"]))
            lt = float(lh["t"]) if lh else _clock_time_of(ts, vs, slopes, float(lad["i"]))
            ladder_out.append({**lad, "t": round(lt, 4)})

        thread_out = None
        if episode.get("thread"):
            raw_th = episode["thread"]
            th_items = []
            raw_items = raw_th.get("items") or ()
            for idx_it, it in enumerate(raw_items):
                th_h = ep_hit_by_bar.get(int(it["i"]))
                tt = float(th_h["t"]) if th_h else _clock_time_of(ts, vs, slopes, float(it["i"]))
                th_items.append({**it, "t": round(tt, 4)})
            for idx_it, it in enumerate(th_items):
                next_t = th_items[idx_it + 1]["t"] if idx_it + 1 < len(th_items) else t_ep_payoff
                it["until"] = round(min(next_t - 0.04, it["t"] + 1.08), 4)
            thread_out = {**raw_th, "items": th_items}

        aside_out = []
        for as_ev in episode.get("aside") or ():
            at_ev = _clock_time_of(ts, vs, slopes, float(as_ev["i"]))
            aside_out.append({
                **as_ev,
                "t": round(at_ev, 4),
                "until": round(min(t_ep_payoff + min(0.85, max(0.55, (t_ep_end - t_ep_payoff) * 0.60)), at_ev + 2.35), 4),
            })

        first_th_t = thread_out["items"][0]["t"] if (thread_out and thread_out["items"]) else None
        compiled_episode = {
            "t0": round(t_ep_peak, 4),
            "t1": t_ep_end,
            "lockT": round(t_ep_peak, 4),
            "ladderEndT": round(ladder_out[-1]["t"] if ladder_out else t_ep_peak, 4),
            "ladderUntil": round((first_th_t + 0.35) if first_th_t is not None else (t_ep_payoff - 0.12), 4),
            "peakI": ep_i0,
            "peakDate": episode["peakDate"],
            "peakPrice": episode["peakPrice"],
            "troughI": ep_i1,
            "troughDate": episode["troughDate"],
            "troughPrice": episode["troughPrice"],
            "depth": episode["depth"],
            "pct": episode["pct"],
            "ladder": ladder_out,
            "thread": thread_out,
            "aside": aside_out,
            "payoff": {
                "t": round(t_ep_payoff, 4),
                "until": t_ep_end,
                "i0": ep_i0,
                "i1": ep_i1,
                "pct": episode["pct"],
                "label": f"{episode['troughDate'].replace('-', '.')} 见底",
            },
        }

    for k, card in enumerate(cards):
        until = card["until"]
        if k + 1 < len(cards):
            until = min(until, cards[k + 1]["t"] - 0.12)
        if dramatic_holds:
            for h_bar, ht0, ht1 in dramatic_holds:
                if card.get("_i", -1) < h_bar - 2 and card["t"] < ht0:
                    until = min(until, ht0 - 0.08)
        max_until = t1 if card.get("finale") else (t_end + (0.5 if intro else 0.0))
        card["until"] = round(min(until, max_until), 3)
        card.pop("_rank", None)
        card.pop("_i", None)
        card.pop("_id", None)

    hits = []
    for hit in snapped:
        hits.append({key: hit.get(key) for key in
                     ("t", "i", "kind", "dir", "tier", "label", "sub", "metric", "base", "level",
                      "step", "group", "also", "mood", "cascade", "cascadePos", "cascadeTotal")})
    era_transitions = []
    era_guard = 1.0 if intro else 0.25
    for idx, era in enumerate(series.eras or []):
        if idx == 0:
            continue
        if not (i0 < era["i0"] <= i1):
            continue
        t_era = _clock_time_of(ts, vs, slopes, float(era["i0"]))
        if t0 + era_guard <= t_era <= t_end - 0.4:
            era_transitions.append({"t": t_era, "index": idx, "label": era["label"],
                                    "from": era.get("from", ""), "to": era.get("to", "")})

    cascade_count = sum(1 for h in snapped if h["kind"] == "cascade_finisher")
    out_window = {
        "duration": t1 - t0, "t0": t0, "t1": t1, "tEnd": t_end, "i0": i0, "i1": i1,
        "clock": {"t": [round(t, 6) for t in ts], "i": [round(v, 4) for v in vs], "m": [round(m, 6) for m in slopes]},
        "hits": hits, "combos": combos, "cards": cards,
        "moodSections": mood_sections, "turningPoints": turning_points,
        "eraTransitions": era_transitions,
        "stats": {"candidates": len(feats["candidates"]), "selected": len(accepted), "onBeat": len(snapped),
                  "budget": budget, "avgBarsPerSecond": round(avg, 3),
                  "cascades": cascade_count, "macroAligned": macro_aligned},
    }
    if compiled_episode is not None:
        out_window["episode"] = compiled_episode
    if approach_knot is not None:
        out_window["approach"] = {
            "t": round(t_end, 4),
            "pre": round(float(approach_sec), 4),
            "targetI": int(i1),
        }
    return out_window


def plan(series, feats, music, duration, *, density=None):
    n = len(series)
    D = float(duration)
    outro = float(np.clip(0.1 * D, 2.8, 6.0)) if D >= 18 else 0.18 * D
    i0 = int(min(n - 2, max(3, n // 220)))
    result = plan_window(series, feats, music, t0=0.0, t1=D, i0=i0, i1=n - 1,
                         density=density, intro=True, outro=outro)
    result.pop("t0", None)
    result.pop("t1", None)
    result.pop("i1", None)
    return result


def pick_flashback_window(series, feats, origin_i=0):
    """Select the single most dramatic future climax window ``[hookI0, hookI1]`` for a cold-open flashback.

    Prefers the highest-impact historical peak-to-trough crash well ahead of ``origin_i`` so the opening
    10 seconds drop straight into the iconic summit & catastrophe before rewinding to Day 1.
    Gracefully falls back to the steepest late-series surge/cliff on additive or monotonic series.
    """
    from hype import features as features_mod

    n = len(series)
    origin_i = int(max(0, min(max(0, n - 4), origin_i)))
    if n < 12:
        return {
            "hookI0": 0, "hookI1": max(1, n - 1), "peakI": max(0, (n - 1) // 2),
            "originI": origin_i, "dir": "up", "ddFrac": 0.0,
            "summitTitle": "阶段高点", "summitSub": series.title or "",
            "payoffLabel": "关键节点", "payoffSub": "",
        }

    closes = series.close
    dec = max(0, int(getattr(series, "decimals", 2)))
    unit = getattr(series, "unit", "") or ""
    is_additive = (unit in features_mod.ADDITIVE_UNITS) or any(v <= 0 for v in closes)
    non_invest = unit in features_mod.NON_INVEST_UNITS

    lo_search = max(origin_i + 6, min(n - 6, origin_i + max(10, int(n * 0.10))))
    best_crash = None
    best_score = -1e18

    if not is_additive:
        # Build running ATH up to each bar so we can reward crashes falling from genuine historic summits.
        run_ath = np.maximum.accumulate(np.asarray(closes, dtype=np.float64))
        cand_pairs = []
        for ep in (feats.get("episodes") or ()):
            pk = int(ep.get("peak", -1))
            tr = int(ep.get("trough", -1))
            if 0 <= pk < tr < n and tr >= lo_search and tr - pk >= 6 and closes[pk] > 0:
                cand_pairs.append((pk, tr))

        # Also scan rolling peak->trough across the full series in case episodes omitted a major drawdown.
        scan_start = max(origin_i + 2, lo_search - max(24, int(n * 0.30)))
        run_pk = scan_start
        local_best_tr = {}
        for k in range(scan_start, n):
            if closes[k] >= closes[run_pk]:
                run_pk = k
            elif k >= lo_search and k - run_pk >= 6 and closes[run_pk] > 0:
                dd = 1.0 - closes[k] / closes[run_pk]
                if dd >= 0.22:
                    prev = local_best_tr.get(run_pk)
                    if prev is None or dd > prev[1]:
                        local_best_tr[run_pk] = (k, dd)
        for pk, (tr, _dd) in local_best_tr.items():
            cand_pairs.append((pk, tr))

        seen_pairs = set()
        for pk, tr in cand_pairs:
            if (pk, tr) in seen_pairs:
                continue
            seen_pairs.add((pk, tr))
            peak_p = float(closes[pk])
            low_p = float(closes[tr])
            if peak_p <= 0 or low_p <= 0 or low_p >= peak_p:
                continue
            dd_frac = 1.0 - low_p / peak_p
            if dd_frac < 0.22:
                continue
            is_ath = peak_p >= run_ath[pk] * 0.992
            span_pen = 12.0 * max(0.0, (tr - pk) / max(120.0, n * 0.42) - 1.0)
            # Slight reward for having generous chronological rewind distance back to origin_i.
            dist_bonus = 6.0 * min(1.0, (tr - origin_i) / max(30.0, n * 0.28))
            ev_bonus = 10.0 if any(
                int(ev.get("tier", 1)) >= 3 and pk - 12 <= int(ev.get("i", -1)) <= tr + 8
                for ev in (series.events or ())
            ) else 0.0
            sc = dd_frac * 100.0 + (18.0 if is_ath else 0.0) + dist_bonus + ev_bonus - span_pen
            if sc > best_score:
                best_score = sc
                best_crash = (pk, tr, dd_frac, is_ath)

    if best_crash is not None:
        peak_i, trough_i, dd_frac, is_ath = best_crash
        span_crash = max(6, trough_i - peak_i)
        max_lead = max(3, min(32, peak_i - origin_i - 1)) if peak_i > origin_i + 3 else 0
        lead_bars = int(np.clip(round(span_crash * 0.14), min(5, max_lead), max_lead)) if max_lead >= 2 else 0
        hook_i0 = max(origin_i + 1, peak_i - lead_bars)
        hook_i1 = int(trough_i)
        # Gently widen hook by up to 8 bars if a major curated event sits right on the edge.
        for ev in (series.events or ()):
            if int(ev.get("tier", 1)) < 3:
                continue
            ei = int(ev.get("i", -1))
            if hook_i0 - 8 <= ei < hook_i0 and ei > origin_i:
                hook_i0 = ei
            elif hook_i1 < ei <= min(n - 1, hook_i1 + 8):
                hook_i1 = ei
        if hook_i1 <= hook_i0 + 2:
            hook_i0 = max(0, hook_i1 - max(6, min(20, n // 4)))

        peak_p = float(closes[peak_i])
        low_p = float(closes[hook_i1])
        peak_ym = series.dates[peak_i][:7].replace("-", ".")
        trough_ym = series.dates[hook_i1][:7].replace("-", ".")
        base_p = float(closes[0])
        if is_ath and base_p > 0 and not non_invest:
            try:
                yrs = max(1, int(series.dates[peak_i][:4]) - int(series.dates[0][:4]))
            except ValueError:
                yrs = 1
            mult = peak_p / base_p
            summit_title = "历史高点"
            if mult >= 8.0 and yrs >= 5:
                summit_sub = f"{yrs}年涨了 {mult:,.0f} 倍 · 触及 {peak_p:,.{dec}f}"
            else:
                summit_sub = f"{series.dates[peak_i].replace('-', '.')} · 触及 {peak_p:,.{dec}f}"
        else:
            summit_title = "阶段峰值" if non_invest else "阶段高点"
            summit_sub = f"{series.dates[peak_i].replace('-', '.')} · 高点 {peak_p:,.{dec}f}"

        payoff_label = f"阶段回落 -{dd_frac * 100:.1f}%" if non_invest else f"最大回撤 -{dd_frac * 100:.1f}%"
        payoff_sub = f"{peak_ym} {peak_p:,.{dec}f} → {trough_ym} {low_p:,.{dec}f}"
        return {
            "hookI0": int(hook_i0),
            "hookI1": int(hook_i1),
            "peakI": int(peak_i),
            "originI": int(origin_i),
            "dir": "down",
            "ddFrac": round(float(dd_frac), 4),
            "summitTitle": summit_title,
            "summitSub": summit_sub,
            "payoffLabel": payoff_label,
            "payoffSub": payoff_sub,
        }

    # Fallback for non-crash / additive / monotonic / demographic datasets: pick steepest climax window.
    win_len = int(np.clip(round(n * 0.24), 8, min(180, max(8, n - origin_i - 2))))
    tail_slice = closes[lo_search:]
    hi_rel = int(np.argmax(tail_slice))
    lo_rel = int(np.argmin(tail_slice))
    hi_i = lo_search + hi_rel
    lo_i = lo_search + lo_rel
    # Compare late surge vs late drop amplitude to pick the more visually dramatic climax.
    hi_start = max(origin_i + 1, hi_i - win_len)
    lo_start = max(origin_i + 1, lo_i - win_len)
    surge_mag = abs(float(closes[hi_i]) - float(closes[hi_start]))
    drop_mag = abs(float(closes[lo_start]) - float(closes[lo_i]))
    if drop_mag > surge_mag * 1.15 and lo_i > lo_start + 3:
        hook_i0, hook_i1, direction = lo_start, lo_i, "down"
        peak_i = lo_start + int(np.argmax(closes[lo_start:lo_i + 1]))
    else:
        hook_i0, hook_i1, direction = hi_start, hi_i, "up"
        peak_i = min(hook_i1 - 1, hook_i0 + max(2, int((hook_i1 - hook_i0) * 0.18)))
    if hook_i1 <= hook_i0 + 2:
        hook_i1 = n - 1
        hook_i0 = max(origin_i + 1, hook_i1 - max(6, win_len))
        peak_i = min(hook_i1 - 1, hook_i0 + max(1, (hook_i1 - hook_i0) // 4))

    p0 = float(closes[hook_i0])
    p1 = float(closes[hook_i1])
    ym0 = series.dates[hook_i0][:7].replace("-", ".")
    ym1 = series.dates[hook_i1][:7].replace("-", ".")
    if is_additive or p0 <= 0:
        diff_v = p1 - p0
        payoff_label = f"剧烈跃升 {diff_v:+.{dec}f} {unit}".strip() if direction == "up" else f"深度回落 {diff_v:+.{dec}f} {unit}".strip()
        payoff_sub = f"{ym0} {p0:+.{dec}f} → {ym1} {p1:+.{dec}f}"
        dd_frac = 0.0
    else:
        pct = (p1 / p0 - 1.0) * 100.0
        payoff_label = f"阶段涨幅 {pct:+.1f}%" if direction == "up" else f"阶段回撤 {pct:.1f}%"
        payoff_sub = f"{ym0} {p0:,.{dec}f} → {ym1} {p1:,.{dec}f}"
        dd_frac = max(0.0, 1.0 - p1 / p0) if direction == "down" else 0.0

    return {
        "hookI0": int(hook_i0),
        "hookI1": int(hook_i1),
        "peakI": int(peak_i),
        "originI": int(origin_i),
        "dir": direction,
        "ddFrac": round(float(dd_frac), 4),
        "summitTitle": "阶段极值" if direction == "up" else "阶段高点",
        "summitSub": f"{series.dates[peak_i].replace('-', '.')} · 数值 {closes[peak_i]:,.{dec}f}",
        "payoffLabel": payoff_label,
        "payoffSub": payoff_sub,
    }


def plan_flashback_window(series, feats, seg_music, *, t0, t1, origin_i, density=None,
                          act_idx=0, act_id="ch-1", title=""):
    """Compile a cold-open flashback hook ``[t0, tFreeze]`` + chrono-freeze ``[tFreeze, tRewind]`` + rewind ``[tRewind, t1]``.

    Guarantees beat-locked historical events & brand spotlights inside the hook and a tactile time-freeze
    before the time-reversed rewind sweep returns to ``origin_i``.
    """
    t0 = float(t0)
    t1 = float(t1)
    total_span = max(3.5, t1 - t0)
    if total_span < 7.0:
        rewind_dur = round(float(np.clip(total_span * 0.16, 0.85, 1.10)), 6)
    else:
        rewind_dur = round(float(np.clip(total_span * 0.10, 0.95, 1.25)), 6)
    t_rewind = round(t1 - rewind_dur, 6)
    hook_span = max(2.2, t_rewind - t0)

    beats = seg_music.get("beats") or ()
    # Clean Trough Freeze breathing window [t_freeze, t_rewind] (~1.25-1.40s) so the crash trough settles
    # completely with zero lingering cards before the matched-cut rewind smoothly pulls back.
    target_freeze_dur = float(np.clip(hook_span * 0.13, 1.22, 1.42)) if hook_span >= 6.5 else min(0.95, hook_span * 0.19)
    target_freeze_t = t_rewind - target_freeze_dur
    freeze_b = [float(b["at"]) for b in beats if t_rewind - 1.55 <= float(b["at"]) <= t_rewind - 1.05 and float(b["at"]) > t0 + 2.0]
    t_freeze = round(min(freeze_b, key=lambda x: abs(x - target_freeze_t)), 6) if freeze_b else round(target_freeze_t, 6)
    freeze_dur = round(max(0.85, t_rewind - t_freeze), 6)

    spec = pick_flashback_window(series, feats, origin_i=origin_i)
    hook_i0 = int(spec["hookI0"])
    hook_i1 = int(spec["hookI1"])
    peak_i = int(spec["peakI"])

    # Snap opening summit lock near t0 + 0.85s (modeled on Douyin refs hitting peak at ~0.8s).
    target_summit = t0 + min(1.05, max(0.60, hook_span * 0.10))
    near_b = [float(b["at"]) for b in beats if t0 + 0.45 <= float(b["at"]) <= min(t_freeze - 1.4, t0 + 1.35)]
    t_summit = round(min(near_b, key=lambda x: abs(x - target_summit)), 4) if near_b else round(target_summit, 4)

    eff_fb_density = (
        max(1.25, float(density) * 1.30)
        if density is not None
        else max(1.30, compute_auto_density(series, feats, seg_music, i0=hook_i0, i1=hook_i1, span=max(1.0, t_freeze - t0), camera_mode="close", role="flashback") * 1.15)
    )
    has_interior_peak = (hook_i0 + 1 < peak_i < hook_i1 - 1)
    w_hook = plan_window(
        series, feats, seg_music,
        t0=t0, t1=t_rewind, i0=hook_i0, i1=hook_i1,
        density=eff_fb_density,
        peak=(peak_i, t_summit) if has_interior_peak else None,
        holds=[(peak_i, 0.45)] if has_interior_peak else (),
        intro=False, outro=freeze_dur, chapter_mode=True, camera_mode="close",
    )

    hook_hits = []
    for h in w_hook["hits"]:
        item = dict(h)
        item["act"] = act_idx
        item["flashback"] = True
        if abs(int(item["i"]) - peak_i) <= 2:
            item["tier"] = max(5, int(item.get("tier") or 4))
            item["flashbackRole"] = "summit"
        elif abs(int(item["i"]) - hook_i1) <= 2:
            item["tier"] = max(5, int(item.get("tier") or 4))
            item["flashbackRole"] = "trough"
        hook_hits.append(item)

    if not any(abs(float(h["t"]) - t_summit) <= 0.25 for h in hook_hits):
        hook_hits.append({
            "t": t_summit, "i": peak_i, "kind": "ath", "dir": "up", "tier": 5,
            "label": spec["summitTitle"], "sub": series.dates[peak_i],
            "metric": "", "base": None, "level": None, "step": 1, "group": None,
            "also": None, "mood": "climax", "cascade": False, "cascadePos": None,
            "cascadeTotal": None, "act": act_idx, "flashback": True, "flashbackRole": "summit",
        })
    t_payoff = round(float(w_hook["tEnd"]), 4)
    if not any(abs(float(h["t"]) - t_payoff) <= 0.25 for h in hook_hits):
        hook_hits.append({
            "t": t_payoff, "i": hook_i1,
            "kind": "bottom" if spec["dir"] == "down" else "ath",
            "dir": spec["dir"], "tier": 5,
            "label": spec["payoffLabel"], "sub": series.dates[hook_i1],
            "metric": "", "base": peak_i, "level": None, "step": 1, "group": None,
            "also": None, "mood": "climax", "cascade": False, "cascadePos": None,
            "cascadeTotal": None, "act": act_idx, "flashback": True, "flashbackRole": "trough",
        })

    # Guarantee beat-locked curated historical events inside the flashback hook!
    ck = w_hook["clock"]
    ck_ts, ck_is, ck_ms = ck["t"], ck["i"], ck["m"]
    beat_ts_hook = [float(b["at"]) for b in beats if t0 + 0.35 <= float(b["at"]) <= t_freeze - 0.18]
    curated_in_hook = [
        ev for ev in (series.events or ())
        if hook_i0 - 2 <= int(ev.get("i", -999)) <= hook_i1 + 2 and (ev.get("title") or "").strip()
    ]
    curated_in_hook.sort(
        key=lambda e: -(int(e.get("tier", 1)) * 30.0 + float(e.get("weight", e.get("score", 50.0))) + (25.0 if e.get("icon") else 0.0))
    )
    locked_fb_events = []
    for ev in curated_in_hook:
        if len(locked_fb_events) >= 3:
            break
        ei = int(max(hook_i0, min(hook_i1, int(ev["i"]))))
        t_nat = _clock_time_of(ck_ts, ck_is, ck_ms, float(ei))
        t_nat = float(np.clip(t_nat, t0 + 0.40, t_freeze - 0.20))
        bt = round(min(beat_ts_hook, key=lambda x: abs(x - t_nat)), 6) if beat_ts_hook else round(t_nat, 6)
        if any(abs(bt - prev_t) < 1.15 for prev_t, _ in locked_fb_events):
            continue
        locked_fb_events.append((bt, ev))
        near_hit = next((h for h in hook_hits if abs(float(h["t"]) - bt) <= 0.16), None)
        if near_hit is not None:
            near_hit["event"] = ev
            near_hit["eventTier"] = max(3, int(ev.get("tier", 3)))
            if not near_hit.get("also"):
                near_hit["also"] = ev["title"]
        else:
            ev_dir = "down" if (ei > 0 and series.close[ei] < series.close[ei - 1]) else spec["dir"]
            hook_hits.append({
                "t": bt, "i": ei, "kind": "event", "dir": ev_dir,
                "tier": max(4, int(ev.get("tier", 3))),
                "label": ev["title"], "sub": ev.get("date") or series.dates[ei],
                "metric": "", "base": None, "level": None, "step": 1, "group": None,
                "also": None, "mood": "climax", "cascade": False, "cascadePos": None,
                "cascadeTotal": None, "act": act_idx, "flashback": True,
                "event": ev, "eventTier": max(3, int(ev.get("tier", 3))),
            })
    hook_hits.sort(key=lambda h: float(h["t"]))

    # Clear event cards cleanly before t_freeze so the trough freeze showcases ONLY the K-line + crash payoff!
    locked_fb_events.sort(key=lambda pair: pair[0])
    raw_fb_cards = []
    if locked_fb_events:
        for bt, ev in locked_fb_events:
            if bt > t_freeze - 0.78:
                continue
            ei = int(max(hook_i0, min(hook_i1, int(ev["i"]))))
            ev_dir = "down" if (ei > 0 and series.close[ei] < series.close[ei - 1]) else spec["dir"]
            c_item = {
                "t": round(bt, 3),
                "until": round(min(t_freeze - 0.14, bt + 2.00), 3),
                "date": ev.get("date") or series.dates[ei],
                "title": ev["title"],
                "sub": _clean_card_sub(ev, ev["title"], ev.get("summary", "")),
                "dir": ev_dir,
                "tier": max(4, int(ev.get("tier", 3))),
                "era": "",
            }
            if ev.get("icon"):
                c_item["icon"] = ev["icon"]
            if ev.get("brand"):
                c_item["brand"] = ev["brand"]
            if ev.get("iconColor"):
                c_item["iconColor"] = ev["iconColor"]
            raw_fb_cards.append(c_item)
    # Include opening summit card only when no curated event already occupies the opening 1.6s.
    if not raw_fb_cards or raw_fb_cards[0]["t"] > t0 + 1.55:
        raw_fb_cards.insert(0, {
            "t": round(t0 + 0.16, 3),
            "until": round(min(t_summit + 1.55, t_freeze - 0.25), 3),
            "date": series.dates[peak_i],
            "title": spec["summitTitle"],
            "sub": spec["summitSub"],
            "dir": "up",
            "tier": 4,
            "era": "",
        })
    hook_cards = []
    for c in sorted(raw_fb_cards, key=lambda x: x["t"]):
        if hook_cards:
            prev_c = hook_cards[-1]
            clipped = round(min(prev_c["until"], c["t"] - 0.08), 3)
            if clipped - prev_c["t"] < 0.72:
                continue
            prev_c["until"] = clipped
        if c["until"] - c["t"] >= 0.72:
            hook_cards.append(c)

    hook_camera_cues = [{
        "kind": "pullback",
        "t": t_payoff,
        "pre": 1.45,
        "hold": round(max(0.85, t_rewind - t_payoff + 0.18), 4),
        "post": 0.22,
        "bannerUntil": round(t_rewind + 0.08, 4),
        "refI": peak_i if spec["dir"] == "down" else hook_i0,
        "targetI": hook_i1,
        "label": spec["payoffLabel"],
        "sub": spec["payoffSub"],
        "dir": spec["dir"],
    }]

    hook_cues = []
    if spec["dir"] == "down":
        hook_cues.append({
            "type": "grade",
            "grade": "danger",
            "t": round(max(t0 + 1.0, t_payoff - 0.55), 4),
            "until": round(t_freeze, 4),
        })
    hook_cues.append({
        "type": "grade",
        "grade": "cold",
        "t": round(t_freeze, 4),
        "until": round(t_rewind, 4),
    })

    return {
        "index": act_idx,
        "id": act_id,
        "title": title or "序幕",
        "t0": round(t0, 6),
        "tFreeze": round(t_freeze, 6),
        "freezeDur": round(freeze_dur, 6),
        "tRewind": t_rewind,
        "t1": round(t1, 6),
        "tEnd": round(t_payoff, 6),
        "rewindDur": rewind_dur,
        "hookI0": hook_i0,
        "hookI1": hook_i1,
        "peakI": peak_i,
        "originI": int(origin_i),
        "originDate": series.dates[int(origin_i)],
        "dir": spec["dir"],
        "payoffLabel": spec["payoffLabel"],
        "payoffSub": spec["payoffSub"],
        "clock": w_hook["clock"],
        "hits": hook_hits,
        "combos": w_hook["combos"],
        "cards": hook_cards,
        "cues": hook_cues,
        "cameraCues": hook_camera_cues,
    }


ENERGY_PROFILES = {
    1: {"density": 0.30, "fx_min_tier": 5, "kick_scale": 0.40, "sfx_db": -4.0, "glow_shift": -0.15},
    2: {"density": 0.55, "fx_min_tier": 4, "kick_scale": 0.60, "sfx_db": -2.5, "glow_shift": -0.08},
    3: {"density": 0.90, "fx_min_tier": 3, "kick_scale": 0.85, "sfx_db": 0.0,  "glow_shift": 0.0},
    4: {"density": 1.20, "fx_min_tier": 3, "kick_scale": 1.00, "sfx_db": 0.8,  "glow_shift": 0.12},
    5: {"density": 1.55, "fx_min_tier": 2, "kick_scale": 1.25, "sfx_db": 1.5,  "glow_shift": 0.25},
}


def energy_profile(level):
    lvl = max(1, min(5, int(level or 3)))
    return dict(ENERGY_PROFILES[lvl])


def plan_acts(series, feats, music_plan, acts, *, density=None):
    """Compile 2–6 unified chronicle chapters onto ONE continuous monotone chart timeline.

    Supports emotion-driven seam kinds:
      - ``aftermath`` (drawdown crash): 2-bar (2.6–4.0s) beat-snapped hold + mono-to-grade recovery + recoveryMath card.
      - ``ignite`` (peak reclaim breakout): 1.2s pre-seam approach slow-mo + silence pocket + explosive drop.
      - ``pivot`` (chapter pivot): crisp beat-snapped transition.
    """
    n = len(series)
    D = float(music_plan["duration"])
    outro = float(np.clip(0.042 * D, 2.6, 4.2)) if D >= 40 else float(np.clip(0.12 * D, 2.4, 4.2))
    segments = music_plan["segments"]
    assert len(segments) == len(acts), "chapters and music segments must align 1:1"

    # Precompute beat-snapped post-seam hold_in for each chapter idx > 0.
    # Aftermath seams hold 2 bars clamped to [2.6, 4.0] s; ignite/pivot seams hold ~2.2 s.
    hold_ins = [0.0]
    for idx in range(1, len(segments)):
        seg = segments[idx]
        prev_exit = acts[idx - 1].get("exit") or ("ignite" if acts[idx - 1].get("goal") else "pivot")
        t0_s, t1_s = float(seg["t0"]), float(seg["t1"])
        span_s = max(1.0, t1_s - t0_s)
        seg_period = float(seg.get("period") or 0.5)
        if prev_exit == "aftermath":
            two_bars = 8.0 * seg_period
            max_h = min(4.0, span_s * 0.24)
            min_h = min(2.6, max_h * 0.85)
            target_h = float(np.clip(two_bars, min_h, max_h))
        elif prev_exit == "rewind":
            # Crisp short origin lock (~0.85s) after time-rewind so Day 1 punches in and starts moving immediately.
            max_h = min(1.25, span_s * 0.10)
            target_h = min(0.85, max_h)
            min_h = min(0.55, max_h * 0.80)
        else:
            max_h = min(2.65, span_s * 0.18)
            target_h = min(2.25, max_h)
            min_h = min(1.85, max_h * 0.85)
        beat_cands = [
            float(b["at"]) for b in (seg.get("beats") or ())
            if t0_s + min_h <= float(b["at"]) <= t0_s + max_h
        ]
        downs = [
            float(b["at"]) for b in (seg.get("beats") or ())
            if b.get("down") and t0_s + min_h <= float(b["at"]) <= t0_s + max_h
        ]
        pool_b = downs or beat_cands
        if pool_b:
            chosen_t = min(pool_b, key=lambda x: abs(x - (t0_s + target_h)))
            hold_ins.append(round(chosen_t - t0_s, 4))
        else:
            hold_ins.append(round(target_h, 4))

    all_hits = []
    all_combos = []
    all_cards = []
    all_cues = []
    all_episodes = []
    compiled_chapters = []
    camera_cues = []
    goals = []
    music_seams = []
    ranking_windows = []
    flashback_windows = []

    # Locate iconic shock events (e.g. 9·11 reopening) for subtle reading pause & mono grade.
    ev_911 = next((ev for ev in (series.events or ()) if ev.get("id") == "ndx-sept11-reopening"), None)

    # Build one continuous knot stream across all chapters so the chart flows unbroken.
    knots = []
    for idx, (act, seg) in enumerate(zip(acts, segments)):
        t0 = float(seg["t0"])
        t1 = float(seg["t1"])
        hold_in = hold_ins[idx]
        t_active = t0 + hold_in
        active_span = max(1.0, t1 - t_active)
        is_last = (idx == len(acts) - 1)
        i0 = int(act["i0"])
        i1 = int(act["i1"])
        prof = energy_profile(act.get("energy", 3))

        # Cold-open flashback chapter: explosive ~10s future climax hook + ~2s live K-line time-rewind back to Day 1.
        if act.get("camera") == "flashback":
            next_chase = next(
                (a for a in acts[idx + 1:] if a.get("camera") not in ("ranking", "flashback")),
                None,
            )
            origin_i = int(next_chase["i0"]) if next_chase is not None else int(i0)
            hold_bar = float(knots[-1][1]) if knots else float(origin_i)
            if not knots or knots[-1][0] < t0 - 1e-4:
                knots.append((t0, hold_bar))
            if knots[-1][0] < t1 - 1e-4:
                knots.append((t1, hold_bar))
            sec_music = {
                "beats": seg["beats"], "period": seg["period"],
                "moodSections": seg["moodSections"], "turningPoints": seg["turningPoints"],
                "onsets": seg.get("onsets") or [],
            }
            fb_win = plan_flashback_window(
                series, feats, sec_music,
                t0=t0, t1=t1, origin_i=origin_i,
                density=(max(1.25, float(density) * prof["density"]) if density is not None else None),
                act_idx=idx, act_id=act["id"], title=act["title"],
            )
            flashback_windows.append(fb_win)
            short_title = str(act.get("shortTitle") or "序幕")[:8]
            ch_entry = {
                "index": idx,
                "id": act["id"],
                "title": act["title"],
                "shortTitle": short_title,
                "role": "flashback",
                "enter": "drop",
                "exit": act.get("exit") or ("rewind" if not is_last else "end"),
                "t0": round(t0, 6),
                "t1": round(t1, 6),
                "tArrive": round(fb_win["tFreeze"], 6),
                "freezeAt": round(fb_win["tFreeze"], 6),
                "freezeDur": round(fb_win["freezeDur"], 4),
                "rewindAt": round(fb_win["tRewind"], 6),
                "rewindDur": round(fb_win["rewindDur"], 4),
                "holdIn": 0.0,
                "holdOutro": 0.0,
                "bannerAt": round(t0, 4),
                "i0": int(fb_win["hookI0"]),
                "i1": int(fb_win["hookI1"]),
                "originI": int(origin_i),
                "fromDate": series.dates[int(fb_win["hookI0"])],
                "toDate": series.dates[int(fb_win["hookI1"])],
                "camera": "flashback",
                "energy": int(act.get("energy", 5)),
                "profile": prof,
                "grade": "danger",
                "track": seg["track"],
                "srcFrom": seg["src_from"],
                "srcTo": seg["src_to"],
                "seam": seg["seam"],
                "key": seg["key"],
                "bpm": seg["bpm"],
                "period": seg["period"],
            }
            compiled_chapters.append(ch_entry)
            if idx > 0 and seg["seam"] != "continue":
                prev_ch = compiled_chapters[idx - 1]
                music_seams.append({
                    "t": round(t0, 6),
                    "arriveT": round(prev_ch["tArrive"], 6),
                    "holdDuration": 0.0,
                    "kind": "pivot",
                    "isBreakout": False,
                    "act": idx,
                    "actTitle": act["title"],
                    "seam": seg["seam"],
                    "fromTrack": prev_ch["track"],
                    "toTrack": seg["track"],
                    "fromKey": prev_ch["key"],
                    "toKey": seg["key"],
                    "period": seg["period"],
                })
            continue

        # Ranking outro chapter: hold K-line clock flat, emit zero K-line hits/cards/cues,
        # and register a dedicated rankingWindow for Canvas2D 3-tier scrolling credits.
        if act.get("camera") == "ranking":
            hold_bar = float(knots[-1][1]) if knots else float(i1)
            if not knots or knots[-1][0] < t0 - 1e-4:
                knots.append((t0, hold_bar))
            if knots[-1][0] < t1 - 1e-4:
                knots.append((t1, hold_bar))
            short_title = str(act.get("shortTitle") or "榜单")[:8]
            ch_entry = {
                "index": idx,
                "id": act["id"],
                "title": act["title"],
                "shortTitle": short_title,
                "role": "ranking",
                "enter": act.get("enter", "intro"),
                "exit": act.get("exit", "end" if is_last else "pivot"),
                "t0": round(t0, 6),
                "t1": round(t1, 6),
                "tArrive": round(t1, 6),
                "holdIn": 0.0,
                "holdOutro": 0.0,
                "bannerAt": round(t0, 4),
                "i0": i0,
                "i1": i1,
                "fromDate": series.dates[i0],
                "toDate": series.dates[i1],
                "camera": "ranking",
                "energy": int(act.get("energy", 4)),
                "profile": prof,
                "grade": "neutral",
                "track": seg["track"],
                "srcFrom": seg["src_from"],
                "srcTo": seg["src_to"],
                "seam": seg["seam"],
                "key": seg["key"],
                "bpm": seg["bpm"],
                "period": seg["period"],
            }
            compiled_chapters.append(ch_entry)
            ranking_windows.append({
                "index": idx,
                "id": act["id"],
                "t0": round(t0, 6),
                "t1": round(t1, 6),
                "title": act["title"],
            })
            if idx > 0 and seg["seam"] != "continue":
                prev_ch = compiled_chapters[idx - 1]
                music_seams.append({
                    "t": round(t0, 6),
                    "arriveT": round(prev_ch["tArrive"], 6),
                    "holdDuration": 0.0,
                    "kind": "pivot",
                    "isBreakout": False,
                    "act": idx,
                    "actTitle": act["title"],
                    "seam": seg["seam"],
                    "fromTrack": prev_ch["track"],
                    "toTrack": seg["track"],
                    "fromKey": prev_ch["key"],
                    "toKey": seg["key"],
                    "period": seg["period"],
                    "intoRanking": True,
                })
            continue

        next_is_ranking = (not is_last and acts[idx + 1].get("camera") == "ranking")
        if next_is_ranking:
            act_outro = round(float(np.clip(2.0 * float(seg.get("period") or 0.5), 0.85, 1.30)), 4)
            hold_next = act_outro
        else:
            act_outro = min(outro, active_span * 0.24) if is_last else 0.0
            hold_next = hold_ins[idx + 1] if not is_last else max(2.2, act_outro)
        t_arrive = t1 - act_outro

        sec_music = {
            "beats": seg["beats"], "period": seg["period"],
            "moodSections": seg["moodSections"], "turningPoints": seg["turningPoints"],
            "onsets": seg.get("onsets") or [],
        }
        if density is None:
            base_d = compute_auto_density(
                series, feats, sec_music,
                i0=i0, i1=i1, span=max(1.0, t_arrive - t_active),
                camera_mode=act.get("camera", "follow"), role=act.get("role", "rise"),
            )
            eff_density = round(min(1.68, base_d * prof["density"]), 3)
        else:
            eff_density = float(density) * prof["density"]
        ph = act.get("peakHold")
        pinned_peaks = [ph] if ph else ()
        holds = []
        if ph:
            holds.append((int(ph["i"]), float(ph["hold"])))
        if ev_911 and i0 + 10 < ev_911["i"] < i1 - 10:
            holds.append((int(ev_911["i"]), 0.95))
        fw = act.get("focusWindow")
        if fw and i0 + 20 < int(fw["troughI"]) < i1 - 20:
            holds.append((int(fw["troughI"]), 0.90))

        ep_spec = act.get("episode")
        bw_spec = act.get("battleWindow")
        ch_exit = act.get("exit") or ("ignite" if act.get("goal") else ("end" if is_last else "pivot"))
        app_sec = 1.20 if (not is_last and not next_is_ranking and ch_exit == "ignite" and t_arrive - t_active > 4.5) else 0.0
        w_plan = plan_window(
            series, feats, sec_music, t0=t_active, t1=t1, i0=i0, i1=i1,
            density=eff_density, holds=holds, pinned_peaks=pinned_peaks,
            intro=(idx == 0), outro=act_outro, chapter_mode=True, focus_window=fw,
            episode=ep_spec, camera_mode=act.get("camera", "follow"),
            battle_window=bw_spec, approach_sec=app_sec,
        )

        # Stitch continuous clock knots:
        # For idx > 0, (t0, i0) is already the tail of chapter idx-1, and w_plan starts at (t_active, i0),
        # creating an exact flat post-drop climax hold across [t0, t0 + hold_in]!
        w_ts, w_is, w_ms = list(w_plan["clock"]["t"]), list(w_plan["clock"]["i"]), list(w_plan["clock"]["m"])

        # Approach slow-mo camera cue (clock slow-mo was already baked into plan_window before hit snapping).
        app_info = w_plan.get("approach")
        if app_info is not None:
            camera_cues.append({
                "kind": "approach",
                "t": app_info["t"],
                "pre": app_info["pre"],
                "hold": 0.08,
                "post": 0.35,
                "targetI": app_info["targetI"],
            })

        if idx > 0 and hold_in > 0.05 and knots:
            if knots[-1][0] < t0 - 1e-4:
                knots.append((t0, float(i0)))
        for tk, ik in zip(w_ts, w_is):
            if knots and tk <= knots[-1][0] + 1e-4:
                continue
            ik_safe = max(knots[-1][1], ik) if knots else ik
            knots.append((tk, ik_safe))
        if not is_last and knots and knots[-1][0] < t1 - 1e-4:
            knots.append((t1, float(i1)))

        for h in w_plan["hits"]:
            h["act"] = idx
            all_hits.append(h)
        all_combos.extend(w_plan["combos"])
        for card in w_plan["cards"]:
            if next_is_ranking:
                card.pop("finale", None)
                if card["t"] >= t1 - 0.55:
                    continue
                card["until"] = round(min(card["until"], t1 - 0.10), 3)
            elif not is_last:
                card.pop("finale", None)
                if card["t"] >= t_arrive - 0.35:
                    continue
                if card["t"] >= t_arrive - 1.25:
                    if int(card.get("tier", 1)) >= 3:
                        shifted_t = round(max(t_active + 1.5, t_arrive - 1.55), 3)
                        prev_end = all_cards[-1]["t"] if all_cards else -99.0
                        if shifted_t >= prev_end + 1.25 and shifted_t < t_arrive - 1.15:
                            card = dict(card)
                            card["t"] = shifted_t
                        else:
                            continue
                    else:
                        continue
                card["until"] = round(min(card["until"], t_arrive - 0.12), 3)
            else:
                # Allow finale cards near t_arrive to stay readable into the early outro instead of flickering!
                card["until"] = round(min(max(card["until"], card["t"] + 2.0), D - 1.2), 3)
            if card["until"] - card["t"] >= (0.72 if getattr(series, "card_density", "normal") == "ultra" else 1.15):
                all_cards.append(card)

        # Emit Episode cameraCue + register compiled Episode if present in this chapter.
        comp_ep = w_plan.get("episode")
        if comp_ep:
            comp_ep["chapter"] = idx
            all_episodes.append(comp_ep)
            camera_cues.append({
                "kind": "episode",
                "t": comp_ep["t0"],
                "pre": 0.90,
                "hold": round(max(1.0, comp_ep["t1"] - comp_ep["t0"]), 4),
                "post": 1.35,
                "t0": comp_ep["t0"],
                "t1": comp_ep["t1"],
                "ladderEndT": comp_ep["ladderEndT"],
                "payoffT": comp_ep["payoff"]["t"],
                "peakI": comp_ep["peakI"],
                "troughI": comp_ep["troughI"],
                "peakPrice": comp_ep["peakPrice"],
                "troughPrice": comp_ep["troughPrice"],
                "hasThread": bool(comp_ep.get("thread")),
                "label": f"{comp_ep['peakDate'][:4]}—{comp_ep['troughDate'][:4]} 叙事段落",
            })

        # Emit intra-chapter local crisis focus cameraCue + subtle danger tint (e.g. 2008 GFC inside 2002->2015).
        if fw:
            t_fw0 = _clock_time_of(w_ts, w_is, w_ms, float(fw["i0"]))
            t_fw1 = _clock_time_of(w_ts, w_is, w_ms, float(fw["i1"]))
            if t_active + 1.5 < t_fw0 < t_arrive - 3.5:
                fw_hold = round(max(3.6, min(7.5, t_fw1 - t_fw0)), 4)
                camera_cues.append({
                    "kind": "focus",
                    "t": round(t_fw0, 4),
                    "pre": 1.35,
                    "hold": fw_hold,
                    "post": 1.65,
                    "refI": int(fw["i0"]),
                    "targetI": int(fw["troughI"]),
                    "focusWidth": 92,
                    "label": fw.get("label", ""),
                })
                all_cues.append({
                    "type": "grade",
                    "grade": "danger",
                    "t": round(t_fw0, 4),
                    "until": round(min(t_arrive - 1.5, t_fw0 + fw_hold + 0.5), 4),
                })

        # Somber brief mono tint when crossing 9·11 reopening.
        if ev_911 and i0 + 10 < ev_911["i"] < i1 - 10:
            t_911 = _clock_time_of(w_ts, w_is, w_ms, float(ev_911["i"]))
            if t_active + 1.0 < t_911 < t_arrive - 0.8:
                all_cues.append({
                    "type": "grade",
                    "grade": "mono",
                    "t": round(max(t_active, t_911 - 0.15), 4),
                    "until": round(min(t_arrive - 0.15, t_911 + 1.85), 4),
                })

        short_title = str(act.get("shortTitle") or act["title"])[:8]
        ch_entry = {
            "index": idx,
            "id": act["id"],
            "title": act["title"],
            "shortTitle": short_title,
            "role": act.get("role", "rise"),
            "enter": act.get("enter", "drop"),
            "exit": ch_exit,
            "t0": round(t0, 6),
            "t1": round(t1, 6),
            "tArrive": round(t_arrive, 6),
            "holdIn": round(hold_in, 4),
            "holdOutro": round(act_outro, 4),
            "bannerAt": round(t_active, 4) if idx > 0 else round(hold_in, 4),
            "i0": i0,
            "i1": i1,
            "fromDate": series.dates[i0],
            "toDate": series.dates[i1],
            "camera": act.get("camera", "follow"),
            "energy": int(act.get("energy", 3)),
            "profile": prof,
            "grade": act.get("grade", "neutral"),
            "track": seg["track"],
            "srcFrom": seg["src_from"],
            "srcTo": seg["src_to"],
            "seam": seg["seam"],
            "key": seg["key"],
            "bpm": seg["bpm"],
            "period": seg["period"],
        }
        compiled_chapters.append(ch_entry)

        # Pullback camera cue triple-locked at t_arrive == t_seam, holding across [t_seam, t_seam + hold_next]!
        pb = act.get("pullback")
        if pb:
            camera_cues.append({
                "kind": "pullback",
                "t": round(t_arrive, 4),
                "pre": 2.5,
                "hold": round(max(1.8, hold_next), 4),
                "post": 2.0,
                "bannerUntil": round(t_arrive + hold_next - 0.08, 4) if not is_last else round(min(D, t_arrive + 2.8), 4),
                "refI": int(pb["refI"]),
                "targetI": int(pb["atI"]),
                "label": pb["label"],
                "sub": pb["sub"],
                "dir": "down",
            })
        # Surface recovery arithmetic only when no pullback banner already covers it,
        # or a non-duplicate curated trough event when no pullback banner is present.
        rm = act.get("recoveryMath")
        if not is_last and hold_next >= 2.0 and not pb:
            if rm:
                all_cards.append({
                    "t": round(t_arrive + 0.35, 3),
                    "until": round(t_arrive + hold_next - 0.12, 3),
                    "date": series.dates[int(rm["atI"])],
                    "title": rm["title"],
                    "sub": rm["sub"],
                    "dir": "down",
                    "tier": 3,
                    "era": "回本算术",
                })
            else:
                shown_dates = {c.get("date") for c in all_cards}
                trough_evs = [
                    ev for ev in (series.events or ())
                    if ev.get("tier", 1) >= 3 and abs(int(ev["i"]) - i1) <= 18 and ev["date"] not in shown_dates
                ]
                if trough_evs:
                    best_ev = max(trough_evs, key=lambda e: (float(e.get("score", 55.0)), -abs(int(e["i"]) - i1)))
                    all_cards.append({
                        "t": round(t_arrive + 0.28, 3),
                        "until": round(t_arrive + hold_next - 0.12, 3),
                        "date": best_ev["date"],
                        "title": best_ev["title"],
                        "sub": _clean_card_sub(best_ev, best_ev["title"], best_ev["summary"]),
                        "dir": "down" if ch_exit == "aftermath" else "up",
                        "tier": 3,
                        "era": _era_label_at(series.eras, int(best_ev["i"])),
                    })

        # Persistent ceiling-locked goal line crossing EXACTLY at t_seam == t1 and celebrating on the new BGM drop!
        gl = act.get("goal")
        if gl:
            goal_until = round(t_arrive + hold_next - 0.08, 4) if not is_last else round(min(D, t_arrive + 3.0), 4)
            prev_pb = acts[idx - 1].get("pullback") if idx > 0 else None
            shares_peak = bool(prev_pb and abs(int(gl["refI"]) - int(prev_pb["refI"])) <= 5)
            goal_start = round(t0 + 0.45, 4) if shares_peak else round(t_active + 1.4, 4)
            goal_item = {
                "t": goal_start,
                "until": goal_until,
                "level": float(gl["level"]),
                "label": gl["label"],
                "refI": int(gl["refI"]),
                "siegeHud": bool(gl.get("siegeHud", True)),
            }
            if gl.get("crossI") is not None:
                goal_item["cross"] = {
                    "t": round(t_arrive, 4),
                    "i": int(gl["crossI"]),
                    "label": gl.get("crossLabel", ""),
                }
                camera_cues.append({
                    "kind": "pullback",
                    "t": round(t_arrive, 4),
                    "pre": 2.2,
                    "hold": round(max(2.0, hold_next), 4),
                    "post": 1.3,
                    "refI": int(gl["refI"]),
                    "targetI": int(gl["crossI"]),
                    "label": "",
                    "sub": "",
                    "dir": "up",
                })
            goals.append(goal_item)

        # Music seam metadata triple-locked to prev_ch["tArrive"] == t0!
        if idx > 0 and seg["seam"] != "continue":
            prev_ch = compiled_chapters[idx - 1]
            prev_exit = prev_ch.get("exit") or ("ignite" if acts[idx - 1].get("goal") else "pivot")
            seam_kind = prev_exit if prev_exit in ("aftermath", "ignite", "pivot", "rewind") else "pivot"
            prev_period = float(prev_ch.get("period") or seg["period"] or 0.5)
            seam_entry = {
                "t": round(t0, 6),
                "arriveT": round(prev_ch["tArrive"], 6),
                "holdDuration": round(hold_in, 4),
                "kind": seam_kind,
                "isBreakout": bool(seam_kind == "ignite" or acts[idx - 1].get("goal")),
                "act": idx,
                "actTitle": act["title"],
                "seam": seg["seam"],
                "fromTrack": prev_ch["track"],
                "toTrack": seg["track"],
                "fromKey": prev_ch["key"],
                "toKey": seg["key"],
                "period": seg["period"],
            }
            if act.get("camera") == "ranking":
                seam_entry["intoRanking"] = True
            if seam_kind == "ignite":
                seam_entry["igniteGap"] = round(float(np.clip(2.0 * prev_period, 0.50, 1.15)), 4)
            elif seam_kind == "rewind":
                seam_entry["rewindDur"] = round(float(prev_ch.get("rewindDur") or 1.10), 4)
                seam_entry["rewindAt"] = round(float(prev_ch.get("rewindAt") or (t0 - seam_entry["rewindDur"])), 6)
                seam_entry["freezeDur"] = round(float(prev_ch.get("freezeDur") or 1.30), 4)
                seam_entry["freezeAt"] = round(float(prev_ch.get("freezeAt") or (seam_entry["rewindAt"] - seam_entry["freezeDur"])), 6)
            music_seams.append(seam_entry)

    # Epic continuous overview pullback for the finale (anchored at the last non-ranking/non-flashback chapter).
    chase_chapters = [c for c in compiled_chapters if c.get("camera") not in ("ranking", "flashback")]
    if chase_chapters:
        last_chase = chase_chapters[-1]
        t_end_film = last_chase["tArrive"]
        final_outro = max(1.0, last_chase["t1"] - t_end_film)
        camera_cues.append({
            "kind": "overview",
            "t": round(t_end_film, 4),
            "pre": 2.8,
            "hold": round(final_outro + 0.6, 4),
            "post": 0.4,
            "refI": 0,
            "targetI": n - 1,
        })
    else:
        t_end_film = D
    camera_cues.sort(key=lambda c: c["t"])

    # Build final single continuous monotone Hermite clock.
    ts = [k[0] for k in knots]
    vs = [k[1] for k in knots]
    slopes = monotone_slopes(ts, vs)

    # Deduplicate overlapping cards across chapter boundaries and enforce readability floor.
    ultra_acts = getattr(series, "card_density", "normal") == "ultra"
    min_act_sep = 0.85 if ultra_acts else 1.30
    min_act_dur = 0.72 if ultra_acts else 1.15
    all_cards.sort(key=lambda c: c["t"])
    clean_cards = []
    seen_card_keys = set()
    for card in all_cards:
        ckey = (card.get("date"), card.get("title"))
        if ckey[0] and ckey[1] and ckey in seen_card_keys:
            continue
        if clean_cards and card["t"] < clean_cards[-1]["t"] + min_act_sep:
            continue
        if clean_cards:
            clipped_until = round(min(clean_cards[-1]["until"], card["t"] - 0.12), 3)
            if clipped_until - clean_cards[-1]["t"] < min_act_dur:
                continue
            clean_cards[-1]["until"] = clipped_until
        if card["until"] - card["t"] >= min_act_dur:
            clean_cards.append(card)
            if ckey[0] and ckey[1]:
                seen_card_keys.add(ckey)

    # Iconic circuit-breaker / extreme shock alert cues (at most 2 per film, >= 28s apart, clear of seams).
    seam_times_all = [float(ms["t"]) for ms in music_seams]
    alert_pool = []
    for card in clean_cards:
        ct = float(card["t"])
        title_c = str(card.get("title") or "")
        is_shock = (("熔断" in title_c and "提出" not in title_c) or "黑色星期一" in title_c)
        if not is_shock:
            continue
        if ct < 2.2 or ct > t_end_film - 2.2:
            continue
        if any(abs(ct - st) < 1.05 for st in seam_times_all):
            continue
        # Find enclosing chapter tArrive so alert ends cleanly before the next seam.
        ch_arr = t_end_film
        for ch in compiled_chapters:
            if ch["t0"] <= ct <= ch["t1"]:
                ch_arr = ch["tArrive"]
                break
        if ch_arr - ct < 1.25:
            continue
        sub_c = str(card.get("sub") or ((card.get("items") or [{}])[0].get("sub") if card.get("items") else "") or "")
        bar_i_a = series.index_of(card["date"]) if card.get("date") else None
        if not sub_c and card.get("date"):
            for raw_ev in (getattr(series, "events", None) or ()):
                if raw_ev.get("date") == card["date"] and (raw_ev.get("note") or raw_ev.get("sub")):
                    sub_c = str(raw_ev.get("note") or raw_ev.get("sub"))
                    break
        if not sub_c and bar_i_a is not None and bar_i_a > 0 and series.close[bar_i_a - 1] > 0:
            day_pct = (series.close[bar_i_a] / series.close[bar_i_a - 1] - 1.0) * 100.0
            sub_c = f"{card['date'].replace('-', '.')} · 全市场触发熔断停牌，当日收盘 {day_pct:+.2f}%"
        alert_pool.append({
            "t": round(max(0.5, ct - 0.08), 3),
            "until": round(min(ch_arr - 0.16, ct + 2.05), 3),
            "date": card.get("date", ""),
            "title": title_c,
            "sub": sub_c,
            "priority": 100 if "熔断" in title_c else 90,
            "i": bar_i_a,
        })
    if len(alert_pool) < 2:
        for h in all_hits:
            if h.get("kind") != "crash" or h.get("dir") != "down":
                continue
            ht = float(h["t"])
            if ht < 2.2 or ht > t_end_film - 2.2 or any(abs(ht - st) < 2.0 for st in seam_times_all):
                continue
            hi_bar = int(h["i"])
            if hi_bar <= 0 or series.close[hi_bar - 1] <= 0:
                continue
            pct_day = (series.close[hi_bar] / series.close[hi_bar - 1] - 1.0) * 100.0
            if pct_day > -11.5:
                continue
            ch_arr = t_end_film
            for ch in compiled_chapters:
                if ch["t0"] <= ht <= ch["t1"]:
                    ch_arr = ch["tArrive"]
                    break
            if ch_arr - ht < 1.45:
                continue
            alert_pool.append({
                "t": round(max(0.5, ht - 0.08), 3),
                "until": round(min(ch_arr - 0.28, ht + 2.0), 3),
                "date": series.dates[hi_bar],
                "title": f"单日暴跌 {pct_day:.1f}%",
                "sub": f"收盘骤降至 {series.close[hi_bar]:,.2f}，市场遭遇极端冲击。",
                "priority": 75,
                "i": hi_bar,
            })
    alert_pool.sort(key=lambda a: (-a["priority"], a["t"]))
    chosen_alerts = []
    for cand_a in alert_pool:
        if len(chosen_alerts) >= 2:
            break
        if any(abs(cand_a["t"] - ex["t"]) < 28.0 for ex in chosen_alerts):
            continue
        chosen_alerts.append(cand_a)
        all_cues.append({
            "type": "alert",
            "level": 2,
            "t": cand_a["t"],
            "until": cand_a["until"],
            "date": cand_a["date"],
            "title": cand_a["title"],
            "sub": cand_a["sub"],
        })
        if cand_a.get("i") is not None and not any(abs(cand_a["t"] - cc["t"]) < 3.5 for cc in camera_cues):
            camera_cues.append({
                "kind": "close",
                "t": round(cand_a["t"] + 0.08, 4),
                "pre": 0.55,
                "hold": 1.45,
                "post": 0.85,
                "targetI": int(cand_a["i"]),
            })
    camera_cues.sort(key=lambda c: c["t"])

    all_hits.sort(key=lambda h: h["t"])
    all_combos.sort(key=lambda c: c["from"])
    for a, b in zip(all_combos, all_combos[1:]):
        a["to"] = min(a["to"], b["from"] - 0.05)

    # 1:1 unified eras & chapter transitions derived directly from compiled_chapters (zero mismatch!).
    unified_eras = [
        {
            "i0": c["i0"],
            "i1": c["i1"],
            "from": c["fromDate"],
            "to": c["toDate"],
            "label": c["shortTitle"],
            "fullTitle": c["title"],
            "t": c["t0"],
            "bannerAt": c["bannerAt"],
        }
        for c in compiled_chapters
    ]
    unified_era_transitions = [
        {
            "t": c["t0"],
            "bannerAt": c["bannerAt"],
            "index": c["index"],
            "label": c["shortTitle"],
            "fullTitle": c["title"],
            "from": c["fromDate"],
            "to": c["toDate"],
        }
        for c in compiled_chapters[1:]
        if c.get("camera") != "ranking"
    ]

    first_chase_i0 = int(chase_chapters[0]["i0"]) if chase_chapters else int(acts[0]["i0"])
    avg = (n - 1 - first_chase_i0) / max(t_end_film, 1.0)
    cascade_count = sum(1 for h in all_hits if h.get("kind") == "cascade_finisher")
    return {
        "duration": D,
        "tEnd": round(t_end_film, 6),
        "i0": first_chase_i0,
        "clock": {"t": [round(t, 6) for t in ts], "i": [round(v, 4) for v in vs], "m": [round(m, 6) for m in slopes]},
        "hits": all_hits,
        "combos": all_combos,
        "cards": clean_cards,
        "cues": all_cues,
        "moodSections": music_plan.get("moodSections") or [],
        "turningPoints": music_plan.get("turningPoints") or [],
        "eras": unified_eras,
        "eraTransitions": unified_era_transitions,
        "chapters": compiled_chapters,
        "acts": compiled_chapters,
        "episodes": all_episodes,
        "cameraCues": camera_cues,
        "goals": goals,
        "musicSeams": music_seams,
        "rankingWindows": ranking_windows,
        "flashbackWindows": flashback_windows,
        "stats": {
            "candidates": len(feats["candidates"]),
            "selected": len(all_hits),
            "onBeat": len(all_hits),
            "budget": len(all_hits),
            "avgBarsPerSecond": round(avg, 3),
            "cascades": cascade_count,
            "macroAligned": len(music_seams),
            "chapters": len(compiled_chapters),
            "acts": len(compiled_chapters),
            "episodes": len(all_episodes),
        },
    }

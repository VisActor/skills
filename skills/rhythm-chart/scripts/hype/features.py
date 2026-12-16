"""Find the moments in a price series that deserve a hit.

Every candidate is a real, recomputable fact about the observations: a new
all-time high, a drawdown crossing 50 %, a round number broken for the first
time, a record streak, an outsized single bar, a reclaimed peak or a sourced
external event. The planner later decides which ones fit the music.
"""

import math
from datetime import date

import numpy as np

DRAWDOWN_TIERS = [
    (0.10, "回撤 10%", 1), (0.15, "回撤 15%", 1), (0.20, "跌入熊市", 2), (0.30, "回撤 30%", 2),
    (0.40, "回撤 40%", 3), (0.50, "腰斩", 4), (0.60, "回撤 60%", 3), (0.75, "再腰斩", 4),
    (0.875, "三度腰斩", 5), (0.9375, "四度腰斩", 5),
]
LONG_DRAWDOWN_EXTRAS = [
    (0.08, "回撤 8%", 1), (0.12, "回撤 12%", 1), (0.25, "回撤 25%", 2),
    (0.35, "回撤 35%", 2), (0.45, "回撤 45%", 3), (0.68, "回撤 68%", 3),
]
RALLY_TIERS = [
    (0.20, "反弹 20%", 1), (0.30, "涨超 30%", 1), (0.50, "涨超 50%", 2), (1.0, "翻倍", 3), (2.0, "3 倍", 3),
    (4.0, "5 倍", 4), (9.0, "10 倍", 4), (19.0, "20 倍", 5), (49.0, "50 倍", 5), (99.0, "100 倍", 5),
]
LONG_RALLY_EXTRAS = [
    (0.15, "反弹 15%", 1), (0.40, "涨超 40%", 1), (0.75, "涨超 75%", 2), (1.5, "2.5 倍", 3), (3.0, "4 倍", 3),
]
LIFETIME_TIERS = [(9.0, "10 倍", 4), (19.0, "20 倍", 4), (49.0, "50 倍", 5), (99.0, "100 倍", 5),
                  (199.0, "200 倍", 5), (499.0, "500 倍", 5), (999.0, "1000 倍", 5)]
PERIOD_WORD = {"day": "单日", "week": "单周", "month": "单月", "quarter": "单季", "year": "单年"}
STREAK_WORD = {"day": "日", "week": "周", "month": "月", "quarter": "季", "year": "年"}
NON_INVEST_UNITS = frozenset({"°C", "℃", "万人", "亿人", "人", "岁", "ppm", "%", "‰", "对", "万对"})
ADDITIVE_UNITS = frozenset({"°C", "℃"})


def _years_months(a, b):
    d0, d1 = date.fromisoformat(a[:10]), date.fromisoformat(b[:10])
    months = (d1.year - d0.year) * 12 + d1.month - d0.month - (d1.day < d0.day)
    years, months = divmod(max(0, months), 12)
    if years and months:
        return f"{years} 年 {months} 个月"
    if years:
        return f"{years} 年"
    days = (d1 - d0).days
    return f"{months} 个月" if months else f"{days} 天"


def fmt_level(value, unit=""):
    if unit == "亿美元" and value >= 10000 and abs(value % 10000) < 1e-6:
        return f"{int(round(value / 10000))} 万亿美元"
    if unit == "美元/股" and value >= 10000 and abs(value % 10000) < 1e-6:
        return f"{int(round(value / 10000))} 万美元/股"
    if value >= 1000 and abs(value - round(value)) < 1e-9:
        body = f"{int(round(value)):,}"
    elif value >= 100 and abs(value - round(value)) < 1e-9:
        body = f"{int(round(value))}"
    else:
        body = f"{value:.4g}"
    return f"{body} {unit}".strip() if unit else body


def nice_levels(lo, hi):
    """Round numbers spaced ~10–25 % apart inside [lo, hi]."""
    levels = []
    k = math.floor(math.log10(max(lo, 1e-9))) - 1
    while 10 ** k <= hi * 1.0001:
        for mantissa in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 7, 8):
            value = mantissa * 10 ** k
            if lo < value <= hi:
                levels.append((value, mantissa))
        k += 1
    return levels


def zigzag(close, threshold, *, abs_step=None):
    """Alternating swing pivots (index, 'low'|'high') with a relative or absolute threshold."""
    pivots = []
    direction = 0
    extreme_i = 0
    for i in range(1, len(close)):
        step = abs_step if abs_step is not None else abs(close[extreme_i]) * threshold
        if direction >= 0:
            if close[i] > close[extreme_i]:
                extreme_i = i
                if direction == 0:
                    direction = 1
            elif close[i] < close[extreme_i] - step:
                pivots.append((extreme_i, "high"))
                direction, extreme_i = -1, i
        if direction < 0:
            if close[i] < close[extreme_i]:
                extreme_i = i
            elif close[i] > close[extreme_i] + step:
                pivots.append((extreme_i, "low"))
                direction, extreme_i = 1, i
    if not pivots or pivots[0][0] != 0:
        first = "low" if not pivots or pivots[0][1] == "high" else "high"
        pivots.insert(0, (0, first))
    return pivots


SHORT_DRAWDOWN_EXTRAS = [
    (0.05, "回调 5%", 1), (0.08, "回撤 8%", 1), (0.12, "回撤 12%", 2),
]
SHORT_RALLY_EXTRAS = [
    (0.08, "反弹 8%", 1), (0.12, "涨超 12%", 1), (0.15, "反弹 15%", 2),
]


def _find_cascades(c, returns, dates, threshold, gran, duration, add, *, non_invest=False):
    """Find rapid 5-bar directional bursts (4/4 metrical golden length).

    A 5-hit cluster starts cleanly ON a main beat and resolves squarely onto
    the next bar's downbeat in both half-beat double-time (3 -> 3& -> 4 -> 4& -> DOWN)
    and quarter-note lock (DOWN -> 2 -> 3 -> 4 -> DOWN).
    """
    n = len(c)
    if n < 25 or not np.any(c > 0):
        return
    unit = STREAK_WORD.get(gran, "期")
    med_abs = float(np.median(np.abs(returns[1:]))) if n > 2 else 0.01
    if n < 2500:
        # Scale cascade target & return floors smoothly to shorter / calmer datasets so
        # genuine 5-bar surges & plunges fire as crisp 5-hit combos instead of starving.
        target_count = max(3, min(10, int(round(duration / 11.5))))
        target_count = min(target_count, max(2, n // 28))
        min_sep = max(12, n // max(4, target_count * 3))
        r5_abs = np.abs(c[5:] / np.maximum(c[:-5], 1e-12) - 1.0) if n > 10 else np.array([0.04])
        p90_5 = float(np.quantile(r5_abs, 0.90)) if len(r5_abs) >= 20 else 0.03
        scale_w = min(1.0, max(0.0, (n - 350) / 2150.0))
        abs_down_cap = 0.032 + (0.085 - 0.032) * scale_w
        abs_up_cap = 0.035 + (0.10 - 0.035) * scale_w
        down_floor = max(0.022, min(abs_down_cap, max(p90_5 * 0.98, 0.32 * threshold)))
        up_floor = max(0.025, min(abs_up_cap, max(p90_5 * 1.05, 0.36 * threshold)))
    else:
        target_count = max(3, min(14, int(round(duration / 20.0))))
        min_sep = max(15, n // max(4, target_count * 3))
        down_floor = max(0.085, 0.45 * threshold)
        up_floor = max(0.10, 0.58 * threshold)

    windows = []
    # Lock to K=5 bars so every cascade is an odd-length cadence starting on a
    # main beat and resolving onto a bar downbeat with zero offbeat jump-start.
    for k in (5,):
        if n <= k + 5:
            continue
        for end in range(k, n):
            start = end - k + 1
            base_c = c[start - 1]
            if base_c <= 0 or np.any(c[start:end + 1] <= 0):
                continue
            ret = float(c[end] / base_c - 1.0)
            down = ret < 0
            if down and -ret < down_floor:
                continue
            if not down and ret < up_floor:
                continue
            seg = returns[start:end + 1]
            sign = -1.0 if down else 1.0
            aligned = int(np.sum(seg * sign > 0))
            if aligned < k - 1:
                continue
            if seg[0] * sign <= 0 or seg[-1] * sign <= 0:
                continue
            peak_day = float(np.max(np.abs(seg)))
            score = abs(ret) * (0.75 + 0.25 * (aligned / k)) + 1.5 * peak_day
            windows.append((score, start, end, ret, down))

    windows.sort(reverse=True)
    chosen = []
    for score, start, end, ret, down in windows:
        if any(abs(end - ce) < min_sep or not (end < cs - 3 or start > ce + 3) for _, cs, ce, _, _ in chosen):
            continue
        chosen.append((score, start, end, ret, down))
        if len(chosen) >= target_count:
            break

    peak_bar_thr = max(2.2, 4.0 * med_abs * 100.0) if n < 2500 else 5.0
    tier5_thr = max(0.12, 3.2 * down_floor) if n < 2500 else 0.24
    for _, start, end, ret, down in chosen:
        k = end - start + 1
        base = start - 1
        group = f"cas{start}"
        direction = "down" if down else "up"
        word = PERIOD_WORD.get(gran, "单期")
        day_rets = [(c[idx] / c[idx - 1] - 1.0) for idx in range(start, end + 1)]
        all_aligned = all((r < 0 if down else r > 0) for r in day_rets)
        peak_idx = int(np.argmin(day_rets) if down else np.argmax(day_rets))
        peak_day_pct = day_rets[peak_idx] * 100.0
        base_score = 45.0 + 180.0 * abs(ret)
        for pos, idx in enumerate(range(start, end + 1), start=1):
            is_last = pos == k
            d_pct = day_rets[pos - 1] * 100.0
            if not is_last:
                is_peak_bar = (pos - 1 == peak_idx and abs(d_pct) >= peak_bar_thr)
                same_dir = (d_pct < 0) if down else (d_pct > 0)
                if same_dir:
                    step_label = f"{word} {d_pct:+.1f}%"
                else:
                    cum_so_far = (c[idx] / c[base] - 1.0) * 100.0
                    step_label = f"累计 {cum_so_far:+.1f}%"
                add(
                    i=idx, kind="cascade", dir=direction,
                    tier=3 if is_peak_bar else 2,
                    label=step_label,
                    sub=f"{k}连击 · 第{pos}击",
                    metric="dd" if down else "gain", base=base, group=group,
                    cascade=True, cascadePos=pos, cascadeTotal=k,
                    score=base_score - 1.0 * (k - pos),
                )
            else:
                fin_tier = 5 if abs(ret) >= tier5_thr else 4
                if down:
                    if abs(ret) >= 0.08 and not non_invest:
                        remain = max(1, int(round(10000.0 * (1.0 + ret))))
                        sub = f"{word}极值 {peak_day_pct:+.2f}% · 1万→{remain:,}"
                        fin_word = "暴跌"
                    elif abs(ret) >= 0.08:
                        sub = f"{word}极值 {peak_day_pct:+.2f}% · 累计 {ret * 100:.1f}%"
                        fin_word = "骤降"
                    else:
                        sub = f"{word}极值 {peak_day_pct:+.2f}% · 累计 {ret * 100:.1f}%"
                        fin_word = "急降" if non_invest else "急跌"
                else:
                    tail = f"{k}{unit}连涨" if all_aligned else f"{k}{unit}大涨"
                    sub = f"{word}极值 {peak_day_pct:+.2f}% · {tail}"
                    fin_word = "狂飙" if abs(ret) >= 0.08 else "拉升"
                add(
                    i=idx, kind="cascade_finisher", dir=direction,
                    tier=fin_tier,
                    label=f"{k}{unit}{fin_word}",
                    sub=sub,
                    metric="dd" if down else "gain", base=base, group=group,
                    cascade=True, cascadePos=pos, cascadeTotal=k,
                    score=base_score + 35.0,
                )


def _find_pulses(c, returns, dates, gran, duration, add):
    """Emit light 3-hit directional micro-combos across the whole series."""
    n = len(c)
    if n < 25 or not np.any(c > 0):
        return
    unit = STREAK_WORD.get(gran, "期")
    word = PERIOD_WORD.get(gran, "单期")
    small_data = n < 2500
    slots = max(8 if small_data else 6, min(32, int(round(duration / (6.2 if small_data else 8.5)))))
    slots = min(slots, max(3, (n - 4) // 7))
    med_abs = float(np.median(np.abs(returns[1:]))) if n > 2 else 0.01
    floor = max(0.012, 2.4 * med_abs) if small_data else max(0.025, 3.0 * med_abs)
    bucket_len = max(6 if small_data else 8, (n - 4) // max(1, slots))

    for b in range(slots):
        lo = max(3, b * bucket_len)
        hi = min(n - 1, (b + 1) * bucket_len)
        if hi - lo < 4:
            continue
        best = None
        fallback = None
        for end in range(lo + 2, hi):
            start = end - 2
            if start < 1 or c[start - 1] <= 0 or np.any(c[start:end + 1] <= 0):
                continue
            seg = returns[start:end + 1]
            ret = float(c[end] / c[start - 1] - 1.0)
            if np.all(seg > 0) or np.all(seg < 0):
                if abs(ret) >= floor and (best is None or abs(ret) > best[0]):
                    best = (abs(ret), start, end, ret, True)
            elif small_data and abs(ret) >= floor * 1.15:
                sign = -1.0 if ret < 0 else 1.0
                if seg[0] * sign > 0 and seg[-1] * sign > 0 and int(np.sum(seg * sign > 0)) >= 2:
                    if fallback is None or abs(ret) > fallback[0]:
                        fallback = (abs(ret), start, end, ret, False)
        pick = best or fallback
        if pick is None:
            continue
        _, start, end, ret, strict_all = pick
        down = ret < 0
        direction = "down" if down else "up"
        group = f"pls{start}"
        ref_date = dates[start - 1][:10].replace("-", ".")
        for pos, idx in enumerate(range(start, end + 1), start=1):
            d_pct = (c[idx] / c[idx - 1] - 1.0) * 100.0
            is_last = pos == 3
            same_dir = (d_pct < 0) if down else (d_pct > 0)
            if is_last:
                lbl = (f"3{unit}连{'跌' if down else '涨'}" if strict_all
                       else f"3{unit}{'急跌' if down else '冲高'}")
            elif same_dir:
                lbl = f"{word} {d_pct:+.1f}%"
            else:
                cum_so_far = (c[idx] / c[start - 1] - 1.0) * 100.0
                lbl = f"波段 {cum_so_far:+.1f}%"
            add(
                i=idx, kind="pulse", dir=direction,
                tier=2 if is_last else 1,
                label=lbl,
                sub=f"较 {ref_date}" if is_last else f"连{'跌' if down else '涨'} {pos}/3",
                metric="dd" if down else "gain", base=start - 1, group=group,
                pulse=True,
                score=1.0 + (22.0 if small_data else 18.0) * abs(ret) + (3.0 if is_last else 0.0),
            )


def analyse(series, *, duration=60.0):
    c = np.asarray(series.close, dtype=float)
    n = len(c)
    dates = series.dates
    gran = series.granularity
    scale = max(1.0, float(duration) / 60.0)
    if np.all(c > 0):
        returns = np.diff(np.log(c), prepend=np.log(c[0]))
    else:
        scale_v = float(np.median(np.abs(c[c != 0]))) if np.any(c) else 1.0
        returns = np.diff(c, prepend=c[0]) / scale_v
    candidates = []

    def add(**item):
        item.setdefault("dir", "up")
        item.setdefault("sub", "")
        item.setdefault("metric", None)
        item.setdefault("base", None)
        item.setdefault("group", None)
        tier = item["tier"]
        item["score"] = item.get("score", 0) + 10 * tier ** 1.6
        candidates.append(item)

    # Swing size decides which percentages are "news" for this series.
    small_data = n < 2500
    window = max(5, min(60, n // 40))
    chunks = returns[1:][: (n - 1) // window * window].reshape(-1, window).sum(axis=1) if n > 2 * window else returns
    vol = float(np.std(chunks)) if len(chunks) > 2 else 0.1
    threshold = float(np.clip(2.2 * vol, 0.055 if small_data else 0.08, 0.30))
    pos_c = c[c > 0]
    price_span = (float(pos_c.max() / pos_c.min()) - 1.0) if len(pos_c) >= 2 else 1.0
    compact_range = small_data and price_span < 1.25
    dd_floor = max(
        0.05 if compact_range else (0.08 if scale >= 1.5 else 0.10),
        (0.55 if compact_range else (0.58 if scale >= 1.5 else 0.7)) * threshold,
    )
    rally_floor = max(
        0.08 if compact_range else (0.15 if scale >= 1.5 else 0.20),
        (0.95 if compact_range else (1.15 if scale >= 1.5 else 1.4)) * threshold,
    )
    dd_extra = (SHORT_DRAWDOWN_EXTRAS if compact_range else []) + (LONG_DRAWDOWN_EXTRAS if scale >= 1.5 else [])
    rally_extra = (SHORT_RALLY_EXTRAS if compact_range else []) + (LONG_RALLY_EXTRAS if scale >= 1.5 else [])
    dd_seen = set()
    dd_tiers = []
    for item_t in sorted(DRAWDOWN_TIERS + dd_extra, key=lambda x: x[0]):
        if item_t[0] not in dd_seen:
            dd_seen.add(item_t[0])
            dd_tiers.append(item_t)
    rally_seen = set()
    rally_tiers = []
    for item_t in sorted(RALLY_TIERS + rally_extra, key=lambda x: x[0]):
        if item_t[0] not in rally_seen:
            rally_seen.add(item_t[0])
            rally_tiers.append(item_t)

    # ---- running high, drawdown episodes, reclaimed peaks -----------------
    non_invest = series.unit in NON_INVEST_UNITS
    is_additive = (series.unit in ADDITIVE_UNITS) or (not np.all(c > 0))
    span_c = max(1e-6, float(c.max() - c.min()))
    ath = np.maximum.accumulate(c)
    ath_idx = [0] + [i for i in range(1, n) if c[i] > ath[i - 1]]
    peak = 0
    episode = None
    episodes = []
    for i in range(1, n):
        if c[i] >= ath[i - 1]:
            if episode is not None:
                episode["end"] = i
                episodes.append(episode)
                episode = None
            peak = i
            continue
        if is_additive:
            dd = (c[peak] - c[i]) / span_c
            if episode is None:
                episode = {"peak": peak, "trough": i, "depth": dd, "end": None, "crossed": set()}
            if dd > episode["depth"]:
                episode["depth"], episode["trough"] = dd, i
            continue
        if c[peak] <= 0:
            continue
        dd = 1 - c[i] / c[peak]
        if episode is None:
            episode = {"peak": peak, "trough": i, "depth": dd, "end": None, "crossed": set()}
        if dd > episode["depth"]:
            episode["depth"], episode["trough"] = dd, i
        for level, label, tier in dd_tiers:
            if level >= dd_floor and dd >= level and level not in episode["crossed"]:
                episode["crossed"].add(level)
                shown_dd = f"回落 {int(round(level * 100))}%" if (non_invest and label == "跌入熊市") else label
                add(i=i, kind="drawdown", dir="down", tier=tier, label=shown_dd,
                    sub=f"较 {dates[peak][:10].replace('-', '.')} 高点", metric="dd", base=peak,
                    group=f"dd{peak}", score=30 * level)
    if episode is not None:
        episodes.append(episode)

    max_ep_dd = max((float(ep["depth"]) for ep in episodes), default=0.0)
    if small_data and 0.0 < max_ep_dd < 0.30:
        recover_floor = max(0.08, min(0.20, max_ep_dd * 0.62))
        bottom_floor = max(0.06, min(0.15, max_ep_dd * 0.52))
        rebound_floor = max(0.04, bottom_floor * 0.55)
        ath_floor = max(0.045, min(0.08, max_ep_dd * 0.35))
    else:
        recover_floor = 0.20
        bottom_floor = 0.15
        rebound_floor = 0.15
        ath_floor = 0.08

    for ep in episodes:
        depth = ep["depth"]
        end_i = ep["end"]
        if end_i is not None:
            if depth >= recover_floor:
                waited = _years_months(dates[ep["peak"]], dates[end_i])
                add(i=end_i, kind="recover", dir="up", tier=4 if depth >= 0.4 else 3,
                    label="刷新峰值" if is_additive else "收复前高", sub=f"时隔 {waited}" if non_invest else f"等了 {waited}",
                    metric="dd", base=ep["peak"], group=f"dd{ep['peak']}", score=20 * depth)
            elif depth >= ath_floor and end_i - ep["peak"] > (10 if small_data else 15):
                add(i=end_i, kind="ath", dir="up", tier=2, label="历史新高",
                    sub=f"超越 {dates[ep['peak']][:10].replace('-', '.')}", score=4 * depth)

    bottom_bars = set()
    for ep in episodes:
        depth, trough = ep["depth"], ep["trough"]
        if is_additive:
            rebound = (c[trough:].max() - c[trough]) / span_c
        else:
            rebound = c[trough:].max() / c[trough] - 1 if c[trough] > 0 else (1.0 if c[trough:].max() > 0 else 0)
        if depth >= bottom_floor and (ep["end"] is not None or rebound >= rebound_floor):
            if depth >= 0.6:
                tier = 5
            elif depth >= 0.35 or (small_data and max_ep_dd < 0.30 and depth >= max_ep_dd * 0.85):
                tier = 4
            else:
                tier = 3
            if is_additive or c[trough] <= 0:
                sub = f"极值 {c[trough]:+.{series.decimals}f} {series.unit}".strip() if is_additive else f"极值 {c[trough]:.{series.decimals}f} {series.unit}".strip()
            elif non_invest:
                sub = f"累计回落 {depth * 100:.1f}% · 较 {dates[ep['peak']][:10].replace('-', '.')}"
            elif depth >= 0.35:
                remain = max(1, int(round(10000.0 * (1.0 - depth))))
                need = int(round((1.0 / max(1.0 - depth, 1e-6) - 1.0) * 100.0))
                sub = f"1万→{remain:,} · 回本需 +{need:,}%"
            else:
                sub = f"最大回撤 · 较 {dates[ep['peak']][:10].replace('-', '.')}"
            if is_additive:
                bottom_label = "低温极值" if c[trough] < 0 else "阶段低谷"
            elif non_invest:
                bottom_label = "历史低谷" if depth >= 0.50 else "阶段低谷"
            else:
                bottom_label = "历史负值" if c[trough] < 0 else "深度见底" if depth >= 0.50 else "阶段见底" if depth >= 0.25 else "回调见底"
            add(i=trough, kind="bottom", dir="down", tier=tier, label=bottom_label, metric="dd", base=ep["peak"],
                sub=sub, group=f"dd{ep['peak']}", score=25 * min(depth, 1.2))
            bottom_bars.add(trough)

    # ---- rallies from swing lows ------------------------------------------
    pivots = zigzag(c, threshold, abs_step=(0.12 * span_c if is_additive else None))
    lows = [i for i, kind in pivots if kind == "low"]
    if not is_additive:
        for k, low in enumerate(lows):
            if c[low] <= 0:
                continue
            from_drawdown = ath[low] > 0 and c[low] < ath[low] * 0.90
            stop = lows[k + 1] if k + 1 < len(lows) else n
            crossed = set()
            for i in range(low + 1, stop):
                gain = c[i] / c[low] - 1
                for level, label, tier in rally_tiers:
                    if level >= rally_floor and gain >= level and level not in crossed:
                        crossed.add(level)
                        shown_label = label if from_drawdown else label.replace("反弹", "涨超")
                        add(i=i, kind="gain", dir="up", tier=tier, label=shown_label,
                            sub=f"较 {dates[low][:10].replace('-', '.')} 低点", metric="gain", base=low,
                            group=f"rally{low}", score=6 * math.log1p(level))
        if small_data and len(pivots) >= 3:
            # Surface genuine local swing highs & lows on compact datasets so close-up wave
            # inflections carry rhythmic hits and form natural wave combos.
            for (p_prev, _), (p_cur, p_kind) in zip(pivots, pivots[1:]):
                if p_cur <= 2 or p_cur >= n - 1 or p_cur in bottom_bars or c[p_prev] <= 0:
                    continue
                move = float(c[p_cur] / c[p_prev] - 1.0)
                if abs(move) < max(0.042, 0.72 * threshold):
                    continue
                is_hi = p_kind == "high"
                add(
                    i=p_cur,
                    kind="ath" if (is_hi and c[p_cur] >= ath[p_cur] * 0.999) else ("gain" if is_hi else "drawdown"),
                    dir="up" if is_hi else "down",
                    tier=2,
                    label=f"波段高点 {move * 100:+.1f}%" if is_hi else f"波段回调 {move * 100:.1f}%",
                    sub=f"较 {dates[p_prev][:10].replace('-', '.')}",
                    metric="gain" if is_hi else "dd",
                    base=p_prev,
                    group=f"rally{p_prev}" if is_hi else f"dd{p_prev}",
                    score=8.0 + 35.0 * abs(move),
                )
        if c[0] > 0:
            crossed = set()
            for i in range(1, n):
                gain = c[i] / c[0] - 1
                for level, label, tier in LIFETIME_TIERS:
                    if gain >= level and level not in crossed:
                        crossed.add(level)
                        add(i=i, kind="gain", dir="up", tier=tier, label=label,
                            sub=f"较 {dates[0][:4]} 年起点", metric="gain", base=0, group="life", score=8 * math.log1p(level))

    # ---- round numbers ------------------------------------------------------
    positive = c[c > 0]
    levels = [(v, 1 if v > 0 and v == 10 ** round(math.log10(v)) else 2) for v in series.levels]
    if not levels and len(positive) and not is_additive:
        levels = nice_levels(float(positive.min()), float(positive.max()))
    for value, mantissa in levels:
        if value <= c[0]:
            continue
        hit = np.flatnonzero(c >= value)
        if len(hit):
            i = int(hit[0])
            decade = mantissa == 1
            lvl_label = f"跨越 0 {series.unit}".strip() if value == 0 else f"突破 {fmt_level(value, series.unit)}"
            add(i=i, kind="milestone", dir="up", tier=3 if (decade or value == 0) else 2, label=lvl_label,
                level=value, group="levels", score=8 if (decade or value == 0) else 3)
    if not is_additive:
        for ep in episodes:
            broken = set()
            drop_ratio = 1.07 if compact_range else 1.18
            for i in range(ep["peak"] + 1, ep["end"] if ep["end"] else n):
                for value, mantissa in levels:
                    if mantissa not in (1, 2, 3, 5) or value in broken:
                        continue
                    if c[i] < value <= c[ep["peak"]] / drop_ratio and c[i - 1] >= value:
                        broken.add(value)
                        add(i=i, kind="milestone", dir="down", tier=3 if mantissa == 1 else 2,
                            label=f"跌破 {fmt_level(value, series.unit)}", level=value, group=f"dd{ep['peak']}",
                            metric="dd", base=ep["peak"], score=4)

    # ---- outsized single bars (duration-scaled & sample-size aware) ---------
    absr = np.abs(returns)
    absr[0] = 0
    med_abs_all = float(np.median(absr[1:])) if n > 2 else 0.01
    if n > (20 if small_data else 60):
        span = 250 if gran == "day" else 52 if gran == "week" else 24
        if small_data:
            span = min(span, max(18, n // 3))
        # O(N) vectorized rolling std via cumulative sums (replaces O(N * span) Python loop).
        r64 = returns.astype(np.float64)
        cs1 = np.empty(n + 1, dtype=np.float64)
        cs2 = np.empty(n + 1, dtype=np.float64)
        cs1[0] = cs2[0] = 0.0
        np.cumsum(r64, out=cs1[1:])
        np.cumsum(r64 * r64, out=cs2[1:])
        idx = np.arange(n)
        lo_i = np.maximum(1, idx - span)
        cnt = np.maximum(1, idx - lo_i).astype(np.float64)
        mean = (cs1[idx] - cs1[lo_i]) / cnt
        var = np.maximum(0.0, (cs2[idx] - cs2[lo_i]) / cnt - mean * mean)
        rolling = np.where(idx > (6 if small_data else 10), np.sqrt(var), np.inf)
        z = absr / np.maximum(rolling, 1e-9)
        q_cut = max(0.982, 0.996 - 0.003 * (scale - 1.0))
        z_cut = max(2.6, 4.0 - 0.3 * (scale - 1.0))
        if small_data:
            # Avoid sample-size starvation: target ~22 extreme bar candidates instead of 0.5% * n.
            q_cut = min(q_cut, max(0.88, 1.0 - 24.0 / max(n, 40)))
            short_w = max(0.0, 1.0 - n / 2500.0)
            z_cut = max(2.05, z_cut - 1.25 * short_w)
            min_abs_bar = max(0.010, 2.2 * med_abs_all)
        else:
            min_abs_bar = 0.0
        cutoff = max(min_abs_bar, float(np.quantile(absr[1:], q_cut)))
        big = [i for i in range(1, n) if z[i] >= z_cut and absr[i] >= cutoff]
        big.sort(key=lambda i: -absr[i])
        word = PERIOD_WORD.get(gran, "单期")
        cap = int(round(24 * scale))
        for rank, i in enumerate(big[:cap]):
            base = c[i - 1]
            change = c[i] - base
            if is_additive:
                label = f"{change:+.{series.decimals}f} {series.unit}".strip()
            else:
                label = f"{change / base * 100:+.2f}%" if base > 0 else f"{change:+.{series.decimals}f}"
            down = change < 0
            bar_sub = f"{word}{'骤降' if down else '跃升'}" if non_invest else f"{word}{'暴跌' if down else '暴涨'}"
            add(i=i, kind="crash" if down else "surge", dir="down" if down else "up",
                tier=4 if rank < max(4, int(3 * scale)) else 3, label=label, sub=bar_sub,
                metric="day", base=i - 1, score=200 * float(absr[i]))

    # ---- rapid multi-hit cascades ("五连击") & continuous micro-pulses -------
    if not is_additive:
        _find_cascades(c, returns, dates, threshold, gran, duration, add, non_invest=non_invest)
        _find_pulses(c, returns, dates, gran, duration, add)

    # ---- streaks --------------------------------------------------------------
    unit = STREAK_WORD.get(gran, "期")
    unit_prefix = "" if gran == "day" else unit
    streak_pairs = ((1, "连升", "up"), (-1, "连降", "down")) if non_invest else ((1, "连涨", "up"), (-1, "连跌", "down"))
    for sign, word, direction in streak_pairs:
        runs = []
        start = None
        for i in range(1, n):
            moving = (c[i] - c[i - 1]) * sign > 0
            if moving and start is None:
                start = i
            if (not moving or i == n - 1) and start is not None:
                end = i if moving else i - 1
                runs.append((start, end))
                start = None
        lengths = [b - a + 1 for a, b in runs]
        if not lengths:
            continue
        if small_data:
            q_st = 0.965 if n < 1000 else 0.985
            min_len = 4 if n < 1000 else 5
            floor = max(min_len, int(np.quantile(lengths, q_st)) if len(lengths) > 12 else min_len)
        else:
            floor = max(6 if scale >= 2.0 else 7, int(np.quantile(lengths, 0.995 if scale >= 2.0 else 0.998)) if len(lengths) > 20 else 7)
        record = 0
        for a, b in runs:
            length = b - a + 1
            if length >= floor:
                is_record = length > record and a > (15 if small_data else 30)
                tier = (4 if length >= 13 else 3) if is_record else 2
                base_c = c[a - 1]
                if is_additive:
                    cum_text = f"{c[b] - base_c:+.{series.decimals}f} {series.unit}".strip()
                else:
                    cum_pct = (c[b] / base_c - 1.0) * 100.0 if base_c > 0 else None
                    cum_text = f"{cum_pct:+.1f}%" if cum_pct is not None else ""
                if is_record:
                    sub = f"刷新最长{word}" + (f" · {cum_text}" if cum_text else "")
                else:
                    sub = f"累计 {cum_text}" if cum_text else f"连续 {length} {unit}{'上升' if sign > 0 else '下降'}"
                add(i=b, kind="streak", dir=direction, tier=tier,
                    label=f"{length} {unit_prefix}{word}", sub=sub, score=length if is_record else 0)
            record = max(record, length)

    # ---- sourced events ---------------------------------------------------------
    epic_pillars = (
        "黑色星期一", "负油价", "救市法案", "救助法案", "CARES", "无限 QE", "千亿救市",
        "首次熔断", "首次触发熔断", "雷曼", "泡沫破裂", "泡沫破灭", "黄仁勋", "沃什", "9·24",
        "收复 1989", "3·12", "FTX", "万亿美元", "美伊冲突", "ChatGPT", "DeepSeek",
    )
    macro_pillars = (
        "熔断", "股灾", "泡沫", "崩盘", "破产", "救市", "救助", "量化宽松", "QE",
        "加息", "降息", "闪崩", "辞任", "复任", "关税", "停火", "冲突", "地震",
        "ETF", "减半", "脱钩", "广场协议", "沃尔克", "四万亿", "汇金",
        "ChatGPT", "DeepSeek", "万亿", "价格战", "9·11", "闪电崩盘",
    )
    med_vol = float(np.median(absr[1:])) if n > 2 else 0.01
    med_vol = max(med_vol, 1e-4)
    for event in series.events:
        tier = {3: 3, 2: 2, 1: 1}[event["tier"]]
        i = event["i"]
        ahead = c[min(n - 1, i + 5)] - c[i]
        day_delta = c[i] - c[max(0, i - 1)]
        title = event.get("title", "")
        ev_id = str(event.get("id") or "")
        local_shock = float(np.max(absr[max(1, i - 2):min(n, i + 3)])) if n > 2 else 0.0
        shock_bonus = min(18.0, 2.6 * (local_shock / med_vol))
        pillar_bonus = 24.0 if any(kw in title for kw in epic_pillars) else (14.0 if any(kw in title for kw in macro_pillars) else 0.0)
        listing_penalty = -12.0 if ev_id.startswith("ndx-listing-") else 0.0
        weight_bonus = (float(event["weight"]) - 5.0) * 3.0 if "weight" in event else 0.0
        ev_score = 25.0 + 10.0 * event["tier"] + shock_bonus + pillar_bonus + listing_penalty + weight_bonus
        event["score"] = ev_score
        direction = "down" if (day_delta < 0 and abs(day_delta) > abs(ahead) * 0.5) or ahead < 0 else "up"
        add(i=i, kind="event", dir=direction, tier=tier, label=title,
            sub=event["summary"], event=event, score=ev_score)

    # Pivot list for the "this swing" readout.
    return {
        "candidates": candidates,
        "ath": ath_idx,
        "pivots": [[int(i), kind] for i, kind in pivots],
        "episodes": [{"peak": e["peak"], "trough": e["trough"], "end": e["end"], "depth": round(e["depth"], 4)}
                     for e in episodes if e["depth"] >= 0.1],
        "volatility": [float(v) for v in _local_volatility(returns)],
    }


def _local_volatility(returns, span=20):
    absr = np.abs(returns)
    span = min(span, len(returns))
    kernel = np.ones(span) / span
    smooth = np.convolve(absr, kernel, mode="same")
    return smooth / max(float(np.median(smooth[smooth > 0])) if np.any(smooth > 0) else 1, 1e-12)


def story_brief(series, feats, *, limit=30):
    """Build a Story-First director brief from factual CSV features.

    Separates structural pivots & human-arithmetic hooks from bear-market dead-cat
    bounces (``bearRallies``), and highlights event coverage gaps.
    """
    c = np.asarray(series.close, dtype=np.float64)
    n = len(c)
    dates = series.dates
    dec = series.decimals
    is_additive = series.unit in ADDITIVE_UNITS

    def _pct(a, b):
        if is_additive or a <= 0:
            return None
        return round((b / a - 1.0) * 100.0, 2)

    # Running ATH & per-bar return
    running_ath = np.maximum.accumulate(c) if n else c
    returns = np.zeros(n, dtype=np.float64)
    for i in range(1, n):
        if is_additive:
            returns[i] = c[i] - c[i - 1]
        elif c[i - 1] > 0:
            returns[i] = c[i] / c[i - 1] - 1.0

    # 1. Human-arithmetic hooks
    hooks = {
        "span": {
            "from": dates[0] if n else "",
            "to": dates[-1] if n else "",
            "duration": _years_months(dates[0], dates[-1]) if n >= 2 else "",
            "sessions": n,
            "startClose": round(float(c[0]), dec) if n else None,
            "endClose": round(float(c[-1]), dec) if n else None,
            "multiple": round(float(c[-1] / c[0]), 2) if (n >= 2 and not is_additive and c[0] > 0 and c[-1] > 0) else None,
            "totalReturnPct": _pct(float(c[0]), float(c[-1])) if n >= 2 else None,
        },
        "maxDrawdown": None,
        "longestRecovery": None,
        "worstBar": None,
        "bestBar": None,
    }

    episodes = feats.get("episodes") or []
    if episodes:
        deepest = max(episodes, key=lambda e: e["depth"])
        p_i, t_i, e_i = deepest["peak"], deepest["trough"], deepest["end"]
        reclaimed = bool(e_i is not None and e_i < n and c[e_i] >= c[p_i] * 0.999)
        hooks["maxDrawdown"] = {
            "peakDate": dates[p_i],
            "peakClose": round(float(c[p_i]), dec),
            "troughDate": dates[t_i],
            "troughClose": round(float(c[t_i]), dec),
            "dropPct": round(-float(deepest["depth"]) * 100.0, 1),
            "reclaimDate": dates[e_i] if reclaimed else None,
            "waitDuration": _years_months(dates[p_i], dates[e_i if reclaimed else n - 1]),
            "reclaimed": reclaimed,
        }
        rec_eps = [e for e in episodes if e["end"] is not None and e["end"] < n and c[e["end"]] >= c[e["peak"]] * 0.999 and e["depth"] >= 0.20]
        if rec_eps:
            longest = max(rec_eps, key=lambda e: (date.fromisoformat(dates[e["end"]][:10]) - date.fromisoformat(dates[e["peak"]][:10])).days)
            lp, lt, le = longest["peak"], longest["trough"], longest["end"]
            hooks["longestRecovery"] = {
                "peakDate": dates[lp],
                "troughDate": dates[lt],
                "reclaimDate": dates[le],
                "dropPct": round(-float(longest["depth"]) * 100.0, 1),
                "waitDuration": _years_months(dates[lp], dates[le]),
            }

    if n >= 2:
        worst_i = int(np.argmin(returns[1:])) + 1
        best_i = int(np.argmax(returns[1:])) + 1
        hooks["worstBar"] = {
            "date": dates[worst_i],
            "close": round(float(c[worst_i]), dec),
            "prevClose": round(float(c[worst_i - 1]), dec),
            "delta": round(float(returns[worst_i]), dec) if is_additive else round(float(returns[worst_i]) * 100.0, 2),
        }
        hooks["bestBar"] = {
            "date": dates[best_i],
            "close": round(float(c[best_i]), dec),
            "prevClose": round(float(c[best_i - 1]), dec),
            "delta": round(float(returns[best_i]), dec) if is_additive else round(float(returns[best_i]) * 100.0, 2),
            "bearRally": bool(not is_additive and running_ath[best_i - 1] > 0 and c[best_i - 1] < running_ath[best_i - 1] * 0.80),
        }

    # 2. Separate structural pivots vs bear-market dead-cat bounces
    structural = []
    bear_rallies = []
    seen_pivot_dates = set()
    raw_cands = sorted(feats.get("candidates") or [], key=lambda x: -float(x.get("score", 0.0)))
    for cand in raw_cands:
        kind = cand.get("kind")
        if kind in ("event", "cascade", "pulse"):
            continue
        i = int(cand["i"])
        day = dates[i]
        dd_from_ath = float(1.0 - c[i - 1] / running_ath[i - 1]) if (i > 0 and not is_additive and running_ath[i - 1] > 0) else 0.0
        day_pct = _pct(float(c[i - 1]), float(c[i])) if i > 0 else None
        is_bear_rally = bool(
            kind in ("surge", "shock", "spike", "rally", "streak")
            and cand.get("dir") == "up"
            and dd_from_ath >= 0.20
            and kind != "reclaim"
        )
        entry = {
            "date": day,
            "close": round(float(c[i]), dec),
            "dayPct": day_pct,
            "kind": kind,
            "dir": cand.get("dir"),
            "tier": cand.get("tier"),
            "label": cand.get("label") or "",
            "sub": cand.get("sub") or "",
        }
        if is_bear_rally:
            entry["bearRally"] = True
            entry["drawdownFromPeakPct"] = round(-float(dd_from_ath) * 100.0, 1)
            entry["note"] = "熊市区间内反弹（疑似死猫跳）：无明确政策/救市等硬核催化剂时建议留白打拍，勿贴水文"
            if len(bear_rallies) < 12:
                bear_rallies.append(entry)
            continue
        if day in seen_pivot_dates:
            continue
        seen_pivot_dates.add(day)
        structural.append(entry)
        if len(structural) >= int(limit):
            break
    structural.sort(key=lambda x: x["date"])

    # 3. Event coverage gaps & recent-3-year density
    ev_dates = sorted({e["date"] for e in (series.events or ())})
    total_days = (date.fromisoformat(dates[-1][:10]) - date.fromisoformat(dates[0][:10])).days if n >= 2 else 0
    gap_threshold_days = 540 if total_days >= 3650 else (180 if total_days >= 1095 else 90)
    gaps = []
    if n >= 2:
        anchors = [dates[0], *ev_dates, dates[-1]]
        for a, b in zip(anchors, anchors[1:]):
            span_d = (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days
            if span_d >= gap_threshold_days:
                gaps.append({"from": a, "to": b, "days": span_d, "duration": _years_months(a, b)})

    recent_cutoff = None
    recent_3y = 0
    if n:
        end_d = date.fromisoformat(dates[-1][:10])
        try:
            recent_cutoff = end_d.replace(year=end_d.year - 3)
        except ValueError:
            recent_cutoff = end_d.replace(year=end_d.year - 3, day=28)
        recent_3y = sum(1 for d_str in ev_dates if date.fromisoformat(d_str[:10]) >= recent_cutoff)

    return {
        "title": series.title,
        "unit": series.unit,
        "hooks": hooks,
        "structuralPivots": structural,
        "bearRallies": bear_rallies,
        "coverage": {
            "eventCount": len(ev_dates),
            "recent3yCount": recent_3y,
            "recent3yRatio": round(recent_3y / len(ev_dates), 3) if ev_dates else 0.0,
            "recent3ySince": recent_cutoff.isoformat() if recent_cutoff else None,
            "gaps": gaps,
        },
    }

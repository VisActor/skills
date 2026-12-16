"""Validate a 2-file Rhythm Chart dataset (CSV + Evidence JSON) with Story-First diagnostics."""

import csv
import json
import re
from bisect import bisect_left
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from hype.dynamic_bar import MISSING_DYNAMIC_BAR_ERROR, normalize_dynamic_bar
from hype.icons import is_valid_icon_uri, lookup_icon, normalize_icons_map
from hype.ranking import (
    MIN_RANKING_ENTRIES,
    MISSING_RANKING_ERROR,
    normalize_ranking,
    too_few_ranking_entries_error,
)
from market import load_evidenced_prices, load_prices
from story import read_json

_YEAR_ENTITY_RE = re.compile(r"^(?:18|19|20)\d{2}(?:\s*年|[-/]\d{1,2}|Q[1-4])?$")


def _is_placeholder_url(url):
    host = (urlsplit(url).hostname or "").lower()
    return host in ("example.org", "example.com") or host.endswith((".example.org", ".example.com"))
_YEAR_RANKING_TITLE_RE = re.compile(r"(?:年度回报|年度涨幅|年度跌幅|年度表现|历年涨幅|历年回报|年化回报|年度收益|月度涨幅|月度回报)")

_WATERY_PATTERNS = (
    "获利回吐", "获利了结", "市场情绪谨慎", "情绪谨慎", "技术性反弹", "技术反弹",
    "逢低买盘", "逢低吸纳", "外围拖累", "市场担忧", "震荡整理", "资金避险",
    "风险偏好回落", "高位回调", "短线回调",
)

_SPOILER_PATTERNS = (
    "随后开启", "后来跌去", "后来涨了", "当时人们还不知道", "日后成为",
    "最终在几年后", "开启了长达", "由此拉开",
)

_UP_WORDS = ("暴涨", "飙升", "井喷", "涨停", "暴拉", "狂飙", "大涨", "反攻", "暴力反弹")
_DOWN_WORDS = ("暴跌", "崩盘", "熔断", "闪崩", "重挫", "腰斩", "大跌", "血洗", "跌停", "跳水")


def _nearest_day(days, target):
    pos = bisect_left(days, target)
    if pos < len(days):
        return days[pos]
    return days[-1] if days else target


def validate_dataset(csv_path, ev_path=None):
    """Return a structured report dict with ``valid``, ``errors``, ``warnings``, and ``stats``."""
    csv_path = Path(csv_path)
    ev_path = Path(ev_path) if ev_path else None
    errors = []
    warnings = []

    if not csv_path.is_file():
        return {"valid": False, "errors": [f"找不到 CSV 文件：{csv_path}"], "warnings": [], "stats": {}}

    # Pre-scan CSV for fast all-at-once diagnostics
    raw_days = []
    closes = {}
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        field_map = {k.strip().lower(): k for k in (reader.fieldnames or [])}
        dcol = next((field_map[a] for a in ("date", "trade_date") if a in field_map), None)
        ccol = next((field_map[a] for a in ("close", "close_points", "ndx_close_points") if a in field_map), None)
        if not dcol or not ccol:
            errors.append("CSV 缺少必填列 date 或 close。")
        else:
            seen = set()
            prev = None
            for line_no, row in enumerate(reader, start=2):
                d = (row.get(dcol) or "").strip()
                c_raw = (row.get(ccol) or "").strip()
                if not d:
                    continue
                if d in seen:
                    errors.append(f"CSV 第 {line_no} 行日期重复：{d}")
                seen.add(d)
                if prev is not None and d < prev:
                    errors.append(f"CSV 第 {line_no} 行日期未升序：{prev} -> {d}")
                prev = d
                if c_raw not in ("", "NA", "null"):
                    try:
                        val = float(c_raw)
                        raw_days.append(d)
                        closes[d] = val
                    except ValueError:
                        errors.append(f"CSV 第 {line_no} 行收盘值不是合法数字：{c_raw}")

    raw_days_set = set(raw_days)
    day_index = {d: idx for idx, d in enumerate(raw_days)}

    ev = None
    if ev_path is not None:
        if not ev_path.is_file():
            errors.append(f"找不到证据 JSON 文件：{ev_path}")
        else:
            try:
                ev = read_json(ev_path)
            except (OSError, ValueError) as exc:
                errors.append(f"证据 JSON 解析失败：{exc}")

    if ev is not None:
        sources = ev.get("sources") or ()
        source_ids = {"input"}
        for src in sources:
            if not isinstance(src, dict):
                continue
            sid = str(src.get("id") or "").strip()
            url = str(src.get("url") or "").strip()
            if sid:
                source_ids.add(sid)
            if _is_placeholder_url(url):
                errors.append(f"来源 {sid or url} 使用了占位示例域名（{url}），请替换为真实一手出处。")
        main_url = str((ev.get("source") or {}).get("url") or "")
        if _is_placeholder_url(main_url):
            errors.append(f"主序列 source.url 使用了占位示例域名（{main_url}），请替换为真实出处。")

        raw_rk_for_icons = ev.get("ranking") if isinstance(ev.get("ranking"), dict) else {}
        raw_db_for_icons = ev.get("dynamicBar") if isinstance(ev.get("dynamicBar"), dict) else {}
        raw_top_icons = ev.get("icons")
        if raw_top_icons is not None:
            if not isinstance(raw_top_icons, dict):
                errors.append("顶层 icons 必须是 {iconId: 'data:image/...;base64,...'} 字典。")
            else:
                bad_icon_keys = [
                    str(k) for k, v in raw_top_icons.items()
                    if str(k) != "_bin" and not is_valid_icon_uri(v)
                ]
                if bad_icon_keys:
                    sample = ", ".join(bad_icon_keys[:5])
                    errors.append(
                        f"顶层 icons 包含 {len(bad_icon_keys)} 项非法图片数据（如 {sample}）："
                        "必须为有效的 data:image/<png|svg+xml|webp|jpeg>;base64,... 内联 URI。"
                    )
        available_icons = normalize_icons_map(
            raw_top_icons,
            raw_rk_for_icons.get("logoData"),
            raw_db_for_icons.get("logoData"),
        )

        events = ev.get("events") or ()
        for idx, item in enumerate(events):
            if not isinstance(item, dict):
                continue
            eid = str(item.get("id") or f"events[{idx}]")
            day = str(item.get("time") or "").strip()
            title = str(item.get("title") or "").strip()
            summary = str(item.get("summary") or "").strip()
            sid = str(item.get("sourceId") or "").strip()

            if sid and source_ids and sid not in source_ids:
                errors.append(f"事件 {eid} 引用的 sourceId='{sid}' 未在 sources[] 中定义。")

            if raw_days and day and day not in raw_days_set:
                hint = _nearest_day(raw_days, day)
                errors.append(f"事件 {eid} 的日期 {day} 不在 CSV 有效观测日中（建议锚定至紧邻观测日 {hint}）。")

            if len(title) > 28:
                warnings.append(f"事件 {eid} 标题 {len(title)} 字（超过 28 字会被截断，建议 ≤ 16 字）：{title}")
            if len(summary) > 66:
                warnings.append(f"事件 {eid} 摘要 {len(summary)} 字（超过 66 字会被截断）。")

            text_all = f"{title} {summary}"
            for wp in _WATERY_PATTERNS:
                if wp in text_all:
                    warnings.append(f"事件 {eid} 疑似水文归因「{wp}」：无硬核催化剂的波动日建议删卡留白打拍。")
                    break
            for sp in _SPOILER_PATTERNS:
                if sp in text_all:
                    warnings.append(f"事件 {eid} 疑似包含事后剧透词「{sp}」，请改为事件当天现场视角。")
                    break

            icon = str(item.get("icon") or "").strip()
            if icon and not lookup_icon(icon, available_icons)[0]:
                warnings.append(
                    f"事件 {eid} 引用的 icon='{icon}' 未在顶层 icons 字典中定义（将被忽略）；"
                    f"请采集对应官方图标并写入 icons['{icon}']。"
                )

            # Check possible after-hours / next-day off-by-one direction mismatch
            if day in day_index:
                pos = day_index[day]
                if pos > 0 and closes[raw_days[pos - 1]] > 0:
                    ret0 = closes[day] / closes[raw_days[pos - 1]] - 1.0
                    ret1 = (
                        closes[raw_days[pos + 1]] / closes[day] - 1.0
                        if pos + 1 < len(raw_days) and closes[day] > 0
                        else None
                    )
                    want_down = any(w in title for w in _DOWN_WORDS) and not any(w in title for w in _UP_WORDS)
                    want_up = any(w in title for w in _UP_WORDS) and not any(w in title for w in _DOWN_WORDS)
                    if want_down and ret0 > 0.005:
                        hint = (
                            f"（次日 {raw_days[pos + 1]} 跌 {ret1 * 100:.1f}%，疑似盘后/周末公告错位 1 日）"
                            if (ret1 is not None and ret1 < -0.015)
                            else "（请核对是否为盘后发布或大盘反向背离）"
                        )
                        warnings.append(f"事件 {eid} ({day}) 标题看跌「{title}」，但当日收盘反而上涨 {ret0 * 100:+.1f}%{hint}。")
                    elif want_up and ret0 < -0.005:
                        hint = (
                            f"（次日 {raw_days[pos + 1]} 涨 {ret1 * 100:+.1f}%，疑似盘后/周末公告错位 1 日）"
                            if (ret1 is not None and ret1 > 0.015)
                            else "（请核对是否为盘后发布或大盘反向背离）"
                        )
                        warnings.append(f"事件 {eid} ({day}) 标题看涨「{title}」，但当日收盘反而下跌 {ret0 * 100:+.1f}%{hint}。")

        # Check undeclared calendar gaps > maxGapDays
        max_gap = ev.get("maxGapDays")
        if isinstance(max_gap, (int, float)) and max_gap > 0 and len(raw_days) >= 2:
            closures = {
                (str(c.get("before") or ""), str(c.get("after") or ""))
                for c in (ev.get("marketClosures") or ())
                if isinstance(c, dict)
            }
            undeclared = []
            for a, b in zip(raw_days, raw_days[1:]):
                try:
                    gap = (date.fromisoformat(b[:10]) - date.fromisoformat(a[:10])).days
                except ValueError:
                    continue
                if gap > max_gap and (a, b) not in closures:
                    undeclared.append((a, b, gap))
            if undeclared:
                sample = ", ".join(f"{a}→{b}({g}天)" for a, b, g in undeclared[:4])
                warnings.append(
                    f"发现 {len(undeclared)} 处超过 maxGapDays={max_gap} 且未在 marketClosures 声明的间隔（如 {sample}）；"
                    "若属真实停市建议补录 marketClosures，否则曲线将在此分段断开。"
                )

        # Check ranking presence, entry count (>=40, ideal 100), icon coverage & forbid calendar-year padding
        rk = ev.get("ranking")
        norm_rk = normalize_ranking(rk, available_icons=available_icons) if isinstance(rk, dict) else None
        if norm_rk is None:
            errors.append(MISSING_RANKING_ERROR)
        else:
            rk_entries = rk.get("entries") or rk.get("items") or []
            rk_title = f"{rk.get('title') or ''} {rk.get('metric') or ''}"
            year_entries = 0
            for ent in rk_entries:
                if not isinstance(ent, dict):
                    continue
                code = str(ent.get("code") or "").strip()
                name = str(ent.get("name") or ent.get("label") or "").strip()
                if (code and _YEAR_ENTITY_RE.match(code)) or (name and _YEAR_ENTITY_RE.match(name)):
                    year_entries += 1
            is_year_ranking = (
                (len(rk_entries) >= 3 and year_entries * 2 >= len(rk_entries))
                or bool(_YEAR_RANKING_TITLE_RE.search(rk_title))
            )
            if is_year_ranking:
                errors.append(
                    "ranking 严禁使用年份/日期（如 1999年、2003年）或「年度回报榜/年度涨幅榜」滥竽充数！"
                    "请改为与标的强相关的真实实体榜单（股指→核心上市公司市值榜；个股→同赛道巨头或持仓榜；"
                    "加密货币→主流币种市值或生态协议 TVL 榜；大宗/债券→央行储备/产油国/持债国/产业链龙头榜）。"
                )
            else:
                norm_entries = norm_rk.get("entries") or []
                if len(norm_entries) < MIN_RANKING_ENTRIES:
                    errors.append(too_few_ranking_entries_error(len(norm_entries)))
                rk_total = len(norm_entries)
                rk_covered = sum(1 for e in norm_entries if e.get("icon"))
                top10 = norm_entries[:10]
                top10_covered = sum(1 for e in top10 if e.get("icon"))
                if rk_total > 0 and (rk_covered / rk_total < 0.6 or top10_covered < min(8, len(top10))):
                    errors.append(
                        f"ranking 榜单图标（icon）覆盖率不足（总计 {rk_covered}/{rk_total}、前 10 名 {top10_covered}/{len(top10)}，"
                        "要求总计 ≥ 60% 且前 10 名 ≥ 80%）：引擎不内置任何图标，请按题材联网批量采集真实官方 LOGO / 币标 / 国旗，"
                        "编码为 data:image/<png|svg+xml>;base64,... 写入顶层 icons 字典并在 entries[].icon 引用对应键名。"
                    )

        # Check dynamicBar presence, multi-period snapshots, icon coverage, survivorship bias & calendar-year padding
        dbar = ev.get("dynamicBar")
        norm_dbar = normalize_dynamic_bar(dbar, available_icons=available_icons) if isinstance(dbar, dict) else None
        if norm_dbar is None:
            errors.append(MISSING_DYNAMIC_BAR_ERROR)
        else:
            snaps = dbar.get("snapshots") or []
            if len(norm_dbar.get("snapshots") or ()) < 2:
                errors.append(
                    "dynamicBar 至少需要 2 期不同日期的历史快照（snapshots），以展示与标的强相关的真实实体排名更迭。"
                )
            if len(snaps) >= 2:
                first_keys = set((snaps[0].get("values") or {}).keys())
                last_keys = set((snaps[-1].get("values") or {}).keys())
                if first_keys and first_keys == last_keys and len(first_keys) >= 4:
                    warnings.append(
                        "dynamicBar 首末期快照的实体集合完全相同（零淘汰/更迭），疑似存在幸存者偏差；"
                        "建议补充昔日霸主跌出榜单的历史记录以强化时代宿命感。"
                    )
            entities = dbar.get("entities") or {}
            is_year_dbar = False
            if isinstance(entities, dict) and len(entities) >= 3:
                year_ents = sum(
                    1
                    for k, v in entities.items()
                    if _YEAR_ENTITY_RE.match(str(k).strip())
                    or _YEAR_ENTITY_RE.match(str((v or {}).get("name") or "").strip())
                )
                if year_ents * 2 >= len(entities):
                    is_year_dbar = True
                    errors.append(
                        "dynamicBar 禁止使用年份/日期（如 1999年、2003年）充当实体；请改为与标的强相关的真实实体"
                        "（股市→上市公司总市值；加密货币→主流币种市值或生态 TVL；大宗/债券→国家/央行/产业链龙头）。"
                    )
            if not is_year_dbar:
                norm_ents = norm_dbar.get("entities") or {}
                db_total = len(norm_ents)
                db_covered = sum(1 for v in norm_ents.values() if isinstance(v, dict) and v.get("icon"))
                if db_total > 0 and db_covered / db_total < 0.6:
                    errors.append(
                        f"dynamicBar 实体图标（icon）覆盖率不足（{db_covered}/{db_total}，要求 ≥ 60%）："
                        "引擎不内置任何图标，请按题材联网批量采集官方 LOGO / 币标 / 国旗并写入顶层 icons 字典，"
                        "在 dynamicBar.entities[code].icon 中引用对应键名。"
                    )

    # Strict engine loader check
    if not errors:
        try:
            if ev is not None:
                load_evidenced_prices(csv_path, ev)
            else:
                load_prices(csv_path, csv_path.stem, csv_path.name, None, "点", 7)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            errors.append(f"引擎严格校验失败：{exc}")

    # Summary stats
    ev_list = (ev.get("events") or ()) if isinstance(ev, dict) else ()
    recent_3y = 0
    if raw_days and ev_list:
        try:
            end_d = date.fromisoformat(raw_days[-1][:10])
            cutoff = end_d.replace(year=end_d.year - 3)
        except ValueError:
            cutoff = end_d.replace(year=end_d.year - 3, day=28)
        for item in ev_list:
            day = str((item or {}).get("time") or "")
            try:
                if day and date.fromisoformat(day[:10]) >= cutoff:
                    recent_3y += 1
            except ValueError:
                pass

    modules = []
    if isinstance(ev, dict):
        for field in ("eras", "levels", "peers", "leaders", "threads", "chapters", "ranking", "dynamicBar"):
            if ev.get(field):
                modules.append(field)

    stats = {
        "sessions": len(raw_days),
        "from": raw_days[0] if raw_days else None,
        "to": raw_days[-1] if raw_days else None,
        "events": len(ev_list),
        "recent3yEvents": recent_3y,
        "recent3yRatio": round(recent_3y / len(ev_list), 3) if ev_list else 0.0,
        "activeModules": modules,
    }
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
    }


def run_validate_data(args):
    report = validate_dataset(args.csv, args.evidence)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        st = report["stats"]
        status = "PASS" if report["valid"] else "FAIL"
        print(
            f"[{status}] {Path(args.csv).name} · {st.get('sessions', 0)} 条观测 "
            f"({st.get('from') or '?'} — {st.get('to') or '?'}) · "
            f"{st.get('events', 0)} 条事件（近 3 年 {st.get('recent3yEvents', 0)} 条 / {st.get('recent3yRatio', 0)*100:.0f}%）"
        )
        if st.get("activeModules"):
            print(f"  已激活增强模块: {', '.join(st['activeModules'])}")
        for err in report["errors"]:
            print(f"  [ERROR] {err}")
        for warn in report["warnings"]:
            print(f"  [WARN]  {warn}")
        if not report["errors"] and not report["warnings"]:
            print("  零错误、零告警，可直接投入生成。")
    if not report["valid"]:
        raise ValueError(f"数据校验未通过（{len(report['errors'])} 项错误）。")

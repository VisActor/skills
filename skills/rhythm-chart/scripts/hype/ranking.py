"""Pure data-driven ranking list schema & normalization (zero built-in data or icons).

Powers the ``ranking`` (榜单落幕) narrative technique using real-entity ranking
entries and dataset-supplied ``icons`` from each dataset's evidence JSON.
"""

import json
import math
from functools import lru_cache
from pathlib import Path

from hype.icons import is_valid_icon_uri, lookup_icon, normalize_icon_key, normalize_icons_map

SKILL_PKG_PATH = Path(__file__).resolve().parents[2] / "package.json"

MIN_RANKING_ENTRIES = 40
IDEAL_RANKING_ENTRIES = 100

MISSING_RANKING_ERROR = (
    "缺少片尾榜单（ranking）真实实体数据：引擎已移除年份兜底合成。"
    f"请在证据 JSON 中提供至少 {MIN_RANKING_ENTRIES} 条（推荐 60–{IDEAL_RANKING_ENTRIES} 条，{IDEAL_RANKING_ENTRIES} 条最佳）"
    "与标的强相关的真实实体 ranking（含 entries 及顶层 icons 映射）。"
)


def too_few_ranking_entries_error(count: int) -> str:
    return (
        f"ranking 榜单条目过少（当前仅 {count} 条，至少需要 {MIN_RANKING_ENTRIES} 条，"
        f"推荐 60–{IDEAL_RANKING_ENTRIES} 条，{IDEAL_RANKING_ENTRIES} 条最佳）："
        "片尾 3 层排名落幕画面需要充足条目支撑纵向滚动节奏，请扩充至至少 40 条与标的强相关的真实实体并配齐图标。"
    )


@lru_cache(maxsize=1)
def is_standalone_skill_runtime() -> bool:
    """Return True when running from the packaged standalone skill (``rhythm-chart-skill``)."""
    try:
        pkg = json.loads(SKILL_PKG_PATH.read_text(encoding="utf-8"))
        return isinstance(pkg, dict) and pkg.get("name") == "rhythm-chart-skill"
    except (OSError, ValueError):
        return False


def validate_ranking_entries(ranking: dict | None, *, min_entries: int | None = None) -> None:
    """Validate that ``ranking`` exists and meets minimum entry count (40+ in strict/skill mode)."""
    if not isinstance(ranking, dict) or not ranking.get("entries"):
        raise ValueError(MISSING_RANKING_ERROR)
    eff_min = MIN_RANKING_ENTRIES if (min_entries is None and is_standalone_skill_runtime()) else (min_entries or 1)
    count = len(ranking["entries"])
    if count < eff_min:
        raise ValueError(too_few_ranking_entries_error(count))


def normalize_logo_key(key: str) -> str:
    return normalize_icon_key(key)


def default_tiers(count):
    """Split ``count`` ranking entries into 3 visually balanced tiers [Tier1, Tier2, Tier3]."""
    n = int(count)
    if n <= 0:
        return []
    if n < 3:
        return [n]
    if n >= 45:
        return [10, 20, n - 30]
    if n >= 25:
        return [8, 12, n - 20]
    if n >= 15:
        return [5, 6, n - 11]
    if n >= 9:
        return [3, 3, n - 6]
    t1 = max(1, min(3, n // 3))
    t2 = max(1, (n - t1) // 2)
    t3 = n - t1 - t2
    if t3 <= 0:
        return [t1, n - t1]
    return [t1, t2, t3]


def infer_decimals(values, *, compact: bool = False) -> int:
    if not values:
        return 1 if compact else 2
    vmax = max(abs(v) for v in values)
    if compact:
        if vmax >= 100:
            return 0
        if vmax >= 10:
            return 1
        return 2
    if vmax >= 1000:
        return 0
    if vmax >= 100:
        return 1
    if vmax >= 10:
        return 2
    return 3


def resolve_entity_visual(
    code: str,
    name: str,
    *,
    icon: str = "",
    logo: str = "",
    available_icons: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Resolve ``(icon_key, data_uri)`` strictly from the dataset's own ``available_icons`` map."""
    pool = available_icons if isinstance(available_icons, dict) else {}
    for raw_ref in (icon, logo):
        key, uri = lookup_icon(raw_ref, pool)
        if key and uri:
            return key, uri
    # Allow keying icons directly by entity code (exact or lowercase) if author omitted explicit `icon`
    c_raw = str(code or "").strip()
    if c_raw:
        key, uri = lookup_icon(c_raw, pool)
        if key and uri:
            return key, uri
    return "", ""


def normalize_ranking(raw, series=None, *, available_icons: dict[str, str] | None = None):
    """Validate and normalize a ranking payload against the dataset's own ``icons`` map."""
    if not isinstance(raw, dict):
        return None
    raw_entries = raw.get("entries")
    if not isinstance(raw_entries, list) or not raw_entries:
        return None

    icon_pool = normalize_icons_map(available_icons, raw.get("logoData"))

    cleaned = []
    for item in raw_entries:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        val = item.get("value")
        if not name or not isinstance(val, (int, float)) or not math.isfinite(val):
            continue
        code = str(item.get("code") or "").strip()[:16]
        entry = {
            "name": name[:32],
            "code": code,
            "value": float(val),
        }
        icon_key, data_uri = resolve_entity_visual(
            code,
            name,
            icon=str(item.get("icon") or ""),
            logo=str(item.get("logo") or ""),
            available_icons=icon_pool,
        )
        if icon_key and data_uri:
            if is_valid_icon_uri(icon_key):
                # Inline data URI provided directly on entry: assign stable short key
                short_k = f"rk-{code.lower() or len(cleaned) + 1}"
                icon_pool[short_k] = data_uri
                icon_key = short_k
            entry["icon"] = icon_key
            backdrop = str(item.get("iconBackdrop") or item.get("logoBackdrop") or "").strip().lower()
            if backdrop == "light":
                entry["iconBackdrop"] = "light"
        note = str(item.get("note") or "").strip()
        if note:
            entry["note"] = note[:40]
        cleaned.append(entry)

    if not cleaned:
        return None

    if raw.get("preserveOrder") is not True:
        cleaned.sort(key=lambda e: -e["value"])
    for idx, entry in enumerate(cleaned, start=1):
        entry["rank"] = idx

    count = len(cleaned)
    raw_tiers = raw.get("tiers")
    if (
        isinstance(raw_tiers, list)
        and 1 <= len(raw_tiers) <= 3
        and all(isinstance(t, int) and t > 0 for t in raw_tiers)
        and sum(raw_tiers) == count
    ):
        tiers = list(raw_tiers)
    else:
        tiers = default_tiers(count)

    # Carry referenced icons only when caller did not already manage a unified top-level icons dict
    used_logos = {}
    if available_icons is None:
        for entry in cleaned:
            ik = entry.get("icon")
            if ik and ik in icon_pool:
                used_logos[ik] = icon_pool[ik]

    theme = str(raw.get("theme") or "").strip().lower()
    if theme not in ("amber", "glacier"):
        theme = "amber"

    decimals = raw.get("decimals")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 4:
        decimals = infer_decimals([e["value"] for e in cleaned])

    fallback_title = series.title if series is not None else "数据榜单"
    fallback_sub = (series.subtitle if series is not None and series.subtitle else "RANKING OUTRO")
    fallback_source = (series.source if series is not None else "")

    out = {
        "title": str(raw.get("title") or fallback_title)[:48],
        "subtitle": str(raw.get("subtitle") or fallback_sub)[:48],
        "symbol": str(raw.get("symbol") or fallback_sub or "")[:24],
        "metric": str(raw.get("metric") or "排名指标")[:24],
        "scope": str(raw.get("scope") or f"TOP {count}")[:28],
        "unit": str(raw.get("unit") or "")[:24],
        "theme": theme,
        "tiers": tiers,
        "decimals": decimals,
        "source": str(raw.get("source") or fallback_source)[:140],
        "asOf": str(raw.get("asOf") or (series.dates[-1] if series is not None and series.dates else ""))[:24],
        "entries": cleaned,
    }
    if used_logos:
        out["logoData"] = used_logos
    return out

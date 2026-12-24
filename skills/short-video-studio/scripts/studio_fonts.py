#!/usr/bin/env python3
"""Unified typography & locked font loader for short-video-studio.

Combines:
  1. Bundled local display WOFF2 fonts (`SmileySans-Oblique`, `Syne-ExtraBold`, `SpaceGrotesk-Bold`)
     available 100% offline.
  2. SHA-256 locked Feishu CDN editorial webfonts (`Noto Sans SC` 100-900, `Noto Serif SC` 200-900,
     `Barlow Condensed` 100-900, `Long Cang` 400) sliced strictly by the exact Unicode codepoints
     used in the video spec so only the needed glyph chunks download and decode cleanly.
  3. 6 curated `fontPreset` style recipes (`doubao-clean`, `editorial-serif`, `kinetic-pop`,
     `tech-cinema`, `editorial-warm`, `bold-poster`) exposing consistent CSS variables:
     `--font-display`, `--font-serif`, `--font-sans`, `--font-mono`, `--font-num`, `--font-hand`.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

STUDIO_ROOT = Path(__file__).resolve().parents[1]
FONT_LOCK_PATH = STUDIO_ROOT / "assets/font-lock.json"
LOCAL_FONTS_DIR = STUDIO_ROOT / "engines/launch/assets/fonts"

# Preset definitions: family stacks + which CDN (family, weights) to preload
FONT_PRESETS: dict[str, dict[str, Any]] = {
    "doubao-clean": {
        "label": "豆包科技演示（清晰现代黑体 + 衬线强调 + 几何数字）",
        "display": '"Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif',
        "serif": '"Noto Serif SC", "Songti SC", Georgia, serif',
        "sans": '"Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif',
        "mono": '"Space Grotesk", "SF Mono", "JetBrains Mono", Menlo, monospace',
        "num": '"Space Grotesk", "Barlow Condensed", "Noto Sans SC", sans-serif',
        "hand": '"Long Cang", "Noto Serif SC", cursive',
        "cdn": {
            "Noto Sans SC": ["400", "500", "600", "700", "900"],
            "Noto Serif SC": ["700", "900"],
            "Barlow Condensed": ["700", "800"],
        },
        "local": ["SpaceGrotesk-Bold.woff2", "Syne-ExtraBold.woff2", "SmileySans-Oblique.woff2"],
    },
    "editorial-serif": {
        "label": "杂志社论（思源宋体大标题 + 思源黑体正文 + 凝缩数字）",
        "display": '"Noto Serif SC", "Syne", "Songti SC", serif',
        "serif": '"Noto Serif SC", "Songti SC", Georgia, serif',
        "sans": '"Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif',
        "mono": '"Space Grotesk", "SF Mono", Menlo, monospace',
        "num": '"Barlow Condensed", "Space Grotesk", sans-serif',
        "hand": '"Long Cang", "Noto Serif SC", cursive',
        "cdn": {
            "Noto Serif SC": ["600", "700", "900"],
            "Noto Sans SC": ["400", "500", "700"],
            "Barlow Condensed": ["700", "800"],
        },
        "local": ["Syne-ExtraBold.woff2", "SpaceGrotesk-Bold.woff2"],
    },
    "kinetic-pop": {
        "label": "高燃潮流快闪（得意黑 + Syne 几何英文字体 + 思源黑体）",
        "display": '"Smiley Sans", "Syne", "Noto Sans SC", sans-serif',
        "serif": '"Noto Serif SC", "Songti SC", serif',
        "sans": '"Noto Sans SC", "Space Grotesk", "PingFang SC", sans-serif',
        "mono": '"Space Grotesk", "SF Mono", Menlo, monospace',
        "num": '"Barlow Condensed", "Syne", "Space Grotesk", sans-serif',
        "hand": '"Long Cang", "Smiley Sans", cursive',
        "cdn": {
            "Noto Sans SC": ["500", "700", "900"],
            "Barlow Condensed": ["700", "900"],
        },
        "local": ["SmileySans-Oblique.woff2", "Syne-ExtraBold.woff2", "SpaceGrotesk-Bold.woff2"],
    },
    "tech-cinema": {
        "label": "电影质感科技大片（得意黑 / Syne 主标 + Space Grotesk UI + 思源黑体）",
        "display": '"Smiley Sans", "Syne", "Noto Sans SC", sans-serif',
        "serif": '"Noto Serif SC", Georgia, serif',
        "sans": '"Space Grotesk", "Noto Sans SC", "PingFang SC", sans-serif',
        "mono": '"Space Grotesk", "SF Mono", "JetBrains Mono", Menlo, monospace',
        "num": '"Syne", "Barlow Condensed", "Space Grotesk", sans-serif',
        "hand": '"Long Cang", cursive',
        "cdn": {
            "Noto Sans SC": ["400", "600", "700", "900"],
            "Noto Serif SC": ["700"],
            "Barlow Condensed": ["700", "800"],
        },
        "local": ["SmileySans-Oblique.woff2", "Syne-ExtraBold.woff2", "SpaceGrotesk-Bold.woff2"],
    },
    "editorial-warm": {
        "label": "人文手写温润风（思源宋体 + 龙藏手写点缀 + 思源黑体）",
        "display": '"Noto Serif SC", "Songti SC", serif',
        "serif": '"Noto Serif SC", "Songti SC", serif',
        "sans": '"Noto Sans SC", "PingFang SC", sans-serif',
        "mono": '"Space Grotesk", "SF Mono", Menlo, monospace',
        "num": '"Barlow Condensed", "Noto Serif SC", sans-serif',
        "hand": '"Long Cang", "Noto Serif SC", cursive',
        "cdn": {
            "Noto Serif SC": ["600", "700", "900"],
            "Noto Sans SC": ["400", "500", "700"],
            "Long Cang": ["400"],
        },
        "local": ["SpaceGrotesk-Bold.woff2"],
    },
    "bold-poster": {
        "label": "高冲击力海报巨字（Barlow Condensed + 得意黑 + 思源超粗黑）",
        "display": '"Barlow Condensed", "Smiley Sans", "Noto Sans SC", sans-serif',
        "serif": '"Noto Serif SC", serif',
        "sans": '"Noto Sans SC", "Space Grotesk", sans-serif',
        "mono": '"Space Grotesk", "SF Mono", Menlo, monospace',
        "num": '"Barlow Condensed", "Syne", sans-serif',
        "hand": '"Long Cang", cursive',
        "cdn": {
            "Noto Sans SC": ["500", "700", "900"],
            "Barlow Condensed": ["700", "800", "900"],
        },
        "local": ["SmileySans-Oblique.woff2", "Syne-ExtraBold.woff2", "SpaceGrotesk-Bold.woff2"],
    },
}

LOCAL_FACE_META: dict[str, tuple[str, str, str]] = {
    "SmileySans-Oblique.woff2": ("Smiley Sans", "100 900", "normal"),
    "Syne-ExtraBold.woff2": ("Syne", "700 900", "normal"),
    "SpaceGrotesk-Bold.woff2": ("Space Grotesk", "400 800", "normal"),
}

_LOCK_CACHE: list[dict[str, Any]] | None = None


def _load_lock_faces() -> list[dict[str, Any]]:
    global _LOCK_CACHE
    if _LOCK_CACHE is None:
        if FONT_LOCK_PATH.is_file():
            _LOCK_CACHE = json.loads(FONT_LOCK_PATH.read_text(encoding="utf-8")).get("faces", [])
        else:
            _LOCK_CACHE = []
    return _LOCK_CACHE


def _parse_unicode_ranges(range_str: str) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    if not range_str:
        return out
    for part in range_str.split(","):
        p = part.strip()
        if not p:
            continue
        if p.upper().startswith("U+"):
            p = p[2:]
        if "-" in p:
            a, b = p.split("-", 1)
            lo = int(a.replace("?", "0"), 16)
            hi = int(b.replace("?", "F"), 16)
        else:
            lo = int(p.replace("?", "0"), 16)
            hi = int(p.replace("?", "F"), 16)
        out.append((lo, hi))
    return out


def _range_covers(range_str: str, codepoints: set[int]) -> bool:
    if not range_str:
        return True
    for lo, hi in _parse_unicode_ranges(range_str):
        for cp in codepoints:
            if lo <= cp <= hi:
                return True
    return False


def _collect_strings(obj: Any, bucket: list[str]) -> None:
    if isinstance(obj, str):
        bucket.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("image", "logoImage", "framesDir", "imagesDir", "galleryDir", "url", "wav", "_frames", "_gallery"):
                continue
            _collect_strings(v, bucket)
    elif isinstance(obj, list):
        for item in obj:
            _collect_strings(item, bucket)


def resolve_font_preset(spec: dict[str, Any], default_preset: str = "doubao-clean") -> str:
    raw = str(spec.get("fontPreset") or (spec.get("theme") or {}).get("fontPreset") or default_preset).strip().lower()
    aliases = {
        "clean": "doubao-clean",
        "doubao": "doubao-clean",
        "story": "doubao-clean",
        "editorial": "editorial-serif",
        "serif": "editorial-serif",
        "magazine": "editorial-serif",
        "pop": "kinetic-pop",
        "smiley": "kinetic-pop",
        "cinema": "tech-cinema",
        "tech": "tech-cinema",
        "warm": "editorial-warm",
        "hand": "editorial-warm",
        "poster": "bold-poster",
        "drop": "bold-poster",
    }
    raw = aliases.get(raw, raw)
    return raw if raw in FONT_PRESETS else default_preset


def copy_local_fonts(out_dir: Path) -> list[str]:
    copied: list[str] = []
    if not LOCAL_FONTS_DIR.is_dir():
        return copied
    dst_dir = out_dir / "assets/fonts"
    dst_dir.mkdir(parents=True, exist_ok=True)
    for fp in LOCAL_FONTS_DIR.glob("*.woff2"):
        shutil.copy2(fp, dst_dir / fp.name)
        copied.append(fp.name)
    return copied


def build_studio_font_assets(
    spec: dict[str, Any],
    out_dir: Path,
    *,
    default_preset: str = "doubao-clean",
    extra_text: str = "",
    timeout_sec: int = 18,
) -> tuple[str, str]:
    """Copy local WOFF2 fonts and return `(head_css, head_loader_html)` for deterministic rendering.

    `head_css` defines local `@font-face` rules + `:root` `--font-*` CSS variables.
    `head_loader_html` loads only the exact SHA-256 verified Feishu CDN font slices needed by
    the video's copy and exposes `window.__STUDIO_FONTS_READY__` (Promise).
    """
    preset_id = resolve_font_preset(spec, default_preset=default_preset)
    preset = FONT_PRESETS[preset_id]
    copied = set(copy_local_fonts(out_dir))

    # Build local @font-face CSS
    local_css_parts: list[str] = []
    for fname, (fam, wt, st) in LOCAL_FACE_META.items():
        if fname in copied:
            local_css_parts.append(
                f'@font-face {{ font-family: "{fam}"; src: url("assets/fonts/{fname}") format("woff2"); '
                f'font-weight: {wt}; font-style: {st}; font-display: block; }}'
            )

    vars_css = f"""
  /* Studio Font Preset: {preset_id} */
  {"".join(local_css_parts)}
  :root {{
    --font-display: {preset["display"]};
    --font-serif: {preset["serif"]};
    --font-sans: {preset["sans"]};
    --font-mono: {preset["mono"]};
    --font-num: {preset["num"]};
    --font-hand: {preset["hand"]};
  }}
"""

    # Collect exact Unicode codepoints used in spec + basic UI punctuation/digits
    chunks: list[str] = [
        "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
        " .,!?:;+-*/%()[]{}<>\"'·—…、。，！？：《》「」【】¥$@#&|",
        "今天有什么工作要处理搜索技能豆包工作图表助手",
        extra_text,
    ]
    _collect_strings(spec, chunks)
    codepoints = {ord(ch) for s in chunks for ch in s if ord(ch) >= 32}

    # Filter locked Feishu CDN faces strictly to preset families/weights + used codepoints
    cdn_spec: dict[str, list[str]] = preset.get("cdn") or {}
    selected_faces: list[dict[str, str]] = []
    seen_keys: set[tuple[str, str, str]] = set()
    for face in _load_lock_faces():
        fam = face.get("family", "")
        wt = str(face.get("weight", "400"))
        if fam not in cdn_spec or wt not in cdn_spec[fam]:
            continue
        ur = face.get("unicodeRange", "")
        if not _range_covers(ur, codepoints):
            continue
        url = face.get("url", "")
        key = (fam, wt, url)
        if not url or key in seen_keys:
            continue
        seen_keys.add(key)
        selected_faces.append(
            {
                "family": fam,
                "weight": wt,
                "style": str(face.get("style", "normal")),
                "unicodeRange": ur,
                "url": url,
                "sha256": str(face.get("sha256", "")),
            }
        )

    loader_cfg = {
        "preset": preset_id,
        "timeout": timeout_sec,
        "faces": selected_faces,
    }
    cfg_json = json.dumps(loader_cfg, ensure_ascii=False).replace("<", "\\u003c")

    loader_js = """
window.__STUDIO_FONTS_READY__ = (async () => {
  const cfgEl = document.getElementById("studio-font-config");
  if (!cfgEl) return { preset: "system", loaded: 0, failed: 0 };
  const cfg = JSON.parse(cfgEl.textContent || "{}");
  const faces = cfg.faces || [];
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), (cfg.timeout || 18) * 1000);
  let loaded = 0, failed = 0;

  // Load local bundled WOFF2 faces first
  try {
    await Promise.all([
      document.fonts.load('700 48px "Smiley Sans"').catch(() => []),
      document.fonts.load('800 48px "Syne"').catch(() => []),
      document.fonts.load('700 32px "Space Grotesk"').catch(() => []),
    ]);
  } catch (_) {}

  // Fetch + SHA-256 verify + decode required CDN slices (deduplicate network fetches by URL for variable fonts)
  const bufCache = new Map();
  const getBuf = async (f) => {
    if (!bufCache.has(f.url)) {
      bufCache.set(f.url, (async () => {
        const res = await fetch(f.url, { signal: controller.signal, credentials: "omit" });
        if (!res.ok) throw new Error("HTTP " + res.status);
        const buf = await res.arrayBuffer();
        if (f.sha256 && crypto && crypto.subtle) {
          const digest = [...new Uint8Array(await crypto.subtle.digest("SHA-256", buf))]
            .map((b) => b.toString(16).padStart(2, "0")).join("");
          if (digest !== f.sha256) throw new Error("SHA256 mismatch");
        }
        return buf;
      })());
    }
    return (await bufCache.get(f.url)).slice(0);
  };

  const batchSize = 16;
  for (let i = 0; i < faces.length; i += batchSize) {
    const batch = faces.slice(i, i + batchSize);
    await Promise.all(batch.map(async (f) => {
      try {
        const buf = await getBuf(f);
        const ff = new FontFace(f.family, buf, {
          weight: f.weight,
          style: f.style || "normal",
          ...(f.unicodeRange ? { unicodeRange: f.unicodeRange } : {}),
        });
        await ff.load();
        document.fonts.add(ff);
        loaded++;
      } catch (_) {
        failed++;
      }
    }));
  }
  clearTimeout(timer);
  try { await document.fonts.ready; } catch (_) {}
  window.__STUDIO_FONTS_STATUS__ = { preset: cfg.preset, requested: faces.length, loaded, failed };
  return window.__STUDIO_FONTS_STATUS__;
})();
""".strip()

    head_loader_html = (
        f'<script id="studio-font-config" type="application/json">{cfg_json}</script>\n'
        f'<script data-studio-font-loader>{loader_js}</script>'
    )
    return vars_css, head_loader_html

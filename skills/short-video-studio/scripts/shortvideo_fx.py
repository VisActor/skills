#!/usr/bin/env python3
"""Short-video native typography, sticker, callout, and CTA outro component kit (CapCut / Douyin aesthetic).

Designed specifically for 3:4 / 9:16 / 16:9 / 1:1 short videos — avoids generic HTML/SaaS rounded boxes,
subtle grey borders, and translucent web pills in favor of thick-stroked variety lettering,
slanted comic ribbons, hard ink shadows, highlighter tape strips, and interactive like/save/follow CTA outro strips.
"""

from __future__ import annotations

import html as _html

SHORTVIDEO_FX_CSS = """
/* === Short-Video Native Typography & Callout Kit (shortvideo-fx v2.7) === */
.sv-stroke-title {
  font-weight: 900;
  color: #ffffff;
  paint-order: stroke fill;
  -webkit-text-stroke: 10px #111318;
  filter: drop-shadow(0 6px 0 #facc15) drop-shadow(0 12px 24px rgba(0, 0, 0, 0.72));
  letter-spacing: 2px;
}
.sv-kicker-tape {
  display: inline-block;
  padding: 8px 24px;
  background: #facc15;
  color: #111318;
  font-weight: 900;
  letter-spacing: 2px;
  border: 3.5px solid #111318;
  box-shadow: 6px 6px 0 #111318;
  transform: skewX(-10deg) rotate(-2deg);
}
.sv-kicker-tape > span {
  display: inline-block;
  transform: skewX(10deg);
}
.sv-rank-ribbon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 6px 20px;
  font-weight: 900;
  color: #111318;
  border: 3.5px solid #111318;
  box-shadow: 5px 5px 0 #111318;
  transform: skewX(-11deg) rotate(-2deg);
  letter-spacing: 1px;
}
.sv-rank-ribbon > span {
  display: inline-block;
  transform: skewX(11deg);
}
.sv-stat-hero {
  font-weight: 900;
  line-height: 0.96;
  font-variant-numeric: tabular-nums;
  paint-order: stroke fill;
  -webkit-text-stroke: 11px #111318;
  filter: drop-shadow(0 6px 0 #111318) drop-shadow(0 12px 26px rgba(0, 0, 0, 0.75));
}
.sv-tape-tag {
  display: inline-block;
  padding: 6px 18px;
  font-weight: 900;
  color: #111318;
  background: #fef08a;
  border: 3px solid #111318;
  box-shadow: 4px 4px 0 #111318;
  transform: rotate(-1.5deg);
}
.sv-tape-tag.alt {
  background: #ffffff;
  color: #111318;
  transform: rotate(1.2deg);
}
.sv-tape-tag.hot {
  background: #ff4d4f;
  color: #ffffff;
  transform: rotate(-1.8deg);
}
.sv-sub-native {
  display: inline-block;
  font-weight: 900;
  color: #ffffff;
  line-height: 1.35;
  letter-spacing: 1.5px;
  paint-order: stroke fill;
  -webkit-text-stroke: 8px #0f1115;
  filter: drop-shadow(0 5px 14px rgba(0, 0, 0, 0.88));
}

/* === Reusable Short-Video Outro CTA Template (点赞 · 收藏 · 关注) === */
.sv-cta-bar {
  margin-top: 22px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  width: 100%;
  opacity: 0;
  z-index: 36;
}
.sv-cta-bar.sv-cta-floating {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 265px;
  margin-top: 0;
  padding: 0 36px;
  pointer-events: none;
}
.sv-cta-bar.sv-cta-floating.sv-cta-compact {
  gap: 8px;
}
.sv-cta-bar.sv-cta-floating.sv-cta-compact .sv-cta-prompt {
  padding: 5px 18px;
  font-size: 20px;
}
.sv-cta-bar.sv-cta-floating.sv-cta-compact .sv-cta-pill {
  padding: 8px 18px;
  font-size: 20px;
}
.sv-cta-bar.sv-cta-floating.sv-cta-compact .sv-cta-question {
  font-size: 17px !important;
  padding: 4px 14px !important;
}
.sv-cta-prompt {
  display: inline-block;
  padding: 7px 22px;
  font-size: 24px;
  font-weight: 900;
  letter-spacing: 1.5px;
  color: #111318;
  background: #facc15;
  border: 3.5px solid #111318;
  box-shadow: 5px 5px 0 #111318;
  transform: rotate(-1.2deg);
}
.sv-cta-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 16px;
  flex-wrap: wrap;
}
.sv-cta-pill {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 11px 24px;
  border-radius: 999px;
  font-size: 24px;
  font-weight: 900;
  letter-spacing: 1px;
  border: 3.5px solid #111318;
  box-shadow: 5px 5px 0 #111318;
  opacity: 0;
}
.sv-cta-pill svg {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
}
.sv-cta-pill.like {
  background: #ff4d6d;
  color: #ffffff;
}
.sv-cta-pill.save {
  background: #facc15;
  color: #111318;
}
.sv-cta-pill.follow {
  background: #ffffff;
  color: #111318;
}
.sv-cta-bar.sv-cta-compact .sv-cta-prompt {
  font-size: 20px;
  padding: 5px 16px;
}
.sv-cta-bar.sv-cta-compact .sv-cta-pill {
  font-size: 20px;
  padding: 8px 18px;
}
.sv-cta-bar.sv-cta-compact .sv-cta-pill svg {
  width: 21px;
  height: 21px;
}
.sv-cta-bar.sv-cta-endcard {
  position: absolute;
  inset: 0;
  margin-top: 0;
  padding: 56px 44px;
  justify-content: center;
  background: radial-gradient(circle at 50% 42%, rgba(28, 32, 46, 0.94), rgba(11, 13, 20, 0.98));
  gap: 24px;
  z-index: 48;
}
.sv-cta-endcard-box {
  width: 100%;
  max-width: 820px;
  padding: 40px 36px;
  border-radius: 28px;
  background: rgba(255, 255, 255, 0.06);
  border: 3.5px solid rgba(250, 204, 21, 0.85);
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.55), 8px 8px 0 #111318;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 22px;
  text-align: center;
}
.sv-cta-endcard-kicker {
  display: inline-block;
  padding: 6px 20px;
  font-size: 20px;
  font-weight: 900;
  letter-spacing: 2px;
  color: #111318;
  background: #facc15;
  border: 3px solid #111318;
  box-shadow: 4px 4px 0 #111318;
  transform: skewX(-8deg) rotate(-1.5deg);
}
.sv-cta-endcard-title {
  font-size: 46px;
  font-weight: 900;
  color: #ffffff;
  line-height: 1.2;
  paint-order: stroke fill;
  -webkit-text-stroke: 8px #111318;
  filter: drop-shadow(0 5px 0 #facc15);
}
.sv-cta-question {
  display: inline-block;
  padding: 10px 24px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.12);
  border: 2px dashed rgba(255, 255, 255, 0.42);
  color: #fef08a;
  font-size: 23px;
  font-weight: 800;
  letter-spacing: 0.5px;
}
.sv-cta-handle {
  font-size: 20px;
  font-weight: 700;
  color: rgba(255, 255, 255, 0.72);
  letter-spacing: 1px;
}
""".strip()

_CTA_ICONS = {
    "like": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
        '<path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 '
        "7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 "
        '22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/></svg>'
    ),
    "save": (
        '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
        '<path d="M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 '
        '9.19 8.63 2 9.24l5.46 4.73L5.82 21z"/></svg>'
    ),
    "follow": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M12 5v14M5 12h14"/></svg>'
    ),
}


def render_cta_bar_html(
    spec: dict | None = None,
    *,
    default_prompt: str = "觉得有用，点赞收藏防走丢",
    floating: bool = False,
    compact: bool = False,
    bottom_px: int | None = None,
    dom_id: str = "svCtaBar",
) -> str:
    """Render standardized short-video Like / Save / Follow CTA outro template.

    Controlled by `spec["cta"]` (or `spec["global"]["cta"]`):
      - `enabled`: defaults to True; set False to omit
      - `style`: `"compact"` (inline/floating 3-button strip, default) or `"endcard"` (full dedicated outro card)
      - `prompt`: short call-to-action headline above the 3 pills
      - `question`: optional comment-section engagement question (shown in endcard mode or below pills)
      - `handle`: optional creator handle (e.g. `@Mina.Daily`)
      - `actions`: list of 1..3 labels, defaults to ["点赞", "收藏", "关注"]
    """
    cfg = {}
    if isinstance(spec, dict):
        if isinstance(spec.get("cta"), dict):
            cfg = spec["cta"]
        elif isinstance((spec.get("global") or {}).get("cta"), dict):
            cfg = spec["global"]["cta"]
        elif spec.get("cta") is False:
            return ""
    if cfg.get("enabled") is False:
        return ""

    style_mode = str(cfg.get("style") or "compact").strip().lower()
    prompt = _html.escape(str(cfg.get("prompt") or default_prompt).strip())
    question = _html.escape(str(cfg.get("question") or "").strip())
    handle = _html.escape(str(cfg.get("handle") or "").strip())
    raw_actions = cfg.get("actions") or ["点赞", "收藏", "关注"]
    if not isinstance(raw_actions, list) or not raw_actions:
        raw_actions = ["点赞", "收藏", "关注"]
    kinds = ["like", "save", "follow"]
    pills = []
    for idx, label in enumerate(raw_actions[:3]):
        kind = kinds[idx % len(kinds)]
        txt = _html.escape(str(label).strip())
        if not txt:
            continue
        pills.append(
            f'<div class="sv-cta-pill {kind}" id="{dom_id}-p{idx}">{_CTA_ICONS[kind]}<span>{txt}</span></div>'
        )
    if not pills:
        return ""

    if style_mode == "endcard":
        kicker = _html.escape(str(cfg.get("kicker") or "下期见 · 欢迎互动").strip())
        q_html = f'<div class="sv-cta-question">{question}</div>' if question else ""
        h_html = f'<div class="sv-cta-handle">{handle}</div>' if handle else ""
        return (
            f'<div class="sv-cta-bar sv-cta-endcard" id="{dom_id}" data-layout-ignore>'
            f'<div class="sv-cta-endcard-box">'
            f'<div class="sv-cta-endcard-kicker">{kicker}</div>'
            f'<div class="sv-cta-endcard-title">{prompt}</div>'
            f'<div class="sv-cta-row">{"".join(pills)}</div>'
            f"{q_html}{h_html}"
            f"</div></div>"
        )

    extra_cls = (" sv-cta-floating" if floating else "") + (" sv-cta-compact" if compact else "")
    inline_style = (
        f' style="bottom:{int(bottom_px)}px"' if (floating and bottom_px is not None) else ""
    )
    prompt_html = f'<div class="sv-cta-prompt">{prompt}</div>' if prompt else ""
    q_html = (
        f'<div class="sv-cta-question" style="font-size:19px;padding:6px 16px;color:#111318;background:#fff;border:2.5px dashed #111318">{question}</div>'
        if question
        else ""
    )
    return (
        f'<div class="sv-cta-bar{extra_cls}" id="{dom_id}"{inline_style} data-layout-ignore>'
        f"{prompt_html}"
        f'<div class="sv-cta-row">{"".join(pills)}</div>'
        f"{q_html}"
        f"</div>"
    )


def render_cta_gsap_js(start_expr: str, dom_id: str = "svCtaBar") -> str:
    """Return GSAP animation snippet for staggered elastic pop-in + sequential highlight pulse."""
    return (
        f"if (document.getElementById('{dom_id}')) {{\n"
        f"  tl.fromTo('#{dom_id}', {{ opacity: 0, y: 18 }}, {{ opacity: 1, y: 0, duration: 0.24, ease: 'power2.out' }}, ({start_expr}) + 0.14);\n"
        f"  [0, 1, 2].forEach((ci) => {{\n"
        f"    const el = document.getElementById('{dom_id}-p' + ci);\n"
        f"    if (el) {{\n"
        f"      tl.fromTo(el, {{ scale: 0.55, opacity: 0, y: 14 }}, {{ scale: 1, opacity: 1, y: 0, duration: 0.26, ease: 'back.out(2.0)' }}, ({start_expr}) + 0.22 + ci * 0.12);\n"
        f"      tl.to(el, {{ scale: 1.11, duration: 0.14, yoyo: true, repeat: 1, ease: 'power2.inOut' }}, ({start_expr}) + 0.78 + ci * 0.14);\n"
        f"    }}\n"
        f"  }});\n"
        f"}}"
    )


def render_cta_seek_js(t_var: str = "t", start_expr: str = "0", dom_id: str = "svCtaBar") -> str:
    """Return pure-JS seek animation snippet for non-GSAP deterministic `window.__seek(t)` engines."""
    return (
        f"(function(){{\n"
        f"  const bar = document.getElementById('{dom_id}');\n"
        f"  if (!bar) return;\n"
        f"  const dt = ({t_var}) - ({start_expr});\n"
        f"  if (dt < 0) {{ bar.style.opacity = '0'; return; }}\n"
        f"  const bp = Math.max(0, Math.min(1, dt / 0.24));\n"
        f"  bar.style.opacity = String(1 - Math.pow(1 - bp, 3));\n"
        f"  bar.style.transform = 'translateY(' + (18 * (1 - bp)).toFixed(1) + 'px)';\n"
        f"  [0, 1, 2].forEach((ci) => {{\n"
        f"    const p = document.getElementById('{dom_id}-p' + ci);\n"
        f"    if (!p) return;\n"
        f"    const pdt = dt - (0.10 + ci * 0.12);\n"
        f"    if (pdt < 0) {{ p.style.opacity = '0'; p.style.transform = 'scale(0.55)'; return; }}\n"
        f"    const u = Math.max(0, Math.min(1, pdt / 0.24));\n"
        f"    const c1 = 1.7, x = u - 1;\n"
        f"    let sc = 1 + (c1 + 1) * x * x * x + c1 * x * x;\n"
        f"    const pulseT = dt - (0.72 + ci * 0.14);\n"
        f"    if (pulseT > 0 && pulseT < 0.28) sc *= (1 + 0.11 * Math.sin(Math.PI * pulseT / 0.28));\n"
        f"    p.style.opacity = String(Math.min(1, u * 1.4));\n"
        f"    p.style.transform = 'scale(' + Math.max(0, sc).toFixed(3) + ')';\n"
        f"  }});\n"
        f"}})();"
    )

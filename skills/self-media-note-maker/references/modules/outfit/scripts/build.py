#!/usr/bin/env python3
"""Bind outfit content to scene templates and assemble delivery."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import importlib.util
import io
import json
import math
import re
import shutil
import sys
import zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
VERSION = "2.5.1"


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def text(value, label, limit, optional=False):
    if not isinstance(value, str) or (not value.strip() and not optional):
        raise ValueError(f"{label}: expected non-empty text")
    if len(value) > limit:
        raise ValueError(
            f"{label}: {len(value)} characters exceeds {limit}; shorten copy, do not truncate it"
        )
    return value.strip()


def color(value):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Colors must be six-digit hex values")
    return value


def load_sources(raw_sources, base):
    from PIL import Image, ImageOps

    if not isinstance(raw_sources, list) or not raw_sources:
        raise ValueError(
            "sources is required; source acquisition is a host capability, not a placeholder"
        )
    images, sources, hashes, paths = {}, {}, {}, {}
    for source in raw_sources:
        sid = text(source.get("id"), "source.id", 80)
        if sid in sources:
            raise ValueError("Duplicate source id: " + sid)
        if source.get("kind") not in ("user", "web", "generated"):
            raise ValueError("Source kind must be user, web or generated")
        if source.get("asset_role") in ("composed_page", "reference_layout"):
            raise ValueError(sid + ": a composed page/reference layout cannot be a clothing asset")
        if source["kind"] == "user":
            source.setdefault("credit", "用户提供")
            source.setdefault("usage", "用户提供用于本次制作")
        for key in ("credit", "usage", "processing"):
            source[key] = text(source.get(key), f"{sid}.{key}", 600)
        if source["kind"] == "web":
            url = urlparse(source.get("url", ""))
            if url.scheme not in ("https", "http") or not url.netloc:
                raise ValueError(sid + ": original source-page URL is required")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", source.get("checked_at", "")):
                raise ValueError(sid + ": checked_at date is required")
        presentation = source.setdefault("presentation", "photo")
        if presentation not in ("photo", "cutout"):
            raise ValueError("presentation must be photo or cutout")
        f = (base / source.get("file", "")).resolve(strict=True)
        if not f.is_file():
            raise ValueError(sid + ": image file required")
        raw = f.read_bytes()
        with Image.open(io.BytesIO(raw)) as original:
            im = ImageOps.exif_transpose(original).convert("RGBA")
        source["_layout_geometry"] = {
            "width": im.width,
            "height": im.height,
            "box": [0, 0, im.width, im.height],
        }
        if min(im.size) < 120:
            raise ValueError(sid + ": source image is too small for a useful outfit image")
        if presentation == "cutout":
            alpha = im.getchannel("A")
            hist = alpha.histogram()
            clear = sum(hist[:16]) / (im.width * im.height)
            box = alpha.point(lambda v: 255 if v >= 16 else 0).getbbox()
            inner = alpha.crop(box) if box else None
            inner_clear = sum(inner.histogram()[:16]) / (inner.width * inner.height) if inner else 0
            if clear < 0.02 or inner_clear < 0.005:
                raise ValueError(
                    sid + ": no real cutout alpha; use photo or prepare and review an actual cutout"
                )
            # Ignore near-invisible matte noise, with an antialiasing safety margin.
            x0, y0, x1, y1 = box
            crop_box = (
                max(0, x0 - 6),
                max(0, y0 - 6),
                min(im.width, x1 + 6),
                min(im.height, y1 + 6),
            )
            source["_layout_geometry"]["box"] = list(crop_box)
            im = im.crop(crop_box)
            source["layout_processing"] = "裁去近透明画布留白；保留边缘余量，主体服装像素不改写"
        im.thumbnail((1800, 1800))
        out = io.BytesIO()
        im.save(out, "PNG")
        images[sid] = "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()
        sources[sid], hashes[sid], paths[sid] = source, digest(raw), str(f)
    return images, sources, hashes, paths


def validate(p, base):
    one_item = p.get("content_template") == "one_item_many_looks"
    comparison = p.get("content_template") == "outfit_comparison"
    if p.get("content_template") not in (
        "multi_look_recommendation",
        "one_item_many_looks",
        "outfit_comparison",
    ):
        raise ValueError(
            "This content template is design-only; use an implemented content template"
        )
    narrative = "comparison_choice" if comparison else "overview_breakdown"
    if p.get("narrative_structure") != narrative:
        raise ValueError(
            "This content template requires "
            + narrative
            + "; do not silently replace another narrative"
        )
    allowed = (
        ("comparison_editorial",)
        if comparison
        else (("one_item_editorial",) if one_item else ("magazine", "comic"))
    )
    if p.get("visual_template") not in allowed:
        raise ValueError("visual_template must match content_template: " + ", ".join(allowed))
    for key, limit in [("title", 40), ("intro", 300)]:
        p[key] = text(p.get(key), key, limit)
    if not isinstance(p.get("cover"), dict):
        raise ValueError("cover is required")
    for key, limit in [("title", 10), ("subtitle", 28)]:
        p["cover"][key] = text(p["cover"].get(key), "cover." + key, limit)
    if not comparison and (not isinstance(p.get("looks"), list) or not 1 <= len(p["looks"]) <= 8):
        raise ValueError(
            "Provide 1–8 actual looks; paginate instead of dropping or duplicating looks"
        )
    if one_item and len(p["looks"]) < 2:
        raise ValueError(
            "one_item_many_looks needs at least two distinct looks of the same core item"
        )
    images, sources, hashes, paths = load_sources(p.get("sources"), base)
    if comparison:
        used = comparison_module().validate(p, sources, hashes, text)
        finish_fields(p)
        return images, sources, used, hashes, paths
    core = p.get("core_item") if one_item else None
    if one_item:
        if not isinstance(core, dict):
            raise ValueError("core_item is required for one_item_many_looks")
        for key, limit in [("id", 80), ("name", 10), ("invariant", 40), ("identity_note", 200)]:
            core[key] = text(core.get(key), "core_item." + key, limit)
        if core.get("evidence_mode") not in ("observed", "illustrative"):
            raise ValueError("core_item.evidence_mode must be observed or illustrative")
        if core.get("image") not in sources:
            raise ValueError("core_item.image must reference an acquired standalone clothing asset")
        if sources[core["image"]]["presentation"] != "cutout":
            raise ValueError("one_item_editorial requires a transparent core-item asset")
        if sources[core["image"]].get("look_id"):
            raise ValueError("The shared core item must not belong to a single look_id")
        if p.setdefault("summary_placement", "last_detail") not in ("last_detail", "separate"):
            raise ValueError("summary_placement must be last_detail or separate")
    look_ids, hero_hashes, used = set(), set(), [core["image"]] if one_item else []
    for n, look in enumerate(p["looks"], 1):
        lid = text(look.get("id"), "look.id", 80)
        if lid in look_ids:
            raise ValueError("Duplicate look id: " + lid)
        look_ids.add(lid)
        fields = [("name", 10), ("occasion", 28), ("reason", 90), ("formula", 36)]
        if not one_item or "teaser" in look:
            fields.append(("teaser", 44))
        for key, limit in fields:
            look[key] = text(look.get(key), f"{lid}.{key}", limit)
        if "cover_note" in look:
            look["cover_note"] = text(look["cover_note"], lid + ".cover_note", 12)
        if look.get("framing") not in ("full", "partial"):
            raise ValueError(lid + ": framing must describe the actual full or partial source")
        hero = look.get("hero")
        if hero not in sources:
            raise ValueError(lid + ": hero image is missing")
        if one_item:
            if look.get("core_item_id") != core["id"]:
                raise ValueError(lid + ": core_item_id must match the shared core item")
            if sources[hero]["presentation"] != "cutout":
                raise ValueError(
                    lid + ": one_item_editorial requires a transparent full/partial subject"
                )
            for key, limit in [("changes", 48), ("core_evidence", 160)]:
                look[key] = text(look.get(key), lid + "." + key, limit)
            if core["evidence_mode"] == "observed" and any(
                sources[s]["kind"] == "generated" for s in (hero, core["image"])
            ):
                raise ValueError(
                    "Generated assets cannot prove observed identity of a real core item"
                )
        if hashes[hero] in hero_hashes:
            raise ValueError("The same photograph cannot masquerade as different looks")
        hero_hashes.add(hashes[hero])
        used.append(hero)
        if not isinstance(look.get("items"), list) or not 1 <= len(look["items"]) <= 5:
            raise ValueError(lid + ": describe 1–5 real visible items; do not fill empty slots")
        core_count = 0
        for i, item in enumerate(look["items"]):
            for key, limit in [("name", 10), ("role", 28)]:
                item[key] = text(item.get(key), f"{lid}.items[{i}].{key}", limit)
            if item.get("image"):
                sid = item["image"]
                shared_core = one_item and item.get("core") is True and sid == core["image"]
                if sid not in sources or (not shared_core and sources[sid].get("look_id") != lid):
                    raise ValueError(
                        lid + ": item image must exist and have matching source.look_id"
                    )
                used.append(sid)
            if one_item and item.get("core") is True:
                core_count += 1
                if item.get("image") != core["image"]:
                    raise ValueError(lid + ": core item must reuse the canonical core_item.image")
        if one_item and core_count != 1:
            raise ValueError(lid + ": exactly one item must be marked core: true")
        if not isinstance(look.get("colors", []), list) or len(look.get("colors", [])) > 4:
            raise ValueError("Use at most four observed garment colors")
        for swatch in look.get("colors", []):
            text(swatch.get("name"), "color.name", 4)
            color(swatch.get("hex"))
        look["_number"] = n
    for sid in used:
        parent = sources[sid].get("parent_id")
        if parent and parent not in sources:
            raise ValueError(sid + ": parent_id must reference an actual source")
    if not isinstance(p.get("summary"), dict):
        raise ValueError("A shared-method summary is required")
    summary = p["summary"]
    summary["title"] = text(summary.get("title"), "summary.title", 18)
    points = summary.get("points")
    if not isinstance(points, list) or not 1 <= len(points) <= 4:
        raise ValueError("summary.points must contain 1–4 reusable methods")
    summary["points"] = [text(s, "summary.point", 55) for s in points]
    summary["boundary"] = text(summary.get("boundary"), "summary.boundary", 90)
    if (
        one_item
        and p["summary_placement"] == "last_detail"
        and (len(points) > 2 or sum(map(len, points)) > 64 or len(summary["boundary"]) > 45)
    ):
        p["summary_placement"] = "separate"
    finish_fields(p)
    return images, sources, list(dict.fromkeys(used)), hashes, paths


def finish_fields(p):
    p["closing"] = text(p.get("closing", ""), "closing", 150, optional=True)
    tags = p.get("hashtags", [])
    if not isinstance(tags, list) or len(tags) > 10:
        raise ValueError("hashtags must be a list of at most 10 strings")
    p["hashtags"] = [text(v, "hashtag", 25).lstrip("#") for v in tags]
    seed = p.setdefault("seed", 1104)
    if type(seed) is not int or not 0 <= seed <= 4294967295:
        raise ValueError("seed must be a uint32")
    for key, value in p.get("palette", {}).items():
        if key not in ("paper", "ink", "accent"):
            raise ValueError("palette supports paper, ink and accent only")
        color(value)
    for key, value in p.get("fonts", {}).items():
        if key not in ("body", "display") or not re.fullmatch(r"[\w -]{1,80}", value):
            raise ValueError("Use a plain, available font family for body/display")


def E(v):
    return html.escape(str(v), quote=True)


def photo(sid, sources, images, alt):
    return f'<img src="{images[sid]}" alt="{E(alt)}" data-image-policy="raster" data-source-id="{E(sid)}" data-presentation="{sources[sid]["presentation"]}">'


def scope(look, sources):
    notes = ["半身参考" if look["framing"] == "partial" else "全身参考"]
    if sources[look["hero"]]["kind"] == "generated":
        notes.append("AI示意")
    return " / ".join(notes)


def credits(p, sources, ids):
    names = list(dict.fromkeys(sources[s]["credit"] for s in ids))
    value = "图片：" + " / ".join(names)
    if len(value) > 60:
        value = "图片来源见帖子正文与来源表"
    if any(sources[s]["kind"] == "generated" for s in ids):
        value += " · 含AI示意图"
    return value


def swatches(look, cls="swatches"):
    return (
        '<div class="'
        + cls
        + '">'
        + "".join(
            f'<span><i style="background:{color(c["hex"])}"></i><b>{E(c["name"])}</b></span>'
            for c in look.get("colors", [])
        )
        + "</div>"
    )


def footer(credit, label):
    return f'<footer class="page-credit"><span>{E(credit)}</span><span>{E(label)}</span></footer>'


def article(kind, stage, ids, body):
    return f'<article data-page class="{kind}" data-stage="{stage}" data-look-ids="{E(json.dumps(ids, ensure_ascii=False))}">{body}</article>'


def groups(looks):
    count = math.ceil(len(looks) / 3)
    size, extra = divmod(len(looks), count)
    start = 0
    for i in range(count):
        end = start + size + (i < extra)
        yield looks[start:end]
        start = end


def magazine_overview(p, looks, sources, images, group_number):
    cards = []
    for look in looks:
        n = look["_number"]
        cards.append(
            f'<section class="look"><p class="thought">{E(look["name"])}</p>'
            f'<div class="cutout-stage">{photo(look["hero"], sources, images, scope(look, sources))}</div>'
            + swatches(look)
            + f"<h2>LOOK {n:02d} · {E(look['name'])}</h2>"
            f'<p class="analysis">{E(look["teaser"])}</p><p class="scope">{E(scope(look, sources))}</p></section>'
        )
    body = f'<header><div><h1 class="headline">{E(p["cover"]["title"])}</h1><p>{E(p["cover"]["subtitle"])}</p></div></header>'
    body += (
        f'<div class="look-grid {"single" if len(looks) == 1 else ""}" style="--columns:{len(looks)}">'
        + "".join(cards)
        + "</div>"
    )
    body += footer(
        credits(p, sources, [look["hero"] for look in looks]), f"总览 {group_number:02d}"
    )
    return article("mag-overview", "overview", [look["id"] for look in looks], body)


def magazine_detail(p, look, sources, images):
    n = look["_number"]
    body = f'<header class="detail-header"><h1>{E(look["name"])}</h1><p>LOOK {n:02d} / 穿搭解析</p></header><div class="breakdown">'
    body += f'<section class="detail-note"><p class="eyebrow">WHEN TO WEAR</p><h2>{E(look["name"])}</h2><p>{E(look["occasion"])}</p></section>'
    body += f'<figure class="full-look">{photo(look["hero"], sources, images, scope(look, sources))}<figcaption>LOOK {n:02d} / {E(scope(look, sources))}</figcaption></figure>'
    for i, item in enumerate(look["items"]):
        img = photo(item["image"], sources, images, item["name"]) if item.get("image") else ""
        body += f'<figure class="item slot-{i} {"" if img else "text-only"}">{img}<figcaption><div class="item-no">{i + 1:02d}</div><h2>{E(item["name"])}</h2><p>{E(item["role"])}</p></figcaption></figure>'
    body += (
        '</div><section class="detail-summary">'
        + swatches(look, "detail-swatches")
        + f"<p>{E(look['reason'])}</p></section>"
    )
    body += footer(credits(p, sources, [look["hero"]]), f"LOOK {n:02d}")
    return article("mag-detail", "item", [look["id"]], body)


def summary_page(p, sources, images):
    comic = p["visual_template"] == "comic"
    dense = (
        len(p["summary"]["points"]) == 4
        or sum(map(len, p["summary"]["points"])) > 120
        or len(p["summary"]["boundary"]) > 70
    )
    body = f'<p class="eyebrow">TAKE IT TO YOUR WARDROBE</p><h1 class="headline">{E(p["summary"]["title"])}</h1><div class="summary-points">'
    body += (
        "".join(
            f'<section class="method"><b>{i:02d}</b><p>{E(point)}</p></section>'
            for i, point in enumerate(p["summary"]["points"], 1)
        )
        + "</div>"
    )
    body += f'<p class="boundary">{E(p["summary"]["boundary"])}</p><div class="summary-looks">'
    # A compact reference strip reuses selected looks; all looks remain in overview/detail.
    for look in [] if dense else p["looks"][:4]:
        body += f"<figure>{photo(look['hero'], sources, images, scope(look, sources))}<figcaption>LOOK {look['_number']:02d}</figcaption></figure>"
    body += "</div>" + footer(
        credits(p, sources, [look["hero"] for look in p["looks"]]), "共性方法 / END"
    )
    return article(
        "summary-page "
        + ("comic-summary" if comic else "mag-summary")
        + (" dense" if dense else ""),
        "summary",
        [look["id"] for look in p["looks"]],
        body,
    )


def comic_pages(p, sources, images, browser_path):
    from playwright.sync_api import sync_playwright

    colors = {
        "paper": "#fff7e6",
        "ink": "#19191c",
        "outer": "#e94f40",
        "blue": "#83b9df",
        "yellow": "#f7d34c",
        "green": "#b4cd9c",
        "pink": "#eea8a2",
    }
    for key, value in p.get("palette", {}).items():
        colors["outer" if key == "accent" else key] = value
    with sync_playwright() as pw:
        options = {"headless": True}
        if browser_path:
            options["executable_path"] = browser_path
        with pw.chromium.launch(**options) as browser:
            context = browser.new_context()
            context.route("**/*", lambda r: r.abort())
            page = context.new_page()
            page.set_content("<!doctype html><html><head></head><body></body></html>")
            for name in (
                "comic-panels.js",
                "comic-copy.js",
                "comic-collection.js",
                "comic-procedural.js",
            ):
                page.add_script_tag(content=(ROOT / "scripts" / name).read_text(encoding="utf-8"))
            result = []
            for gi, group in enumerate(groups(p["looks"]), 1):
                c = {
                    "title": p["cover"]["title"],
                    "subtitle": p["cover"]["subtitle"],
                    "palette": "custom",
                    "colors": colors,
                    "seed": p["seed"],
                    "footer": "搭配理由，逐套展开",
                    "caption": credits(p, sources, [look["hero"] for look in group]),
                    "looks": [
                        {
                            "id": look["id"],
                            "name": look["name"],
                            "note": look.get("cover_note", scope(look, sources)),
                            "number": look["_number"],
                            "tag": f"LOOK {look['_number']:02d}",
                        }
                        for look in group
                    ],
                }
                svg = page.evaluate(
                    "([c,images])=>OutfitCollection.buildSvg(c,images)",
                    [c, {look["id"]: images[look["hero"]] for look in group}],
                )
                result.append(
                    article("comic", "overview", [look["id"] for look in group], svg_policy(svg))
                )
            for look in p["looks"]:
                sid = look["hero"]
                n = look["_number"]
                # Five items use one full-width row and two paired rows; no fake fourth slot.
                c = {
                    "title": look["name"],
                    "subtitle": look["occasion"],
                    "palette": "custom",
                    "colors": colors,
                    "seed": (p["seed"] + n) & 0xFFFFFFFF,
                    "lookNumber": n,
                    "formula": look["formula"],
                    "heroCaption": scope(look, sources),
                    "sceneLine": "图片来源见正文",
                    "products": [
                        {"id": f"item-{i}", "number": i + 1, "name": v["name"], "note": v["role"]}
                        for i, v in enumerate(look["items"])
                    ],
                }
                imgs = {"hero": images[sid]}
                imgs.update(
                    {
                        f"item-{i}": images[v["image"]]
                        for i, v in enumerate(look["items"])
                        if v.get("image")
                    }
                )
                svgs = page.evaluate(
                    "([c,images])=>OutfitProcedural.buildPages(c,images)", [c, imgs]
                )
                # The reasons remain visible in the detail composition rather than caption-only.
                reason = f'<div class="comic-reason">{E(look["reason"])}</div>'
                for part, svg in enumerate(svgs, 1):
                    continuation = (
                        f'<span class="comic-continuation">LOOK {n:02d} · {part}/{len(svgs)}</span>'
                        if len(svgs) > 1
                        else ""
                    )
                    result.append(
                        article(
                            "comic", "item", [look["id"]], svg_policy(svg) + reason + continuation
                        )
                    )
            context.close()
    return result


def svg_policy(svg):
    svg = svg.replace(
        "<svg ",
        '<svg data-image-policy="decorative" data-image-reason="漫画分格、网点与标注版式；照片分别标记raster" ',
        1,
    )
    return svg.replace("<image ", '<image data-image-policy="raster" ')


def caption(p, sources, used):
    if p["content_template"] == "outfit_comparison":
        parts = comparison_module().caption_parts(p)
    else:
        parts = [p["intro"]]
        if p["content_template"] == "one_item_many_looks":
            parts.append("保持不变：" + p["core_item"]["invariant"])
            if p["core_item"]["evidence_mode"] == "illustrative":
                parts.append("本组为同款设计的 AI 穿搭示意，不是同一实物的试穿记录。")
        for look in p["looks"]:
            lines = [
                f"{look['_number']:02d}｜{look['name']}",
                look["formula"],
                look["reason"],
                "适用建议：" + look["occasion"],
            ]
            if p["content_template"] == "one_item_many_looks":
                lines.insert(2, "变化：" + look["changes"])
                if look.get("teaser") and look["teaser"] != look["changes"]:
                    lines.insert(1, look["teaser"])
            if look["framing"] == "partial":
                lines.append("本图仅展示半身，未展示的鞋履不作推断。")
            parts.append("\n".join(lines))
        parts.append(
            "可以复用的方法：\n"
            + "\n".join(f"{i}. {s}" for i, s in enumerate(p["summary"]["points"], 1))
            + "\n"
            + p["summary"]["boundary"]
        )
    if p["closing"]:
        parts.append(p["closing"])
    lines = []
    for sid in used:
        s = sources[sid]
        line = f"{sid}：{s['credit']}"
        if s.get("url"):
            line += "\n" + s["url"]
        if s["kind"] == "generated":
            line += "（AI示意）"
        if s["processing"] not in ("无", "原图直接使用"):
            line += "；处理：" + s["processing"]
        lines.append(line)
    parts.append("图片来源：\n" + "\n".join(lines))
    if any(sources[s]["usage"] == "permission_not_verified" for s in used):
        parts.append("素材复用许可尚未核实；来源署名不代表已获授权。")
    if p["hashtags"]:
        parts.append(" ".join("#" + t for t in p["hashtags"]))
    return "\n\n".join(parts) + "\n"


def empty_output(path):
    path = path.resolve()
    if path.exists() and any(path.iterdir()):
        raise ValueError("Use a new empty output directory: " + str(path))
    path.mkdir(parents=True, exist_ok=True)
    return path


def comparison_module():
    spec = importlib.util.spec_from_file_location(
        "outfit_comparison", ROOT / "scripts/comparison.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build(input_path, output, browser_path=None, new_post=False):
    p = json.loads(input_path.read_text(encoding="utf-8"))
    if new_post:
        if "pages" not in p:
            raise ValueError("New outfit posts require functional pages")
        design = p.setdefault("design", {})
        design.setdefault("layout_intent", "subject")
        if not design.get("style"):
            raise ValueError(
                "New outfit posts require an explicit design.style: style_one or style_two"
            )
    if "pages" in p:
        from functional_pages import build as build_functional

        return build_functional(p, input_path, output, new_post=new_post)
    if "copy" in p:
        raise ValueError(
            "Copy-first creation uses the pages protocol; legacy templates remain for rebuilding old files"
        )
    images, sources, used, hashes, paths = validate(p, input_path.parent)
    # Generate before creating delivery files: a failed layout is never a partial album.
    comparison = p["content_template"] == "outfit_comparison"
    if comparison:
        pages = comparison_module().render_pages(p, sources, images, photo, footer, credits)
    elif p["content_template"] == "one_item_many_looks":
        spec = importlib.util.spec_from_file_location(
            "outfit_one_item", ROOT / "scripts/one_item.py"
        )
        one_item = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(one_item)
        pages = one_item.render_pages(
            p, sources, images, photo, swatches, footer, credits, scope, article
        )
    elif p["visual_template"] == "comic":
        pages = comic_pages(p, sources, images, browser_path)
    else:
        pages = [
            magazine_overview(p, g, sources, images, i) for i, g in enumerate(groups(p["looks"]), 1)
        ]
        pages += [magazine_detail(p, look, sources, images) for look in p["looks"]]
    if not comparison and (
        p["content_template"] != "one_item_many_looks" or p["summary_placement"] == "separate"
    ):
        pages.append(summary_page(p, sources, images))
    defaults = {
        "body": "Noto Sans SC",
        "display": "ZCOOL KuaiLe" if p["visual_template"] == "comic" else "Noto Serif SC",
    }
    defaults.update(p.get("fonts", {}))
    variables = "".join(f"--{k}:{json.dumps(v)};" for k, v in defaults.items())
    if p["visual_template"] == "comic":
        variables += "--paper:#fff7e6;--ink:#19191c;--accent:#e94f40;"
    variables += "".join(f"--{k}:{color(v)};" for k, v in p.get("palette", {}).items())
    css = (ROOT / "assets/magazine.css").read_text(encoding="utf-8") + "\n:root{" + variables + "}"
    if p["content_template"] == "one_item_many_looks":
        css += "\n" + (ROOT / "assets/one-item.css").read_text(encoding="utf-8")
        css += (
            "\n:root{"
            + "".join(f"--{k}:{color(v)};" for k, v in p.get("palette", {}).items())
            + "}"
        )
    if comparison:
        css += "\n" + (ROOT / "assets/comparison.css").read_text(encoding="utf-8")
        css += (
            "\n.cmp-page{"
            + "".join(f"--{k}:{color(v)};" for k, v in p.get("palette", {}).items())
            + "}"
        )
    css += "\n.comic-reason{position:absolute;left:62px;top:1165px;width:962px;background:var(--paper);padding:10px 12px;border:2px solid var(--ink);font-size:21px;line-height:1.45;min-height:72px}"
    css += "\n.comic-continuation{position:absolute;bottom:30px;right:50px;background:var(--paper);font:16px Arial,sans-serif;padding:3px}"
    doc = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    doc += (
        f'<meta name="outfit-version" content="{VERSION}"><meta name="outfit-renderer" content="html-screenshot"><title>{E(p["title"])}</title><style>{css}</style></head><body>'
        + "".join(pages)
        + "</body></html>"
    )
    output = empty_output(output)
    (output / "artwork.html").write_text(doc, encoding="utf-8")
    (output / "title.txt").write_text(p["title"] + "\n", encoding="utf-8")
    (output / "post.txt").write_text(caption(p, sources, used), encoding="utf-8")
    dump(output / "sources.json", [sources[s] | {"sha256": hashes[s]} for s in used])
    dump(output / "post.json", {k: v for k, v in p.items()})
    meta = {
        "version": VERSION,
        "contentTemplate": p["content_template"],
        "visualTemplate": p["visual_template"],
        "narrativeStructure": p["narrative_structure"],
        "lookIds": [look["id"] for look in p.get("looks", [])],
        "pageCount": len(pages),
        "renderer": "html-screenshot",
        "textEditable": True,
        "htmlSha256": digest(doc.encode()),
        "sourcePaths": paths,
        "sourceHashes": hashes,
    }
    if comparison:
        meta["comparisonIds"] = [g["id"] for g in p["comparisons"]]
        meta["optionIds"] = {g["id"]: [o["id"] for o in g["options"]] for g in p["comparisons"]}
    dump(output / "build.json", meta)
    return meta


def assemble(build_dir, export_dir, output):
    from PIL import Image

    m = json.loads((build_dir / "build.json").read_text(encoding="utf-8"))
    if m.get("copySha256"):
        import post_copy

        post_copy.verify_build(build_dir, m)
    r = json.loads((export_dir / "report.json").read_text(encoding="utf-8"))
    if (
        not r.get("ok")
        or r.get("inputSha256") != m["htmlSha256"]
        or len(r.get("pages", [])) != m["pageCount"]
    ):
        raise ValueError("Export must succeed and match this exact build; no stale or partial PNGs")
    if digest((build_dir / "artwork.html").read_bytes()) != m["htmlSha256"]:
        raise ValueError("Build artwork changed after export; rebuild and export again")
    for sid, path in m["sourcePaths"].items():
        if digest(Path(path).read_bytes()) != m.get("sourceHashes", {}).get(sid):
            raise ValueError(
                "Source image changed after build; rebuild/export before assembling: " + sid
            )
    pngs = []
    for i, page in enumerate(r["pages"], 1):
        if page.get("file") != f"page-{i:02d}.png":
            raise ValueError("Export pages are not sequential")
        file = export_dir / page["file"]
        with Image.open(file) as image:
            if image.size != (1080, 1440):
                raise ValueError("Expected actual 1080×1440 PNG: " + str(file))
        if digest(file.read_bytes()) != page.get("sha256"):
            raise ValueError("PNG changed after export: " + file.name)
        pngs.append(file)
    with zipfile.ZipFile(export_dir / "images.zip") as archive:
        if sorted(archive.namelist()) != [f.name for f in pngs] or any(
            archive.read(f.name) != f.read_bytes() for f in pngs
        ):
            raise ValueError("images.zip must contain the exact exported PNGs")
    preview = export_dir / "成品" / "图文.html"
    if r.get("previewSha256") and digest(preview.read_bytes()) != r["previewSha256"]:
        raise ValueError("Preview changed after export; re-export before assembling")
    output = empty_output(output)
    for name in ("title.txt", "post.txt", "sources.json", "post.json", "build.json"):
        shutil.copy2(build_dir / name, output / name)
    if (build_dir / "copy.json").exists():
        shutil.copy2(build_dir / "copy.json", output / "copy.json")
    for name in ("artwork.html", "images.zip", "report.json"):
        shutil.copy2(export_dir / name, output / name)
    for file in pngs:
        shutil.copy2(file, output / file.name)
    # Keep the internal content source rebuildable after moving the delivery folder.
    assets = output / "assets"
    assets.mkdir()
    post = json.loads((output / "post.json").read_text(encoding="utf-8"))
    mapped = {}
    for i, source in enumerate(post["sources"], 1):
        original = Path(m["sourcePaths"][source["id"]])
        target = assets / f"{i:02d}{original.suffix.lower()}"
        shutil.copy2(original, target)
        mapped[source["id"]] = str(target.relative_to(output))
        source["file"] = mapped[source["id"]]
    dump(output / "post.json", post)
    saved_sources = json.loads((output / "sources.json").read_text(encoding="utf-8"))
    for source in saved_sources:
        source["file"] = mapped[source["id"]]
    dump(output / "sources.json", saved_sources)
    title = (output / "title.txt").read_text(encoding="utf-8").strip()
    copy = (output / "post.txt").read_text(encoding="utf-8")
    copy_link = ""
    alternate_titles = ""
    material_label = "小红书爆款穿搭笔记 · " + {"style_one": "风格一", "style_two": "剪贴手账"}.get(
        m["visualTemplate"], m["visualTemplate"]
    )
    if (output / "copy.json").exists():
        manuscript = json.loads((output / "copy.json").read_text(encoding="utf-8"))
        copy_link = '<a href="copy.json">文案源文件</a>'
        if manuscript.get("title_alternatives"):
            alternate_titles = (
                "<details><summary>备选标题</summary><ul>"
                + "".join("<li>" + E(t) + "</li>" for t in manuscript["title_alternatives"])
                + "</ul></details>"
            )
        material_label = "小红书爆款穿搭笔记 · 标题、文案、话题与组图"
    sources = json.loads((output / "sources.json").read_text(encoding="utf-8"))
    source_html = "<ul>"
    for s in sources:
        credit = E(s["credit"])
        if s.get("url"):
            credit = (
                f'<a href="{E(s["url"])}" target="_blank" rel="noopener noreferrer">{credit}</a>'
            )
        source_html += f"<li>{E(s['id'])} · {credit} · {E(s['usage'])}<br>{E(s['processing'])}</li>"
    source_html += "</ul>"
    gallery = "".join(
        f'<figure><img src="data:image/png;base64,{base64.b64encode(f.read_bytes()).decode()}" alt="第{i}页"><figcaption>{i:02d} / {len(pngs):02d}</figcaption></figure>'
        for i, f in enumerate(pngs, 1)
    )
    ready = r.get("deliveryReady", False)
    status = (
        "字体与导出检查通过；请核对内容及素材使用范围。"
        if ready
        else "字体回退草稿：可评审排版，尚未达到模板字体要求。"
    )
    css = "body{margin:0;background:#f4f2ec;color:#202824;font:16px/1.7 system-ui,sans-serif}main{max-width:1180px;margin:auto;padding:48px 28px}h1{font-size:36px;line-height:1.3}h2{margin-top:36px}a{color:#276857}nav{display:flex;gap:20px;flex-wrap:wrap}.box{background:white;border:1px solid #dddacf;border-radius:14px;padding:24px;margin:24px 0}pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere;margin:0}.gallery{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}figure{margin:0}figure img{width:100%;height:auto;border-radius:4px}figcaption{font-size:14px;color:#59635c}li{margin:12px 0;overflow-wrap:anywhere}.status{color:#635c46}@media(max-width:650px){main{padding:24px 16px}h1{font-size:28px}.gallery{grid-template-columns:1fr}}"
    doc = f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)}</title><style>{css}</style></head><body><main><p>{E(material_label)}</p><h1>{E(title)}</h1>{alternate_titles}<p class="status">{E(status)}</p><nav><a href="images.zip">下载组图ZIP</a><a href="artwork.html">纯作品HTML</a><a href="title.txt">标题文本</a><a href="post.txt">正文文本</a>{copy_link}</nav><section class="box"><h2 style="margin-top:0">帖子文案</h2><pre>{E(copy)}</pre></section><h2>帖子组图</h2><div class="gallery">{gallery}</div><section class="box"><h2 style="margin-top:0">图片来源</h2>{source_html}</section></main></body></html>'
    (output / "index.html").write_text(doc, encoding="utf-8")
    if ready:
        from publish_images import publish

        if r.get("previewSha256"):
            publish(output, preview, pngs)
        else:
            from post_copy import preview_caption

            note = preview_caption(build_dir) if m.get("copySha256") else {"title": title}
            publish(output, output / "artwork.html", pngs, scene="穿搭", caption=note)
    return {"ok": True, "deliveryReady": ready, "pages": len(pngs), "output": str(output)}


def main():
    a = argparse.ArgumentParser(description=__doc__)
    mode = a.add_mutually_exclusive_group(required=True)
    mode.add_argument("--input", type=Path)
    mode.add_argument("--assemble", type=Path)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--export", type=Path)
    a.add_argument("--browser")
    a.add_argument(
        "--new-post",
        action="store_true",
        help="Apply the selected visual intent when creating a new note",
    )
    args = a.parse_args()
    if args.new_post and not args.input:
        a.error("--new-post requires --input")
    try:
        if args.assemble and not args.export:
            raise ValueError("--assemble requires --export")
        result = (
            assemble(args.assemble, args.export, args.output)
            if args.assemble
            else build(args.input.resolve(), args.output, args.browser, new_post=args.new_post)
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

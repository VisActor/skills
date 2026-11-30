"""Render outfit notes using a note-wide style and composable functional pages."""

from __future__ import annotations

import argparse
import base64
import copy
import io
import json
import math
from pathlib import Path

import build as common
import cover_design
import outfit_journal
import post_copy

ROOT = Path(__file__).resolve().parent.parent
CATALOG = json.loads((ROOT / "references/page-routing.json").read_text(encoding="utf-8"))
E = common.E


def route_plan(structure, style=None):
    if style not in CATALOG["styles"]:
        raise ValueError("Unknown outfit style: " + str(style))
    if structure not in CATALOG["narratives"]:
        raise ValueError(
            "Unknown narrative structure; preserve user outline instead of inventing an ID"
        )
    return {
        "narrative_structure": structure,
        "design": {"style": style},
        "pages": copy.deepcopy(CATALOG["narratives"][structure]["plan"]),
        "guidance": CATALOG["narratives"][structure]["guidance"],
        "status": "layout suggestion; content and images still required",
    }


def content(value, label, limit, optional=False):
    return common.text(value, label, limit, optional)


def unit_box(values, label):
    if (
        not isinstance(values, list)
        or len(values) != 4
        or any(type(v) not in (int, float) or not math.isfinite(v) for v in values)
    ):
        raise ValueError(label + ": expected [x,y,width,height] in normalized source coordinates")
    x, y, w, h = values
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > 1.000001 or y + h > 1.000001:
        raise ValueError(label + ": crop/subject must stay within the actual source")
    return values


def validate(post, sources, new_post=False):
    if new_post and not post.get("design", {}).get("style"):
        raise ValueError(
            "New outfit posts require an explicit design.style: style_one or style_two"
        )
    for key, limit in [("title", 60), ("intro", 2000 if post.get("copy") else 500)]:
        post[key] = content(post.get(key), key, limit)
    if not isinstance(post.get("pages"), list) or not 1 <= len(post["pages"]) <= 30:
        raise ValueError("Provide 1–30 actual functional pages")
    structure = post.get("narrative_structure")
    if structure and structure not in CATALOG["narratives"]:
        raise ValueError("Unknown narrative_structure; omit it for an explicit custom outline")
    intent = post.get("design", {}).get("layout_intent")
    if intent not in (None, "subject", "photo", "context"):
        raise ValueError("design.layout_intent must be subject, photo or context")
    if "style" in post.get("design", {}) and post["design"]["style"] not in CATALOG["styles"]:
        raise ValueError("design.style must be style_one or style_two")
    journal = post.get("design", {}).get("style") == "style_two"
    ids = set()
    used = []
    stages = []
    for page in post["pages"]:
        pid = content(page.get("id"), "page.id", 80)
        if pid in ids:
            raise ValueError("Duplicate page id: " + pid)
        ids.add(pid)
        kind = page.get("type")
        function = page.get("function", kind)
        if new_post and (kind == "summary" or function == "summary"):
            raise ValueError(
                f"{pid}: new outfit posts have no summary page; keep useful advice in the last content page notes or the caption"
            )
        spec = CATALOG["pages"].get(kind)
        if spec is None and not new_post:
            spec = CATALOG.get("legacy_pages", {}).get(kind)
        if spec is None:
            raise ValueError(f"Unknown page type {kind}")
        role = CATALOG["functions"].get(function) or (
            CATALOG.get("legacy_functions", {}).get(function) if not new_post else None
        )
        if not role or role["type"] != kind:
            raise ValueError(f"{pid}: incompatible page function {function} for {kind}")
        if function == "stage" and not page.get("time_label"):
            raise ValueError(f"{pid}: provide the actual time or stage label")
        if function == "result" and page.get("mode") != "before_after":
            raise ValueError(f"{pid}: result needs a verified before and after comparison")
        defaults = {
            "photo": {"overview": "collage", "breakdown": "polaroid"},
            "context": {"overview": "collage", "breakdown": "context"},
        }
        preferred = defaults.get(intent, {}).get(kind, spec["variants"][0])
        if journal:
            legacy = page.get("variant")
            if legacy and legacy not in (*spec["variants"], "journal_" + function):
                raise ValueError(f"{pid}: unsupported journal layout {legacy}")
            page["variant"] = "journal_" + function
            if page.get("focus_crop") is not None:
                unit_box(page["focus_crop"], "focus_crop")
        else:
            page.setdefault("variant", preferred)
            if (
                intent == "subject"
                and kind in ("overview", "breakdown")
                and page["variant"] != preferred
            ):
                raise ValueError(
                    f"{pid}: subject layout needs {preferred}. Prepare a transparent subject from the original photo."
                )
            if page["variant"] not in spec["variants"]:
                raise ValueError(pid + ": visual variant must belong to its page family")
        preserve = page.get("text_mode") == "preserve"
        page["title"] = content(page.get("title"), pid + ".title", 80 if preserve else 16)
        page["dek"] = content(page.get("dek", ""), pid + ".dek", 400 if preserve else 48, True)
        if (
            new_post
            and page is post["pages"][0]
            and (len(page["title"]) > 14 or len(page["dek"]) > 28)
        ):
            raise ValueError(
                pid
                + ": write a concise cover title (up to 14 characters) and one short subtitle (up to 28); keep the full detail in the caption or inner pages"
            )
        eyebrow_default = (
            ""
            if new_post and page is post["pages"][0]
            else (role["name"] if page.get("function") else "THE OUTFIT EDIT")
        )
        page["eyebrow"] = content(page.get("eyebrow", eyebrow_default), pid + ".eyebrow", 60, True)
        page["time_label"] = content(page.get("time_label", ""), pid + ".time_label", 25, True)
        if not isinstance(page.get("stages", []), list):
            raise ValueError("stages must be a list")
        if structure and not page.get("stages"):
            raise ValueError(pid + ": bind page content to its narrative stages")
        stages.extend(page.get("stages", []))
        if len(page.get("notes", [])) > 2:
            raise ValueError(pid + ": combine or continue long notes on another page")
        for note in page.get("notes", []):
            content(note.get("heading", ""), "note.heading", 14, True)
            content(note.get("text"), "note.text", 65)
        if set(page.get("stages", [])) & {
            "summary",
            "boundaries",
            "outcome",
            "recommendation",
            "result_check",
        }:
            if not page.get("notes") and not page.get("takeaway"):
                raise ValueError(
                    pid + ": closing/check stage needs real advice, boundary or outcome content"
                )

        def ref(sid):
            if sid not in sources:
                raise ValueError(pid + ": missing acquired image " + str(sid))
            used.append(sid)
            return sources[sid]

        def require_subject(source):
            if not (new_post and journal and intent == "subject"):
                return
            if source["presentation"] == "cutout" or source.get("asset_role") == "garment":
                return
            raise ValueError(
                f"{pid}: subject collage needs a transparent person before adding the paper edge"
            )

        if kind == "overview":
            looks = page.get("looks")
            limit = 6 if journal or page["variant"] == "collage" else 3
            if not isinstance(looks, list) or not 1 <= len(looks) <= limit:
                raise ValueError(
                    pid + f": overview supports 1–{limit} looks per page; continue for more"
                )
            flow = page.get("annotation_flow", "block")
            if flow not in ("block", "contour") or (
                flow == "contour" and not journal and page["variant"] != "stack"
            ):
                raise ValueError("annotation_flow contour belongs to stack overviews")
            for look in looks:
                source = ref(look.get("image"))
                require_subject(source)
                content(look.get("name"), "look.name", 80 if preserve else 10)
                content(
                    look.get("text", ""),
                    "look.text",
                    300 if preserve else (24 if flow == "contour" else 32),
                    True,
                )
                if look.get("text_side", "left") not in ("left", "right"):
                    raise ValueError("text_side must be left or right")
                if page["variant"] == "collage":
                    content(look.get("detail", ""), "look.detail", 45, True)
                if page["variant"] == "stack" and source["presentation"] != "cutout":
                    raise ValueError(
                        "Stack overview needs a transparent subject. Prepare and review the mask from the original photo."
                    )
            if page.get("cluster_titles") and not journal:
                count = min(len(looks), 3)
                if (
                    page["variant"] != "collage"
                    or not isinstance(page["cluster_titles"], list)
                    or len(page["cluster_titles"]) != count
                ):
                    raise ValueError(
                        "cluster_titles must match the collage paper clusters (up to three)"
                    )
                for value in page["cluster_titles"]:
                    content(value, "cluster_title", 14)
            content(page.get("takeaway", ""), "takeaway", 400 if preserve else 55, True)
        elif kind == "breakdown":
            source = ref(page.get("hero"))
            require_subject(source)
            if not journal and intent == "subject" and source["presentation"] != "cutout":
                raise ValueError(f"{pid}: subject breakdown needs a verified cutout of the hero")
            items = page.get("items")
            limit = 4 if page["variant"] in ("polaroid", "context") else 6
            if not isinstance(items, list) or not 1 <= len(items) <= limit:
                raise ValueError(
                    pid + f": this variant fits 1–{limit} items; continue instead of dropping items"
                )
            for item in items:
                content(item.get("name"), "item.name", 80 if preserve else 12)
                content(item.get("text"), "item.text", 300 if preserve else 28, preserve)
                if new_post and function in ("breakdown", "case"):
                    crop = item.get("crop")
                    if crop is not None:
                        unit_box(crop, "item.crop")
                    if (not crop and item.get("image") in (None, "", page["hero"])) or (
                        crop and crop[2] * crop[3] >= 0.90
                    ):
                        raise ValueError(
                            f"{pid} / {item['name']}: bind a measured hero detail crop [x,y,w,h] or a separate detail image"
                        )
                if item.get("image"):
                    s = ref(item["image"])
                    if s.get("look_id") and page.get("look_id") and s["look_id"] != page["look_id"]:
                        raise ValueError(pid + ": item belongs to a different look")
                if item.get("crop"):
                    if item.get("image") and item["image"] != page["hero"]:
                        raise ValueError("Detail crops must reference the hero image")
                    unit_box(item["crop"], "item.crop")
                match = item.get("match", "unverified")
                if match not in ("same_item", "similar", "unverified", "detail_crop"):
                    raise ValueError("Unknown item match relationship")
                if match == "same_item" and not item.get("identity_evidence"):
                    raise ValueError(
                        "same_item requires identity evidence; otherwise label as a reference"
                    )
            if page["variant"] == "context" and source["presentation"] != "photo":
                raise ValueError(
                    "Context-sensitive screenshots must retain the original photo/background"
                )
            if page.get("subject_box"):
                unit_box(page["subject_box"], "subject_box")
        elif kind == "summary":
            require_subject(ref(page.get("hero")))
            content(page.get("takeaway"), "takeaway", 400 if preserve else 55)
        elif kind == "annotation":
            ref(page.get("hero"))
            annotations = page.get("annotations")
            if not isinstance(annotations, list) or not 1 <= len(annotations) <= 4:
                raise ValueError(pid + ": annotate 1–4 meaningful locations")
            for note in annotations:
                content(note.get("title"), "annotation.title", 10)
                content(note.get("text"), "annotation.text", 32)
                target = note.get("target")
                label = note.get("label")
                if (
                    not isinstance(target, list)
                    or len(target) != 2
                    or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in target)
                ):
                    raise ValueError(
                        "Arrow target must reference normalized source-image coordinates"
                    )
                if not journal and (
                    not isinstance(label, list)
                    or len(label) != 2
                    or not 0 <= label[0] <= 0.77
                    or not 0.17 <= label[1] <= 0.75
                ):
                    raise ValueError("Label must stay within the poster body")
        else:
            for side in ("left", "right"):
                obj = page.get(side, {})
                ref(obj.get("image"))
                content(obj.get("label"), side + ".label", 14)
                content(obj.get("text", ""), side + ".text", 42, True)
            criteria = page.get("criteria", [])
            if len(criteria) > 2:
                raise ValueError("Use up to two comparison dimensions per page; continue for more")
            for row in criteria:
                for key, limit in [("dimension", 8), ("left", 22), ("right", 22)]:
                    content(row.get(key), "criterion." + key, limit)
            if page.get("mode", "choice") not in ("choice", "before_after"):
                raise ValueError("Comparison mode must be choice or before_after")
            if page.get("mode") == "before_after" and (
                not page.get("same_subject_evidence") or page.get("evidence_status") != "observed"
            ):
                raise ValueError(
                    "Before/after needs real corresponding subject evidence; without it show a proposal"
                )
            if page.get("mode") == "before_after" and any(
                sources[page[s]["image"]]["kind"] == "generated" for s in ("left", "right")
            ):
                raise ValueError("AI illustrations cannot prove an observed before/after result")
            if "verification" in page.get("stages", []) and page.get("mode") != "before_after":
                raise ValueError(
                    "Verification comparison needs observed before/after evidence; otherwise use a proposal annotation"
                )
        if kind in ("annotation", "breakdown") and "verification" in page.get("stages", []):
            if page.get("evidence_status") not in ("observed", "proposal"):
                raise ValueError("Verification must say observed or proposal")
    if structure:
        expected = CATALOG["narratives"][structure]["stages"]
        positions = [expected.index(s) if s in expected else -1 for s in stages]
        if -1 in positions or positions != sorted(positions) or set(stages) != set(expected):
            raise ValueError(
                "Narrative stages must be complete and ordered; merge stages in a page or repeat a stage across pages"
            )
    for design in [post.get("design", {})] + [p.get("design", {}) for p in post["pages"]]:
        if design.get("background", "plain") not in ("plain", "stripe", "grid", "paper"):
            raise ValueError("Unsupported background")
        for key in ("paper", "ink", "accent"):
            if key in design:
                common.color(design[key])
        if "cover" in design:
            if not isinstance(design["cover"], dict) or set(design["cover"]) - {
                "paper",
                "ink",
                "accent",
            }:
                raise ValueError("design.cover supports paper, ink and accent")
            for value in design["cover"].values():
                common.color(value)
        for key in ("body_font", "display_font"):
            if key in design:
                import re

                if not re.fullmatch(r"[\w -]{1,80}", design[key]):
                    raise ValueError("Use a plain font family name")
    common.finish_fields(post)
    return list(dict.fromkeys(used))


def image_tag(sid, sources, images, alt="", crop=None, cls="fp-photo"):
    data = images[sid]
    if crop:
        from PIL import Image, ImageOps

        # Source-space crop; do not regenerate an unseen garment.
        with Image.open(sources[sid]["_absolute_file"]) as im:
            im = ImageOps.exif_transpose(im).convert("RGBA")
            x, y, w, h = crop
            im = im.crop(
                (
                    round(x * im.width),
                    round(y * im.height),
                    round((x + w) * im.width),
                    round((y + h) * im.height),
                )
            )
            stream = io.BytesIO()
            im.save(stream, "PNG")
            data = "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode()
    return f'<img class="{cls}" src="{data}" alt="{E(alt)}" data-source-id="{E(sid)}" data-image-policy="raster">'


def fit_geometry(source, rect):
    x, y, w, h = rect
    g = source["_layout_geometry"]
    x0, y0, x1, y1 = g["box"]
    iw, ih = x1 - x0, y1 - y0
    scale = min(w / iw, h / ih)
    return x + (w - iw * scale) / 2, y + (h - ih * scale) / 2, scale, g


def project(source, target, rect):
    x, y, scale, g = fit_geometry(source, rect)
    u, v = target
    x0, y0, x1, y1 = g["box"]
    px = u * g["width"]
    py = v * g["height"]
    if not x0 <= px <= x1 or not y0 <= py <= y1:
        raise ValueError("Arrow points outside retained image area")
    return x + (px - x0) * scale, y + (py - y0) * scale


def arrow(start, end, ink):
    x, y = start
    tx, ty = end
    dx, dy = tx - x, ty - y
    c1 = (x + dx * 0.2 + 25, y + dy * 0.55)
    c2 = (x + dx * 0.7 - 18, y + dy * 0.85)
    angle = math.atan2(ty - c2[1], tx - c2[0])
    arms = [(tx - 26 * math.cos(angle + d), ty - 26 * math.sin(angle + d)) for d in (-0.48, 0.48)]
    path = f"M{x:.1f} {y:.1f} C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {tx:.1f} {ty:.1f}"
    return f'<path d="{path}" fill="none" stroke="{ink}" stroke-width="5" stroke-linecap="round"/><path d="M{arms[0][0]:.1f} {arms[0][1]:.1f} L{tx:.1f} {ty:.1f} L{arms[1][0]:.1f} {arms[1][1]:.1f}" fill="none" stroke="{ink}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>'


def header(page):
    stamp = f'<span class="fp-time">{E(page["time_label"])}</span>' if page["time_label"] else ""
    return f'<header class="fp-header"><p class="eyebrow">{E(page["eyebrow"])}{stamp}</p><h1 class="headline {"long" if len(page["title"]) > 12 else ""}">{E(page["title"])}</h1><p class="dek">{E(page["dek"])}</p></header>'


def notes(page):
    return (
        '<div class="fp-notes">'
        + "".join(
            f"<section><h2>{E(n.get('heading', ''))}</h2><p>{E(n['text'])}</p></section>"
            for n in page.get("notes", [])
        )
        + "</div>"
    )


def render_overview(page, sources, images, design):
    if page["variant"] == "collage":
        from cut_paper import render_collage

        header_space = (390 if len(page["title"]) > 8 else 280) if design.get("_cover") else 0
        return render_collage(page, images, design["background"], header_space=header_space)
    if page.get("annotation_flow") != "contour":
        cards = []
        for number, look in enumerate(page["looks"], 1):
            photo = image_tag(look["image"], sources, images, look["name"], cls="fp-cutout")
            cards.append(
                f'<figure class="look-column">{photo}<figcaption>'
                f"<span>LOOK {number:02}</span><b>{E(look['name'])}</b>"
                f"<p>{E(look.get('text', ''))}</p></figcaption></figure>"
            )
        takeaway = f'<p class="takeaway">{E(page["takeaway"])}</p>' if page.get("takeaway") else ""
        return '<div class="look-columns">' + "".join(cards) + "</div>" + takeaway
    n = len(page["looks"])
    layout = {
        1: [(315, 290, 450, 850)],
        2: [(85, 320, 390, 850), (570, 265, 405, 900)],
        3: [(55, 355, 350, 785), (355, 230, 405, 1030), (705, 565, 320, 690)],
    }[n]
    label_layout = {
        1: [(65, 550)],
        2: [(88, 260), (710, 1170)],
        3: [(60, 250), (775, 270), (75, 1140)],
    }[n]
    if design.get("_cover"):
        top = 380 if len(page["title"]) > 8 else 280
        scale = (1300 - top) / (1300 - 230)
        layout = [(x, top + (y - 230) * scale, w, h * scale) for x, y, w, h in layout]
        label_layout = [(x, top + (y - 230) * scale) for x, y in label_layout]
    contour = page.get("annotation_flow") == "contour"
    out = (
        ""
        if contour
        else '<p class="edge left">WARDROBE / STYLE / EVERYDAY</p><p class="edge right">THE OUTFIT EDIT / LOOKBOOK</p>'
    )
    for i, (look, box, label) in enumerate(zip(page["looks"], layout, label_layout), 1):
        x, y, w, h = box
        lx, ly = label
        out += (
            f'<figure class="fp-look" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;--tilt:{[-3, 2, -2, 3][i - 1]}deg">'
            + image_tag(look["image"], sources, images, look["name"], cls="fp-cutout")
            + f'<figcaption class="fp-look-number">{i:02d}</figcaption></figure>'
        )
        copy = "" if contour else f"<p>{E(look.get('text', ''))}</p>"
        out += f'<div class="overview-note" style="left:{lx}px;top:{ly}px"><span class="number">LOOK {i:02d}</span><b>{E(look["name"])}</b>{copy}</div>'
    if contour:
        from contour_type import render

        out += render(page, images, layout)
    if page.get("takeaway"):
        out += f'<p class="takeaway">{E(page["takeaway"])}</p>'
    return out


def render_breakdown(page, sources, images):
    variant = page["variant"]
    out = ""
    sid = page["hero"]
    if variant == "context":
        out += (
            '<div class="context-photo">'
            + image_tag(sid, sources, images, "保留背景的原始穿搭照片")
            + "</div>"
        )
    else:
        out += (
            '<figure class="fp-main">'
            + image_tag(sid, sources, images, "原始穿搭造型")
            + "</figure>"
        )
    for i, item in enumerate(page["items"]):
        side = "left" if i % 2 == 0 else "right"
        row = i // 2
        top = 270 + row * 320
        if variant == "polaroid":
            top = 325 + row * 545
        if variant == "context":
            top = (285 + row * 590) if side == "left" else (400 + row * 460)
        if variant == "context" and page.get("subject_box"):
            bx, by, bw, bh = page["subject_box"]
            sx, sy = project(sources[sid], [bx, by], (0, 230, 1080, 990))
            ex, ey = project(sources[sid], [bx + bw, by + bh], (0, 230, 1080, 990))
            cx = 48 if side == "left" else 802
            if min(cx + 230, ex) > max(cx, sx) and min(top + 310, ey) > max(top, sy):
                raise ValueError(
                    "Context side note would cover the supplied subject region; use another page/variant"
                )
        has_image = bool(item.get("image") or item.get("crop"))
        crop = item.get("crop")
        img = (
            image_tag(item.get("image", sid), sources, images, item["name"], crop, "detail-img")
            if has_image
            else ""
        )
        relation = (
            "原图局部"
            if crop
            else (
                "搭配参考"
                if item.get("image") and item.get("match", "unverified") != "same_item"
                else ""
            )
        )
        annotation = f'<span class="relation">{E(relation)}</span>' if relation else ""
        out += f'<figure class="fp-side {side} {"" if has_image else "text-only"}" style="top:{top}px;--tilt:{-5 if side == "left" else 5}deg"><span class="item-no">{i + 1:02d}</span>{img}<figcaption><h2>{E(item["name"])}</h2><p>{E(item["text"])}</p>{annotation}</figcaption></figure>'
    return out + notes(page)


def render_annotation(page, sources, images, design):
    sid = page["hero"]
    rect = (130, 255, 820, 1010)
    out = (
        '<figure class="annotation-photo">'
        + image_tag(sid, sources, images, "原始穿搭照片与局部标注")
        + "</figure>"
    )
    paths = ""
    if page.get("evidence_status") == "proposal":
        out += '<p class="proposal">调整建议 · 尚无调整后结果</p>'
    for note in page["annotations"]:
        x, y = note["label"][0] * 1080, note["label"][1] * 1440
        endpoint = project(sources[sid], note["target"], rect)
        start = (x + 235 if x < 540 else x, y + 75)
        paths += arrow(start, endpoint, design.get("accent", "#355f69"))
        out += f'<div class="fp-annotation-label" style="left:{x}px;top:{y}px" data-target="{endpoint[0]:.2f},{endpoint[1]:.2f}"><b>{E(note["title"])}</b><p>{E(note["text"])}</p></div>'
    out += f'<svg class="fp-arrows" viewBox="0 0 1080 1440" data-image-policy="decorative" data-image-reason="手绘曲线箭头指向原图归一化位置">{paths}</svg>'
    return out + notes(page)


def render_comparison(page, sources, images):
    out = '<div class="divider"></div><div class="versus">/</div>'
    for side in ("left", "right"):
        obj = page[side]
        out += (
            f'<figure class="compare-side {side}"><h2 class="side-label">{E(obj["label"])}</h2><div class="photo-wrap">'
            + image_tag(obj["image"], sources, images, obj["label"])
            + f"</div><figcaption>{E(obj.get('text', ''))}</figcaption></figure>"
        )
    out += '<div class="fp-criteria">'
    for row in page.get("criteria", []):
        out += f'<div class="criterion"><b>{E(row["dimension"])}</b><p>{E(row["left"])}</p><p>{E(row["right"])}</p></div>'
    return out + "</div>" + notes(page)


def caption(post, sources, used):
    if post.get("copy"):
        # Keep the authored post, not an automatically concatenated slide transcript.
        return post_copy.publish_text(post["copy"], sources, used)
    parts = [post["intro"]]
    for i, p in enumerate(post["pages"], 1):
        lines = [f"{i:02d}｜" + p["title"]]
        if p["time_label"]:
            lines.append(p["time_label"])
        if p["dek"]:
            lines.append(p["dek"])
        if p["type"] == "overview":
            lines += [v["name"] + "：" + v.get("text", "") for v in p["looks"]]
            lines += [v["name"] + "补充：" + v["detail"] for v in p["looks"] if v.get("detail")]
            if p.get("takeaway"):
                lines.append(p["takeaway"])
        elif p["type"] == "breakdown":
            for v in p["items"]:
                relation = (
                    "（原图局部）"
                    if v.get("crop")
                    else (
                        "（搭配参考）"
                        if v.get("image") and v.get("match", "unverified") != "same_item"
                        else ""
                    )
                )
                lines.append(v["name"] + relation + "：" + v["text"])
        elif p["type"] == "summary":
            lines.append(p["takeaway"])
        elif p["type"] == "annotation":
            if p.get("evidence_status") == "proposal":
                lines.append("以下为调整建议，尚无调整后结果。")
            lines += [v["title"] + "：" + v["text"] for v in p["annotations"]]
        else:
            lines += [p[s]["label"] + "：" + p[s].get("text", "") for s in ("left", "right")]
            lines += [
                r["dimension"] + "：" + r["left"] + " / " + r["right"]
                for r in p.get("criteria", [])
            ]
        lines += [n.get("heading", "") + "：" + n["text"] for n in p.get("notes", [])]
        parts.append("\n".join(lines))
    if post["closing"]:
        parts.append(post["closing"])
    source_lines = []
    for sid in used:
        s = sources[sid]
        line = f"{sid}：{s['credit']}"
        if s.get("url"):
            line += "\n" + s["url"]
        if s["kind"] == "generated":
            line += "（AI示意）"
        source_lines.append(line + "；" + s["processing"])
    parts.append("图片来源：\n" + "\n".join(source_lines))
    if any(sources[s]["usage"] == "permission_not_verified" for s in used):
        parts.append("素材复用许可尚未核实，署名不等于获得授权。")
    if post["hashtags"]:
        parts.append(" ".join("#" + x for x in post["hashtags"]))
    return "\n\n".join(parts) + "\n"


def build(post, input_path, output, new_post=False):
    if new_post and not post.get("design", {}).get("style"):
        raise ValueError(
            "New outfit posts require an explicit design.style: style_one or style_two"
        )
    manuscript = post_copy.bind(post)
    images, sources, hashes, paths = common.load_sources(post.get("sources"), input_path.parent)
    for sid in sources:
        sources[sid]["_absolute_file"] = paths[sid]
    used = validate(post, sources, new_post=new_post)
    post_copy.validate_pages(manuscript, post["pages"])
    journal = post.get("design", {}).get("style") == "style_two"
    if journal and post["design"].get("layout_intent") != "context":
        # Keep original assets for source-coordinate crops and annotations.
        sources = {sid: dict(source) for sid, source in sources.items()}
        for sid in used:
            source = sources[sid]
            source["_requires_sticker"] = source.get("asset_role") == "garment"
            if (
                source["presentation"] == "photo"
                and source.get("asset_role") in (None, "garment")
                and not source.get("paper_outline")
            ):
                sticker = outfit_journal.product_sticker(images[sid])
                if sticker:
                    source["_product_sticker"] = sticker
    design_settings = post.setdefault("design", {})
    selected_style = CATALOG["styles"].get(design_settings.get("style"), {})
    fallback = {
        "paper": selected_style.get("cover", "#FFFFFF"),
        "ink": selected_style.get("ink", "#202524"),
        "accent": selected_style.get("accent", "#355F69"),
    }
    fallback.update({k: v for k, v in design_settings.items() if k in fallback})
    first_design = post["pages"][0].get("design", {})
    # Existing explicit page colors remain usable; new automatic covers use a full paired palette.
    if not new_post or "cover" in first_design:
        fallback.update({k: v for k, v in first_design.items() if k in fallback})
    if "cover" in first_design:
        design_settings["cover"] = first_design["cover"]
    cover_colors = cover_design.resolve(design_settings, fallback, randomize=new_post)
    pages = []
    manifest = []
    for i, p in enumerate(post["pages"], 1):
        design = {"paper": "#fff", "ink": "#202524", "accent": "#355f69", "background": "plain"}
        selected = CATALOG["styles"].get(post.get("design", {}).get("style"))
        if selected:
            cover = p["type"] == "overview"
            design.update(
                paper=selected["cover"] if cover else selected["paper"],
                ink=selected["ink"],
                accent=selected["accent"],
                background="plain" if cover else "grid",
            )
        design.update(post.get("design", {}))
        design.update(p.get("design", {}))
        if i == 1:
            design.update(cover_colors)
            design["background"] = p.get("design", {}).get("background", "plain")
            design["_cover"] = True
        styles = "".join(
            f"--{k}:{v};" for k, v in design.items() if k in ("paper", "ink", "accent")
        )
        if i == 1:
            title_size = (116 if len(p["title"]) <= 8 else 96) if p["type"] == "overview" else 72
            styles += f"--cover-title-size:{title_size}px;"
            styles += "".join(
                f"--{key}:{value};"
                for key, value in cover_design.decoration_colors(cover_colors).items()
            )
        if "body_font" in design:
            styles += "--body:" + json.dumps(design["body_font"]) + ";"
        if "display_font" in design:
            styles += "--display:" + json.dumps(design["display_font"]) + ";"
        page_ids = []
        if p["type"] == "overview":
            page_ids = [v["image"] for v in p["looks"]]
        elif p["type"] == "comparison":
            page_ids = [p[s]["image"] for s in ("left", "right")]
        else:
            page_ids = [p["hero"]] + [v["image"] for v in p.get("items", []) if v.get("image")]
        credit = common.credits(post, sources, page_ids)
        if journal:
            function = p.get("function", p["type"])

            def image(sid, alt, crop=None):
                return image_tag(sid, sources, images, alt, crop)

            role = CATALOG["functions"].get(function) or CATALOG.get("legacy_functions", {}).get(
                function
            )
            pages.append(
                outfit_journal.render(
                    p, role["name"], i, len(post["pages"]), sources, image, credit, images
                )
            )
        else:
            if p["type"] == "overview":
                body = render_overview(p, sources, images, design)
            elif p["type"] == "breakdown":
                body = render_breakdown(p, sources, images)
            elif p["type"] == "annotation":
                body = render_annotation(p, sources, images, design)
            elif p["type"] == "summary":
                body = (
                    '<figure class="recap-look">'
                    + image_tag(p["hero"], sources, images, p["title"])
                    + '</figure><p class="recap-advice">'
                    + E(p["takeaway"])
                    + "</p>"
                    + notes(p)
                )
            else:
                body = render_comparison(p, sources, images)
            footer = f'<footer class="fp-footer"><span class="credit">{E(credit)}</span><span>{i:02d} / {len(post["pages"]):02d}</span></footer>'
            if p.get("evidence_status") == "proposal" and p["type"] == "breakdown":
                body += '<span class="fp-proposal-note">仅为方案 · 未验证效果</span>'
            pages.append(
                f'<article data-page data-page-id="{E(p["id"])}" data-function="{E(p.get("function", p["type"]))}" data-stages="{E(json.dumps(p.get("stages", [])))}" class="fp-page fp-{p["type"]} {p["variant"]} bg-{design["background"]}" style="{E(styles)}">'
                + header(p)
                + body
                + footer
                + "</article>"
            )
        if i == 1:
            import re

            pages[-1] = re.sub(r'(<article\b[^>]*class=")', r"\1cover-page ", pages[-1], count=1)
            if journal:
                pages[-1] = pages[-1].replace("<article ", f'<article style="{E(styles)}" ', 1)
        manifest.append(
            {
                "id": p["id"],
                "type": p["type"],
                "variant": p["variant"],
                "stages": p.get("stages", []),
                "imageIds": page_ids,
                **({"copyRefs": p["copy_refs"]} if manuscript else {}),
            }
        )
    if any(p.get("text_mode") == "preserve" for p in post["pages"]):
        preserved = []
        for markup, p in zip(pages, post["pages"]):
            if p.get("text_mode") == "preserve":
                import re

                markup = re.sub(r'(<article\b[^>]*class=")', r"\1preserve-script ", markup, count=1)
            preserved.append(markup)
        pages = preserved
    stylesheet = "outfit-journal.css" if journal else "functional-pages.css"
    css = (ROOT / "assets" / stylesheet).read_text(encoding="utf-8")
    if any(p.get("text_mode") == "preserve" for p in post["pages"]):
        css += "\n" + (ROOT / "assets/preserve-script.css").read_text(encoding="utf-8")
    css += "\n" + (ROOT / "assets/cover.css").read_text(encoding="utf-8")
    doc = (
        f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="outfit-version" content="{common.VERSION}"><meta name="outfit-renderer" content="html-screenshot"><title>{E(post["title"])}</title><style>{css}</style></head><body>'
        + "".join(pages)
        + "</body></html>"
    )
    output = common.empty_output(output)
    (output / "artwork.html").write_text(doc, encoding="utf-8")
    (output / "title.txt").write_text(post["title"] + "\n", encoding="utf-8")
    (output / "post.txt").write_text(caption(post, sources, used), encoding="utf-8")
    if manuscript:
        common.dump(output / "copy.json", manuscript)
    # Persist only used sources, making assembled delivery portable without unrelated assets.
    post["sources"] = [{k: v for k, v in sources[s].items() if k != "_absolute_file"} for s in used]
    common.dump(output / "post.json", post)
    common.dump(output / "sources.json", [s | {"sha256": hashes[s["id"]]} for s in post["sources"]])
    meta = {
        "version": common.VERSION,
        "contentTemplate": "functional_pages",
        "visualTemplate": "functional_pages",
        "narrativeStructure": post.get("narrative_structure"),
        "pageCount": len(pages),
        "pages": manifest,
        "renderer": "html-screenshot",
        "textEditable": True,
        "htmlSha256": common.digest(doc.encode()),
        "sourcePaths": {s: paths[s] for s in used},
        "sourceHashes": {s: hashes[s] for s in used},
    }
    meta["skill"] = "xiaohongshu-outfit-post"
    meta["coverDesign"] = {
        **cover_colors,
        "palette": design_settings.get("cover_palette"),
        "decoration": cover_design.decoration_colors(cover_colors),
        "titleContrast": round(
            cover_design.contrast(cover_colors["paper"], cover_colors["ink"]), 2
        ),
    }
    if post.get("design", {}).get("style"):
        meta["visualTemplate"] = post["design"]["style"]
    for entry, page in zip(manifest, post["pages"]):
        entry["function"] = page.get("function", page["type"])
    if post.get("design", {}).get("layout_intent"):
        meta["layoutIntent"] = post["design"]["layout_intent"]
    if manuscript:
        meta.update({"copyFirst": True, "copySha256": post_copy.fingerprint(manuscript)})
    common.dump(output / "build.json", meta)
    return meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", choices=CATALOG["narratives"], required=True)
    parser.add_argument("--style", choices=CATALOG["styles"], required=True)
    args = parser.parse_args()
    print(json.dumps(route_plan(args.route, args.style), ensure_ascii=False, indent=2))

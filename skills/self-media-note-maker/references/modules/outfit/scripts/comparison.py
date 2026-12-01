"""Outfit choices: grouped overview, whole-look pair, and item-swap detail."""

import html
import json
import math


def E(value):
    return html.escape(str(value), quote=True)


def validate(p, sources, hashes, text):
    groups = p.get("comparisons")
    if not isinstance(groups, list) or not 1 <= len(groups) <= 8:
        raise ValueError("comparisons requires 1–8 actual comparison groups")
    if p.get("looks") or p.get("summary"):
        raise ValueError(
            "Comparison uses comparisons and per-option advice; do not supply ignored looks/summary"
        )
    seen, used = set(), []

    def asset(sid, gid, oid=None):
        if sid not in sources:
            raise ValueError("Missing comparison image: " + str(sid))
        source = sources[sid]
        if source.get("comparison_id") != gid or source.get("option_id") != oid:
            raise ValueError(sid + ": comparison_id/option_id must match its content owner")
        used.append(sid)
        return source

    for n, group in enumerate(groups, 1):
        for key, limit in [("id", 80), ("name", 14), ("question", 28), ("conditions", 42)]:
            group[key] = text(group.get(key), "comparison." + key, limit)
        gid = group["id"]
        if gid in seen:
            raise ValueError("Duplicate comparison id: " + gid)
        seen.add(gid)
        mode = group.get("mode")
        if mode not in ("whole_look", "item_swap"):
            raise ValueError("Comparison mode must be whole_look or item_swap")
        evidence = group.get("evidence_mode")
        if evidence not in ("observed", "illustrative", "proposal") or (
            mode == "whole_look" and evidence == "proposal"
        ):
            raise ValueError("Use observed/illustrative; proposal is only for item_swap")
        dimensions = group.get("dimensions")
        if not isinstance(dimensions, list) or not 1 <= len(dimensions) <= 3:
            raise ValueError(gid + ": provide 1–3 shared comparison dimensions")
        dim_ids = []
        for dim in dimensions:
            dim["id"] = text(dim.get("id"), gid + ".dimension.id", 40)
            dim["label"] = text(dim.get("label"), gid + ".dimension.label", 6)
            dim_ids.append(dim["id"])
        if len(set(dim_ids)) != len(dim_ids):
            raise ValueError(gid + ": duplicate dimension id")
        options = group.get("options")
        if not isinstance(options, list) or not 2 <= len(options) <= (
            2 if mode == "whole_look" else 4
        ):
            raise ValueError(gid + ": whole_look needs two options; item_swap needs 2–4")
        group_sources = []
        if mode == "item_swap":
            base = group.get("base")
            if not isinstance(base, dict):
                raise ValueError(gid + ": item_swap requires a shared base outfit")
            for key, limit in [("invariant", 38), ("replace_item", 8), ("evidence_note", 180)]:
                base[key] = text(base.get(key), gid + ".base." + key, limit)
            if base.get("framing") not in ("full", "partial"):
                raise ValueError(gid + ": describe the actual base framing")
            asset(base.get("image"), gid)
            group_sources.append(base["image"])
        elif group.get("base"):
            raise ValueError(gid + ": whole_look does not use a shared base")
        option_ids, option_hashes = set(), set()
        for i, option in enumerate(options):
            for key, limit in [("id", 40), ("label", 10), ("when", 24), ("reason", 36)]:
                option[key] = text(option.get(key), gid + ".option." + key, limit)
            oid = option["id"]
            if oid in option_ids:
                raise ValueError(gid + ": duplicate option id")
            option_ids.add(oid)
            sid = option.get("image")
            asset(sid, gid, oid)
            if hashes[sid] in option_hashes:
                raise ValueError(gid + ": the same image cannot masquerade as different options")
            option_hashes.add(hashes[sid])
            group_sources.append(sid)
            image_type = option.get("image_type")
            allowed = (
                ("outfit",)
                if mode == "whole_look"
                else (("item",) if evidence == "proposal" else ("outfit", "detail"))
            )
            if image_type not in allowed:
                raise ValueError(
                    gid + ": image_type does not support the claimed comparison evidence"
                )
            if image_type == "outfit" and option.get("framing") not in ("full", "partial"):
                raise ValueError(gid + ": describe the actual option framing")
            if mode == "item_swap" and evidence != "proposal":
                option["evidence_note"] = text(
                    option.get("evidence_note"), gid + ".option.evidence_note", 180
                )
            findings = option.get("findings")
            if (
                not isinstance(findings, list)
                or [f.get("dimension_id") for f in findings] != dim_ids
            ):
                raise ValueError(
                    gid + ": options must compare the same dimensions in the same order"
                )
            for finding in findings:
                finding["text"] = text(finding.get("text"), gid + ".finding", 30)
            option["_letter"] = chr(65 + i)
        if evidence == "observed" and any(sources[s]["kind"] == "generated" for s in group_sources):
            raise ValueError(
                gid + ": generated images cannot claim observed replacement or real outfits"
            )
        group["_number"] = n
    for sid in used:
        if sources[sid].get("parent_id") and sources[sid]["parent_id"] not in sources:
            raise ValueError(sid + ": parent_id must reference an actual source")
    return list(dict.fromkeys(used))


def overview_groups(groups):
    count = math.ceil(len(groups) / 3)
    size, extra = divmod(len(groups), count)
    start = 0
    for i in range(count):
        end = start + size + (i < extra)
        yield groups[start:end]
        start = end


def evidence_label(group):
    return {
        "observed": "实图对比",
        "illustrative": "搭配示意",
        "proposal": "单品搭配方案 · 非替换实拍",
    }[group["evidence_mode"]]


def image_label(option):
    if option["image_type"] == "item":
        return "候选单品"
    if option["image_type"] == "detail":
        return "局部对照"
    return "半身参考" if option["framing"] == "partial" else "整套参考"


def page(kind, groups, body):
    ids = [g["id"] for g in groups]
    return f'<article data-page class="cmp-page {kind}" data-stage="choice" data-comparison-ids="{E(json.dumps(ids))}">{body}</article>'


def heading(p, group=None, part=""):
    if group:
        kicker = f"COMPARE {group['_number']:02d} / " + (
            "WHOLE LOOKS" if group["mode"] == "whole_look" else "ONE CHANGE"
        )
        title, subtitle = group["question"], group["name"] + (" · " + part if part else "")
    else:
        kicker, title, subtitle = "OUTFIT CHOICES", p["cover"]["title"], p["cover"]["subtitle"]
    return f'<header class="cmp-heading"><p class="cmp-kicker">{E(kicker)}</p><h1 class="headline">{E(title)}</h1><p class="cmp-subtitle">{E(subtitle)}</p></header>'


def advice(option):
    return f'<section class="cmp-advice" data-stage="recommendation"><h2>{option["_letter"]} · {E(option["when"])}</h2><p>{E(option["reason"])}</p></section>'


def render_pages(p, sources, images, photo, footer, credits):
    pages = []
    groups = p["comparisons"]
    # Single group goes straight to detail. Overview always keeps groups intact.
    if len(groups) > 1:
        for number, batch in enumerate(overview_groups(groups), 1):
            body = heading(p) + f'<div class="cmp-overview-grid count-{len(batch)}">'
            used = []
            for group in batch:
                body += f'<section class="cmp-overview-group" data-comparison-id="{E(group["id"])}"><div class="cmp-group-copy"><b>{group["_number"]:02d}</b><h2>{E(group["name"])}</h2><p>{E(group["question"])}</p><small>{E(evidence_label(group))}</small></div>'
                body += f'<div class="cmp-pairs options-{len(group["options"])}">'
                for option in group["options"]:
                    used.append(option["image"])
                    body += f'<figure data-option-id="{E(option["id"])}">' + photo(
                        option["image"], sources, images, option["label"]
                    )
                    body += f"<figcaption><b>{option['_letter']}</b> {E(option['label'])}</figcaption></figure>"
                body += "</div></section>"
            body += "</div>" + footer(credits(p, sources, used), f"对比总览 {number:02d}")
            pages.append(page("cmp-overview", batch, body))

    for group in groups:
        options = group["options"]
        chunks = (
            [options]
            if group["mode"] == "whole_look"
            else [options[i : i + 2] for i in range(0, len(options), 2)]
        )
        for part, chunk in enumerate(chunks, 1):
            body = heading(p, group, f"{part}/{len(chunks)}" if len(chunks) > 1 else "")
            body += f'<p class="cmp-conditions">{E(group["conditions"])}<span>{E(evidence_label(group))}</span></p>'
            used = [o["image"] for o in chunk]
            if group["mode"] == "whole_look":
                body += '<div class="cmp-whole-media">'
                for option in chunk:
                    body += f'<figure data-option-id="{E(option["id"])}"><h2><b>{option["_letter"]}</b> {E(option["label"])}</h2>'
                    body += (
                        photo(option["image"], sources, images, option["label"])
                        + f"<figcaption>{E(image_label(option))}</figcaption></figure>"
                    )
                body += '</div><section class="cmp-matrix" data-stage="comparison">'
                for i, dim in enumerate(group["dimensions"]):
                    body += f'<div class="cmp-matrix-row"><h3>{E(dim["label"])}</h3>'
                    body += (
                        "".join(
                            f'<p data-option-id="{E(o["id"])}">{E(o["findings"][i]["text"])}</p>'
                            for o in chunk
                        )
                        + "</div>"
                    )
                body += (
                    '</section><div class="cmp-advice-pair">'
                    + "".join(advice(o) for o in chunk)
                    + "</div>"
                )
            else:
                base = group["base"]
                used.insert(0, base["image"])
                body += (
                    f'<div class="cmp-swap-layout count-{len(chunk)}"><figure class="cmp-base"><div class="cmp-base-image">'
                    + photo(base["image"], sources, images, "基础穿搭")
                    + "</div>"
                )
                body += f"<figcaption><h2>只换 · {E(base['replace_item'])}</h2><p>保持：{E(base['invariant'])}</p><small>{'半身参考' if base['framing'] == 'partial' else '基础穿搭'}</small></figcaption></figure>"
                for i, option in enumerate(chunk):
                    body += f'<section class="cmp-option slot-{i}" data-option-id="{E(option["id"])}"><h2><b>{option["_letter"]}</b> {E(option["label"])}</h2><div class="cmp-option-image">'
                    body += (
                        photo(option["image"], sources, images, option["label"])
                        + f'</div><p class="cmp-image-label">{E(image_label(option))}</p><dl data-stage="comparison">'
                    )
                    for dim, finding in zip(group["dimensions"], option["findings"]):
                        body += f"<dt>{E(dim['label'])}</dt><dd>{E(finding['text'])}</dd>"
                    body += "</dl>" + advice(option) + "</section>"
                body += "</div>"
            body += footer(
                credits(p, sources, used),
                f"对比 {group['_number']:02d}"
                + (f" · {part}/{len(chunks)}" if len(chunks) > 1 else ""),
            )
            pages.append(
                page("cmp-whole" if group["mode"] == "whole_look" else "cmp-swap", [group], body)
            )
    return pages


def caption_parts(p):
    parts = [p["intro"]]
    for group in p["comparisons"]:
        lines = [
            f"{group['_number']:02d}｜{group['question']}",
            "比较条件：" + group["conditions"],
            evidence_label(group),
        ]
        if group["mode"] == "item_swap":
            lines += [
                "只替换：" + group["base"]["replace_item"],
                "保持不变：" + group["base"]["invariant"],
            ]
        for option in group["options"]:
            lines += [f"{option['_letter']}｜{option['label']}（{image_label(option)}）"]
            lines += [
                dim["label"] + "：" + finding["text"]
                for dim, finding in zip(group["dimensions"], option["findings"])
            ]
            lines += ["选择建议：" + option["when"] + "；" + option["reason"]]
        parts.append("\n".join(lines))
    return parts

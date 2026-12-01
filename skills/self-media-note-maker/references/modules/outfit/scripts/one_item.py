"""Editable one-item/many-looks editorial HTML; only subject assets are raster."""

import html
import math


def E(value):
    return html.escape(str(value), quote=True)


def cover_groups(looks):
    """Balance 2–4 looks around the shared item without dropping looks."""
    count = math.ceil(len(looks) / 4)
    size, extra = divmod(len(looks), count)
    start = 0
    for i in range(count):
        end = start + size + (i < extra)
        yield looks[start:end]
        start = end


def detail_chunks(look):
    """Conservative row-space estimate; dense copy continues without shrinking type."""
    core = next(item for item in look["items"] if item.get("core"))
    others = [item for item in look["items"] if not item.get("core")]

    def height(item):
        if item.get("image"):
            return (
                48 + math.ceil(len(item["name"]) / 9) * 37 + math.ceil(len(item["role"]) / 11) * 35
            )
        return 48 + math.ceil(len(item["name"]) / 13) * 44 + math.ceil(len(item["role"]) / 16) * 38

    chunks, current, used = [], [core], height(core)
    for item in others:
        cost = height(item)
        if used + cost > 600 and len(current) > 1:
            chunks.append(current)
            current = [core]
            used = height(core)
        current.append(item)
        used += cost
    chunks.append(current)
    return chunks


def render_pages(p, sources, images, photo, swatches, footer, credits, scope, article):
    core = p["core_item"]
    pages = []
    evidence = (
        "同款设计 · AI 穿搭示意"
        if core["evidence_mode"] == "illustrative"
        else "同一件单品 · 多种搭法"
    )
    for group_number, looks in enumerate(cover_groups(p["looks"]), 1):
        body = '<header class="oi-heading"><p class="oi-kicker">ONE PIECE / MANY WAYS</p>'
        body += f'<h1 class="headline">{E(p["cover"]["title"])}</h1><p class="oi-subtitle">{E(p["cover"]["subtitle"])}</p></header>'
        body += f'<div class="oi-orbit count-{len(looks)}"><figure class="oi-core" data-core-item-id="{E(core["id"])}">'
        body += photo(core["image"], sources, images, core["name"])
        body += f"<figcaption><small>THE CONSTANT</small><h2>{E(core['name'])}</h2><p>{E(core['invariant'])}</p></figcaption></figure>"
        for slot, look in enumerate(looks):
            body += f'<figure class="oi-look pos-{slot}" data-look-id="{E(look["id"])}">'
            body += photo(look["hero"], sources, images, scope(look, sources))
            body += f"<figcaption><b>{look['_number']:02d}</b><span><h2>{E(look['name'])}</h2><p>{E(look.get('cover_note', look['name']))}</p></span></figcaption></figure>"
        body += '</div><p class="oi-cover-note">' + E(evidence) + "</p>"
        body += footer(
            credits(p, sources, [core["image"]] + [look["hero"] for look in looks]),
            f"搭法总览 {group_number:02d}",
        )
        pages.append(article("oi-cover", "overview", [look["id"] for look in looks], body))

    details = [
        (look, items, part, len(chunks))
        for look in p["looks"]
        for chunks in [detail_chunks(look)]
        for part, items in enumerate(chunks, 1)
    ]
    for index, (look, visible_items, part, parts) in enumerate(details):
        last = index == len(details) - 1 and p["summary_placement"] == "last_detail"
        n = look["_number"]
        body = f'<header class="oi-detail-heading"><p class="oi-kicker">LOOK {n:02d} / ONE PIECE, MANY WAYS</p><h1><em>{n:02d}</em><span class="headline">{E(look["name"])}</span></h1><p>{E(look["occasion"])}</p></header>'
        body += f'<div class="oi-change"><span>不变 · {E(core["name"])}</span><p>变化 · {E(look["changes"])}</p></div>'
        body += f'<div class="oi-breakdown"><div class="oi-items count-{len(visible_items)}">'
        for item in visible_items:
            sid = item.get("image")
            body += (
                '<figure class="oi-item'
                + (" oi-text-item" if not sid else "")
                + '" data-core="'
                + str(bool(item.get("core"))).lower()
                + '">'
            )
            if sid:
                body += (
                    '<div class="oi-item-image">'
                    + photo(sid, sources, images, item["name"])
                    + "</div>"
                )
            body += f'<figcaption><p class="oi-item-label">{"KEEP / 保持" if item.get("core") else "CHANGE / 变化"}</p><h2>{E(item["name"])}</h2><p>{E(item["role"])}</p></figcaption></figure>'
        body += '</div><figure class="oi-full-look" data-look-id="' + E(look["id"]) + '">'
        body += photo(look["hero"], sources, images, scope(look, sources))
        body += "<figcaption>" + E(scope(look, sources)) + "</figcaption></figure></div>"
        body += (
            '<section class="oi-reason"><div><p class="oi-kicker">COLOR PALETTE</p>'
            + swatches(look, "detail-swatches")
            + "</div>"
        )
        body += f"<div><h2>这套为什么成立</h2><p>{E(look['reason'])}</p></div></section>"
        if last:
            body += (
                '<section class="oi-reuse" data-stage="summary"><h2>'
                + E(p["summary"]["title"])
                + "</h2><div>"
            )
            body += "".join("<p>" + E(s) + "</p>" for s in p["summary"]["points"])
            body += '<p class="oi-boundary">' + E(p["summary"]["boundary"]) + "</p></div></section>"
        ids = [look["hero"]] + [i["image"] for i in visible_items if i.get("image")]
        label = f"LOOK {n:02d} / {len(p['looks']):02d}"
        if parts > 1:
            label += f" · 拆解 {part}/{parts}"
        body += footer(credits(p, sources, ids), label)
        pages.append(
            article("oi-detail" + (" with-reuse" if last else ""), "item", [look["id"]], body)
        )
    return pages

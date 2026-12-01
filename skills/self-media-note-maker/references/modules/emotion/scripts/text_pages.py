"""Page roles shared by illustration notes and text collections."""

import html

EXCERPT = ("文字摘录", "单独呈现一段值得停下来读的文字。")
TEXT_LIMITS = {"text": 180, "source": 48, "title": 32}


def is_text_cover(page, layout):
    return page["type"] == "resonance" and (
        page.get("variant") == "text" or getattr(layout, "TEXT_ONLY", False)
    )


def fields_for(page, layout):
    backdrop = (
        ["background_image"]
        if getattr(layout, "TEXT_ONLY", False) and page.get("background_image")
        else []
    )
    if is_text_cover(page, layout):
        return ["title", *backdrop]
    if page["type"] != "excerpt":
        return [*layout.FIELDS[page["type"]], *backdrop]
    fields = ["text", *backdrop]
    if page.get("source"):
        fields.append("source")
    if page.get("image"):
        if getattr(layout, "TEXT_ONLY", False):
            raise ValueError("纸上手写的背景图请使用 background_image。")
        fields.append("image")
    return fields


def text_body(page, index, data):
    def words(key, tag):
        value = html.escape(page[key])
        return (
            f'<{tag} class="words sheet-{key}" data-bind="pages.{index}.{key}" '
            f'data-limit="{TEXT_LIMITS[key]}">{value}</{tag}>'
        )

    if page["type"] == "resonance":
        return (
            '<div class="text-area"><div class="inscription">'
            + words("title", "h1")
            + "</div></div>"
        )
    source = words("source", "cite") if page.get("source") else ""
    picture = ""
    if page.get("image"):
        key = page["image"]
        asset = data["assets"][key]
        picture = (
            f'<img class="excerpt-art art" data-asset="{html.escape(key)}" '
            f'src="{html.escape(asset["src"])}" alt="{html.escape(asset["alt"])}">'
        )
    return (
        picture
        + '<div class="text-area"><div class="inscription">'
        + words("text", "p")
        + source
        + "</div></div>"
    )

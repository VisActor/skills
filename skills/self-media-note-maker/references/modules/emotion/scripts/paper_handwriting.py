import html

from text_pages import EXCERPT, TEXT_LIMITS, text_body

LABEL = "纸上手写"
TEXT_ONLY = True
FUNCTIONS = {
    "resonance": ("共鸣引入", "用一句读者可能对自己说过的话开篇。"),
    "scene": ("情境推进", "前后两个动作，让读者看见这一刻发生了什么。"),
    "metaphor": ("隐喻解释", "先写眼前的物象，再借它说出心里的感受。"),
    "contrast": ("转折对照", "对照两段心声，找出同一件事在前后的差别。"),
    "closure": ("情绪收束", "用一个小动作回应开头，给余下的感受留白。"),
    "excerpt": EXCERPT,
}
FIELDS = {
    "resonance": ("title",),
    "scene": ("moment", "next_moment"),
    "metaphor": ("observation", "meaning"),
    "contrast": ("before_label", "before", "after_label", "after"),
    "closure": ("action", "echo"),
    "excerpt": ("text",),
}
LIMITS = {
    **TEXT_LIMITS,
    "moment": 48,
    "next_moment": 48,
    "observation": 36,
    "meaning": 60,
    "before_label": 10,
    "before": 48,
    "after_label": 10,
    "after": 48,
    "action": 40,
    "echo": 48,
}


def page_body(page, index, data):
    kind = page["type"]
    if kind in ("resonance", "excerpt"):
        return text_body(page, index, data)

    def words(field, css):
        return (
            f'<p class="words {css}" data-bind="pages.{index}.{field}" '
            f'data-limit="{LIMITS[field]}">{html.escape(page[field])}</p>'
        )

    if kind == "scene":
        body = words("moment", "sheet-text") + words("next_moment", "following")
    elif kind == "metaphor":
        body = words("observation", "sheet-title") + words("meaning", "interpretation")
    elif kind == "contrast":
        body = "".join(
            '<div class="entry">'
            + words(key + "_label", "when")
            + words(key, "sheet-text")
            + "</div>"
            for key in ("before", "after")
        )
    else:
        body = words("action", "sheet-text") + words("echo", "afterthought")
    return '<div class="text-area"><div class="inscription">' + body + "</div></div>"

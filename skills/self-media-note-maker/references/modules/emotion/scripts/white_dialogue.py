import html

from text_pages import EXCERPT

LABEL = "A · 留白对话漫画"
FUNCTIONS = {
    "excerpt": EXCERPT,
    "resonance": ("共鸣引入", "单幅场景＋一句内心话，让读者认出自己的情绪。"),
    "scene": ("情境推进", "上下双格，用动作和对白推进一个小事件。"),
    "metaphor": ("隐喻解释", "用一幅具体画面，解释一种抽象感受。"),
    "contrast": ("转折对照", "保持同一情境，展示两种理解或回应。"),
    "closure": ("情绪收束", "回到日常小动作，给情绪留一个出口。"),
}
FIELDS = {
    "resonance": ("title", "thought", "caption", "image"),
    "scene": (
        "top_caption",
        "top_thought",
        "top_image",
        "left_dialogue",
        "right_dialogue",
        "bottom_image",
    ),
    "metaphor": ("title", "metaphor_label", "caption", "image"),
    "contrast": ("title", "left_quote", "right_quote", "left_image", "right_image", "caption"),
    "closure": ("title", "image", "caption"),
}
LIMITS = {
    "title": 32,
    "caption": 50,
    "thought": 24,
    "top_caption": 30,
    "top_thought": 24,
    "left_dialogue": 22,
    "right_dialogue": 35,
    "metaphor_label": 10,
    "left_quote": 32,
    "right_quote": 32,
}


def illustrated_body(i, p, data):
    def words(field, cls=None, tag="p"):
        return f'<{tag} class="words {cls or field.replace("_", "-")}" data-bind="pages.{i}.{field}" data-limit="{LIMITS[field]}">{html.escape(p[field])}</{tag}>'

    def art(field, cls):
        key = p[field]
        a = data["assets"][key]
        return f'<img class="art {cls}" data-asset="{html.escape(key)}" src="{html.escape(a["src"])}" alt="{html.escape(a["alt"])}">'

    def stem(cls=""):
        return f'<svg aria-hidden="true" class="stem {cls}" viewBox="0 0 44 66"><path d="M27 5 Q20 32 9 57"/></svg>'

    kind = p["type"]
    if kind == "resonance":
        body = (
            words("title", tag="h1")
            + words("thought")
            + stem()
            + art("image", "hero")
            + words("caption")
        )
    elif kind == "scene":
        body = (
            '<div class="panel panel-top">'
            + words("top_caption")
            + art("top_image", "top-art")
            + words("top_thought")
            + stem("top-stem")
            + "</div>"
        )
        body += (
            '<div class="panel panel-bottom">'
            + words("left_dialogue")
            + words("right_dialogue")
            + art("bottom_image", "bottom-art")
            + stem("left-stem")
            + stem("right-stem")
            + "</div>"
        )
    elif kind == "metaphor":
        body = (
            words("title", tag="h2")
            + art("image", "hero")
            + words("metaphor_label")
            + words("caption")
        )
    elif kind == "contrast":
        body = words("title", tag="h2") + '<div class="compare">'
        for side in ("left", "right"):
            body += (
                '<div class="compare-panel">'
                + words(side + "_quote", "quote")
                + art(side + "_image", "comparison-art")
                + "</div>"
            )
        body += "</div>" + words("caption")
    else:
        body = words("title", tag="h2") + art("image", "hero") + words("caption")
    return body

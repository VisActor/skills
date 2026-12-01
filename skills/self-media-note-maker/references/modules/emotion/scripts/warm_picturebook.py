import html

from text_pages import EXCERPT

LABEL = "B · 温暖生活绘本"
FUNCTIONS = {
    "excerpt": EXCERPT,
    "resonance": ("情境封面", "用一个具体动作带出主题。"),
    "scene": ("生活片段", "镜头拉远一点，看见人物平常是怎么过的。"),
    "metaphor": ("物件隐喻", "人物暂时离开镜头，让一件生活物品替她说话。"),
    "contrast": ("心态变化", "同一位置、同一视角，只改变物件和动作。"),
    "closure": ("小行动收束", "回到人物身上，用一个小动作结束故事。"),
}
FIELDS = {
    kind: ("title", "caption", "image") for kind in ("resonance", "scene", "metaphor", "closure")
}
FIELDS["contrast"] = ("title", "before", "after", "before_image", "after_image")
LIMITS = {"title": 30, "caption": 65, "before": 32, "after": 32}


def illustrated_body(i, p, data):
    def words(field, cls=None, tag="p"):
        return f'<{tag} class="words {cls or field.replace("_", "-")}" data-bind="pages.{i}.{field}" data-limit="{LIMITS[field]}">{html.escape(p[field])}</{tag}>'

    def art(field, cls):
        key = p[field]
        a = data["assets"][key]
        return f'<img class="art {cls}" data-asset="{html.escape(key)}" src="{html.escape(a["src"])}" alt="{html.escape(a["alt"])}">'

    kind = p["type"]
    if kind == "contrast":
        body = words("title", tag="h2")
        for side in ("before", "after"):
            body += art(side + "_image", side + "-image") + words(side)
    else:
        body = art("image", "scene-art") + words("title", tag="h2") + words("caption")
    return body

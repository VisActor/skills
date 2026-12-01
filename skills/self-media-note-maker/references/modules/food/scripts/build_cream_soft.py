"""Build food functional pages with the cream soft-shadow templates."""

import argparse
import hashlib
import html
import json
import math
import re
import shutil
from collections import OrderedDict
from pathlib import Path

from food_common import icon as diagram
from food_common import require_empty_output
from layout_density import decorate
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "assets/cream-soft/templates"
FUNCTIONS = {
    "overview": "成品总览",
    "ingredients": "备料清单",
    "steps": "步骤操作",
    "detail": "细节标注",
    "comparison": "对比选择",
    "meal-plan": "餐单计划",
}
ICONS = {
    "overview": '<path d="M9 11c-5-1-6-8 0-9 2-5 9-5 11 0 6-1 7 8 1 9v11H9zM9 17h12" transform="translate(1 2)"/>',
    "ingredients": '<path d="M5 12h22l-3 14H8zM10 12l5-9m3 9 5-9M12 17v5m8-5v5"/>',
    "steps": '<path d="M7 3v9m4-9v9m-8-9v9q0 5 8 5v12M24 3q-7 8-2 14h4V3h-2zm2 14v12"/>',
    "detail": '<circle cx="14" cy="13" r="9"/><path d="m21 20 8 9M10 13h8m-4-4v8"/>',
    "comparison": '<path d="M7 8h20m-5-5 5 5-5 5M25 24H5m5-5-5 5 5 5"/>',
    "meal-plan": '<rect x="4" y="6" width="24" height="23" rx="5"/><path d="M10 3v6m12-6v6M4 13h24m-17 6h1m7 0h1m-9 5h1m7 0h1"/>',
    "check": '<path d="m6 16 6 6L27 7"/>',
    "leaf": '<path d="M5 25C2 12 15 3 28 4c-1 15-11 24-23 21zm1 0 15-15"/>',
    "bowl": '<path d="M3 15h26c-1 9-7 13-13 13S4 24 3 15zm7-4q-4-5 0-8m7 8q-4-5 0-8m7 8q-4-5 0-8"/>',
}


def E(v):
    return html.escape(str(v), quote=True)


def need(obj, key):
    if not isinstance(obj, dict):
        raise ValueError(f"{key}: expected an object containing this field; provide a JSON object")
    v = obj.get(key)
    if v is None or v == "" or v == []:
        raise ValueError("Required field: " + key)
    return v


def limit(values, lo, hi, name):
    if not isinstance(values, list):
        raise ValueError(f"{name}: must be an array; provide {lo}–{hi} entries in []")
    if len(values) < lo:
        raise ValueError(
            f"{name}: missing entries; add {lo}–{hi} valid entries"
            + (" with src, source and alt" if "photos" in name else "")
        )
    if len(values) > hi:
        raise ValueError(
            f"{name}: {len(values)} entries exceed {hi}; split over-capacity content into continuation pages"
        )


def icon(name):
    return '<svg viewBox="0 0 32 32" aria-hidden="true">' + ICONS[name] + "</svg>"


class Builder:
    def __init__(self, inp, out):
        self.data = json.loads(inp.read_text())
        self.base = inp.parent
        self.out = out
        self.images = {}
        self.fallbacks = []
        for k in ("title", "body", "pages"):
            need(self.data, k)
        limit(self.data["pages"], 1, 60, "pages")
        for i, page in enumerate(self.data["pages"]):
            if not isinstance(page, dict):
                raise ValueError(
                    f"pages[{i}]: provide a page object containing type, title and page-specific fields"
                )
        if not isinstance(self.data.get("tags"), list) or not isinstance(
            self.data.get("sources"), list
        ):
            raise ValueError(
                "tags and sources must be arrays; use [] when no tags or external sources apply"
            )
        require_empty_output(out)
        (out / "assets/photos").mkdir(parents=True, exist_ok=True)
        (out / "assets/design").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "assets/cream-soft/style.css", out / "assets/design/style.css")

    def image(self, item, contain=False):
        if not isinstance(item, dict):
            raise ValueError(
                "photo: provide an object with src, source and alt; omit an optional photo instead of using null"
            )
        focal = item.get("focalPoint", [0.5, 0.5])
        if (
            not isinstance(focal, list)
            or len(focal) != 2
            or any(
                isinstance(x, bool)
                or not isinstance(x, (int, float))
                or not math.isfinite(x)
                or not 0 <= x <= 1
                for x in focal
            )
        ):
            raise ValueError(
                "photo.focalPoint: provide [x, y] with two finite numbers in 0..1, for example [0.5, 0.5]; correct it or omit focalPoint for centre placement"
            )
        src = (self.base / need(item, "src")).resolve()
        need(item, "source")
        need(item, "alt")
        if src.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            raise ValueError("Unsupported photo format")
        with Image.open(src) as im:
            im.verify()
        dest = (
            self.out
            / "assets/photos"
            / (hashlib.sha256(src.read_bytes()).hexdigest()[:12] + src.suffix.lower())
        )
        if src != dest:
            shutil.copyfile(src, dest)
        rel = str(dest.relative_to(self.out))
        self.images[item["src"]] = rel
        if contain:
            focal = [0.5, 0.5]
        return (
            '<img src="'
            + E(rel)
            + '" alt="'
            + E(item["alt"])
            + '" style="object-fit:'
            + ("contain" if contain else "cover")
            + ";object-position:"
            + str(focal[0] * 100)
            + "% "
            + str(focal[1] * 100)
            + '%">'
        )

    def visual(self, item, step=False):
        if item.get("image"):
            return self.image(item["image"])
        reason = item.get("imageFallback")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(
                "缺少实物照片：先使用用户图片或联网检索；无法取得或明确选图解时写明 imageFallback 原因"
            )
        self.fallbacks.append({"item": item.get("name", item.get("title", "")), "reason": reason})
        label = "操作图解 · 暂缺实拍" if step else "图解示意 · 暂缺实物图"
        return (
            '<div class="media-fallback">'
            + diagram(item.get("icon", "bowl"))
            + "<small data-check>"
            + label
            + "</small></div>"
        )

    def header(self, p):
        title = E(need(p, "title"))
        if p["type"] == "overview" and "\n" in p["title"]:
            a, b = p["title"].rsplit("\n", 1)
            title = E(a) + "<br><em>" + E(b) + "</em>"
        subtitle = (
            "" if p["type"] == "overview" else "<p data-check>" + E(p.get("subtitle", "")) + "</p>"
        )
        return (
            '<header class="content-head"><div><h1 data-check>'
            + title
            + "</h1>"
            + subtitle
            + '</div><span class="round-icon raised">'
            + icon(p["type"])
            + "</span></header>"
        )

    def render(self, p):
        kind = need(p, "type")
        if kind not in FUNCTIONS:
            raise ValueError("Unknown page type")
        v = {"HEAD": self.header(p)}
        if kind == "overview":
            limit(p["photos"], 1, 3, "photos")
            limit(p["points"], 1, 3, "points")
            lines = p.get("subtitle", "").split("\n", 1)
            points = "".join(
                '<section class="point-card raised"><div class="point-top"><span class="round-icon '
                + ("gold" if i == 0 else "inset")
                + '">'
                + icon("bowl" if i == 0 else "leaf")
                + "</span><h3 data-check>"
                + E(need(x, "label"))
                + "</h3></div><p data-check>"
                + E(need(x, "text"))
                + "</p></section>"
                for i, x in enumerate(p["points"])
            )
            v.update(
                PHOTO_COUNT=len(p["photos"]),
                PHOTOS="".join(self.image(x) for x in p["photos"]),
                DISH=E(lines[0]),
                INTRO=E(lines[1] if len(lines) > 1 else ""),
                POINTS=points,
                POINT_COUNT=len(p["points"]),
            )
        elif kind == "ingredients":
            limit(p["items"], 1, 6, "ingredients")
            groups = OrderedDict()
            for x in p["items"]:
                need(x, "name")
                need(x, "amount")
                groups.setdefault(need(x, "group"), []).append(x)
            if sum(math.ceil(len(x) / 2) for x in groups.values()) > 3:
                raise ValueError("Too many grouped rows; split ingredient page")
            blocks = []
            for group, items in groups.items():
                cards = "".join(
                    '<section class="ingredient-card raised"><div><h3 data-check>'
                    + E(x["name"])
                    + '</h3><span class="amount" data-check>'
                    + E(x["amount"])
                    + '</span></div><div class="ingredient-photo inset">'
                    + self.visual(x)
                    + "</div></section>"
                    for x in items
                )
                blocks.append(
                    '<section class="ingredient-group" data-count="'
                    + str(len(items))
                    + '" style="--rows:'
                    + str(math.ceil(len(items) / 2))
                    + '"><h2 class="group-title" data-check>'
                    + E(group)
                    + '</h2><div class="ingredient-grid">'
                    + cards
                    + "</div></section>"
                )
            strip = (
                '<div class="dish-strip inset">'
                + (self.image(p["photo"]) if p.get("photo") else "")
                + "<div><h2 data-check>"
                + E(p.get("dish", "食材清单"))
                + '</h2></div><span class="serving gold" data-check>'
                + E(need(p, "servings"))
                + "</span></div>"
            )
            tip = (
                '<div class="prep-tip inset">'
                + icon("check")
                + "<p data-check>"
                + E(p["tip"])
                + "</p></div>"
                if p.get("tip")
                else ""
            )
            v.update(DISH_STRIP=strip, GROUPS="".join(blocks), TIP=tip)
        elif kind == "steps":
            limit(p["steps"], 1, 4, "steps")
            cards = []
            for i, x in enumerate(p["steps"], 1):
                for field in ("title", "text", "check"):
                    need(x, field)
                role = x.get("imageRole", "reference")
                if role not in ("reference", "process"):
                    raise ValueError("Invalid image role")
                badge = (
                    '<span class="photo-role">动作参考图</span>'
                    if role == "reference" and x.get("image")
                    else ""
                )
                cards.append(
                    '<section class="step-card raised"><div class="step-photo">'
                    + self.visual(x, step=True)
                    + badge
                    + '</div><div class="step-copy"><div class="step-title"><span class="step-number gold">'
                    + str(i)
                    + "</span><h2 data-check>"
                    + E(x["title"])
                    + "</h2></div><p data-check>"
                    + E(x["text"])
                    + '</p><p class="step-check" data-check>'
                    + E(x["check"])
                    + "</p></div></section>"
                )
            v.update(STEPS="".join(cards), STEP_COUNT=len(cards))
        elif kind == "detail":
            limit(p["annotations"], 1, 3, "annotations")
            with Image.open((self.base / p["photo"]["src"]).resolve()) as im:
                w, h = im.size
            # The photo box is 4:3 and preserves the entire centered original.
            s = min(4 / w, 3 / h)
            dw = w * s
            dh = h * s
            pins = []
            rows = []
            for i, x in enumerate(p["annotations"], 1):
                if not isinstance(x, dict) or any(
                    isinstance(x.get(k), bool)
                    or not isinstance(x.get(k), (int, float))
                    or not math.isfinite(x[k])
                    or not 0 <= x[k] <= 1
                    for k in ("x", "y")
                ):
                    raise ValueError(
                        f"annotations[{i - 1}].x/y: provide finite numbers in 0..1, for example x: 0.5, y: 0.5; measure the point on the original photo and correct these fields"
                    )
                left = ((4 - dw) / 2 + x["x"] * dw) / 4 * 100
                top = ((3 - dh) / 2 + x["y"] * dh) / 3 * 100
                pins.append(
                    '<span class="photo-pin" style="left:'
                    + str(left)
                    + "%;top:"
                    + str(top)
                    + '%">'
                    + str(i)
                    + "</span>"
                )
                rows.append(
                    '<section class="annotation-item"><span class="annotation-number inset">'
                    + str(i).zfill(2)
                    + "</span><h2 data-check>"
                    + E(need(x, "label"))
                    + "</h2><p data-check>"
                    + E(need(x, "text"))
                    + "</p></section>"
                )
            v.update(
                PHOTO=self.image(p["photo"], True), PINS="".join(pins), ANNOTATIONS="".join(rows)
            )
        elif kind == "comparison":
            limit(p["options"], 2, 2, "comparison objects")
            limit(p["dimensions"], 1, 3, "dimensions")
            options = "".join(
                '<section class="option raised"><div class="option-photo">'
                + self.image(need(x, "image"))
                + "</div><h2 data-check>"
                + E(need(x, "title"))
                + "</h2><p data-check>"
                + E(need(x, "advice"))
                + "</p></section>"
                for x in p["options"]
            )
            rows = "".join(
                '<section class="compare-row"><h3 data-check>'
                + E(need(x, "label"))
                + "</h3><p data-check>"
                + E(need(x, "left"))
                + "</p><p data-check>"
                + E(need(x, "right"))
                + "</p></section>"
                for x in p["dimensions"]
            )
            verdict = (
                '<div class="compare-verdict"><strong data-check>怎么选</strong><p data-check>'
                + E(p["verdict"])
                + "</p></div>"
                if p.get("verdict")
                else ""
            )
            v.update(OPTIONS=options, DIMENSIONS=rows, VERDICT=verdict)
        else:
            limit(p["rows"], 1, 7, "meal rows")
            limit(p["columns"], 1, 3, "meal columns")
            for i, x in enumerate(p["rows"]):
                meals = need(x, "meals")
                if not isinstance(meals, list):
                    raise ValueError(
                        f"rows[{i}].meals: must be an array; provide one non-empty string per column"
                    )
                if len(meals) != len(p["columns"]):
                    raise ValueError(
                        f"rows[{i}].meals: expected {len(p['columns'])} entries, one per column"
                    )
                if any(not isinstance(m, str) or not m.strip() for m in meals):
                    raise ValueError(
                        f"rows[{i}].meals: each entry must be a non-empty string; supply the meal text"
                    )
            photos = p.get("photos", [])
            limit(photos, 0, 3, "meal-plan.photos")
            rows = "".join(
                '<section class="meal-row"><span class="meal-day" data-check>'
                + E(need(x, "day"))
                + "</span>"
                + "".join("<p data-check>" + E(m) + "</p>" for m in x["meals"])
                + "</section>"
                for x in p["rows"]
            )
            v.update(
                SERVINGS=E(need(p, "servings")),
                PHOTOS="".join(self.image(x) for x in photos),
                COLUMN_COUNT=len(p["columns"]),
                COLUMNS="".join("<span data-check>" + E(x) + "</span>" for x in p["columns"]),
                ROWS=rows,
                SHOPPING=E(need(p, "shopping")),
                BASKET_ICON=icon("ingredients"),
            )
        template = (TEMPLATES / (kind + ".html")).read_text()
        for key, value in v.items():
            template = template.replace("{{" + key + "}}", str(value))
        if re.search(r"{{[A-Z_]+}}", template):
            raise ValueError("Unfilled template slot")
        template = decorate(template, p)
        return (
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=1080"><title>'
            + E(p["title"].replace("\n", " · "))
            + '</title><link rel="stylesheet" href="assets/design/style.css"></head><body>'
            + template
            + "</body></html>"
        )

    def build(self):
        pages = []
        for i, p in enumerate(self.data["pages"], 1):
            file = f"page-{i:02}.html"
            try:
                content = self.render(p)
            except (KeyError, ValueError) as e:
                raise ValueError(f"Page {i} ({p.get('type')}): {e}") from e
            (self.out / file).write_text(content)
            pages.append(
                {
                    "file": file,
                    "type": p["type"],
                    "function": FUNCTIONS[p["type"]],
                    "title": p["title"].replace("\n", " · "),
                    "note": p.get("note", ""),
                    "sourceNote": p.get("sourceNote", ""),
                }
            )
        data = json.loads(json.dumps(self.data))
        data["style"] = "cream-soft"
        data.pop("visualStyle", None)

        def rewrite(v):
            if isinstance(v, dict):
                if "src" in v and v["src"] in self.images:
                    v["src"] = self.images[v["src"]]
                for child in v.values():
                    rewrite(child)
            elif isinstance(v, list):
                for child in v:
                    rewrite(child)

        rewrite(data["pages"])
        (self.out / "post-input.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
        m = {
            **{k: data[k] for k in ("title", "body", "tags", "sources")},
            "demo": bool(data.get("demo")),
            "style": "cream-soft",
            "pages": pages,
            "size": [1080, 1440],
            "mediaFallbacks": self.fallbacks,
        }
        (self.out / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2))
        (self.out / "sources.json").write_text(
            json.dumps(data["sources"], ensure_ascii=False, indent=2)
        )
        (self.out / "post.md").write_text(
            data["title"]
            + "\n\n"
            + data["body"]
            + "\n\n"
            + " ".join("#" + x.lstrip("#") for x in data["tags"])
        )
        frames = "".join(
            '<section><div class="frame"><iframe src="'
            + E(p["file"])
            + '" title="'
            + E(p["function"])
            + '" scrolling="no"></iframe></div></section>'
            for p in pages
        )
        (self.out / "artwork.html").write_text(
            '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
            + E(data["title"])
            + "</title><style>*{box-sizing:border-box}body{margin:0;background:#eee6d8}main{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));max-width:1410px;margin:auto;padding:30px;gap:30px}section{min-width:0}.frame{width:100%;aspect-ratio:3/4;overflow:hidden}iframe{width:1080px;height:1440px;border:0;transform-origin:0 0}@media(max-width:720px){main{grid-template-columns:minmax(0,1fr);padding:15px;gap:20px}}</style><main>"
            + frames
            + '</main><script>document.querySelectorAll(".frame").forEach(f=>new ResizeObserver(()=>{f.querySelector("iframe").style.transform="scale("+f.clientWidth/1080+")"}).observe(f));</script></html>'
        )
        return m


def build(inp, out):
    return Builder(inp, out).build()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    try:
        m = Builder(a.input.resolve(), a.out.resolve()).build()
    except (OSError, ValueError, TypeError, KeyError, ImportError) as error:
        ap.exit(
            1,
            f"Cream recipe build failed: {error}\nCorrect the indicated field; keep partial files and retry in a new --out directory.\n",
        )
    print(json.dumps({"pages": len(m["pages"]), "out": str(a.out)}, ensure_ascii=False))

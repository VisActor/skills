"""Photo recipes, cooking collages and illustrated recipe cards from shared content."""

import hashlib
import json
import math
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
from font_resources import bootstrap
from food_common import FUNCTIONS, MediaBuilder, count, esc, req
from layout_density import decorate
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
STYLES = ("photo-recipe", "photo-collage", "illustrated-recipe")
FUNCTION_NAMES = dict(FUNCTIONS, recipe="整道食谱")


class Builder(MediaBuilder):
    def __init__(self, inp, out, style):
        if style not in STYLES:
            raise ValueError("Unknown recipe style")
        super().__init__(inp, out)
        self.style = style
        self.function_names = FUNCTION_NAMES
        for name, source in [
            ("common.css", ROOT / "assets/recipe/common.css"),
            ("style.css", ROOT / "assets/recipe" / style / "style.css"),
        ]:
            shutil.copyfile(source, out / "assets/design" / name)
        self.font_script = ""
        if style == "illustrated-recipe":
            self.font_script = bootstrap(
                ["LXGW WenKai"],
                self.base,
                self.data.get("font_mode", "auto"),
                self.data.get("font_timeout", 20),
                {"LXGW WenKai": (ROOT / "assets/fonts/WenKai-OFL.txt").read_text()},
            )

    def image(self, item, extra="", mode=None, centered=False):
        if item.get("kind", "photo") not in ("photo", "illustration"):
            raise ValueError("image kind must be photo or illustration")
        result = super().image(item, extra=extra, mode=mode, centered=centered)
        crop = item.get("crop")
        if crop is None:
            return result
        if (
            not isinstance(crop, list)
            or len(crop) != 4
            or any(
                isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
                for v in crop
            )
        ):
            raise ValueError("crop must be [x, y, width, height] in 0..1")
        x, y, w, h = crop
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > 1.000001 or y + h > 1.000001:
            raise ValueError("crop must lie inside the original asset")
        with Image.open((self.base / item["src"]).resolve()) as im:
            width, height = im.size
        fit = "meet" if centered or mode == "contain" else "slice"
        href = esc(self.used_images[item["src"]])
        clip = "crop-" + hashlib.sha256((href + str(crop)).encode()).hexdigest()[:12]
        rect = f'x="{x * width}" y="{y * height}" width="{w * width}" height="{h * height}"'
        return (
            f'<svg class="asset-window" role="img" aria-label="{esc(item["alt"])}" '
            f'viewBox="{x * width} {y * height} {w * width} {h * height}" '
            f'preserveAspectRatio="xMidYMid {fit}"><defs><clipPath id="{clip}"><rect {rect}/></clipPath></defs>'
            f'<g clip-path="url(#{clip})"><image href="{href}" '
            f'width="{width}" height="{height}"/></g></svg>'
        )

    def visual(self, item, step=False):
        if item.get("image"):
            return self.image(item["image"])
        if self.style == "illustrated-recipe" and item.get("imageFallback"):
            from food_common import icon

            self.fallbacks.append(
                {
                    "item": item.get("name", item.get("title", "")),
                    "reason": str(item["imageFallback"]),
                }
            )
            return (
                '<div class="media-fallback">'
                + icon(item.get("icon", "bowl"))
                + "<small data-check>插画示意</small></div>"
            )
        return super().visual(item, step=step)

    def header(self, p, extra=""):
        subtitle = "<p data-check>" + esc(p["subtitle"]) + "</p>" if p.get("subtitle") else ""
        return (
            '<header class="content-head"><h1 data-check>'
            + esc(req(p, "title"))
            + "</h1>"
            + subtitle
            + extra
            + "</header>"
        )

    def ingredients(self, items, compact=False):
        self.checked_count(items, 1, 6, "ingredients")
        nodes = []
        for item in items:
            for field in ("name", "amount", "group"):
                req(item, field)
            media = self.visual(item)
            label = (
                '<small class="media-kind">插画示意</small>'
                if item.get("image", {}).get("kind") == "illustration"
                else ""
            )
            nodes.append(
                '<section class="ingredient-card"><div class="ingredient-image">'
                + media
                + label
                + "</div>"
                '<div class="ingredient-copy"><span class="ingredient-group" data-check>'
                + esc(item["group"])
                + "</span>"
                "<h2 data-check>"
                + esc(item["name"])
                + "</h2><p data-check>"
                + esc(item["amount"])
                + "</p></div></section>"
            )
        return (
            '<div class="ingredients-grid'
            + (" compact" if compact else "")
            + '" data-count="'
            + str(len(items))
            + '">'
            + "".join(nodes)
            + "</div>"
        )

    def steps(self, steps, compact=False):
        self.checked_count(steps, 1, 6 if compact else 4, "steps")
        nodes = []
        for i, item in enumerate(steps, 1):
            for field in ("title", "text", "check"):
                req(item, field)
            role = item.get("imageRole", "reference")
            if role not in ("reference", "process"):
                raise ValueError("imageRole must be reference or process")
            illustration = item.get("image", {}).get("kind") == "illustration"
            label = (
                "插画示意"
                if illustration
                else ("动作参考图" if role == "reference" and item.get("image") else "")
            )
            badge = '<small class="media-kind">' + label + "</small>" if label else ""
            text = (
                '<h2 data-check><span class="step-number">'
                + str(i).zfill(2)
                + "</span>"
                + esc(item["title"])
                + "</h2><p data-check>"
                + esc(item["text"])
                + '</p><p class="step-check" data-check>'
                + esc(item["check"])
                + "</p>"
            )
            nodes.append(
                '<section class="recipe-step"><div class="step-image">'
                + self.visual(item, step=True)
                + badge
                + '</div><div class="step-copy">'
                + text
                + "</div></section>"
            )
        return (
            '<div class="steps-grid'
            + (" compact" if compact else "")
            + '" data-count="'
            + str(len(steps))
            + '">'
            + "".join(nodes)
            + "</div>"
        )

    def render(self, p):
        kind = req(p, "type")
        if kind not in FUNCTION_NAMES:
            raise ValueError("Unsupported recipe functional page")
        values = {"HEADER": self.header(p), "TITLE": esc(req(p, "title"))}
        if kind == "overview":
            photos = count(p, "photos", 1, 3)
            points = count(p, "points", 1, 3)
            values.update(
                PHOTOS="".join(self.image(x) for x in photos),
                PHOTO_COUNT=str(len(photos)),
                POINTS="".join(
                    "<section><h2 data-check>"
                    + esc(req(x, "label"))
                    + "</h2><p data-check>"
                    + esc(req(x, "text"))
                    + "</p></section>"
                    for x in points
                ),
            )
        elif kind == "ingredients":
            values.update(
                SERVINGS=esc(req(p, "servings")),
                ITEMS=self.ingredients(req(p, "items")),
                TIP='<p class="prep-tip" data-check>' + esc(p["tip"]) + "</p>"
                if p.get("tip")
                else "",
            )
        elif kind == "steps":
            values["STEPS"] = self.steps(req(p, "steps"))
        elif kind == "detail":
            photo = req(p, "photo")
            with Image.open((self.base / photo["src"]).resolve()) as im:
                width, height = im.size
            crop = photo.get("crop", [0, 0, 1, 1])
            width *= crop[2]
            height *= crop[3]
            scale = min(948 / width, 711 / height)
            pins = []
            explanations = []
            for i, item in enumerate(count(p, "annotations", 1, 3), 1):
                for axis in ("x", "y"):
                    v = item.get(axis)
                    if (
                        isinstance(v, bool)
                        or not isinstance(v, (int, float))
                        or not math.isfinite(v)
                        or not 0 <= v <= 1
                    ):
                        raise ValueError("Annotation coordinate must be in 0..1")
                x = ((948 - width * scale) / 2 + item["x"] * width * scale) / 948 * 100
                y = ((711 - height * scale) / 2 + item["y"] * height * scale) / 711 * 100
                pins.append(f'<span class="photo-pin" style="left:{x}%;top:{y}%">{i}</span>')
                explanations.append(
                    '<section><span class="detail-number">'
                    + str(i).zfill(2)
                    + "</span><h2 data-check>"
                    + esc(req(item, "label"))
                    + "</h2><p data-check>"
                    + esc(req(item, "text"))
                    + "</p></section>"
                )
            values.update(
                PHOTO=self.image(photo, mode="contain", centered=True),
                PINS="".join(pins),
                ANNOTATIONS="".join(explanations),
            )
        elif kind == "comparison":
            options = count(p, "options", 2, 2)
            values.update(
                OPTIONS="".join(
                    '<section><div class="compare-photo">'
                    + self.image(req(x, "image"))
                    + "</div><h2 data-check>"
                    + esc(req(x, "title"))
                    + "</h2><p data-check>"
                    + esc(req(x, "advice"))
                    + "</p></section>"
                    for x in options
                ),
                DIMENSIONS="".join(
                    "<section><h2 data-check>"
                    + esc(req(x, "label"))
                    + "</h2><p data-check>"
                    + esc(req(x, "left"))
                    + "</p><p data-check>"
                    + esc(req(x, "right"))
                    + "</p></section>"
                    for x in count(p, "dimensions", 1, 3)
                ),
                VERDICT='<p class="prep-tip" data-check>' + esc(p["verdict"]) + "</p>"
                if p.get("verdict")
                else "",
            )
        elif kind == "meal-plan":
            columns = count(p, "columns", 1, 3)
            rows = count(p, "rows", 1, 7)
            for row in rows:
                count(row, "meals", len(columns), len(columns))
            photos = p.get("photos", [])
            if photos:
                self.checked_count(photos, 1, 3, "meal plan photos")
            values.update(
                SERVINGS=esc(req(p, "servings")),
                COLUMNS="".join("<span data-check>" + esc(x) + "</span>" for x in columns),
                COLUMN_COUNT=str(len(columns)),
                ROWS="".join(
                    "<section><h2 data-check>"
                    + esc(req(r, "day"))
                    + "</h2>"
                    + "".join("<p data-check>" + esc(v) + "</p>" for v in r["meals"])
                    + "</section>"
                    for r in rows
                ),
                PHOTOS="".join(self.image(x) for x in photos),
                SHOPPING=esc(req(p, "shopping")),
            )
        elif kind == "recipe":
            # Compact recipes are an authored page, not an automatic summary.
            # No removal, shortening, inferred amounts, or hidden overflow.
            values.update(
                PHOTO=self.image(req(p, "photo")),
                SERVINGS=esc(req(p, "servings")),
                ITEMS=self.ingredients(req(p, "items"), compact=True),
                STEPS=self.steps(req(p, "steps"), compact=True),
            )
        template = (
            ROOT / "assets/recipe" / self.style / "templates" / (kind + ".html")
        ).read_text()
        for key, value in values.items():
            template = template.replace("{{" + key + "}}", value)
        if re.search(r"{{[A-Z_]+}}", template):
            raise ValueError("Unfilled recipe template slot")
        template = decorate(template, p)
        return (
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=1080"><title>'
            + esc(p["title"])
            + '</title><link rel="stylesheet" href="assets/design/common.css"><link rel="stylesheet" href="assets/design/style.css"></head><body>'
            + template
            + self.font_script
            + "</body></html>"
        )

    def build(self):
        # Keep the existing independent output contract and portable paths.
        manifest = super().build()
        manifest["style"] = self.style
        (self.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        copied = json.loads((self.out / "post-input.json").read_text())
        copied["style"] = self.style
        (self.out / "post-input.json").write_text(json.dumps(copied, ensure_ascii=False, indent=2))
        return manifest


def build(inp, out, style):
    return Builder(inp, out, style).build()

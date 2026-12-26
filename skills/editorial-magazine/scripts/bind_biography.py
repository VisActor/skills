"""Fill the packaged biography panorama with a manuscript and embedded photographs."""

import base64
import re
import xml.etree.ElementTree as ET
from copy import deepcopy
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps
from portrait_wrap import contours

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "biography.html"
IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp",
               "GIF": "image/gif", "AVIF": "image/avif"}
MAX_IMAGE_BYTES = 32 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000


def _fields(item, label, required, optional=()):
    if not isinstance(item, dict):
        raise ValueError(f"{label} 必须为对象")
    missing = set(required).difference(item)
    unknown = set(item).difference(required, optional)
    if missing or unknown:
        raise ValueError(f"{label} 缺少字段 {sorted(missing)}，未知字段 {sorted(unknown)}")


def _string(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} 需要填写文字")
    return value.strip()


def _text(node, value):
    # ElementTree escapes content in both text nodes and attributes.
    for child in list(node):
        node.remove(child)
    lines = value.splitlines()
    node.text = lines[0]
    for line in lines[1:]:
        ET.SubElement(node, "br").tail = line


def _fill_list(parent, tag, records, headings, label):
    if not isinstance(records, list) or not records:
        raise ValueError(f"{label} 需要至少一条内容")
    template_items = parent.findall(tag)
    if not template_items:
        raise ValueError(f"人物模板缺少 {label} 栏目")
    position = list(parent).index(template_items[0])
    prototype = template_items[0]
    for old in template_items:
        parent.remove(old)
    for i, record in enumerate(records):
        item_label = f"{label}[{i}]"
        _fields(record, item_label, (*headings, "text"))
        item = deepcopy(prototype)
        for old in list(item):
            if old.tag == "p" and old.get("class") is None:
                item.remove(old)
        for key, path in headings.items():
            _text(item.find(path), _string(record[key], f"{item_label}.{key}"))
        copy = _string(record["text"], f"{item_label}.text")
        if label == "works":
            _text(ET.SubElement(item, "p"), copy)
        else:
            for line in copy.splitlines():
                if line.strip():
                    ET.SubElement(item, "p").text = line.strip()
        parent.insert(position + i, item)


def _bind_image(figure, item, base, label):
    _fields(item, label, ("path", "alt", "caption"))
    path = (base / _string(item["path"], f"{label}.path")).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise ValueError(f"{label}.path 需要位于稿件目录中的本地图片")
    with path.open("rb") as stream:
        data = stream.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError(f"{label} 图片大于 32 MiB，请提供适合排版的缩图")
    geometry = None
    try:
        with Image.open(BytesIO(data)) as im:
            fmt = im.format
            if fmt not in IMAGE_TYPES or getattr(im, "n_frames", 1) != 1:
                raise ValueError(f"{label} 需要可解码的静态 PNG、JPEG、WebP、GIF 或 AVIF")
            if im.width * im.height > MAX_IMAGE_PIXELS:
                raise ValueError(f"{label} 图片大于 4000 万像素")
            im.load()
            if label == "portrait":
                if fmt != "PNG":
                    raise ValueError("portrait 需要已经去背景的透明 PNG")
                rgba = ImageOps.exif_transpose(im).convert("RGBA")
                alpha = rgba.getchannel("A")
                counts = alpha.histogram()
                if counts[0] == 0 or not sum(counts[224:]):
                    raise ValueError("portrait 必须同时有透明背景和清晰的可见主体")
                if "A" not in im.getbands() or im.getexif().get(274, 1) != 1:
                    normalized = BytesIO()
                    rgba.save(normalized, format="PNG")
                    data = normalized.getvalue()
                geometry = (rgba.size, alpha.point(lambda a: 255 if a > 32 else 0).getbbox())
    except OSError as exc:
        raise ValueError(f"{label} 无法解码图片 {path.name}") from exc

    image = figure.find("img")
    image.attrib.pop("data-placeholder", None)
    image.set("data-image-policy", "raster")
    image.set("alt", _string(item["alt"], f"{label}.alt"))
    image.set("src", f"data:{IMAGE_TYPES[fmt]};base64,{base64.b64encode(data).decode('ascii')}")
    _text(figure.find("figcaption"), _string(item["caption"], f"{label}.caption"))
    if geometry:
        return data, *geometry
    return None


def _mobile_float_polygon(polygon):
    # Each 486px column has 8px inline padding and 24px top padding. shape-outside
    # percentages refer to its 470x850 float, whereas contours() uses canvas space.
    def local_point(match):
        x, y = map(float, match.groups())
        return f"{(x * 486 - 800) / 470:.3f}% {y - 2400 / 850:.3f}%"

    return re.sub(r"([\d.]+)% ([\d.]+)%", local_point, polygon)


def build_article(payload, base_dir, edition, page_number, page_count):
    """Return the filled <article>, using the CSS in this package's biography template."""
    required = ("name", "identity", "intro", "mastheadRight", "source", "portrait", "early",
                "scene", "milestones", "topics", "works")
    _fields(payload, "人物全景", required, ("mastheadLeft", "worksTitle"))
    if edition not in ("mobile", "classic"):
        raise ValueError("edition 应为 mobile 或 classic")
    if type(page_number) is not int or type(page_count) is not int or not 1 <= page_number <= page_count:
        raise ValueError("页码应在 1 和总页数之间")

    html = TEMPLATE.read_text(encoding="utf-8")
    sample = re.search(r'<article\b[^>]*\bdata-template="biography"[^>]*>.*?</article>', html, re.S)
    if not sample:
        raise ValueError("人物模板缺少全景页")
    pattern = r"<!-- mobile-sample: (.*?) -->(.*?)<!-- /mobile-sample -->"
    fragment = re.sub(pattern, lambda m: m[1 if edition == "mobile" else 2], sample[0], flags=re.S)
    article = ET.fromstring(fragment)
    article.set("data-bio-bound", "1")
    header = article.find("header")
    mastheads = article.findall("./div[@class='masthead']/span")
    _text(mastheads[0], _string(payload.get("mastheadLeft", mastheads[0].text), "mastheadLeft"))
    _text(mastheads[1], _string(payload["mastheadRight"], "mastheadRight"))
    for path, key in (("h1", "name"), ("p[@class='identity']", "identity"), ("p[@class='intro']", "intro")):
        _text(header.find(path), _string(payload[key], key))

    body = article.find("./div[@class='bio-body']")
    left = body.find("./aside[@class='bio-side chronology']")
    right = body.find("./aside[@class='bio-side topics']")
    _fill_list(left, "section", payload["milestones"],
               {"date": "p[@class='year']/span", "title": "h2"}, "milestones")
    _fill_list(right, "section", payload["topics"], {"title": "p[@class='ribbon']/span"}, "topics")

    works = article.find("./section[@class='works']")
    if isinstance(payload["works"], list) and len(payload["works"]) > 3:
        raise ValueError("works 底栏最多容纳三项，其余请安排到详情页")
    if "worksTitle" in payload:
        _text(works.find("h2"), _string(payload["worksTitle"], "worksTitle"))
    _fill_list(works, "div[@class='work']", payload["works"],
               {"date": "p[@class='date']", "title": "h3"}, "works")
    foot = article.findall("./footer/span")
    _text(foot[0], _string(payload["source"], "source"))
    _text(foot[1], f"{page_number:02d} / {page_count:02d}")

    base = Path(base_dir).resolve()
    _bind_image(header.find("figure"), payload["early"], base, "early")
    scene = works.find("figure")
    scene.set("style", "grid-column:-2 / -1")
    _bind_image(scene, payload["scene"], base, "scene")
    portrait = body.find("figure")
    image_bytes, (iw, ih), bounds = _bind_image(portrait, payload["portrait"], base, "portrait")

    # Match the real rendered contain box to the coordinates used by the wrap helper.
    # A wide silhouette can use a narrower box while preserving useful reading rails.
    mobile = edition == "mobile"
    image_width, image_height, flow_height = (700, 760, 850) if mobile else (972, 1112, 1200)
    padding, gap, rail = (8, 14, 210) if mobile else (0, 22, 160)
    reach = max(iw / 2 - bounds[0], bounds[2] - iw / 2)
    limit = (486 - padding - rail - gap) / reach
    if min(image_width / iw, image_height / ih) > limit:
        image_width = max(1, int(iw * limit))
    shape = contours(BytesIO(image_bytes), width=972, image_width=image_width,
                     image_height=image_height, flow_height=flow_height, gap=gap)
    lhs, rhs = shape["leftShape"], shape["rightShape"]
    if mobile:
        lhs, rhs = _mobile_float_polygon(lhs), _mobile_float_polygon(rhs)
    article.set("style", f"--left-shape:{lhs};--right-shape:{rhs}")
    portrait.find("img").set("style", f"width:{image_width}px;margin-inline:auto;object-position:center")
    return ET.tostring(article, encoding="unicode", method="html")

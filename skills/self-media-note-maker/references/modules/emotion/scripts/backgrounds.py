"""Find and embed a handwriting background before rendering the local document."""

import base64
import hashlib
import html
import json
import re
import sys
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

PAPER_SEARCH = 'intitle:"paper texture" filetype:bitmap'
PLACEMENTS = ("top", "center", "bottom", "left", "right")
INKS = ("dark", "light")
MIMES = ("image/jpeg", "image/png", "image/webp")


def fetch(url, limit):
    request = Request(
        url, headers={"User-Agent": "VisualNotes/0.4 (handwriting background search)"}
    )
    with urlopen(request, timeout=9) as response:
        content = response.read(limit + 1)
    if len(content) > limit:
        raise ValueError("图片或搜索结果过大")
    return content


def plain(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def search_commons(query):
    params = dict(
        action="query",
        format="json",
        generator="search",
        gsrsearch=query,
        gsrnamespace=6,
        gsrlimit=10,
        prop="imageinfo",
        iiurlwidth=1280,
        iiprop="url|size|mime|extmetadata",
        iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl",
    )
    result = json.loads(
        fetch("https://commons.wikimedia.org/w/api.php?" + urlencode(params), 2_000_000)
    )
    pages = sorted(result.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"])
    tried = 0
    for page in pages:
        info = next(iter(page.get("imageinfo", [])), {})
        if info.get("mime") not in MIMES or min(info["width"], info["height"]) < 900:
            continue
        metadata = info.get("extmetadata", {})
        license_name = metadata.get("LicenseShortName", {}).get("value", "")
        if not license_name:
            continue
        urls = [info["thumburl"]] if info.get("thumburl") else []
        if 0 < info.get("size", 0) <= 7_000_000:
            urls.append(info["url"])
        for url in dict.fromkeys(urls):
            try:
                raw = fetch(url, 7_000_000)
            except (OSError, ValueError):
                continue
            if raw.startswith(b"\xff\xd8\xff"):
                mime = "image/jpeg"
            elif raw.startswith(b"\x89PNG\r\n\x1a\n"):
                mime = "image/png"
            elif raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
                mime = "image/webp"
            else:
                continue
            return {
                "src": f"data:{mime};base64," + base64.b64encode(raw).decode(),
                "alt": page["title"].removeprefix("File:"),
                "image_url": url,
                "source_url": info["descriptionurl"],
                "license": plain(license_name),
                "license_url": metadata.get("LicenseUrl", {}).get("value", ""),
                "author": plain(metadata.get("Artist", {}).get("value", "")),
                "search_query": query,
            }
        tried += 1
        if tried >= 3:
            break
    raise ValueError("未取得可用背景")


def prepare(data, offline=False):
    """Explicit assets take precedence. Reuse a search result within this note."""
    assets = data.setdefault("assets", {})
    cache = {}
    for page in data["pages"]:
        if page.get("background_image"):
            continue
        if (
            offline
            or data.get("background_mode") == "local-paper"
            or page.get("background_status") == "bundled-paper"
        ):
            page["background_status"] = "bundled-paper"
            continue
        query = page.get("background_query") or data.get("background_query") or PAPER_SEARCH
        if not isinstance(query, str) or not query.strip():
            raise ValueError("background_query 应为图片搜索词。")
        if query not in cache:
            try:
                asset = search_commons(query)
                key = "web-" + hashlib.sha256(query.encode()).hexdigest()[:16]
                while key in assets:
                    key += "-bg"
                assets[key] = asset
                cache[query] = key
            except (OSError, ValueError, KeyError) as exc:
                print(f"背景搜索「{query}」失败，已使用随包纸纹：{exc}", file=sys.stderr)
                cache[query] = None
        if cache[query]:
            page["background_image"] = cache[query]
        else:
            page["background_status"] = "bundled-paper"


def composition(page, file):
    # Sample the same centered portrait crop used by CSS object-fit: cover.
    if not isinstance(page, dict):
        raise ValueError("背景分析需要页面对象；请检查 pages 中的页面内容。")
    if page.get("position") is not None and page["position"] not in PLACEMENTS:
        raise ValueError("position 应为 top/center/bottom/left/right，请按背景留白选择。")
    if page.get("ink") is not None and page["ink"] not in INKS:
        raise ValueError("ink 应为 dark 或 light，请按背景对比度选择。")
    if page.get("position") and page.get("ink"):
        page["background_analysis"] = {
            "status": "manual",
            "reason": "使用稿件显式指定的位置和墨色；需人工检查文字对比度。",
        }
        return
    try:
        from PIL import Image, ImageOps, ImageStat
    except ImportError as error:
        raise ValueError(
            "背景自动分析失败：缺少 Pillow，未自动选择落字位置或墨色。请补齐 requirements.txt 依赖后重试；或在页面显式填写 position（top/center/bottom/left/right）和 ink（dark/light），人工检查对比度后再构建。"
        ) from error
    with Image.open(file) as original:
        crop = ImageOps.fit(ImageOps.exif_transpose(original).convert("L"), (90, 120))
    zones = {
        "top": (12, 12, 77, 52),
        "center": (12, 38, 77, 78),
        "bottom": (12, 71, 77, 110),
        "left": (7, 25, 55, 88),
        "right": (35, 25, 82, 88),
    }
    candidates = [page["position"]] if page.get("position") else zones
    best_score = -1000
    for name in candidates:
        region = crop.crop(zones[name])
        stats = ImageStat.Stat(region)
        brightness = stats.mean[0]
        ink = page.get("ink") or ("dark" if brightness >= 145 else "light")
        contrast = brightness if ink == "dark" else 255 - brightness
        score = contrast - 1.35 * stats.stddev[0]
        if score > best_score:
            best_score, best_position, best_ink = score, name, ink
    page["position"], page["ink"] = best_position, best_ink
    page["background_analysis"] = {"status": "analyzed", "position": best_position, "ink": best_ink}


def credits(data):
    rows = []
    for key in dict.fromkeys(p.get("background_image") for p in data["pages"]):
        if not key:
            continue
        asset = data["assets"][key]
        url = asset.get("source_url") or ""
        if urlsplit(url).scheme not in ("https", "http"):
            continue
        label = " · ".join(
            filter(None, (asset.get("author"), asset.get("alt"), asset.get("license")))
        )
        rows.append((label or "背景图片", url))
    return rows

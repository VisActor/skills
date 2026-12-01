"""Portable galleries and native HTML archives for the photo-based food styles."""

import html
import shutil
import zipfile
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


def esc(value):
    return html.escape(str(value), quote=True)


def source_link(title, url):
    if urlparse(str(url)).scheme in ("http", "https"):
        return '<a href="' + esc(url) + '" target="_blank" rel="noopener">' + esc(title) + "</a>"
    return esc(title) + ((" · " + esc(url)) if url else "")


def gallery(out, m):
    style = m.get("style", "photo-recipe")
    profiles = {
        "photo-recipe": (
            "实拍食谱",
            "PHOTO RECIPE",
            "成品大图、食材与对应操作的照片，按内容拆页。",
        ),
        "photo-collage": (
            "实拍拼图",
            "PHOTO COLLAGE",
            "上方大成品图，下方按顺序拼接备料与步骤，白色描边文字贴图。",
        ),
        "illustrated-recipe": (
            "插画食谱",
            "ILLUSTRATED RECIPE",
            "暖纸底与食物插画，图解食材、动作和状态。",
        ),
        "cream-soft": (
            "奶油柔影食谱",
            "FOOD NOTE / CREAM SOFT",
            "暖奶油底色、黄油黄重点和柔和凹凸卡片，结合大圆角实拍。高光、阴影、图标和文字由原生 HTML/CSS/SVG 排版，再截图为图片。",
        ),
    }
    label, kicker, description = profiles[style]
    design = out / "assets/design"
    design.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(
        ROOT / "assets" / ("recipe" if style != "cream-soft" else "cream-soft") / "gallery.css",
        design / "gallery.css",
    )
    n = len(m["pages"])
    title = label if m.get("demo") else m["title"]
    cards = []
    nav = []
    for i, p in enumerate(m["pages"], 1):
        notes = ""
        if p.get("note") or p.get("sourceNote"):
            notes = (
                "<details><summary>页面说明</summary><p>"
                + esc(p.get("note", ""))
                + "</p><p>"
                + esc(p.get("sourceNote", ""))
                + "</p></details>"
            )
        cards.append(
            '<article class="sample" id="sample-'
            + str(i)
            + '"><div class="sample-head"><b>'
            + str(i).zfill(2)
            + " / "
            + esc(p["function"])
            + '</b><a href="'
            + esc(p["file"])
            + '" target="_blank">可编辑 HTML ↗</a></div><a class="art" href="'
            + esc(p["file"].replace(".html", ".png"))
            + '" target="_blank"><img src="'
            + esc(p["file"].replace(".html", ".png"))
            + '" alt="'
            + esc(p["title"])
            + '"></a><p>'
            + esc(p["title"])
            + "</p>"
            + notes
            + "</article>"
        )
        nav.append(
            '<a href="#sample-'
            + str(i)
            + '">'
            + str(i).zfill(2)
            + " "
            + esc(p["function"])
            + "</a>"
        )
    source_list = "".join(
        "<li>"
        + source_link(s.get("title", s.get("description", "素材")), s.get("url", ""))
        + "<span>"
        + esc(s.get("author", ""))
        + " · "
        + esc(s.get("license", ""))
        + "</span>"
        + ("<span>" + esc(s["changes"]) + "</span>" if s.get("changes") else "")
        + "</li>"
        for s in m["sources"]
    )
    demo = (
        '<p class="demo">本组为独立模板演示；用量和餐单为排版示例。不同来源的步骤照片逐张标为动作参考，不代表同一道菜连续实拍。</p>'
        if m.get("demo")
        else ""
    )
    name = m.get("packageName", "xiaohongshu-food-post.zip")
    package = (
        '<a href="' + esc(name) + '" download>下载 Skill</a>' if (out / name).is_file() else ""
    )
    fallbacks = ""
    if m.get("mediaFallbacks"):
        fallbacks = (
            '<section class="section"><h2>缺图与回退说明</h2><ul>'
            + "".join(
                "<li>" + esc(x["item"]) + "：" + esc(x["reason"]) + "</li>"
                for x in m["mediaFallbacks"]
            )
            + "</ul></section>"
        )
    copy = (out / "post.md").read_text()
    content = (
        """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>"""
        + esc(title)
        + """ · 材料集</title><link rel="stylesheet" href="assets/design/gallery.css"></head><body><main><header><div class="kicker">RECIPE REVIEW</div><h1>"""
        + esc(title)
        + """</h1><p>食谱内容由所选模板进行原生排版并导出。</p><div class="actions"><a href="artwork.html">浏览纯作品</a><a href="images.zip" download>下载 """
        + str(n)
        + """ 张图片</a><a href="editable-html.zip" download>下载可编辑 HTML</a><a href="post.md" download>下载文案</a>"""
        + package
        + """</div>"""
        + demo
        + """</header><nav class="function-nav">"""
        + "".join(nav)
        + """</nav><section class="grid">"""
        + "".join(cards)
        + """</section><section class="section"><h2>标题、正文与话题</h2><button class="copy-button" id="copy">复制文案</button><pre class="copy-block" id="copy-content">"""
        + esc(copy)
        + """</pre></section>"""
        + fallbacks
        + """<section class="section"><details><summary>照片来源与许可</summary><ul>"""
        + source_list
        + """</ul></details><div class="meta-links"><a href="sources.json">素材来源</a><a href="post-input.json">内容 JSON</a><a href="render-report.json">截图检查</a></div></section></main><script>document.getElementById('copy').onclick=async function(){try{await navigator.clipboard.writeText(document.getElementById('copy-content').innerText);this.textContent='已复制';}catch{this.textContent='请选中文字复制';}}</script></body></html>"""
    )
    content = content.replace("RECIPE REVIEW", kicker).replace(
        "食谱内容由所选模板进行原生排版并导出。", description
    )
    (out / "index.html").write_text(content)


def editable_archive(out, m):
    """The archive opens native HTML; gallery download links stay outside it."""
    with zipfile.ZipFile(out / "editable-html.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("index.html", (out / "artwork.html").read_text())
        files = [
            out / "artwork.html",
            out / "post.md",
            out / "post-input.json",
            out / "sources.json",
            out / "manifest.json",
            out / "render-report.json",
        ]
        files.extend(out / p["file"] for p in m["pages"])
        files.extend(out / p["file"].replace(".html", ".png") for p in m["pages"])
        files.extend(p for p in (out / "assets").rglob("*") if p.is_file())
        for p in files:
            if p.is_file():
                archive.write(p, str(p.relative_to(out)))

"""Build an editable emotion note with the selected page layouts. Python standard library only."""

import argparse
import base64
import copy
import html
import json
import mimetypes
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
import backgrounds
import paper_handwriting
import warm_picturebook
import white_dialogue
from font_resources import bootstrap
from text_pages import TEXT_LIMITS, fields_for, is_text_cover, text_body

ASSETS = Path(__file__).resolve().parent.parent / "assets"
STYLES = {
    "white-dialogue": white_dialogue,
    "warm-picturebook": warm_picturebook,
    "paper-handwriting": paper_handwriting,
}


def check_page_shapes(data):
    if not isinstance(data.get("pages"), list) or not data["pages"]:
        raise ValueError("至少需要一页。功能页可以重复、跳过和重排。")
    if not isinstance(data.get("assets", {}), dict):
        raise ValueError("assets 应为素材对象；纯文字稿可省略，不能使用数组或字符串。")
    for i, page in enumerate(data["pages"]):
        if not isinstance(page, dict):
            raise ValueError(f"第{i + 1}页应为包含 type 和本页文字字段的对象，请检查 pages 数组。")


def check(data, assets_dir, layout):
    check_page_shapes(data)
    for i, page in enumerate(data["pages"]):
        kind = page.get("type")
        if kind not in layout.FUNCTIONS:
            raise ValueError(f"第{i + 1}页未知功能：{kind}")
        if layout is paper_handwriting:
            if (
                page.get("position", "center") not in backgrounds.PLACEMENTS
                or page.get("ink", "dark") not in backgrounds.INKS
            ):
                raise ValueError(f"第{i + 1}页的落字位置或墨色无效。")
        if page.get("variant") is not None and (kind != "resonance" or page["variant"] != "text"):
            raise ValueError(f"第{i + 1}页不支持此版式 {page['variant']}。")
        limits = TEXT_LIMITS if kind == "excerpt" or is_text_cover(page, layout) else layout.LIMITS
        for key in fields_for(page, layout):
            value = page.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"第{i + 1}页缺少字段：{key}")
            if "image" in key:
                asset = data.get("assets", {}).get(value)
                if not asset:
                    raise ValueError(
                        f"第{i + 1}页缺少插画：{value}。请按本页画面准备真实素材；示例 JSON 不附带插画。"
                    )
                if (
                    not isinstance(asset, dict)
                    or not isinstance(asset.get("src"), str)
                    or not asset["src"].strip()
                ):
                    raise ValueError(
                        f"第{i + 1}页素材 {value} 缺少有效 src；请填写已取得的本地图片路径或 PNG/JPEG/WebP data URL。"
                    )
                if asset["src"].startswith("data:"):
                    if not re.match(r"^data:image/(png|jpeg|webp);base64,", asset["src"]):
                        raise ValueError("内嵌插画需为 PNG、JPEG 或 WebP。")
                    base64.b64decode(asset["src"].split(",", 1)[1], validate=True)
                elif not (assets_dir / asset["src"]).is_file():
                    raise ValueError(
                        f"第{i + 1}页缺少插画：{value}。请按本页画面准备真实素材；示例 JSON 不附带插画。"
                    )
            elif len(value.replace("\n", "")) > limits[key]:
                raise ValueError(f"第{i + 1}页{key}超过{limits[key]}字，请拆句或另加一页。")


def uri(path):
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


EDITOR = r"""
<script>
const data=JSON.parse(document.getElementById('template-data').textContent);
document.querySelectorAll('[data-asset]').forEach(el=>el.src=data.assets[el.dataset.asset].src);
function setPath(path,value){const keys=path.split('.');let o=data;for(const k of keys.slice(0,-1))o=o[k];o[keys.at(-1)]=value;}
function download(name,text,type){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000);}
function sync(){document.querySelectorAll('[data-bind]').forEach(el=>{const text=el.innerText;setPath(el.dataset.bind,text);el.textContent=text;});document.getElementById('template-data').textContent=JSON.stringify(data).replaceAll('<','\\u003c');}
function validate(){if(document.querySelector('.text-area[data-overflow]')){alert('文字超出本页，请调整断行或拆页。');return false;}const bad=[...document.querySelectorAll('[data-limit]')].find(e=>e.innerText.replaceAll('\n','').length>Number(e.dataset.limit));if(bad){alert('这一段过长，请精简文字或拆成另一页。');bad.focus();return false;}return true;}
document.querySelectorAll('[data-bind]').forEach(el=>{el.contentEditable='plaintext-only';el.spellcheck=false;});
document.querySelectorAll('[data-asset]').forEach(el=>el.addEventListener('dblclick',()=>{const input=document.createElement('input');input.type='file';input.accept='image/png,image/jpeg,image/webp';input.onchange=()=>{if(!input.files[0])return;const reader=new FileReader();reader.onload=()=>{const asset=data.assets[el.dataset.asset];asset.src=reader.result;if(el.classList.contains('sheet-background')){for(const key of ['source_url','image_url','license','license_url','author','search_query'])delete asset[key];asset.alt=input.files[0].name;}document.querySelectorAll('[data-asset]').forEach(img=>{if(img.dataset.asset===el.dataset.asset){img.src=reader.result;img.alt=asset.alt;}});};reader.readAsDataURL(input.files[0]);};input.click();}));
document.getElementById('save-html').onclick=()=>{if(!validate())return;sync();const cloned=document.documentElement.cloneNode(true);cloned.querySelectorAll('[data-asset]').forEach(img=>img.removeAttribute('src'));download('emotion-'+data.style+'-edited.html','<!doctype html>\n'+cloned.outerHTML,'text/html');};
document.getElementById('save-json').onclick=()=>{if(!validate())return;sync();download('emotion-content-edited.json',JSON.stringify(data,null,2),'application/json');};
document.getElementById('export-tip').onclick=()=>alert('保存 HTML 后，用配套 export.py 指向该文件，即可按 .page 导出 1080 × 1440 PNG。导出器会隐藏工具栏。');
</script>
"""


def uses_text_layout(page, layout):
    return layout is paper_handwriting or page["type"] == "excerpt" or is_text_cover(page, layout)


def pages_html(data, layout):
    sections = []
    for index, page in enumerate(data["pages"]):
        kind = page["type"]
        classes = ["page", kind]
        name = layout.FUNCTIONS[kind][0]
        if uses_text_layout(page, layout):
            classes.append("text-page")
            if kind == "resonance":
                classes.append("text-cover")
                if layout is not paper_handwriting:
                    name = "纯文字封面"
            if page.get("image"):
                classes.append("with-art")
            content = (paper_handwriting.page_body if layout is paper_handwriting else text_body)(
                page, index, data
            )
            if layout is paper_handwriting and page.get("background_image"):
                key = page["background_image"]
                asset = data["assets"][key]
                classes.extend(("with-background", "pos-" + page["position"], "ink-" + page["ink"]))
                backdrop = (
                    f'<img class="sheet-background" data-asset="{html.escape(key)}" '
                    f'src="{html.escape(asset["src"])}" alt="{html.escape(asset.get("alt", ""))}">'
                )
                content = backdrop + content
        else:
            content = layout.illustrated_body(index, page, data)
        sections.append(
            f'<section class="{" ".join(classes)}" aria-label="{index + 1} · {name}" data-page="{index + 1}">{content}</section>'
        )
    return "\n".join(sections)


def document(data, css, layout, editable=False, font_script=""):
    edit_hint = "点击文字编辑" + (" · 双击图片替换" if data["assets"] else "")
    toolbar = (
        f'<nav class="editor-tools"><strong>{layout.LABEL}</strong><small>{edit_hint}</small><button id="save-html">保存 HTML</button><button id="save-json">导出内容 JSON</button><button id="export-tip">如何导出图片</button></nav>'
        if editable
        else ""
    )
    script = (
        '<script id="template-data" type="application/json">'
        + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        + "</script>"
        + EDITOR
        if editable
        else ""
    )
    has_text = any(uses_text_layout(p, layout) for p in data["pages"])
    fit_script = (
        "<script>" + (Path(__file__).resolve().parent / "fit.js").read_text() + "</script>"
        if has_text
        else ""
    )
    visual = (
        data
        if not editable
        else {**data, "assets": {k: {**v, "src": ""} for k, v in data["assets"].items()}}
    )
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>'
        + layout.LABEL
        + "</title><style>"
        + css
        + '</style></head><body class="'
        + ("editing" if editable else "")
        + '">'
        + toolbar
        + pages_html(visual, layout)
        + script
        + font_script
        + fit_script
        + "</body></html>"
    )


def gallery(data, layout, style_dir):
    e = html.escape
    post = data["post"]
    note = e(post.get("fiction_note", ""))
    context = f"<p>{note}</p>" if note else ""
    sources = backgrounds.credits(data)
    if sources:
        links = "".join(f'<li><a href="{e(url)}">{e(label)}</a></li>' for label, url in sources)
        context += f"<aside><h3>背景图片来源</h3><ul>{links}</ul></aside>"
    if any(p.get("background_status") == "bundled-paper" for p in data["pages"]):
        context += (
            "<p>使用随包纸纹的页面："
            + "、".join(
                str(i)
                for i, p in enumerate(data["pages"], 1)
                if p.get("background_status") == "bundled-paper"
            )
            + "。</p>"
        )
    cards = []
    for i, page in enumerate(data["pages"], 1):
        kind = page["type"]
        name = layout.FUNCTIONS[kind][0]
        if is_text_cover(page, layout) and layout is not paper_handwriting:
            name = "纯文字封面"
        purpose = f"<p>{e(layout.FUNCTIONS[kind][1])}</p>" if layout is paper_handwriting else ""
        src = f"pages/{i:02d}-{kind}.png"
        cards.append(
            f'<article class="card"><a class="preview" href="{src}"><img src="{src}" alt="{i} · {name}"></a><div class="card-text"><span class="number">{i:02d}</span><h2>{name}</h2>{purpose}<a href="{src}" download>下载此页 ↗</a></div></article>'
        )
    return (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{e(post["title"])}</title><style>{(style_dir / "gallery.css").read_text()}</style><main><header><div class="eyebrow">{layout.LABEL}</div>'
        f'<h1>{e(post["title"])}</h1></header><nav class="actions"><a href="images.zip" download>下载 {len(cards)} 张组图</a>'
        '<a href="editable.html">打开可编辑稿</a><a href="artwork.html">连续阅读</a><a href="post.txt" download>下载笔记文案</a></nav>'
        f'<section class="grid">{"".join(cards)}</section><section class="copy"><div><h2>配套文案</h2><pre>{e(post["body"])}</pre>'
        f'<p class="chips">{e(" ".join("#" + t for t in post["tags"]))}</p>{context}</div></section></main></html>'
    )


def build(
    data_path,
    assets_dir,
    out,
    render=True,
    browser=None,
    offline=False,
    *,
    new_post=False,
    font_assets=None,
    font_mode="auto",
    font_timeout=20,
):
    data = json.loads(data_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(
            "内容 JSON 顶层应为对象，包含 post 和 pages；请勿传入数组、字符串或 null。"
        )
    if new_post and not data.get("style"):
        raise ValueError(f"新作品须按内容和素材明确选择 style：{', '.join(STYLES)}。")
    style = data.setdefault("style", "white-dialogue")
    if not isinstance(style, str) or style not in STYLES:
        raise ValueError(f"未知模板 {style}，可用模板为 {', '.join(STYLES)}。")
    layout = STYLES[style]
    style_dir = ASSETS / style
    post = data.get("post")
    if not isinstance(post, dict):
        raise ValueError(
            '缺少有效 post 对象；请在内容 JSON 中填写 post: {"title": "标题", "body": "正文", "tags": []}，保留已有 pages 后重试。'
        )
    if not all(isinstance(post.get(k), str) and post[k].strip() for k in ("title", "body")):
        raise ValueError("post 需要非空 title 和 body。")
    for k in ("tags", "alternative_titles"):
        if not isinstance(post.setdefault(k, []), list) or not all(
            isinstance(v, str) for v in post[k]
        ):
            raise ValueError(f"post.{k} 应为字符串数组。")
    if out.exists() and any(out.iterdir()):
        raise ValueError("请为本次笔记指定一个新的或空的交付目录。")
    check_page_shapes(data)
    if layout is paper_handwriting:
        backgrounds.prepare(data, offline)
    check(data, assets_dir, layout)
    images = out / "assets"
    images.mkdir(parents=True, exist_ok=True)
    used = dict.fromkeys(
        p[field] for p in data["pages"] for field in fields_for(p, layout) if "image" in field
    )
    data["assets"] = {key: data["assets"][key] for key in used}
    for i, asset in enumerate(data["assets"].values(), 1):
        src = asset["src"]
        if src.startswith("data:"):
            mime, encoded = src.split(",", 1)
            ext = mime.split("/")[1].split(";")[0]
            raw = base64.b64decode(encoded, validate=True)
        else:
            file = assets_dir / src
            if not file.resolve().is_relative_to(assets_dir.resolve()):
                raise ValueError(f"插画应位于指定素材目录：{src}")
            ext = file.suffix.lower().lstrip(".")
            if ext not in ("jpg", "jpeg", "webp", "png"):
                raise ValueError(f"插画应为 PNG、JPEG 或 WebP：{src}")
            raw = file.read_bytes()
        asset["src"] = f"assets/figure-{i:02d}.{ext}"
        (out / asset["src"]).write_bytes(raw)
    if layout is paper_handwriting:
        for page in data["pages"]:
            if page.get("background_image"):
                backgrounds.composition(page, out / data["assets"][page["background_image"]]["src"])
    css = (style_dir / "templates.css").read_text()
    if any(uses_text_layout(p, layout) for p in data["pages"]):
        css = (ASSETS / "text-pages/layout.css").read_text() + "\n" + css
    if layout is paper_handwriting:
        resources = [style_dir / "paper.webp"]
        license_file = style_dir / "LongCang-OFL.txt"
    else:
        resources = []
        license_file = ASSETS / "white-dialogue/WenKai-OFL.txt"
    for resource in [*resources, license_file]:
        shutil.copy2(resource, images / resource.name)
    family = "Long Cang" if layout is paper_handwriting else "LXGW WenKai"
    font_script = bootstrap(
        [family],
        font_assets,
        "offline" if offline else font_mode,
        font_timeout,
        {family: license_file.read_text(encoding="utf-8")},
    )
    (out / "artwork.html").write_text(document(data, css, layout, font_script=font_script))
    inline = copy.deepcopy(data)
    for asset in inline["assets"].values():
        asset["src"] = uri(out / asset["src"])
    inline_css = css
    for resource in resources:
        inline_css = inline_css.replace("assets/" + resource.name, uri(images / resource.name))
    embedded = document(inline, inline_css, layout, editable=True, font_script=font_script)
    license_text = html.escape(license_file.read_text())
    (out / "editable.html").write_text(
        embedded.replace("</body>", f'<template id="font-license">{license_text}</template></body>')
    )
    (out / "content.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    copy_text = "\n\n".join(
        v for v in [post["title"], post["body"], " ".join("#" + t for t in post["tags"])] if v
    )
    if post["alternative_titles"]:
        copy_text += "\n\n备选标题：\n" + "\n".join(post["alternative_titles"])
    sources = backgrounds.credits(data)
    if sources:
        copy_text += "\n\n背景图片来源\n" + "\n".join(f"{label} {url}" for label, url in sources)
    (out / "post.txt").write_text(copy_text + "\n")
    if render:
        from export import export

        report = export(out / "artwork.html", out / "pages", browser)
        frozen = Path(report["frozen_html"]).read_text(encoding="utf-8")
        resolved = "".join(re.findall(r'<style data-note-fonts="[^"]*">.*?</style>', frozen, re.S))
        status = (
            '<meta name="note-font-status" content="'
            + html.escape(json.dumps(report["fontResolution"], ensure_ascii=False), quote=True)
            + '">'
        )
        editable_path = out / "editable.html"
        editable = re.sub(
            r"<script data-note-font-loader>.*?</script>", "", editable_path.read_text(), flags=re.S
        )
        editable_path.write_text(editable.replace("</head>", resolved + status + "</head>"))
        (out / "render-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
        from publish_images import publish

        publish(
            out,
            out / "editable.html",
            [out / "pages" / f"{p['page']:02}-{p['type']}.png" for p in report["pages"]],
            scene="情感",
            caption=post,
        )
        (out / "index.html").write_text(gallery(data, layout, style_dir))
    print(f"{len(data['pages'])} 页 · {out.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--assets", type=Path, help="默认相对于内容 JSON 寻找插画。")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--browser", help="可选，本机 Chromium 或 Chrome 的可执行路径。")
    parser.add_argument(
        "--html-only", action="store_true", help="仅制作 HTML、内容数据与文案，不导出 PNG。"
    )
    parser.add_argument("--offline", action="store_true", help="复用已有背景，缺图使用随包纸纹。")
    parser.add_argument(
        "--new-post", action="store_true", help="新作必须明确选择 style；省略风格仅供旧工程重导。"
    )
    parser.add_argument("--font-mode", choices=["auto", "offline", "system"], default="auto")
    parser.add_argument(
        "--font-assets", type=Path, help="本次可选字体目录，含 fonts.json 和授权 WOFF2"
    )
    parser.add_argument("--font-timeout", type=float, default=20)
    args = parser.parse_args()
    try:
        build(
            args.data,
            args.assets or args.data.parent,
            args.out,
            not args.html_only,
            args.browser,
            args.offline,
            new_post=args.new_post,
            font_assets=args.font_assets,
            font_mode=args.font_mode,
            font_timeout=args.font_timeout,
        )
    except (OSError, ValueError, TypeError, KeyError, ImportError) as error:
        parser.exit(
            1,
            f"情感图文构建失败：{error}\n请修正上述输入或依赖问题，核对本次目录内已完成的文件；保留原稿，用新的交付目录重试。\n",
        )

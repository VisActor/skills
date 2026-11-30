#!/usr/bin/env python3
"""Export validated food HTML to PNG, then build a portable delivery gallery."""

import argparse
import hashlib
import html
import json
import os
import sys
import threading
import zipfile
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
from urllib.parse import quote

from font_resources import freeze
from playwright.sync_api import sync_playwright


def esc(v):
    return html.escape(str(v), quote=True)


def gallery(out, m):
    from review_gallery import gallery as render

    return render(out, m)


@contextmanager
def local_origin(out):
    """Expose only this generated delivery on an ephemeral loopback port."""

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(out)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:" + str(server.server_address[1]) + "/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def cream_state(page):
    return page.evaluate(
        """async()=>{await document.fonts.ready;await Promise.all([...document.images].map(i=>i.decode()));await Promise.all([...document.querySelectorAll('svg.asset-window image')].map(e=>{const i=new Image();i.src=e.getAttribute('href');return i.decode()}));const root=document.querySelector('.page').getBoundingClientRect();const bad=[];for(const e of document.querySelectorAll('[data-check],.photo-role,.photo-pin')){if(!e.getClientRects().length)continue;const r=e.getBoundingClientRect();if(r.bottom>root.bottom-20||r.top<root.top+16||r.left<root.left+20||r.right>root.right-20)bad.push(e.innerText);const range=document.createRange();range.selectNodeContents(e);for(const t of range.getClientRects()){if(t.bottom>root.bottom-16||t.top<root.top+12||t.left<root.left+16||t.right>root.right-16)bad.push(e.innerText);let ancestor=e;while(ancestor&&ancestor.className!=='page'){const style=getComputedStyle(ancestor),a=ancestor.getBoundingClientRect();if(['hidden','clip'].includes(style.overflowY)&&(t.bottom>a.bottom+2||t.top<a.top-2))bad.push(e.innerText+'（被容器裁切）');if(['hidden','clip'].includes(style.overflowX)&&(t.right>a.right+2||t.left<a.left-2))bad.push(e.innerText+'（被容器裁切）');ancestor=ancestor.parentElement;}}}return{images:document.images.length,bad:[...new Set(bad)],size:[root.width,root.height],fontFamily:getComputedStyle(document.querySelector('h1')).fontFamily}}"""
    )


def export(out, *, review_materials=False):
    m = json.loads((out / "manifest.json").read_text())
    results = []
    style = m.get("style", "photo-recipe")
    if style not in ("cream-soft", "photo-recipe", "photo-collage", "illustrated-recipe"):
        raise ValueError("Unknown output style")
    with local_origin(out) as origin, sync_playwright() as pw:
        kwargs = {"headless": True, "args": ["--allow-file-access-from-files"]}
        if os.getenv("FOOD_BROWSER"):
            kwargs["executable_path"] = os.environ["FOOD_BROWSER"]
        browser = pw.chromium.launch(**kwargs)
        page = browser.new_page(viewport={"width": 1080, "height": 1440}, device_scale_factor=1)
        for p in m["pages"]:
            file = (out / p["file"]).resolve()
            if not file.is_relative_to(out.resolve()) or file.suffix != ".html":
                raise ValueError("Page file must be generated HTML inside output directory")
            page.goto(origin + quote(p["file"]), wait_until="load")
            font_resolution = freeze(page)
            state = cream_state(page)
            state["fontResolution"] = font_resolution
            file.write_text(page.content(), encoding="utf-8")
            if state["size"] != [1080, 1440]:
                raise ValueError("Unexpected page dimensions")
            if state["bad"]:
                raise ValueError(
                    p["file"]
                    + " failed; split long content into continuation pages: "
                    + json.dumps(state, ensure_ascii=False)
                )
            png = out / p["file"].replace(".html", ".png")
            page.locator(".page").screenshot(path=str(png))
            state.update(file=png.name, sha256=hashlib.sha256(png.read_bytes()).hexdigest())
            results.append(state)
        browser.close()
    font_strategy = "system Chinese serif + sans; awaited fonts and image decode"
    if style == "illustrated-recipe":
        font_strategy = (
            "CDN -> optional local WOFF2 -> system fallback; resolved before layout, frozen in HTML"
        )
    (out / "render-report.json").write_text(
        json.dumps(
            {"size": [1080, 1440], "style": style, "pages": results, "fontStrategy": font_strategy},
            ensure_ascii=False,
            indent=2,
        )
    )
    from publish_images import publish

    delivery = publish(out, None, [out / p["file"] for p in results], scene="美食", caption=m)
    if review_materials:
        with zipfile.ZipFile(out / "images.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for result in results:
                archive.write(out / result["file"], result["file"])
        from review_gallery import editable_archive

        editable_archive(out, m)
        from portable import standalone

        (out / "editable.html").write_text(standalone(out), encoding="utf-8")
        gallery(out, m)
    print(
        json.dumps(
            {"exported": len(results), "out": str(out), "deliverable": str(delivery / "图文.html")},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--review-materials",
        action="store_true",
        help="在工作目录另外生成材料集、图片 ZIP 和可编辑稿",
    )
    args = parser.parse_args()
    export(args.out.resolve(), review_materials=args.review_materials)

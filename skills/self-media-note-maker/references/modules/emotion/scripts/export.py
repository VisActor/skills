"""Export page sections from native or edited HTML with a local Chromium browser."""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
from zipfile import ZIP_DEFLATED, ZipFile

from font_resources import freeze
from playwright.sync_api import sync_playwright


def export(html_path, out, browser_path):
    out.mkdir(parents=True, exist_ok=True)
    report = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=browser_path, headless=True)
        page = browser.new_page(viewport={"width": 1200, "height": 1600}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded")
        page.add_style_tag(
            content=".editor-tools{display:none!important}.page{margin:0 auto 20px!important}"
        )
        font_resolution = freeze(page)
        page.evaluate("typeof fitTextPages === 'function' && fitTextPages()")
        page.evaluate("document.fonts.ready")
        page.locator("img").evaluate_all("(els)=>Promise.all(els.map(i=>i.decode()))")
        font_loaded = bool(font_resolution) and all(r["status"] == "loaded" for r in font_resolution)
        if page.locator(".text-area[data-overflow]").count():
            raise ValueError("文字超出页面，请调整断行或拆页。")
        for i, el in enumerate(page.locator(".page").all(), 1):
            kind = el.get_attribute("class").split()[1]
            if not re.fullmatch(r"[a-z][a-z0-9-]*", kind):
                raise ValueError("无效页面类型")
            metrics = el.evaluate("""el=>{const r=el.getBoundingClientRect();return {
                width:r.width,height:r.height,
                brokenImages:[...el.querySelectorAll('img')].filter(x=>!x.complete||!x.naturalWidth).map(x=>x.alt),
                textOutsidePage:[...el.querySelectorAll('.words')].filter(x=>{const b=x.getBoundingClientRect();return b.left<r.left||b.right>r.right||b.top<r.top||b.bottom>r.bottom}).map(x=>x.textContent),
                textOverlaps:(()=>{const t=[...el.querySelectorAll('.words')];let overlaps=[];for(let a=0;a<t.length;a++)for(let b=a+1;b<t.length;b++){const x=t[a].getBoundingClientRect(),y=t[b].getBoundingClientRect();if(Math.min(x.right,y.right)-Math.max(x.left,y.left)>2&&Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>2)overlaps.push([t[a].textContent,t[b].textContent]);}return overlaps;})()
            }}""")
            el.screenshot(path=str(out / f"{i:02d}-{kind}.png"))
            report.append({"page": i, "type": kind, **metrics})
        html_path.write_text(page.content(), encoding="utf-8")
        browser.close()
    result = {
        "font_loaded": font_loaded,
        "fontResolution": font_resolution,
        "js_errors": errors,
        "pages": report,
    }
    assert report and not errors
    assert all(
        r["width"] == 1080
        and r["height"] == 1440
        and not r["brokenImages"]
        and not r["textOutsidePage"]
        and not r["textOverlaps"]
        for r in report
    ), result
    with ZipFile(out.parent / "images.zip", "w", ZIP_DEFLATED) as archive:
        for r in report:
            name = f"{r['page']:02d}-{r['type']}.png"
            archive.write(out / name, name)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--browser", default=None)
    parser.add_argument("--report", type=Path)
    a = parser.parse_args()
    result = export(a.html, a.out, a.browser)
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))

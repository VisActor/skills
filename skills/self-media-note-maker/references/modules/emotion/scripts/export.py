"""Export into a fresh directory; never modify the user's input HTML."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
from browser_resources import browser_path as select_browser
from font_resources import freeze
from playwright.sync_api import sync_playwright


class ExportError(ValueError):
    def __init__(self, result):
        self.result = result
        super().__init__(result["error"])


def export(html_path, out, browser_path, report_path=None):
    browser_path = select_browser(browser_path)
    html_path, out = Path(html_path).resolve(), Path(out).resolve()
    report_path = Path(report_path).resolve() if report_path else out.parent / "export-report.json"
    frozen = out.parent / "exported.html"
    archive_path = out.parent / "images.zip"
    if any(p.exists() for p in (out, frozen, archive_path, report_path)):
        raise ValueError(
            "导出位置已有文件：先核对 export-report.json 和已生成文件；使用新的交付目录重试，原稿和旧产物不会覆盖。"
        )
    if any(p == html_path for p in (frozen, archive_path, report_path)) or html_path.is_relative_to(
        out
    ):
        raise ValueError("输入原稿不能位于导出目录或报告/固化文件路径；请选择新的交付目录。")
    if not html_path.is_file():
        raise ValueError("输入 HTML 不存在；请提供已保存的编辑稿路径。")
    before = hashlib.sha256(html_path.read_bytes()).hexdigest()
    result = {
        "status": "running",
        "input": str(html_path),
        "input_sha256": before,
        "input_unchanged": True,
        "pages": [],
        "js_errors": [],
        "completed": [],
        "failed_step": None,
        "skipped": [],
        "frozen_html": str(frozen),
    }
    step = "启动浏览器"
    out.mkdir(parents=True)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=browser_path, headless=True)
            try:
                page = browser.new_page(
                    viewport={"width": 1200, "height": 1600}, device_scale_factor=1
                )
                page.on("pageerror", lambda e: result["js_errors"].append(str(e)))
                step = "读取 HTML、字体和图片"
                page.goto(html_path.as_uri(), wait_until="domcontentloaded")
                page.evaluate(
                    """()=>{let s=document.getElementById('note-export-style');if(!s){s=document.createElement('style');s.id='note-export-style';document.head.append(s)}s.textContent='.editor-tools{display:none!important}.page{margin:0 auto 20px!important}'}"""
                )
                records = freeze(page)
                result.update(
                    fontResolution=records,
                    font_loaded=bool(records) and all(r["status"] == "loaded" for r in records),
                )
                page.evaluate("typeof fitTextPages === 'function' && fitTextPages()")
                page.evaluate("document.fonts.ready")
                page.locator("img").evaluate_all("(els)=>Promise.all(els.map(i=>i.decode()))")
                step = "校验页面"
                elements = page.locator(".page").all()
                if not elements:
                    raise ValueError("没有找到 .page 页面；请检查输入是否为本场景的图文 HTML。")
                if result["js_errors"]:
                    raise ValueError("页面 JavaScript 错误：" + "; ".join(result["js_errors"]))
                if page.locator(".text-area[data-overflow]").count():
                    raise ValueError("文字超出页面；请缩短断行或拆页后另存稿件再导出。")
                for i, el in enumerate(elements, 1):
                    step = f"第{i}页校验与截图"
                    classes = el.get_attribute("class").split()
                    kind = classes[1] if len(classes) > 1 else "page"
                    if not re.fullmatch(r"[a-z][a-z0-9-]*", kind):
                        raise ValueError(f"第{i}页类型无效；请检查页面 class。")
                    metrics = el.evaluate("""el=>{const r=el.getBoundingClientRect(),t=[...el.querySelectorAll('.words')];return {
                      width:r.width,height:r.height,
                      brokenImages:[...el.querySelectorAll('img')].filter(x=>!x.complete||!x.naturalWidth).map(x=>x.alt),
                      textOutsidePage:t.filter(x=>{const b=x.getBoundingClientRect();return b.left<r.left||b.right>r.right||b.top<r.top||b.bottom>r.bottom}).map(x=>x.textContent),
                      textOverlaps:(()=>{const overlaps=[];for(let a=0;a<t.length;a++)for(let b=a+1;b<t.length;b++){const x=t[a].getBoundingClientRect(),y=t[b].getBoundingClientRect();if(Math.min(x.right,y.right)-Math.max(x.left,y.left)>2&&Math.min(x.bottom,y.bottom)-Math.max(x.top,y.top)>2)overlaps.push([t[a].textContent,t[b].textContent]);}return overlaps;})()
                    }}""")
                    if (
                        metrics["width"] != 1080
                        or metrics["height"] != 1440
                        or any(
                            metrics[k] for k in ("brokenImages", "textOutsidePage", "textOverlaps")
                        )
                    ):
                        raise ValueError(
                            "页面尺寸、图片或文字边界不合格；核对报告并调整该页："
                            + json.dumps(metrics, ensure_ascii=False)
                        )
                    target = out / f"{i:02d}-{kind}.png"
                    el.screenshot(path=str(target))
                    result["pages"].append({"page": i, "type": kind, **metrics})
                    result["completed"].append(str(target))
                if result["js_errors"]:
                    raise ValueError("页面 JavaScript 错误：" + "; ".join(result["js_errors"]))
                step = "另存固化 HTML"
                frozen.write_text(page.content(), encoding="utf-8")
                result["completed"].append(str(frozen))
            finally:
                browser.close()
        step = "图片打包"
        with ZipFile(archive_path, "x", ZIP_DEFLATED) as archive:
            for target in result["completed"]:
                if Path(target).suffix == ".png":
                    archive.write(target, Path(target).name)
        result["completed"].append(str(archive_path))
        result["status"] = "success"
    except Exception as exc:
        result.update(
            status="partial_failure" if result["completed"] else "failed",
            error=str(exc),
            failed_step=step,
            skipped=["未完成页面", "完整成品交付（失败时禁止宣称完成）"],
            next_step="先核对本报告 completed 和实际文件；保留原稿，修正失败页面或环境后换新交付目录重试。",
        )
    finally:
        result["input_unchanged"] = hashlib.sha256(html_path.read_bytes()).hexdigest() == before
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if result["status"] != "success":
        raise ExportError(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--browser", default=None)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                export(args.html, args.out, args.browser, args.report), ensure_ascii=False, indent=2
            )
        )
    except ExportError as exc:
        print(json.dumps(exc.result, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(1)
    except (ValueError, OSError) as exc:
        print("导出未完成：" + str(exc), file=sys.stderr)
        sys.exit(1)

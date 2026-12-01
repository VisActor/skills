#!/usr/bin/env python3
"""Check self-contained, static magazine HTML and export each data-page to PNG."""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
from browser_resources import browser_path as select_browser

AUDIT = r"""async () => {
  const errors = [];
  const pages = [...document.querySelectorAll('[data-page]')];
  if (!pages.length) errors.push('No [data-page] elements');
  if (document.querySelector('script,iframe,canvas,video,audio,object,embed'))
    errors.push('Use static HTML/SVG/images only; remove scripts or embedded runtime media');
  const fonts = [...document.fonts].map(f => ({family:f.family,status:f.status}));
  for (const f of fonts) if (f.status === 'error') errors.push('Font failed: '+f.family);
  const describe = el => el.tagName.toLowerCase()+(el.id?'#'+el.id:'')+' '+(el.textContent||'').trim().slice(0,45);
  const decoded = new Map();
  const decode = async url => {
    if (!decoded.has(url)) decoded.set(url, (async () => {
      try {
        const image = new Image(); image.src = url;
        await Promise.race([image.decode(),
          new Promise((_,reject) => setTimeout(() => reject(Error('Image decode timed out')), 5000))]);
        return image.naturalWidth > 0;
      } catch { return false; }
    })());
    return decoded.get(url);
  };
  const urls = value => [...(value||'').matchAll(/url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*))\s*\)/gi)]
    .map(m => (m[1] || m[2] || m[3] || '').trim());
  const raster = url => /^data:image\/(png|jpe?g|webp|avif|gif);base64,/i.test(url);
  const ownResources = el => {
    const found = [];
    if (el.matches('img')) found.push(el.currentSrc || el.getAttribute('src') || '');
    if (el.localName === 'image') found.push(el.getAttribute('href') || el.getAttribute('xlink:href') || '');
    for (const pseudo of [null,'::before','::after']) {
      const css = getComputedStyle(el,pseudo);
      found.push(...urls(css.backgroundImage), ...urls(css.maskImage),
        ...urls(css.getPropertyValue('-webkit-mask-image')), ...urls(css.content));
    }
    return [...new Set(found)].filter(url => !url.startsWith('#'));
  };
  const info = [];
  for (const [index,page] of pages.entries()) {
    const box = page.getBoundingClientRect(), style = getComputedStyle(page);
    const backdrop = page.matches('.route') && page.querySelector('.route-background');
    if (backdrop || page.dataset.routeLayout === 'alternating-v1') {
      const map = page.querySelector('.map');
      const stops = map ? [...map.querySelectorAll(':scope > .stop')] : [];
      if (stops.length < 2) errors.push(`Page ${index+1}: route needs at least two station cards`);
      if (map) {
        const mid = map.getBoundingClientRect().left + map.clientWidth / 2;
        if (stops.some((el,i) => {
          const card = el.getBoundingClientRect();
          return i % 2 ? card.left < mid : card.right > mid;
        })) errors.push(`Page ${index+1}: route station cards must alternate left and right`);
      }
    }
    if (backdrop && ![null,'::before','::after'].some(pseudo =>
      getComputedStyle(backdrop,pseudo).backgroundImage.includes('gradient('))) {
      errors.push(`Page ${index+1}: missing route photo contrast mask`);
    }
    const fanPhotos = [...page.querySelectorAll('.fan .slice')].map(cell =>
      [cell,...cell.querySelectorAll('*')].flatMap(ownResources).find(raster)).filter(Boolean);
    if (new Set(fanPhotos).size !== fanPhotos.length) {
      errors.push(`Page ${index+1}: repeated photo in cover fan`);
    }
    if (page.parentElement.closest('[data-page]')) errors.push('Nested data-page');
    if (box.width < 1 || box.height < 1 || !Number.isInteger(box.width) || !Number.isInteger(box.height))
      errors.push(`Page ${index+1}: expected positive integer pixel dimensions`);
    if (style.transform !== 'none') errors.push(`Page ${index+1}: remove page transform`);
    if (!page.textContent.trim() && !page.querySelector('img,svg,[role="img"],[data-image-policy="raster"]') &&
        !ownResources(page).length) errors.push(`Page ${index+1}: empty`);
    const within = (a,b) => a.left >= b.left-1 && a.top >= b.top-1 && a.right <= b.right+1 && a.bottom <= b.bottom+1;
    // Inspect actual rendered carriers, not just a whitelist of marked <img>s.
    // Includes CSS/pseudo backgrounds and SVG <image> inside patterns/defs.
    for (const slot of [page,...page.querySelectorAll('*')]) {
      const resources = ownResources(slot);
      const explicit = slot.getAttribute('data-image-policy');
      const carrier = resources.length || slot.matches('img,image,svg,[role="img"],[data-image-policy],[data-placeholder]');
      if (!carrier) continue;
      const owner = slot.closest('[data-image-policy]');
      const policy = owner?.getAttribute('data-image-policy');
      const label = `Page ${index+1}: image slot ${describe(slot)}`;
      if (!owner || !['raster','diagram','decorative'].includes(policy))
        errors.push(label+': missing/invalid data-image-policy');
      const placeholderText = [slot.getAttribute('alt'),slot.getAttribute('aria-label'),
        slot.getAttribute('title'),slot.querySelector('title')?.textContent].filter(Boolean).join(' ');
      if (slot.hasAttribute('data-placeholder') ||
          /(?:^|[\s_-])placeholder(?:$|[\s_-])/i.test(slot.getAttribute('class')||'') ||
          /占位|待补(?:图|图片)|placeholder/i.test(placeholderText))
        errors.push(label+': unresolved placeholder');
      if (policy === 'diagram' || policy === 'decorative') {
        if (!owner.getAttribute('data-image-reason')?.trim())
          errors.push(label+': diagram/decorative exception needs data-image-reason');
        continue;
      }
      const allResources = explicit === 'raster'
        ? [...new Set([resources,...[...slot.querySelectorAll('*')].map(ownResources)].flat())]
        : resources;
      if ((explicit === 'raster' || slot.matches('img,image,[role="img"]')) && !allResources.length)
        errors.push(label+': content image requires acquired photo/generated illustration; missing asset');
      if (policy === 'raster' && slot.matches('svg') && !allResources.length)
        errors.push(label+': content image requires acquired photo/generated illustration; geometry is not a photo');
      for (const url of allResources) {
        if (!raster(url)) errors.push(label+': content image requires embedded raster; SVG/placeholders/external assets are not allowed');
        else if (!await decode(url)) errors.push(label+': broken content image');
      }
    }
    for (const el of [page,...page.querySelectorAll('*')]) {
      if (el.closest('defs,title,desc,clipPath,mask,style')) continue;
      const css = getComputedStyle(el), r = el.getBoundingClientRect();
      if (css.display === 'none' || css.visibility === 'hidden' || (!r.width && !r.height)) continue;
      if (!within(r,box)) errors.push(`Page ${index+1}: outside page: ${describe(el)}`);
      const svg = el.ownerSVGElement;
      if (svg && !within(r,svg.getBoundingClientRect())) errors.push(`Page ${index+1}: outside SVG: ${describe(el)}`);
      // Visible font ascenders can exceed line-height without clipping copy.
      if (!svg && (el.scrollWidth > el.clientWidth+1 ||
          ((el === page || css.overflowY !== 'visible') && el.scrollHeight > el.clientHeight+1)) && css.display !== 'inline')
        errors.push(`Page ${index+1}: overflowing box: ${describe(el)}`);
      if (css.webkitLineClamp && css.webkitLineClamp !== 'none' && css.webkitLineClamp !== '0')
        errors.push(`Page ${index+1}: line clamp hides copy: ${describe(el)}`);
      if (el.tagName === 'IMG' && (!el.complete || !el.naturalWidth)) errors.push(`Page ${index+1}: broken image`);
      for (const child of el.childNodes) {
        if (child.nodeType !== Node.TEXT_NODE || !child.textContent.trim() || svg) continue;
        const range = document.createRange(); range.selectNodeContents(child);
        for (const rect of range.getClientRects()) {
          if (!within(rect,box)) errors.push(`Page ${index+1}: text outside page: ${describe(el)}`);
          if (css.overflow !== 'visible' && !within(rect,r)) errors.push(`Page ${index+1}: clipped text: ${describe(el)}`);
        }
      }
    }
    info.push({page:index+1,width:box.width,height:box.height,fontFamily:style.fontFamily});
  }
  return {pages:info,fonts,errors:[...new Set(errors)]};
}"""


def export(
    html: Path,
    output: Path,
    browser_path: str | None = None,
    font_mode: str = "auto",
    font_assets: Path | None = None,
    font_timeout: float = 20,
    *,
    caption=None,
) -> dict:
    if font_mode not in ("auto", "offline", "system") or font_timeout <= 0:
        raise ValueError("Invalid font mode or timeout")
    html = html.resolve(strict=True)
    output = output.resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    report = {"ok": False, "pages": [], "errors": [], "externalRequests": []}
    try:
        spec = importlib.util.spec_from_file_location(
            "magazine_environment", Path(__file__).with_name("check_environment.py")
        )
        environment = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(environment)
        report["environment"] = environment.check(select_browser(browser_path))
        if not report["environment"]["ok"]:
            report["errors"].extend(report["environment"]["errors"])
            raise ValueError("Export prerequisites unavailable; see environment in report.json")
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            options = {"headless": True}
            selected_browser = select_browser(browser_path)
            if selected_browser:
                options["executable_path"] = selected_browser
            with pw.chromium.launch(**options) as browser:
                context = browser.new_context(
                    viewport={"width": 1600, "height": 1600},
                    device_scale_factor=1,
                    java_script_enabled=False,
                )

                def route_request(route):
                    request = route.request
                    if request.url == html.as_uri() and request.is_navigation_request():
                        route.continue_()
                    elif request.url.startswith("data:"):
                        route.continue_()
                    else:
                        report["externalRequests"].append(request.url)
                        route.abort()

                context.route("**/*", route_request)
                page = context.new_page()
                page.set_default_timeout(15000)
                page.goto(html.as_uri(), wait_until="load", timeout=30000)
                title = page.title()
                spec = importlib.util.spec_from_file_location(
                    "magazine_font_loading", Path(__file__).with_name("font_loading.py")
                )
                font_loader = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(font_loader)
                report["fontResolution"] = font_loader.resolve_fonts(
                    page,
                    context.request,
                    font_assets or Path(__file__).resolve().parent.parent / "assets",
                    font_mode,
                    font_timeout,
                )
                page.evaluate("""() => Promise.race([
                    Promise.all([document.fonts.ready,
                        ...[...document.images].map(i => i.decode().catch(() => {}))]),
                    new Promise((_, reject) => setTimeout(() => reject(Error('Resources timed out')), 15000))
                ])""")
                magazine = Path(__file__).resolve().parent.parent / "assets/magazine"
                if page.locator(
                    "article.route .route-background, article.geographic-route .map-layout, article.culture .landscape-band, article.detail .detail-grid, article.photo-essay, article.itinerary .day-cols, article.checklist .check-cols, article.comparison .compare-table, article.annotation .annotation-frame"
                ).count():
                    if not page.locator("#travel-phone-reading").count():
                        page.evaluate(
                            """css => {
                            const style = document.createElement('style');
                            style.id = 'travel-phone-reading';
                            style.textContent = css;
                            document.head.appendChild(style);
                        }""",
                            (magazine / "phone-reading.css").read_text(),
                        )
                if page.locator('article[data-summary-layout="editorial-weather-v1"]').count():
                    summary = (magazine.parent / "summary-pages.html").read_text(encoding="utf-8")
                    summary_css = re.search(
                        r'<style id="travel-summary-layout">([\s\S]*?)</style>', summary
                    )
                    if not summary_css:
                        raise ValueError("Travel summary layout stylesheet is missing")
                    page.evaluate(
                        """css => {
                        document.querySelector('#travel-summary-layout')?.remove();
                        const style=document.createElement('style');
                        style.id='travel-summary-layout';style.textContent=css;
                        document.head.appendChild(style);
                    }""",
                        summary_css.group(1),
                    )
                    report["summaryLayout"] = page.evaluate(
                        Path(__file__).with_name("summary_layout.js").read_text()
                    )
                if page.locator(
                    'article.travel-page[data-layout-version="2"],article[data-summary-layout="editorial-weather-v1"]'
                ).count():
                    template = (magazine.parent / "content-pages.html").read_text(encoding="utf-8")
                    match = re.search(
                        r'<style id="travel-content-layout">([\s\S]*?)</style>', template
                    )
                    if not match:
                        raise ValueError("Travel content layout stylesheet is missing")
                    page.evaluate(
                        """css => {
                        document.querySelector('#travel-content-layout')?.remove();
                        const style = document.createElement('style');
                        style.id = 'travel-content-layout';style.textContent = css;
                        document.head.appendChild(style);
                    }""",
                        match.group(1),
                    )
                    report["contentLayout"] = page.evaluate(
                        Path(__file__).with_name("content_layout.js").read_text()
                    )
                if page.locator("article.route .map").count():
                    page.evaluate((Path(__file__).resolve().parent / "route-layout.js").read_text())
                report.update(page.evaluate(AUDIT))
                if report["externalRequests"]:
                    report["errors"].append(
                        "External resources blocked; inline CSS, fonts and images"
                    )
                if report["errors"]:
                    raise ValueError("Layout/resource checks failed; see report.json")
                pages = page.locator("[data-page]")
                for index, meta in enumerate(report["pages"]):
                    filename = f"page-{index + 1:02d}.png"
                    pages.nth(index).screenshot(
                        path=str(output / filename), animations="disabled", timeout=30000
                    )
                    meta["file"] = filename
                # Freeze resolved fonts and status into the delivered static document.
                final_html = page.content()
                context.close()
        (output / "magazine.html").write_text(final_html, encoding="utf-8")
        with zipfile.ZipFile(output / "images.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for meta in report["pages"]:
                archive.write(output / meta["file"], meta["file"])
        from publish_images import publish

        publish(
            output,
            output / "magazine.html",
            [output / p["file"] for p in report["pages"]],
            scene="旅行",
            caption=caption if caption is not None else {"title": title},
        )
        report["ok"] = True
    except Exception as exc:
        report["errors"].append(str(exc))
        # Never leave partial screenshots looking like a successful delivery.
        for path in output.glob("page-*.png"):
            path.unlink()
        for name in ("images.zip", "magazine.html"):
            (output / name).unlink(missing_ok=True)
    (output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--browser", help="Existing Chromium/Chrome executable")
    parser.add_argument("--font-mode", choices=["auto", "offline", "system"], default="auto")
    parser.add_argument(
        "--font-assets",
        type=Path,
        help="Optional assets directory containing fonts.json and licensed WOFF2",
    )
    parser.add_argument(
        "--font-timeout", type=float, default=20, help="Total CDN loading deadline in seconds"
    )
    parser.add_argument("--draft", type=Path, help="发布定稿 JSON，包含 title、body 和 hashtags")
    args = parser.parse_args()
    try:
        from publish_images import read_caption

        caption = read_caption(args.draft) if args.draft else None
        report = export(
            args.html,
            args.output,
            args.browser,
            args.font_mode,
            args.font_assets,
            args.font_timeout,
            caption=caption,
        )
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

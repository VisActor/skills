#!/usr/bin/env python3
"""Check self-contained, static magazine HTML and export each data-page to PNG."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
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
  const contrast = (a,b) => {
    const lum = color => {
      const rgb = color.match(/[\d.]+/g).slice(0,3).map(Number).map(v => {
        v/=255; return v<=.04045 ? v/12.92 : ((v+.055)/1.055)**2.4;
      });
      return rgb.reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
    };
    const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05);
  };
  for (const [index,page] of pages.entries()) {
    const box = page.getBoundingClientRect(), style = getComputedStyle(page);
    const nativeText = [...page.querySelectorAll('h1,h2,p,figcaption,text')].filter(el => {
      const s=getComputedStyle(el),r=el.getBoundingClientRect();
      return el.textContent.trim() && s.display!=='none' && s.visibility!=='hidden' && Number(s.opacity)>0 && r.width>0 && r.height>0 && parseFloat(s.fontSize)>=16;
    });
    if (nativeText.length < 2) errors.push(`Page ${index+1}: editable text/layout required; a flattened poster is not an HTML template`);
    if (page.matches('.cover-page')) {
      const title=page.querySelector('h1'),heading=title&&getComputedStyle(title);
      if (!title || parseFloat(heading.fontSize)<72)
        errors.push('Cover: use a prominent title rather than the inner-page manuscript font size');
      for (const el of title?.matches('.tiles') ? title.querySelectorAll('span') : [title]) {
        if (!el) continue;
        const css=getComputedStyle(el),bg=title.matches('.tiles') ? css.backgroundColor : style.backgroundColor;
        if (contrast(css.color,bg)<7) errors.push('Cover: title and its background need stronger contrast');
      }
      const head=page.querySelector('.fp-header')?.getBoundingClientRect();
      for (const el of page.querySelectorAll('.collage-copy,.collage-label')) {
        const rect=el.getBoundingClientRect();
        if(head && rect.top<head.bottom+12)
          errors.push('Cover: reserve a clear title band above collage annotations');
      }
    }
    if (page.matches('.fp-page')) {
      const foot=page.querySelector('.fp-footer')?.getBoundingClientRect();
      for(const text of page.querySelectorAll('.contour-copy')) {
        const ref=text.querySelector('textPath')?.getAttribute('href');
        const path=ref&&document.getElementById(ref.slice(1));
        if(!path||text.getComputedTextLength()>path.getTotalLength()*.92-8)
          errors.push(`Page ${index+1}: contour note exceeds its curve; shorten the note instead of clipping characters`);
      }
      for(const el of page.querySelectorAll('.collage-copy[data-copy-bottom]')) {
        if(el.getBoundingClientRect().bottom>box.top+Number(el.dataset.copyBottom))
          errors.push(`Page ${index+1}: collage copy exceeds its space; shorten notes or continue looks on another page`);
      }
      for(const el of page.querySelectorAll('.fp-notes *, .takeaway')) {
        const r=el.getBoundingClientRect();
        if(foot&&r.bottom>foot.top-5) errors.push(`Page ${index+1}: functional-page notes overlap footer`);
      }
      for(const el of page.querySelectorAll('.fp-side')) {
        const box=el.getBoundingClientRect(),copy=el.querySelector('figcaption')?.getBoundingClientRect();
        if(copy&&(copy.bottom>box.bottom-2||copy.top<box.top-1)) errors.push(`Page ${index+1}: side copy exceeds frame; continue dense items`);
      }
      const labels=[...page.querySelectorAll('.fp-annotation-label')].map(e=>e.getBoundingClientRect());
      for(let i=0;i<labels.length;i++) for(let j=i+1;j<labels.length;j++) {
        const a=labels[i],b=labels[j];
        if(Math.min(a.right,b.right)>Math.max(a.left,b.left)&&Math.min(a.bottom,b.bottom)>Math.max(a.top,b.top))
          errors.push(`Page ${index+1}: annotation labels overlap`);
      }
    }
    if (page.matches('.oi-detail')) {
      const foot=page.querySelector('footer').getBoundingClientRect();
      for (const el of page.querySelectorAll('.oi-reason,.oi-reuse'))
        if (el.getBoundingClientRect().bottom>foot.top-5) errors.push(`Page ${index+1}: content overlaps footer`);
      for (const el of page.querySelectorAll('.oi-item')) {
        const r=el.getBoundingClientRect(),c=el.querySelector('figcaption').getBoundingClientRect();
        if(c.top<r.top-1||c.bottom>r.bottom+1) errors.push(`Page ${index+1}: item text exceeds row; split dense detail`);
      }
    }
    if (page.matches('.cmp-page')) {
      const rect=selector=>page.querySelector(selector)?.getBoundingClientRect();
      const foot=rect('footer');
      const clear=(a,b)=>{const x=rect(a),y=rect(b);if(x&&y&&x.bottom>y.top-4)
        errors.push(`Page ${index+1}: comparison sections overlap: ${a} / ${b}`);};
      clear('.cmp-heading','.cmp-conditions');clear('.cmp-conditions','.cmp-whole-media');
      clear('.cmp-conditions','.cmp-swap-layout');clear('.cmp-heading','.cmp-overview-grid');
      clear('.cmp-whole-media','.cmp-matrix');clear('.cmp-matrix','.cmp-advice-pair');
      for(const el of page.querySelectorAll('.cmp-advice-pair,.cmp-base,.cmp-option'))
        if(el.getBoundingClientRect().bottom>foot.top-5)
          errors.push(`Page ${index+1}: comparison content overlaps footer`);
      for(const group of page.querySelectorAll('.cmp-overview-group')) {
        const r=group.getBoundingClientRect();
        for(const el of group.querySelectorAll('*')) {
          const c=el.getBoundingClientRect();
          if(c.top<r.top-1||c.bottom>r.bottom+1)
            errors.push(`Page ${index+1}: overview group exceeds its row`);
        }
      }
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
    info.push({page:index+1,width:box.width,height:box.height,fontFamily:style.fontFamily,nativeTextElements:nativeText.length});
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
    report = {
        "ok": False,
        "deliveryReady": False,
        "renderer": "html-screenshot",
        "pages": [],
        "errors": [],
        "externalRequests": [],
        "inputSha256": hashlib.sha256(html.read_bytes()).hexdigest(),
    }
    try:
        build_file = html.parent / "build.json"
        if caption is None and build_file.is_file():
            build = json.loads(build_file.read_text(encoding="utf-8"))
            if build.get("copySha256") and build.get("htmlSha256") == report["inputSha256"]:
                from post_copy import preview_caption, verify_build

                verify_build(html.parent, build)
                caption = preview_caption(html.parent)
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
                report.update(page.evaluate(AUDIT))
                report["fontQuality"] = font_loader.assess_typography(page)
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
                    meta["sha256"] = hashlib.sha256((output / filename).read_bytes()).hexdigest()
                # Freeze resolved fonts and status into the delivered static document.
                final_html = (
                    page.content() if report["fontResolution"] else html.read_text(encoding="utf-8")
                )
                context.close()
        (output / "artwork.html").write_text(final_html, encoding="utf-8")
        with zipfile.ZipFile(output / "images.zip", "w", zipfile.ZIP_DEFLATED) as archive:
            for meta in report["pages"]:
                archive.write(output / meta["file"], meta["file"])
        from publish_images import publish

        report["deliveryReady"] = report["fontQuality"]["status"] == "ready" and all(
            f["status"] == "loaded" for f in report["fontResolution"]
        )
        if report["deliveryReady"]:
            delivery = publish(
                output,
                output / "artwork.html",
                [output / p["file"] for p in report["pages"]],
                scene="穿搭",
                caption=caption if caption is not None else {"title": title},
            )
            report["previewSha256"] = hashlib.sha256(
                (delivery / "图文.html").read_bytes()
            ).hexdigest()
        report["ok"] = True
    except Exception as exc:
        report["deliveryReady"] = False
        report["errors"].append(str(exc))
        # Never leave partial screenshots looking like a successful delivery.
        for path in output.glob("page-*.png"):
            path.unlink()
        for name in ("images.zip", "artwork.html"):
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

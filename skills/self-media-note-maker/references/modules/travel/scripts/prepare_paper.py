#!/usr/bin/env python3
"""Generate seeded Canvas paper and freeze it into static HTML for export.py.

Uses the sibling paper-texture.js in an isolated blank browser context. Input
HTML is never executed. The browser-only API remains usable without Python.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


class PaperDocument(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.lines = [0]
        self.lines.extend(m.end() for m in re.finditer("\n", source))
        self.pages = []
        self.current = None
        self.feed(source)
        if not self.pages:
            raise ValueError('No article[data-style="paper-collage"][data-page] found')
        if len({p["id"] for p in self.pages}) != len(self.pages):
            raise ValueError("data-page values must be unique")
        if any(not p["layers"] for p in self.pages):
            raise ValueError("Each paper page needs at least one [data-paper-layer]")

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "canvas", "iframe", "object", "embed", "video", "audio"}:
            raise ValueError("Use static input HTML; remove scripts/canvas/embedded media first")
        a = dict(attrs)
        raw = self.get_starttag_text()
        line, column = self.getpos()
        span = (self.lines[line - 1] + column, raw)
        if tag == "article":
            if self.current is not None:
                raise ValueError("Nested articles are unsupported")
            if a.get("data-style") == "paper-collage" and "data-page" in a:
                self.current = {"id": a["data-page"], "attrs": a, "span": span, "layers": []}
                self.pages.append(self.current)
        if self.current is not None and "data-paper-layer" in a:
            self.current["layers"].append((span, a))

    def handle_endtag(self, tag):
        if tag == "article":
            self.current = None


def set_attribute(tag, name, value):
    # Attribute names here are internal constants; leave all other source intact.
    pattern = rf'\s{re.escape(name)}(?:\s*=\s*(?:"[^"]*"|\x27[^\x27]*\x27|[^\s>]+))?(?=\s|/?>)'
    tag = re.sub(pattern, "", tag, flags=re.I)
    if value is None:
        return tag
    return tag[:-1] + f' {name}="{escape(str(value), quote=True)}">'


def inline_local_fonts(source, base):
    """Freeze local WOFF2 faces so moving ready.html cannot break title fonts."""

    def face(match):
        def url(value):
            reference = value.group(1).strip().strip('"\x27')
            if reference.startswith("data:"):
                return value.group()
            parts = urlsplit(reference)
            if parts.scheme or parts.netloc or parts.query or parts.fragment:
                raise ValueError("Use embedded fonts or local WOFF2 files: " + reference)
            path = (base / unquote(parts.path)).resolve()
            if path.suffix.lower() != ".woff2" or not path.is_file():
                raise ValueError("Copy template WOFF2 assets beside your HTML: " + reference)
            data = path.read_bytes()
            if data[:4] != b"wOF2":
                raise ValueError("Invalid WOFF2 font: " + reference)
            return 'url("data:font/woff2;base64,' + base64.b64encode(data).decode() + '")'

        return re.sub(r"url\(([^)]+)\)", url, match.group(), flags=re.I)

    return re.sub(r"@font-face\s*\{[^}]*\}", face, source, flags=re.I)


def lossless_png(raw, page_id):
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as image:
        compressed = io.BytesIO()
        image.save(compressed, format="PNG", optimize=True)
        png = compressed.getvalue()
        with Image.open(io.BytesIO(png)) as check:
            if (
                check.mode != image.mode
                or check.size != image.size
                or check.tobytes() != image.tobytes()
            ):
                raise ValueError(
                    f"Paper compression changed pixels on page {page_id}. "
                    "Stopped before writing this texture or ready.html. Keep earlier textures for diagnosis; "
                    "check Pillow PNG encoding without colour conversion or lossy optimization, "
                    "then regenerate with the same seed/options in a new empty output directory. "
                    "Do not export an incomplete ready.html or bypass the pixel check."
                )
    return png


def prepare(source_path, output, browser_path=None, seed=None, options=None):
    from playwright.sync_api import sync_playwright

    source_path, output = Path(source_path).resolve(), Path(output).resolve()
    source = source_path.read_text(encoding="utf-8")
    source = inline_local_fonts(source, source_path.parent)
    source = re.sub(r'<style data-paper-generated="1">.*?</style>', "", source, flags=re.S)
    document = PaperDocument(source)
    if "</head>" not in source:
        raise ValueError("Input needs an explicit </head>")
    if output.exists() and any(output.iterdir()):
        raise ValueError("Output directory must be empty")
    config = dict(options or {})
    if seed is not None and not 0 <= seed <= 4294967295:
        raise ValueError("seed must be in 0..4294967295")
    settings = []
    for index, item in enumerate(document.pages):
        value = (
            (seed + index * 7919) % (2**32)
            if seed is not None
            else int(item["attrs"].get("data-paper-seed", 20261105 + index * 7919))
        )
        settings.append({**config, "seed": value})
    patches, styles, manifest = [], [], []
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        launch = {"headless": True}
        if browser_path:
            launch["executable_path"] = str(browser_path)
        browser = pw.chromium.launch(**launch)
        try:
            context = browser.new_context()
            context.route("**/*", lambda route: route.abort())
            page = context.new_page()
            page.set_content("<!doctype html><title>Paper material generation</title>")
            page.add_script_tag(content=Path(__file__).with_name("paper-texture.js").read_text())
            # Validate every configuration before creating any paper files.
            page.evaluate("items => items.forEach(p => PaperTexture.geometry(p))", settings)
            for index, (item, params) in enumerate(zip(document.pages, settings), 1):
                result = page.evaluate(
                    """async params => {
                  const canvas=document.createElement('canvas');
                  const metadata=PaperTexture.render(canvas, params);
                  const blob=await PaperTexture.toBlob(canvas);
                  const data=await new Promise((resolve,reject)=>{
                    const reader=new FileReader();reader.onload=()=>resolve(reader.result);
                    reader.onerror=()=>reject(reader.error);reader.readAsDataURL(blob);
                  });
                  canvas.width=canvas.height=1;
                  return {metadata,data};
                }""",
                    params,
                )
                raw = base64.b64decode(result["data"].split(",", 1)[1])
                png = lossless_png(raw, item["id"])
                name, key = f"paper-{index:02d}.png", f"p{index}"
                (output / name).write_bytes(png)
                data_url = "data:image/png;base64," + base64.b64encode(png).decode()
                # Direct declaration avoids large CSS custom-property expansion limits.
                styles.append(
                    f'article[data-paper-key="{key}"] [data-paper-layer]{{background-image:url("{data_url}");background-size:cover;background-position:center}}'
                )
                start, raw_tag = item["span"]
                updated = set_attribute(raw_tag, "data-paper-key", key)
                updated = set_attribute(
                    updated, "data-paper-seed", result["metadata"]["options"]["seed"]
                )
                patches.append((start, len(raw_tag), updated))
                for (start, raw_tag), attrs in item["layers"]:
                    if attrs.get("data-placeholder") == "paper":
                        patches.append(
                            (start, len(raw_tag), set_attribute(raw_tag, "data-placeholder", None))
                        )
                manifest.append(
                    {"page": item["id"], "file": name, "bytes": len(png), **result["metadata"]}
                )
            context.close()
            for start, length, value in sorted(patches, reverse=True):
                source = source[:start] + value + source[start + length :]
            source = source.replace(
                "</head>",
                '<style data-paper-generated="1">' + "\n".join(styles) + "</style></head>",
                1,
            )
            # Scripts stay disabled even during this verification of the input layout.
            check_context = browser.new_context(java_script_enabled=False)
            check_context.route("**/*", lambda route: route.abort())
            check = check_context.new_page()
            check.set_content(source, wait_until="load")
            checks = check.evaluate("""async () => {
              const results=[];
              for(const p of document.querySelectorAll('article[data-paper-key]')){
                const layers=[...p.querySelectorAll('[data-paper-layer]')];
                for(const el of layers){
                  const value=getComputedStyle(el).backgroundImage;
                  if(!value.startsWith('url("data:image/png;base64,'))throw Error('Paper background missing: '+p.dataset.page);
                }
                const value=getComputedStyle(layers[0]).backgroundImage;
                const image=new Image();image.src=value.slice(5,-2);await image.decode();
                const box=p.getBoundingClientRect();
                if(box.width!==image.naturalWidth||box.height!==image.naturalHeight)throw Error('Page and paper dimensions differ: '+p.dataset.page);
                results.push({page:p.dataset.page,layers:layers.length,width:box.width,height:box.height,decoded:true});
              }
              return results;
            }""")
            check_context.close()
        finally:
            browser.close()
    (output / "ready.html").write_text(source, encoding="utf-8")
    receipt = {"ok": True, "pages": manifest, "background_checks": checks}
    (output / "paper-manifest.json").write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument(
        "--browser", type=Path, help="Existing Chrome/Chromium; otherwise Playwright Chromium"
    )
    p.add_argument("--seed", type=int, help="Base seed; omitted uses each article data-paper-seed")
    for name in ("width", "height", "folds"):
        p.add_argument("--" + name, type=int)
    for name in ("strength", "grain", "warmth"):
        p.add_argument("--" + name, type=float)
    args = p.parse_args()
    options = {
        k: getattr(args, k)
        for k in ("width", "height", "folds", "strength", "grain", "warmth")
        if getattr(args, k) is not None
    }
    try:
        result = prepare(args.html, args.output, args.browser, args.seed, options)
    except Exception as exc:
        p.exit(
            1,
            f"Paper preparation failed: {exc}\nInput HTML was not changed. Stop final export; inspect any completed paper PNGs, correct the reported cause, then use a new empty --output directory.\n",
        )
    print(
        json.dumps(
            {
                "ok": result["ok"],
                "pages": len(result["pages"]),
                "html": str(args.output.resolve() / "ready.html"),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

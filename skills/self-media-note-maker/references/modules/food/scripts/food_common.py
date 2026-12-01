"""Shared recipe validation, media, illustrations and output writing; no visual template."""

import hashlib
import html
import json
import math
import shutil

FUNCTIONS = {
    "overview": "成品总览",
    "ingredients": "备料清单",
    "steps": "步骤操作",
    "detail": "细节标注",
    "comparison": "对比选择",
    "meal-plan": "餐单计划",
}


def require_empty_output(out):
    """Check before creating assets or copying CSS so confirmed builds stay intact."""
    if out.is_symlink() or (out.exists() and (not out.is_dir() or any(out.iterdir()))):
        raise ValueError(
            "Output directory must be new or empty; keep existing files and choose a new --out directory"
        )


def esc(v):
    return html.escape(str(v), quote=True)


def req(obj, key):
    value = obj.get(key)
    if value is None or value == "" or value == []:
        raise ValueError("Required field: " + key)
    return value


def count(obj, key, lo, hi):
    arr = req(obj, key)
    if not isinstance(arr, list) or not lo <= len(arr) <= hi:
        raise ValueError(f"{key}: expected {lo}..{hi} entries; split into continuation pages")
    return arr


def icon(kind):
    shapes = {
        "tomato": '<path d="M75 45 C20 30 8 119 67 130 C130 142 153 52 101 44Z" fill="#ED816B"/><path d="M88 49 l-20 -15 19 2 8 -18 4 20 22 -2 -18 15" fill="#85A879"/>',
        "cucumber": '<path d="M34 113 Q16 82 79 30 Q101 9 122 30 Q144 54 80 116 Q51 142 34 113Z" fill="#9BC69C"/><path d="M43 105 L112 37 M50 117 L124 44 M30 93 L97 27" stroke="#51775B"/>',
        "beet": '<path d="M54 55 Q25 98 87 141 Q153 99 122 56Z" fill="#C16C7C"/><path d="M84 55 Q50 25 64 9 Q88 14 90 48 Q104 15 127 18 Q127 40 97 55" fill="#85A879"/><path d="M86 140 l8 14"/>',
        "mango": '<path d="M33 107 Q15 63 69 35 Q116 5 141 42 Q158 91 111 124 Q59 151 33 107Z" fill="#EDC86F"/><path d="M50 105 Q57 66 122 44" fill="none"/><path d="M124 40 Q116 17 139 17" fill="none"/>',
        "salt": '<path d="M60 45 h60 l17 91 H43Z" fill="#FFF9F2"/><path d="M59 28 h62 v21 H59Z" fill="#91C9DE"/><path d="M70 20 v3 M90 18 v3 M110 20 v3"/><path d="M67 89 h46 M77 105 h27" stroke="#B5A58D"/>',
        "egg": '<path d="M85 20 C53 20 25 70 30 101 C39 151 131 142 139 98 C143 66 114 20 85 20Z" fill="#FFF9E9"/><ellipse cx="85" cy="91" rx="28" ry="30" fill="#E9BE51"/>',
        "oil": '<path d="M65 25 h42 v20 l13 20 v69 H52 V65 l13 -20Z" fill="#E9CE8A"/><path d="M64 15 h44 v18 H64Z" fill="#85A879"/><rect x="61" y="78" width="50" height="31" fill="#FFF9F2"/>',
        "wash": '<path d="M30 87 h120 l-15 48 H45Z" fill="#B8D7AD"/><path d="M40 82 v-30 q0 -24 25 -24 h48 v19 H82" fill="none"/><path d="M94 52 v13 M110 56 v17 M126 52 v13" stroke="#66B7CC" stroke-width="6"/>',
        "cut": '<rect x="22" y="63" width="143" height="70" rx="15" fill="#E9CE8A"/><path d="M40 105 Q50 80 78 84 L102 110Z" fill="#9BC69C"/><path d="M70 30 l58 55 -15 17 -57 -57Z" fill="#FFF9F2"/><path d="M45 16 l26 26 -12 13 -25 -26Z" fill="#795D59"/>',
        "mix": '<path d="M20 75 h143 q-15 65 -72 65 Q33 138 20 75Z" fill="#F3B299"/><path d="M115 20 l-30 85" stroke="#795D59" stroke-width="10"/><path d="M37 60 q45 -38 91 0" fill="none"/><path d="M117 44 l15 15 -21 5" fill="none"/>',
        "plate": '<ellipse cx="90" cy="89" rx="77" ry="47" fill="#FFF9F2"/><ellipse cx="90" cy="89" rx="58" ry="30" fill="#B8D7AD"/><circle cx="64" cy="85" r="15" fill="#ED816B"/><circle cx="105" cy="91" r="17" fill="#E9CE8A"/><path d="M80 70 l18 11 -7 23 -20 -8Z" fill="#9BC69C"/>',
        "bowl": '<path d="M20 60 h140 Q151 137 91 137 Q28 135 20 60Z" fill="#F3B299"/><ellipse cx="90" cy="60" rx="70" ry="22" fill="#FFF9F2"/><path d="M60 24 q-10 15 0 24 M90 15 q-10 15 0 24 M120 24 q-10 15 0 24" fill="none"/>',
    }
    if kind not in shapes:
        raise ValueError("Unsupported illustration: " + str(kind))
    return (
        '<svg class="food-icon" viewBox="0 0 180 160" aria-label="原生图解">'
        + shapes[kind]
        + "</svg>"
    )


class MediaBuilder:
    def __init__(self, input_path, out):
        self.base = input_path.parent
        self.data = json.loads(input_path.read_text())
        if not isinstance(self.data, dict):
            raise ValueError(
                "Input must be a JSON object containing title, body, tags, sources and pages"
            )
        for field in ("title", "body"):
            req(self.data, field)
        for field in ("tags", "sources"):
            if not isinstance(self.data.get(field), list):
                raise ValueError(
                    f"{field}: must be an array; use [] when none are available, without inventing entries"
                )
        if not all(isinstance(tag, str) for tag in self.data["tags"]):
            raise ValueError("tags: use an array of strings, or [] for no topics")
        count(self.data, "pages", 1, 60)
        for i, page in enumerate(self.data["pages"]):
            if not isinstance(page, dict):
                raise ValueError(
                    f"pages[{i}]: provide a page object with type, title and the fields required for that page"
                )
        require_empty_output(out)
        self.out = out
        self.out.mkdir(parents=True, exist_ok=True)
        (out / "assets/photos").mkdir(parents=True, exist_ok=True)
        (out / "assets/design").mkdir(parents=True, exist_ok=True)
        self.used_images = {}
        self.fallbacks = []

    def image(self, item, extra="", mode=None, centered=False):
        if not isinstance(item, dict):
            raise ValueError(
                "photo: provide an object with src, alt and source; omit an optional photo instead of using null"
            )
        focal = item.get("focalPoint", [0.5, 0.5])
        if (
            not isinstance(focal, list)
            or len(focal) != 2
            or any(
                isinstance(v, bool)
                or not isinstance(v, (int, float))
                or not math.isfinite(v)
                or not 0 <= v <= 1
                for v in focal
            )
        ):
            raise ValueError(
                "photo.focalPoint: use [x, y] with two finite numbers in 0..1, for example [0.5, 0.5]; correct the value or omit focalPoint to use the image centre"
            )
        src = (self.base / req(item, "src")).resolve()
        req(item, "alt")
        req(item, "source")
        if src.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            raise ValueError("Unsupported photo format")
        if not src.is_file():
            raise ValueError(f"Missing photo: {src}")
        from PIL import Image

        with Image.open(src) as photo:
            photo.verify()
        digest = hashlib.sha256(src.read_bytes()).hexdigest()[:12]
        destination = self.out / "assets/photos" / (digest + src.suffix.lower())
        if src != destination:
            shutil.copyfile(src, destination)
        rel = str(destination.relative_to(self.out))
        self.used_images[item["src"]] = rel
        if centered:
            focal = [0.5, 0.5]
        fit = mode or item.get("fit", "cover")
        if fit not in ("cover", "contain"):
            raise ValueError("Invalid image fit")
        return f'<img src="{esc(rel)}" alt="{esc(item["alt"])}" style="object-position:{focal[0] * 100}% {focal[1] * 100}%;object-fit:{fit}" {extra}>'

    def checked_count(self, values, low, high, label):
        if not isinstance(values, list) or not low <= len(values) <= high:
            raise ValueError(
                f"{label}: expected {low}–{high} entries; split into continuation pages"
            )

    def visual(self, item, step=False):
        if item.get("image"):
            return self.image(item["image"])
        reason = item.get("imageFallback")
        if not reason:
            raise ValueError(
                "缺少实物照片：先使用用户图片或联网检索；无法取得或明确选图解时写明 imageFallback"
            )
        self.fallbacks.append(
            {"item": item.get("name", item.get("title", "")), "reason": str(reason)}
        )
        label = "操作图解 · 暂缺实拍" if step else "图解示意 · 暂缺实物图"
        return (
            '<div class="media-fallback">'
            + icon(item.get("icon", "bowl"))
            + "<small data-check>"
            + label
            + "</small></div>"
        )

    def build(self):
        pages = []
        for i, p in enumerate(self.data["pages"], 1):
            file = f"page-{i:02}.html"
            try:
                rendered = self.render(p)
            except (KeyError, ValueError) as exc:
                raise ValueError(f"第{i}页（{p.get('type', '?')}）：{exc}") from exc
            (self.out / file).write_text(rendered)
            pages.append(
                dict(
                    file=file,
                    type=p["type"],
                    function=getattr(self, "function_names", FUNCTIONS)[p["type"]],
                    title=p["title"].replace("\n", " · "),
                    note=p.get("note", ""),
                    sourceNote=p.get("sourceNote", ""),
                )
            )
        data_copy = json.loads(json.dumps(self.data, ensure_ascii=False))
        data_copy["style"] = self.style

        def rewrite(value):
            if isinstance(value, dict):
                if "src" in value and value["src"] in self.used_images:
                    value["src"] = self.used_images[value["src"]]
                for child in value.values():
                    rewrite(child)
            elif isinstance(value, list):
                for child in value:
                    rewrite(child)

        rewrite(data_copy["pages"])
        (self.out / "post-input.json").write_text(
            json.dumps(data_copy, ensure_ascii=False, indent=2)
        )
        manifest = {
            "title": data_copy["title"],
            "body": data_copy["body"],
            "tags": data_copy["tags"],
            "demo": bool(data_copy.get("demo")),
            "style": self.style,
            "pages": pages,
            "sources": data_copy["sources"],
            "size": [1080, 1440],
            "mediaFallbacks": self.fallbacks,
        }
        (self.out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        (self.out / "sources.json").write_text(
            json.dumps(self.data["sources"], ensure_ascii=False, indent=2)
        )
        (self.out / "post.md").write_text(
            self.data["title"]
            + "\n\n"
            + self.data["body"]
            + "\n\n"
            + " ".join("#" + t.lstrip("#") for t in self.data["tags"])
        )
        frames = "".join(
            '<section><div class="frame"><iframe src="'
            + p["file"]
            + '" title="'
            + esc(p["function"])
            + '" scrolling="no"></iframe></div></section>'
            for p in pages
        )
        (self.out / "artwork.html").write_text(
            '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
            + esc(data_copy["title"])
            + "</title><style>*{box-sizing:border-box}body{margin:0;background:#eeede4}main{max-width:1380px;margin:auto;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:26px;padding:26px}main>section{min-width:0}.frame{width:100%;aspect-ratio:3/4;position:relative;overflow:hidden;background:#f5f0e5}iframe{display:block;width:1080px;height:1440px;border:0;transform-origin:0 0}@media(max-width:700px){main{grid-template-columns:minmax(0,1fr);padding:14px;gap:20px}}</style><main>"
            + frames
            + '</main><script>document.querySelectorAll(".frame").forEach(f=>new ResizeObserver(()=>{f.querySelector("iframe").style.transform="scale("+f.clientWidth/1080+")"}).observe(f));</script></html>'
        )
        return manifest

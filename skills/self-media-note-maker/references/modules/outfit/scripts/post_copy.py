"""Preserve the authored post before turning its sections into illustrated pages."""

from __future__ import annotations

import argparse
import copy
import hashlib
import html
import json
from pathlib import Path


def clean(value, label, limit, optional=False):
    if not isinstance(value, str) or (not value.strip() and not optional):
        raise ValueError(label + ": expected text")
    if len(value) > limit:
        raise ValueError(label + ": too long; edit the manuscript instead of truncating it")
    return value.strip()


def normalize(raw):
    if not isinstance(raw, dict):
        raise ValueError("copy must contain the authored title and sections")
    result = copy.deepcopy(raw)
    result["title"] = clean(result.get("title"), "copy.title", 60)
    sections = result.get("sections")
    if not isinstance(sections, list) or not 1 <= len(sections) <= 30:
        raise ValueError("copy.sections needs 1–30 authored sections")
    ids = set()
    for section in sections:
        if not isinstance(section, dict):
            raise ValueError("copy section must be an object")
        section["id"] = clean(section.get("id"), "copy.section.id", 80)
        if section["id"] in ids:
            raise ValueError("Duplicate copy section id: " + section["id"])
        ids.add(section["id"])
        section["text"] = clean(section.get("text"), "copy.section.text", 2000)
        section.setdefault("on_images", True)
        if type(section["on_images"]) is not bool:
            raise ValueError("on_images must be a boolean")
    if sum(len(s["text"]) for s in sections) > 12000:
        raise ValueError("Manuscript exceeds local delivery capacity; split the post")
    tags = result.get("hashtags", [])
    if not isinstance(tags, list) or len(tags) > 10:
        raise ValueError("copy.hashtags supports up to 10 tags")
    result["hashtags"] = [clean(t, "copy.hashtag", 25).lstrip("#") for t in tags]
    if any(not t or any(c.isspace() for c in t) for t in result["hashtags"]):
        raise ValueError("Each hashtag must be one non-empty topic")
    alternatives = result.get("title_alternatives", [])
    if not isinstance(alternatives, list) or len(alternatives) > 4:
        raise ValueError("Use up to four alternate titles")
    result["title_alternatives"] = [clean(t, "alternate title", 60) for t in alternatives]
    return result


def body_text(manuscript):
    return "\n\n".join(s["text"] for s in manuscript["sections"])


def preview_caption(directory):
    manuscript = normalize(json.loads((directory / "copy.json").read_text(encoding="utf-8")))
    return {
        "title": manuscript["title"],
        "body": body_text(manuscript),
        "hashtags": manuscript["hashtags"],
    }


def publish_text(manuscript, sources, used):
    parts = [body_text(manuscript)]
    credits = []
    if any(sources[s]["kind"] == "generated" for s in used):
        credits.append("配图含AI穿搭示意，非本人实物试穿。")
    for sid in used:
        source = sources[sid]
        if source["kind"] == "generated":
            continue
        line = source["credit"] + ("：" + source["url"] if source.get("url") else "")
        if line not in credits:
            credits.append(line)
    if credits:
        parts.append("图片来源：\n" + "\n".join(credits))
    if any(sources[s]["usage"] == "permission_not_verified" for s in used):
        parts.append("网络素材的复用许可尚未核实，署名不等于获得转载授权。")
    if manuscript["hashtags"]:
        parts.append(" ".join("#" + t for t in manuscript["hashtags"]))
    return "\n\n".join(parts) + "\n"


def fingerprint(manuscript):
    return hashlib.sha256(
        json.dumps(manuscript, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def bind(post):
    """One source of truth; legacy visual-only files may still omit copy."""
    if "copy" not in post:
        return None
    manuscript = normalize(post["copy"])
    aliases = {
        "title": manuscript["title"],
        "intro": manuscript["sections"][0]["text"],
        "hashtags": manuscript["hashtags"],
    }
    for field, value in aliases.items():
        if field in post and post[field] != value:
            raise ValueError(field + " conflicts with the authored copy; update both intentionally")
        post[field] = value
    if post.get("closing") and post["closing"] != manuscript["sections"][-1]["text"]:
        raise ValueError("closing conflicts with the authored copy")
    post["copy"] = manuscript
    return manuscript


def validate_pages(manuscript, pages):
    if manuscript is None:
        return
    known = {s["id"] for s in manuscript["sections"]}
    used = set()
    for page in pages:
        refs = page.get("copy_refs")
        if (
            not isinstance(refs, list)
            or not refs
            or any(not isinstance(r, str) or r not in known for r in refs)
        ):
            raise ValueError("Each page needs copy_refs pointing to existing manuscript sections")
        used.update(refs)
    missing = {s["id"] for s in manuscript["sections"] if s["on_images"]} - used
    if missing:
        raise ValueError("Unillustrated manuscript sections: " + ", ".join(sorted(missing)))


def verify_build(directory, meta):
    if not meta.get("copySha256"):
        return
    manuscript = normalize(json.loads((directory / "copy.json").read_text(encoding="utf-8")))
    post = json.loads((directory / "post.json").read_text(encoding="utf-8"))
    if (
        fingerprint(manuscript) != meta["copySha256"]
        or fingerprint(normalize(post["copy"])) != meta["copySha256"]
    ):
        raise ValueError(
            "Authored copy changed after build; rebuild the affected pages before delivery"
        )
    validate_pages(manuscript, post["pages"])
    if [p.get("copy_refs") for p in post["pages"]] != [p.get("copyRefs") for p in meta["pages"]]:
        raise ValueError("Copy-to-page mapping changed after build; rebuild before delivery")
    sources = {
        s["id"]: s for s in json.loads((directory / "sources.json").read_text(encoding="utf-8"))
    }
    if (directory / "title.txt").read_text(encoding="utf-8") != manuscript["title"] + "\n" or (
        directory / "post.txt"
    ).read_text(encoding="utf-8") != publish_text(manuscript, sources, list(meta["sourcePaths"])):
        raise ValueError(
            "Published text differs from authored copy; edit the manuscript and rebuild"
        )


def write_draft(raw, output):
    if not isinstance(raw, dict):
        raise ValueError("Manuscript input must be an object")
    manuscript = normalize(raw.get("copy", raw))
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a new empty draft directory")
    output.mkdir(parents=True, exist_ok=True)
    (output / "copy.json").write_text(
        json.dumps(manuscript, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output / "title.txt").write_text(manuscript["title"] + "\n", encoding="utf-8")
    tags = " ".join("#" + t for t in manuscript["hashtags"])
    (output / "post.txt").write_text(
        body_text(manuscript) + ("\n\n" + tags if tags else "") + "\n", encoding="utf-8"
    )
    e = html.escape
    paragraphs = "".join(
        "<p>" + e(s["text"]).replace("\n", "<br>") + "</p>" for s in manuscript["sections"]
    )
    alternatives = "".join("<li>" + e(t) + "</li>" for t in manuscript["title_alternatives"])
    css = "body{margin:0;background:#f4f2ec;color:#202824;font:17px/1.85 system-ui,sans-serif}main{max-width:760px;margin:auto;padding:44px 24px}h1{font-size:32px;line-height:1.4}p{white-space:normal;margin:20px 0}a{color:#276857}nav{display:flex;gap:24px;flex-wrap:wrap}.label{font-size:14px;color:#657366}.tags{color:#276857}details{border-top:1px solid #d2d9cd;padding-top:18px;margin-top:32px}"
    doc = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'
        + e(manuscript["title"])
        + "</title><style>"
        + css
        + '</style></head><body><main><p class="label">穿搭帖子文案 · 先写正文，再做组图</p><h1>'
        + e(manuscript["title"])
        + '</h1><nav><a href="title.txt">标题</a><a href="post.txt">完整正文</a><a href="copy.json">文案源文件</a></nav>'
        + paragraphs
        + '<p class="tags">'
        + e(tags)
        + "</p>"
        + (
            ("<details><summary>备选标题</summary><ul>" + alternatives + "</ul></details>")
            if alternatives
            else ""
        )
        + "</main></body></html>"
    )
    (output / "index.html").write_text(doc, encoding="utf-8")
    return {
        "ok": True,
        "copySha256": fingerprint(manuscript),
        "sections": len(manuscript["sections"]),
        "output": str(output.resolve()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = write_draft(json.loads(args.input.read_text(encoding="utf-8")), args.output)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(
            1,
            f"Draft creation failed: {error}\nCorrect the authored title/sections and retry in a new output directory; do not replace a confirmed draft.\n",
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))

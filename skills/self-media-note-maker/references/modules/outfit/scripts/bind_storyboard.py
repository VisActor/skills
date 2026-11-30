"""Lossless binding of an existing storyboard to native outfit page families.

Assets are acquired outside this module and supplied by image_query. No prose is
rewritten here. Page capacity may cause continuation, with source indices kept.
"""

from copy import deepcopy


def bind(script, assets):
    pages = []
    all_visuals = [
        i for p in script["pages"] for i in p.get("items", []) if i.get("image_query") in assets
    ]
    if not all_visuals:
        raise ValueError("Acquire at least one image actually requested by this storyboard")

    def binding(query):
        value = assets.get(query)
        if isinstance(value, str):
            return {"image": value}
        if isinstance(value, dict) and value.get("image"):
            return {
                k: value[k] for k in ("image", "crop", "match", "identity_evidence") if k in value
            }
        raise ValueError(f"缺少已取得的素材或原图裁框：{query}")

    hero = binding(all_visuals[0]["image_query"])["image"]
    for index, raw in enumerate(script["pages"]):
        role = raw["role"]
        items = deepcopy(raw.get("items", []))
        if role == "summary":
            raise ValueError(
                "穿搭不再使用独立总结页；请把必要建议并入最后一张内容页或保留在正文，再绑定脚本。"
            )
        if role not in ("overview", "breakdown", "summary"):
            raise ValueError("Explicit binding needed for " + role)
        groups = [items[i : i + 3] for i in range(0, len(items), 3)] or [[]]
        for part, group in enumerate(groups):
            p = {
                "id": f"page-{index + 1}-{part + 1}",
                "source_page": index,
                "source_items": list(range(part * 3, part * 3 + len(group))),
                "type": role,
                "title": raw["title"],
                "dek": raw.get("line", ""),
                "copy_refs": ["body"],
                "text_mode": "preserve",
            }
            if role == "overview":
                visuals = [i for i in group if i.get("image_query") in assets]
                if not visuals:
                    visuals = all_visuals[:3]
                p["looks"] = [
                    {
                        "image": binding(i["image_query"])["image"],
                        "name": i["label"],
                        "text": i.get("text", ""),
                    }
                    for i in visuals
                ]
                original = "\n".join(
                    v for i in group for v in [i.get("label", ""), i.get("text", "")] if v
                )
                p["takeaway"] = original
            elif role == "breakdown":
                refs = [binding(i.get("image_query")) for i in group]
                crop_parents = {r["image"] for r in refs if r.get("crop")}
                if len(crop_parents) > 1:
                    raise ValueError("同一造型的局部裁图应来自同一张主图")
                if raw.get("hero_query"):
                    p["hero"] = binding(raw["hero_query"])["image"]
                elif crop_parents:
                    p["hero"] = next(iter(crop_parents))
                else:
                    raise ValueError("使用独立细节图时请用 hero_query 绑定本页的完整造型")
                p["items"] = [
                    dict(name=i["label"], text=i.get("text", ""), **r) for i, r in zip(group, refs)
                ]
            else:
                p["hero"] = hero
                p["takeaway"] = "\n".join(
                    v for i in group for v in [i.get("label", ""), i.get("text", "")] if v
                ) or raw.get("line", "")
            pages.append(p)
    return pages


def main():
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", required=True, type=Path)
    parser.add_argument(
        "--assets",
        required=True,
        type=Path,
        help="JSON mapping exact image_query to acquired source id",
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    pages = bind(json.loads(args.script.read_text()), json.loads(args.assets.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"pages": pages}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

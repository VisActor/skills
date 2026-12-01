"""Export scene copy and storyboard without changing either."""

import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

DELIVERIES = ("all", "caption", "storyboard")


def field(record, key, *, allow_empty=False):
    value = record.get(key) if isinstance(record, dict) else None
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        raise ValueError(f"缺少有效字段 {key}")
    return value


def caption_text(draft):
    title = field(draft, "title")
    body = field(draft, "body")
    tags = draft.get("hashtags", draft.get("tags"))
    if not isinstance(tags, list) or any(
        not isinstance(tag, str) or not tag.strip().lstrip("#").strip() for tag in tags
    ):
        raise ValueError("话题应为字符串数组")
    hashtags = " ".join("#" + tag.strip().lstrip("#") for tag in tags)
    return f"标题\n{title}\n\n文案\n{body}\n\n话题\n{hashtags}\n"


def storyboard_rows(draft):
    pages = draft.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ValueError("逐页脚本需要至少一页")
    rows = []
    for number, page in enumerate(pages, 1):
        if not isinstance(page, dict) or page.get("page", number) != number:
            raise ValueError(f"第 {number} 行的原稿页码不连续")
        rows.append(
            [
                number,
                len(pages),
                field(page, "function"),
                field(page, "on_image_text", allow_empty=True),
                field(page, "visual"),
            ]
        )
    return rows


def deliver(draft, output, *, only="all"):
    if not isinstance(draft, dict) or only not in DELIVERIES:
        raise ValueError("定稿须为 JSON 对象，并指定有效的交付范围")
    caption = caption_text(draft) if only != "storyboard" else None
    rows = storyboard_rows(draft) if only != "caption" else None
    output = Path(output)
    if output.exists():
        raise ValueError("请指定新的稿件交付目录")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "稿件"
        stage.mkdir()
        if caption is not None:
            (stage / "文案.txt").write_text(caption, encoding="utf-8")
        if rows is not None:
            with (stage / "逐页脚本.csv").open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["页码", "总图数", "功能页", "实际上图的文字", "画面与素材"])
                writer.writerows(rows)
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--only", choices=DELIVERIES, default="all")
    args = parser.parse_args()
    try:
        deliver(json.loads(args.input.read_text(encoding="utf-8")), args.out, only=args.only)
    except (OSError, ValueError) as error:
        parser.error(str(error))

"""Export an indexed 9:16 carousel from individually verified shows."""
import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from gala import load_program, render
from playwright.sync_api import sync_playwright

COVER = Path(__file__).resolve().parents[1] / "assets" / "cover.html"


def plan(folder):
    data = json.loads((folder / "collection.json").read_text(encoding="utf-8"))
    for key in ("title", "year", "subtitle", "note"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f"缺少合集字段 {key}")
    stations = data["stations"]
    if not 2 <= len(stations) <= 6:
        raise ValueError("目录支持 2–6 台")
    used = set()
    number = 2
    for station in stations:
        name = station["dir"]
        if not name or name in (".", "..") or Path(name).name != name or name in used:
            raise ValueError("每台须使用不同的直接子目录")
        used.add(name)
        if station["kind"] not in ("节目单", "节目节选", "阵容节选", "官宣阵容"):
            raise ValueError("请确认资料类型")
        for key in ("time", "name"):
            if not station[key].strip():
                raise ValueError(f"缺少 {key}")
        pages = load_program(folder / name / "program.json")["pages"]
        station["start"] = number
        number += len(pages)
        station["range"] = f"{station['start']:02}" if len(pages) == 1 else f"{station['start']:02}–{number-1:02}"
    data["total"] = number - 1
    return data


def guides(data, index):
    stations = data["stations"]
    station = stations[index]
    next_station = stations[index + 1] if index + 1 < len(stations) else None
    stop = next_station["start"] if next_station else data["total"] + 1
    result = []
    for number in range(station["start"], stop):
        cue = ""
        if number == stop - 1:
            cue = "下一台 · " + next_station["name"] if next_station else "回到第 01 页查台"
        result.append({"page": f"{number:02} / {data['total']:02}", "cue": cue, "kind": station["kind"]})
    return result


def export(folder, browser_path):
    data = plan(folder)
    if (folder / "render").exists():
        raise FileExistsError("已有导出目录，请换用新版本")
    with TemporaryDirectory(dir=folder) as temp:
        work = Path(temp)
        output = work / "render"
        output.mkdir()
        for i, station in enumerate(data["stations"]):
            part = work / station["dir"]
            part.mkdir()
            for name in ("hero.png", "background.png", "program.json"):
                shutil.copyfile(folder / station["dir"] / name, part / name)
            try:
                render(part, browser_path, guide=guides(data, i))
            except ValueError as err:
                raise ValueError(f"{station['name']}：{err}") from err
            for offset, file in enumerate(sorted((part / "render").glob("[0-9]*.png"))):
                file.replace(output / f"{station['start']+offset:02}.png")

        payload = json.dumps(data, ensure_ascii=False).replace("<", r"\u003c")
        html = COVER.read_text(encoding="utf-8").replace("__COLLECTION__", payload)
        shutil.copyfile(folder / "cover.png", work / "cover.png")
        cover = work / "index.html"
        cover.write_text(html, encoding="utf-8")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=browser_path)
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.goto(cover.as_uri())
            page.evaluate("""async () => {
              const img = new Image()
              img.src = 'cover.png'
              await img.decode()
              await document.fonts.ready
            }""")
            if not page.evaluate("""() => document.querySelector('main').getBoundingClientRect().bottom <= 1720 &&
               [...document.querySelectorAll('h1,strong')].every(el => el.getClientRects().length === 1) &&
               [...document.querySelectorAll('main,main *')].every(el => el.clientWidth === 0 || el.scrollWidth <= el.clientWidth)"""):
                raise ValueError("封面越界，请缩短标题或调整目录")
            page.screenshot(path=output / "01.png")
            columns = min(5, data["total"])
            page.set_viewport_size({"width": 390 * columns, "height": 694})
            preview = work / 'review.html'
            preview.write_text(f'<body style="margin:0;background:#222;display:grid;grid-template-columns:repeat({columns},390px)">' + ''.join(
                f'<img width="390" style="display:block" src="render/{i:02}.png">'
                for i in range(1, data["total"] + 1)
            ) + '</body>', encoding='utf-8')
            page.goto(preview.as_uri(), timeout=90000)
            page.evaluate("async () => await Promise.all([...document.images].map(img => img.decode()))")
            page.screenshot(path=output / "mobile.png", full_page=True, timeout=90000)
            browser.close()
        for station in data["stations"]:
            (work / station["dir"] / "index.html").replace(folder / station["dir"] / "index.html")
        cover.replace(folder / "index.html")
        (work / "directory.json").write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
        (work / "directory.json").replace(folder / "directory.json")
        output.rename(folder / "render")
        print(f"含封面共 {data['total']} 页，输出至 {folder / 'render'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--browser")
    args = parser.parse_args()
    export(args.folder.resolve(), args.browser)

"""Render a programme and its two local artwork layers into Douyin slides."""
import argparse
import json
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

TEMPLATE = Path(__file__).resolve().parents[1] / 'assets' / 'gala.html'


def load_program(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    for key in ('title', 'theme', 'details', 'source'):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError(f'缺少 {key}')
    for key in ('base', 'gold', 'ice'):
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', data['colors'][key]):
            raise ValueError(f'请提供六位色值：{key}')
    pages = data.get('pages')
    if not isinstance(pages, list) or not pages:
        raise ValueError('节目单为空')
    for index, rows in enumerate(pages, 1):
        if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
            raise ValueError(f'第 {index} 页应有 1 至 10 组')
        for row in rows:
            for key in ('no', 'artist', 'program'):
                if not isinstance(row.get(key), str) or not row[key].strip():
                    raise ValueError(f'第 {index} 页缺少 {key}，编号请用字符串')
            size = row.get('artistSize', 38)
            if not isinstance(size, int) or not 34 <= size <= 38:
                raise ValueError('署名字号须在 34–38 px 之间')
    return data


def render(folder, browser_path, *, guide=None):
    data = load_program(folder / 'program.json')
    if guide:
        data['guide'] = guide
    output = folder / 'render'
    if output.exists():
        raise FileExistsError(f'已有导出目录，请使用新版本目录：{output}')
    payload = json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')
    html = TEMPLATE.read_text(encoding='utf-8').replace('__PROGRAM__', payload)
    with TemporaryDirectory(dir=folder) as temp, sync_playwright() as pw:
        work = Path(temp)
        for name in ('hero.png', 'background.png'):
            shutil.copyfile(folder / name, work / name)
        preview = work / 'index.html'
        preview.write_text(html, encoding='utf-8')
        browser = pw.chromium.launch(executable_path=browser_path)
        page = browser.new_page(viewport={'width': 1080, 'height': 1920})
        page.goto(preview.as_uri())
        page.evaluate("""async () => {
          for (const name of ['hero.png','background.png']) {
            const img = new Image()
            img.src = name
            await img.decode()
          }
          await document.fonts.ready
        }""")
        slides = page.locator('article')
        if slides.count() != len(data['pages']):
            raise ValueError('HTML 页数与原稿不符')
        for number, rows in enumerate(data['pages'], 1):
            slide = slides.nth(number - 1)
            valid = slide.evaluate("""node => {
              const top = node.getBoundingClientRect().top
              const header = node.querySelector('header')
              const main = node.querySelector('main')
              return header.lastElementChild.getBoundingClientRect().bottom <= top + header.offsetHeight
                && main.getBoundingClientRect().bottom <= top + 1720
                && [...node.querySelectorAll('*')].every(el => el.scrollWidth <= el.clientWidth || el.clientWidth === 0)
            }""")
            if not valid or slide.locator('section').count() != len(rows):
                raise ValueError(f'第 {number} 页越界或条数异常，请检查换行并调整分页')
            slide.screenshot(path=work / f'{number:02}.png')
        page.set_viewport_size({"width": 390, "height": 694})
        page.evaluate("document.body.style.zoom = 390 / 1080")
        page.locator('body').screenshot(path=work / 'mobile.png')
        browser.close()
        output.mkdir(exist_ok=False)
        for file in work.glob('*.png'):
            if file.name not in ('hero.png', 'background.png'):
                file.replace(output / file.name)
        preview.replace(folder / 'index.html')
        print(f"{len(data['pages'])} 页，{sum(map(len, data['pages']))} 组，输出至 {output}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--browser', help='Chromium 或 Chrome 可执行文件路径')
    args = parser.parse_args()
    render(args.folder.resolve(), args.browser)

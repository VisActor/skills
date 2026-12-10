"""Start a magazine draft or bind a manuscript to its approved biography page."""
import argparse
import json
import re
from html import escape
from html.parser import HTMLParser
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def draft_template(template, edition):
    draft = (ASSETS / f"{template}.html").read_text(encoding="utf-8")
    draft = re.sub(r"<!-- mobile-sample: (.*?) -->(.*?)<!-- /mobile-sample -->",
                   lambda m: m[1 if edition == "mobile" else 2], draft, flags=re.DOTALL)
    if edition == "mobile":
        css = (ASSETS / "mobile-reading.css").read_text(encoding="utf-8")
        pos = draft.rindex("</style>") + len("</style>")
        draft = draft[:pos] + f'\n<style id="mobile-reading">\n{css}\n</style>' + draft[pos:]
    return draft


class Pages(HTMLParser):
    """Locate replacement ranges without reserializing unrelated authored markup."""
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.starts = [0, *(m.end() for m in re.finditer("\n", source))]
        self.pages = []
        self.stack = []
        self.styles = []
        self.style_start = None
        self.head_end = None
        self.has_bound_wrapper = False
        self.feed(source)
        self.close()
        if self.stack or self.style_start or self.head_end is None:
            raise ValueError("书稿需要完整的 head、style 和 article 结束标签")

    def source_offset(self):
        line, column = self.getpos()
        return self.starts[line - 1] + column

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-bio-template-root" in attrs:
            self.has_bound_wrapper = True
        if "data-page" in attrs and tag != "article":
            raise ValueError("书稿中的页面须为 article[data-page]")
        if tag == "article":
            is_page = "data-page" in attrs
            if is_page and any(entry[2] for entry in self.stack):
                raise ValueError("书稿不能嵌套 article[data-page]")
            self.stack.append((self.source_offset(), attrs, is_page))
        elif tag == "style":
            self.style_start = (self.source_offset(), self.source_offset() + len(self.get_starttag_text()), attrs)

    def handle_endtag(self, tag):
        if tag == "head":
            self.head_end = self.source_offset()
        elif tag in ("style", "article"):
            end = self.source.index(">", self.source_offset()) + 1
            if tag == "style" and self.style_start:
                self.styles.append((*self.style_start, self.source_offset(), end))
                self.style_start = None
            elif tag == "article" and self.stack:
                start, attrs, is_page = self.stack.pop()
                if is_page:
                    self.pages.append((start, end, attrs))


def compose_book(book, template, payload, base, edition):
    from bind_biography import build_article
    layout = Pages(book)
    if (len(layout.pages) < 2 or layout.pages[0][2].get("data-page-role") != "cover"
            or layout.pages[1][2].get("data-template") != "biography"
            or sum(p[2].get("data-template") == "biography" for p in layout.pages) != 1):
        raise ValueError("整组须以独立封面开篇，第二页须保留唯一的 data-template=\"biography\" article")
    start, end, _ = layout.pages[1]
    article = build_article(payload, base, edition, 2, len(layout.pages))
    if not layout.has_bound_wrapper:
        article = '<div data-bio-template-root="1">' + article + '</div>'
    changes = [(start, end, article)]
    # Keep adjacent pages' authored styles, including their globals, out of the panorama.
    # A font face is a document-wide resource; allow the exporter's font styles to remain global.
    for first, content, attrs, close, last in layout.styles:
        if attrs.get("id") == "bound-biography-style":
            changes.append((first, last, ""))
        elif "data-bio-neighbors" not in attrs:
            css = book[content:close]
            if "@import" in css.lower():
                raise ValueError("书稿 CSS 需自包含，移除 @import 或内嵌字体后再绑定")
            opening = book[first:content-1] + " data-bio-neighbors>"
            # Within @scope the explicit :scope selector addresses the root itself.
            isolated = '@scope (:root) to ([data-bio-template-root]) {\n' + css.replace(":root", ":scope") + '\n}'
            changes.append((first, last, opening + isolated + book[close:last]))

    ref = Pages(template)
    css = "\n".join(template[c:z] for _, c, _, z, _ in ref.styles)
    # Root supplies the book palette. Use the approved template body typography locally.
    body_font = re.search(r"body\s*\{([^{}]+)\}", css)
    if not body_font:
        raise ValueError("人物模板缺少正文字体定义")
    defaults = f':scope{{{body_font[1]};line-height:normal;letter-spacing:normal;text-align:start;'
    defaults += f'display:contents;--page-width:1080px;--page-height:{1440 if edition == "mobile" else 1920}px}}'
    if edition == "mobile":
        mobile_vars = re.search(r":root\s*\{([^{}]+)\}", (ASSETS / "mobile-reading.css").read_text(encoding="utf-8"))
        defaults += ":scope{" + mobile_vars[1] + "}"
    locked = f'\n<style id="bound-biography-style">@scope ([data-bio-template-root]) {{\n{defaults}\n{css}\n}}</style>\n'
    changes.append((layout.head_end, layout.head_end, locked))
    for first, last, replacement in sorted(changes, key=lambda change: (change[0], change[1]), reverse=True):
        book = book[:first] + replacement + book[last:]
    return book


def bound_draft(content, book, edition, folio):
    from bind_biography import build_article
    payload = json.loads(content.read_text(encoding="utf-8"))
    template = draft_template("biography", edition)
    if book:
        return compose_book(book.read_text(encoding="utf-8"), template, payload, content.parent, edition)
    article = build_article(payload, content.parent, edition, *(folio or (1, 1)))
    layout = Pages(template)
    first, last = layout.pages[0][0], layout.pages[-1][1]
    html = template[:first] + article + template[last:]
    return re.sub(r"<title>.*?</title>", lambda _: "<title>" + escape(payload["name"]) + "</title>", html, count=1, flags=re.S)


def outfit_book_draft(edition):
    """Combine the three approved page roles before any manuscript is filled in."""
    book = draft_template("outfits", edition)
    detail = draft_template("outfit-detail", edition)
    pages = Pages(book)
    parts = Pages(detail)
    start, end, _ = parts.pages[0]
    changes = [(pages.pages[-1][1], pages.pages[-1][1], "\n" + detail[start:end])]
    for _, start_css, attrs, end_css, _ in pages.styles:
        if attrs.get("id") == "mobile-reading":
            continue
        css = book[start_css:end_css].replace(":root", ":scope")
        changes.append((start_css, end_css,
                        '@scope (:root) to ([data-template="outfit-detail"]) {\n' + css + '\n}'))
    # The shared mobile stylesheet belongs last. The detail template's rules
    # target its article, so an overview header cannot change the detail grid.
    own_css = "\n".join(detail[c:z] for _, c, attrs, z, _ in parts.styles
                        if attrs.get("id") != "mobile-reading")
    at = next((first for first, _, attrs, _, _ in pages.styles
               if attrs.get("id") == "mobile-reading"), pages.head_end)
    changes.append((at, at, '<style id="outfit-detail-layout">\n' + own_css + '\n</style>\n'))
    for a, b, replacement in sorted(changes, key=lambda part: part[0], reverse=True):
        book = book[:a] + replacement + book[b:]
    return book


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", choices=sorted(p.stem for p in ASSETS.glob("*.html")))
    parser.add_argument("output", type=Path)
    parser.add_argument("--edition", choices=("mobile", "classic"), default="mobile")
    parser.add_argument("--with-details", action="store_true", help="Start the outfit cover, overview and reusable detail page in one book")
    parser.add_argument("--content", type=Path, help="Biography panorama content JSON (assets beside the manuscript)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--book", type=Path, help="Bind page 2 in a finished biography draft")
    group.add_argument("--folio", nargs=2, type=int, metavar=("PAGE", "COUNT"), help="Printed folio for an isolated overview")
    args = parser.parse_args()
    if args.with_details and args.template != "outfits":
        parser.error("--with-details 适用于 outfits 整组起稿")
    if (args.content and args.template != "biography") or ((args.book or args.folio) and not args.content):
        parser.error("--content 适用于 biography，--book/--folio 须与 --content 合用")
    try:
        if args.content:
            draft = bound_draft(args.content, args.book, args.edition, args.folio)
        elif args.with_details:
            draft = outfit_book_draft(args.edition)
        else:
            draft = draft_template(args.template, args.edition)
        if args.template == "biography" and not args.content:
            draft = draft.replace("</head>", '<meta name="biography-overview" content="bind"></head>', 1)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        try:
            output = args.output.open("x", encoding="utf-8")
        except FileExistsError:
            parser.error(f"output already exists: {args.output}")
        with output:
            output.write(draft)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

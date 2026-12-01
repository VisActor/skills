"""Embed the assets referenced by a generated recipe's HTML and stylesheets."""

import base64
import html
import mimetypes
import re


def standalone(root):
    root = root.resolve()

    def local(base, ref):
        path = (base / html.unescape(ref)).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"素材不在制作目录：{ref}")
        return path

    def uri(base, ref):
        if ref.startswith(("data:", "#")):
            return ref
        path = local(base, ref)
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")

    def sheet(path):
        return re.sub(
            r"""url\(\s*['"]?([^)'"]+)['"]?\s*\)""",
            lambda m: 'url("' + uri(path.parent, m[1].strip()) + '")',
            path.read_text(),
        )

    def document(path):
        text = path.read_text()
        text = re.sub(
            r'<link\b[^>]*rel="stylesheet"[^>]*href="([^"]+)"[^>]*>',
            lambda m: "<style>" + sheet(local(path.parent, m[1])) + "</style>",
            text,
        )

        def embed_image(match):
            tag = match.group()
            attribute = "src" if re.match(r"<img\b", tag, re.I) else r"(?:xlink:)?href"
            return re.sub(
                rf"(\s{attribute}\s*=\s*)([\"'])(.*?)\2",
                lambda item: (
                    item[1] + item[2] + html.escape(uri(path.parent, item[3]), quote=True) + item[2]
                ),
                tag,
                flags=re.I | re.S,
            )

        text = re.sub(r"<(?:img|image)\b[^>]*>", embed_image, text, flags=re.I)
        return re.sub(
            r'(<iframe\b[^>]*?)\bsrc="([^"]+)"',
            lambda m: (
                m[1]
                + 'srcdoc="'
                + html.escape(document(local(path.parent, m[2])), quote=True)
                + '"'
            ),
            text,
        )

    return document(root / "artwork.html")

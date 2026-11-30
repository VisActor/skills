"""Expose content counts to style-owned layouts without changing copy or page order."""


def decorate(template, page):
    keys = ("items", "steps", "annotations", "rows", "dimensions", "points", "photos")
    attrs = " ".join(f'data-{key}="{len(page.get(key, []))}"' for key in keys)
    return template.replace('<article class="page ', "<article " + attrs + ' class="page ', 1)

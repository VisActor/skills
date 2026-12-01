"""Assign independent destination photos to the paper travel cover."""

import hashlib


def cover_panels(primary, candidates, read_bytes):
    """Return the active template slots. Prefer the bound primary in the central slice."""
    unique = []
    seen = set()
    for asset in (primary, *candidates):
        digest = hashlib.sha256(read_bytes(asset)).digest()
        if digest not in seen:
            unique.append(asset)
            seen.add(digest)
        if len(unique) == 5:
            break
    slots = ("center", "left", "right", "lower-left", "lower-right")
    count = 5 if len(unique) == 5 else min(3, len(unique))
    return dict(zip(slots[:count], unique[:count]))

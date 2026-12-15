#!/usr/bin/env python3
"""Uniform draw from the templates the AI has already assessed as feasible."""

import argparse
import json
import secrets

STYLES = {"fashion-collage", "snapshot-paper"}


def draw(eligible):
    candidates = sorted(set(eligible))
    if not candidates or not set(candidates) <= STYLES:
        raise ValueError("List supported, feasible video templates")
    return {"mode": "random", "eligible": candidates, "style": secrets.choice(candidates)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--eligible", nargs="+", required=True, choices=sorted(STYLES))
    a = ap.parse_args()
    print(json.dumps(draw(a.eligible), ensure_ascii=False))

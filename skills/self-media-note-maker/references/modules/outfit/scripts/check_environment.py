#!/usr/bin/env python3
"""Check export prerequisites without installing packages or launching a browser."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import re
import sys
from pathlib import Path


def check(browser_path: str | None = None) -> dict:
    errors = []
    packages = {}
    if sys.version_info < (3, 10):
        errors.append("Python >=3.10 is required")
    for name, lower, upper in [("playwright", (1, 49), (2, 0)), ("Pillow", (10, 0), (13, 0))]:
        try:
            version = importlib.metadata.version(name)
            parts = re.match(r"^(\d+)\.(\d+)", version)
            packages[name] = version
            if not parts or not lower <= tuple(map(int, parts.groups())) < upper:
                errors.append(f"{name} {version} is outside the declared range")
        except importlib.metadata.PackageNotFoundError:
            errors.append(
                f"Missing package: {name}; install requirements.txt in an isolated environment"
            )
    executable = browser_path
    if not executable and "playwright" in packages:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                executable = pw.chromium.executable_path
        except Exception as exc:
            errors.append(f"Cannot resolve Playwright Chromium: {exc}")
    if not executable or not Path(executable).is_file() or not os.access(executable, os.X_OK):
        errors.append(
            "Missing executable Chromium/Chrome; install Playwright Chromium or pass --browser"
        )
    return {
        "ok": not errors,
        "python": sys.version.split()[0],
        "packages": packages,
        "browser": executable,
        "errors": errors,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser")
    result = check(parser.parse_args().browser)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["ok"] else 1)

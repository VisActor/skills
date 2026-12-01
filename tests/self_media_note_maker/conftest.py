"""Shared real-browser fixtures for note media regressions."""

import os

import pytest


@pytest.fixture(scope="module")
def browser():
    api = pytest.importorskip("playwright.sync_api")
    with api.sync_playwright() as pw:
        options = {"headless": True}
        if os.getenv("NOTE_FONT_BROWSER"):
            options["executable_path"] = os.environ["NOTE_FONT_BROWSER"]
        try:
            instance = pw.chromium.launch(**options)
        except api.Error as error:
            if os.getenv("NOTE_REQUIRE_BROWSER") == "1":
                pytest.fail(f"Required Chromium could not launch: {error}")
            pytest.skip(f"Chromium unavailable: {error}")
        yield instance
        instance.close()

"""Validate AI-authored short captions against the publication draft; never rewrite copy."""

import math


def validate_captions(plan):
    visual = plan.get("visual", {})
    if "cardMotion" in visual and not isinstance(visual["cardMotion"], bool):
        raise ValueError("visual.cardMotion must be a boolean")
    backdrop = visual.get("backdrop", {})
    if not isinstance(backdrop, dict) or (
        "enabled" in backdrop and not isinstance(backdrop["enabled"], bool)
    ):
        raise ValueError("visual.backdrop needs an optional enabled boolean")
    if "opacity" in backdrop and (
        not isinstance(backdrop["opacity"], (int, float))
        or isinstance(backdrop["opacity"], bool)
        or not math.isfinite(backdrop["opacity"])
        or not 0 <= backdrop["opacity"] <= 1
    ):
        raise ValueError("visual.backdrop.opacity must be between zero and one")
    treatment = plan.get("videoText", {}).get("treatment", "auto")
    if treatment not in {
        "auto",
        "plain",
        "desktop-sticker",
        "cut-paper",
        "camera-pop",
        "outline-pop",
        "camera-editorial",
    }:
        raise ValueError("Unknown caption treatment")
    size = plan.get("videoText", {}).get("size", 64)
    if (
        not isinstance(size, (int, float))
        or isinstance(size, bool)
        or not math.isfinite(size)
        or not 48 <= size <= 80
    ):
        raise ValueError("Caption size must be 48–80px")
    mode = plan.get("videoText", {}).get("mode")
    present = any(s.get("captions") for s in plan["shots"])
    if mode is None and not present:
        return
    if mode not in {"eli5", "visual-only"}:
        raise ValueError("videoText.mode must be eli5 or visual-only")
    if mode == "visual-only":
        if present or plan["videoText"].get("requestedBy") != "user":
            raise ValueError("Visual-only needs an explicit request and no captions")
        return
    copy = plan.get("copy", {})
    refs = {s["id"] for s in copy.get("sections", []) if s.get("id") and s.get("text")}
    if copy.get("body"):
        refs.add("body")
    if not refs:
        raise ValueError("ELI5 captions need the full publication draft in copy")
    for shot in plan["shots"]:
        if "captionY" in shot and (
            not isinstance(shot["captionY"], (int, float))
            or isinstance(shot["captionY"], bool)
            or not math.isfinite(shot["captionY"])
            or not 0 <= shot["captionY"] <= 1700
        ):
            raise ValueError("captionY must be a finite position inside the reading area")
        end = 0
        for cap in shot.get("captions", []):
            if not isinstance(cap.get("text"), str) or not cap["text"].strip():
                raise ValueError("Caption text must be authored, not an empty placeholder")
            if "lines" in cap and (
                not isinstance(cap["lines"], list)
                or not 1 <= len(cap["lines"]) <= 2
                or any(not isinstance(x, str) or not x for x in cap["lines"])
                or "".join(cap["lines"]) != cap["text"]
            ):
                raise ValueError(
                    "Caption lines must preserve the exact original text, including punctuation"
                )
            emphasis = cap.get("emphasis", [])
            if not isinstance(emphasis, list) or any(
                not isinstance(x, str) or not x or x not in cap["text"] or "\n" in x
                for x in emphasis
            ):
                raise ValueError(
                    "Caption emphasis must match an authored phrase within the caption"
                )
            start, stop = cap.get("start"), cap.get("end")
            if (
                any(
                    not isinstance(x, (int, float)) or isinstance(x, bool) or not math.isfinite(x)
                    for x in [start, stop]
                )
                or not end <= start < stop <= shot["duration"]
            ):
                raise ValueError("Captions need ordered, nonoverlapping in-shot times")
            if not cap.get("sourceRefs") or not set(cap["sourceRefs"]) <= refs:
                raise ValueError("Caption sourceRefs must point to publication sections")
            read = cap.get("readingSeconds")
            if read is not None and (
                not isinstance(read, (int, float))
                or not math.isfinite(read)
                or read <= 0
                or read > stop - start + 0.001
            ):
                raise ValueError("Leave the AI-assessed reading time visible")
            end = stop


def validate_snapshot(plan, base):
    # Reuse scene/provenance checks, without imposing a whole-body camera framing on close-ups.
    from street_camera import validate_camera

    temporary = {
        **plan,
        "camera": {
            **plan.get("camera", {}),
            "sceneId": plan.get("camera", {}).get("sceneId")
            or (plan.get("scenes") or [{}])[0].get("id"),
        },
    }
    validate_camera(temporary, base)
    for shot in plan["shots"]:
        if shot.get("view", "whole") not in {"whole", "upper", "return"}:
            raise ValueError("Snapshot view must be whole, upper or return")
        if shot.get("paperTransition", "stack") not in {
            "slide",
            "stack",
            "fold",
            "iris",
            "tear",
            "isolate",
        }:
            raise ValueError("Unknown snapshot paperTransition")

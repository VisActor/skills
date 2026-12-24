"""Scene binding and alpha-derived outlines for the street-camera video design."""

import math

from PIL import Image

DEFAULT_CAMERA = {
    "framing": {"height": 0.745, "top": 0.112, "centerX": 0.5},
    "lens": [
        {"at": 0, "zoom": 0.90},
        {"at": 0.12, "zoom": 0.96},
        {"at": 0.50, "zoom": 1.08},
        {"at": 0.85, "zoom": 1.00},
    ],
    "overscan": 1.2,
    "panPixels": 13,
    "tiltDegrees": 0.22,
}


def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate_scenes(plan, base):
    scenes = plan.get("scenes", [])
    if not scenes:
        raise ValueError(
            "street-camera needs a real scene photograph with source, credit and license"
        )
    scene_ids = set()
    for scene in scenes:
        sid = scene.get("id")
        if not isinstance(sid, str) or not sid or sid in scene_ids:
            raise ValueError("Scene IDs must be nonempty and unique")
        scene_ids.add(sid)
        if any(not scene.get(k) for k in ("src", "source", "credit", "license")):
            raise ValueError("Scene photograph needs src, source, credit and license")
        path = base / scene["src"]
        if not path.is_file():
            raise ValueError("Scene photograph missing: " + scene["src"])
        with Image.open(path) as im:
            w, h = im.size
        if scene.get("crop"):
            r = scene["crop"]
            if (
                len(r) != 4
                or not all(finite(x) for x in r)
                or min(r[:2]) < 0
                or min(r[2:]) <= 0
                or r[0] + r[2] > w
                or r[1] + r[3] > h
            ):
                raise ValueError("Scene crop must stay inside its photograph")
        focal = scene.get("focal", [0.5, 0.5])
        if len(focal) != 2 or any(not finite(x) or not 0 <= x <= 1 for x in focal):
            raise ValueError("Scene focal must be normalized x/y")
    return scene_ids


def validate_camera(plan, base):
    scene_ids = validate_scenes(plan, base)
    cfg = {**DEFAULT_CAMERA, **plan.get("camera", {})}
    if cfg.get("sceneId") not in scene_ids:
        raise ValueError("camera.sceneId must bind a supplied scene")
    lens = cfg["lens"]
    if (
        not isinstance(lens, list)
        or len(lens) < 2
        or any(
            not isinstance(p, dict)
            or not finite(p.get("at"))
            or not 0 <= p["at"] <= 1
            or not finite(p.get("zoom"))
            or not 0.75 <= p["zoom"] <= 1.3
            for p in lens
        )
    ):
        raise ValueError("Lens keys need normalized at and zoom .75–1.3")
    if lens[0]["at"] != 0 or [p["at"] for p in lens] != sorted(set(p["at"] for p in lens)):
        raise ValueError("Lens keys must start at zero and advance once")
    for key, low, high in [
        ("overscan", 1.06 / min(p["zoom"] for p in lens), 2),
        ("panPixels", 0, 30),
        ("tiltDegrees", 0, 0.6),
    ]:
        if not finite(cfg[key]) or not low <= cfg[key] <= high:
            raise ValueError("Invalid camera." + key + "; preserve scene coverage")
    shots = plan["shots"]
    if not any(s["function"] == "look" for s in shots):
        raise ValueError("street-camera needs at least one whole-look shot")
    for i, shot in enumerate(shots):
        if (
            shot["function"] not in {"overview", "look"}
            or shot["function"] == "overview"
            and i != 0
        ):
            raise ValueError(
                "street-camera supports an optional opening overview and whole-look shots; use another design for detail/compare"
            )
        if shot.get("sceneId", cfg["sceneId"]) not in scene_ids:
            raise ValueError("Shot sceneId is not supplied")
        frame = {**DEFAULT_CAMERA["framing"], **cfg.get("framing", {}), **shot.get("framing", {})}
        for key, low, high in [("height", 0.4, 0.85), ("top", 0.06, 0.25), ("centerX", 0.3, 0.7)]:
            if not finite(frame[key]) or not low <= frame[key] <= high:
                raise ValueError("Invalid camera framing." + key)
        if frame["top"] + frame["height"] > 0.94:
            raise ValueError("Keep the whole look inside the live view")
        if shot["function"] == "look" and shot.get("view", "whole") == "whole":
            actor = next(a for a in plan["actors"] if a["id"] == shot["actorIds"][0])
            with Image.open(base / actor["cutout"]) as im:
                iw, ih = im.size
            k = min(1920 * frame["height"] / ih, 1080 * 0.82 / iw)
            x_margin = 0.02 + (cfg["panPixels"] + 8) / 1080
            y_margin = 0.02 + (cfg["panPixels"] * 0.54 + 12) / 1920
            for zoom in (p["zoom"] for p in lens):
                center = 0.5 + (frame["centerX"] - 0.5) * zoom
                left, right = center - iw * k / 1080 * zoom / 2, center + iw * k / 1080 * zoom / 2
                top = 0.5 + (frame["top"] - 0.5) * zoom
                bottom = top + ih * k / 1920 * zoom
                if (
                    left < x_margin
                    or right > 1 - x_margin
                    or top < y_margin
                    or bottom > 1 - y_margin
                ):
                    raise ValueError(
                        "Lens and framing would crop the whole look; leave room for head, shoes and handheld motion"
                    )
    if shots[0]["function"] == "overview":
        opening = cfg.get("intro", {})
        if opening.get("layout", "collage") not in {"collage", "editorial-cover"}:
            raise ValueError("Unknown camera intro layout")
        if opening.get("layout") == "editorial-cover":
            lines = opening.get("titleLines", [opening.get("topic", shots[0]["title"])])
            topic = opening.get("topic", shots[0]["title"])
            if (
                not isinstance(lines, list)
                or not 1 <= len(lines) <= 2
                or any(not isinstance(x, str) or not x for x in lines)
                or "".join(lines) != topic
            ):
                raise ValueError(
                    "Cover titleLines must preserve the authored topic in one or two lines"
                )
            sizes = opening.get("titleSizes", [])
            if (
                not isinstance(sizes, list)
                or sizes
                and (
                    len(sizes) != len(lines)
                    or any(not finite(x) or not 80 <= x <= 220 for x in sizes)
                )
            ):
                raise ValueError("Cover titleSizes must fit each title line, 80–220px")
        if any(not isinstance(opening.get(k, ""), str) for k in ("topic", "question")):
            raise ValueError("Intro text must be authored strings")
        if any(k not in {"starburst", "ribbon"} for k in opening.get("ornaments", [])):
            raise ValueError("Unknown camera intro ornament")
        if shots[1]["actorIds"][0] not in shots[0]["actorIds"]:
            raise ValueError("First camera subject must come from the opening collage")


def alpha_outlines(path):
    """Trace all substantial exterior components; never substitute a bounding box."""
    with Image.open(path) as im:
        original = im.size
        mask = im.getchannel("A")
    scale = min(1, 240 / mask.width, 720 / mask.height)
    size = (max(1, round(mask.width * scale)), max(1, round(mask.height * scale)))
    mask = mask.resize(size, Image.Resampling.LANCZOS).point(lambda x: 255 if x >= 100 else 0)
    if not mask.getbbox():
        raise ValueError("Camera cutout has no visible subject")
    px = mask.load()
    def on(x, y):
        return 0 <= x < size[0] and 0 <= y < size[1] and px[x, y] != 0
    edges = {}

    def edge(a, b):
        edges.setdefault(a, []).append(b)

    for y in range(size[1]):
        for x in range(size[0]):
            if not on(x, y):
                continue
            if not on(x, y - 1):
                edge((x, y), (x + 1, y))
            if not on(x + 1, y):
                edge((x + 1, y), (x + 1, y + 1))
            if not on(x, y + 1):
                edge((x + 1, y + 1), (x, y + 1))
            if not on(x - 1, y):
                edge((x, y + 1), (x, y))
    loops = []
    while edges:
        start = min(edges, key=lambda p: (p[1], p[0]))
        points, current = [], start
        while current in edges:
            points.append(current)
            choices = edges[current]
            following = choices.pop()
            if not choices:
                del edges[current]
            current = following
            if current == start:
                break
        if current != start or len(points) < 4:
            continue
        points.append(start)
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:])) / 2
        if area > 0:
            # Remove collinear pixel-edge vertices, retaining concave clothing edges.
            ring = points[:-1]
            reduced = [
                p
                for i, p in enumerate(ring)
                if (p[0] - ring[i - 1][0]) * (ring[(i + 1) % len(ring)][1] - p[1])
                != (p[1] - ring[i - 1][1]) * (ring[(i + 1) % len(ring)][0] - p[0])
            ]
            if reduced:
                reduced.append(reduced[0])
                loops.append((area, reduced))
    if not loops:
        raise ValueError("Could not derive a closed subject outline")
    largest = max(a for a, _ in loops)
    return [
        [
            [round(x * original[0] / size[0], 2), round(y * original[1] / size[1], 2)]
            for x, y in loop
        ]
        for area, loop in sorted(loops, key=lambda v: -v[0])
        if area >= max(2, largest * 0.0008)
    ]


def package_camera(movie, base, output, copy_asset):
    authored = movie.get("camera", {})
    movie["camera"] = {**DEFAULT_CAMERA, **authored}
    if movie.get("videoText") and "framing" not in authored:
        movie["camera"]["framing"] = {"height": 0.63, "top": 0.10, "centerX": 0.5}
    for scene in movie["scenes"]:
        scene["src"] = copy_asset(scene["src"])
    for actor in movie["actors"]:
        actor["outlines"] = alpha_outlines(output / actor["cutout"])

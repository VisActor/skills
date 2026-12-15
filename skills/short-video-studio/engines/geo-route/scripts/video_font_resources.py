"""Resolve this run's font resources from work-environment configuration, never skill assets."""

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

ROLES = ("body", "heading", "numeral")


def configure_fonts(plan, config_path=None, extra_roles=()):
    path = config_path or os.environ.get("SHORT_VIDEO_FONT_CONFIG")
    if path:
        path = Path(path).expanduser().resolve()
        config = json.loads(path.read_text(encoding="utf-8"))
        base = path.parent
        origin = str(path)
    elif plan.get("visual", {}).get("fonts"):
        config = {"mode": "system", "roles": plan["visual"]["fonts"]}
        base = Path.cwd()
        origin = "authored environment system selection"
    else:
        raise ValueError(
            "Configure video fonts in the work environment: --font-config FILE or SHORT_VIDEO_FONT_CONFIG; no built-in fonts"
        )
    mode = config.get("mode", "files")
    if mode not in {"files", "system"}:
        raise ValueError("Font mode must be files or system")
    roles = config.get("roles", {})
    if not isinstance(roles, dict) or any(k not in roles for k in ("body", "heading")):
        raise ValueError("Environment font config requires body and heading roles")
    roles = {
        k: dict(roles.get(k, roles["heading"] if k in ("title", "bubble") else roles["body"]))
        for k in (*ROLES, *extra_roles)
    }
    faces = config.get("faces", [])
    # An existing image fonts.json can remain the common resource inventory.
    if config.get("manifest"):
        manifest = (base / config["manifest"]).resolve()
        faces = json.loads(manifest.read_text())
        base = manifest.parent
    for role, r in roles.items():
        if (
            not isinstance(r.get("family"), str)
            or not r["family"].strip()
            or any(c in r["family"] for c in "\n\r{};")
        ):
            raise ValueError("Each font role needs a configured family")
        weight = str(r.get("weight", "400"))
        if not re.fullmatch(r"[1-9][0-9]{0,2}|1000", weight):
            raise ValueError("Role weight must be numeric 1–1000")
        r["weight"] = weight
        r["style"] = r.get("style", "normal")
        if r["style"] not in {"normal", "italic", "oblique"}:
            raise ValueError("Invalid font style")
        r["alias"] = "Studio Video " + role
        if mode == "system":
            r["local"] = r.get("local", r["family"])
            continue
        matches = []
        for f in faces:
            ws = str(f.get("weight", "400")).split()
            if (
                f.get("family") == r["family"]
                and f.get("style", "normal") == r["style"]
                and (
                    len(ws) == 1
                    and ws[0] == weight
                    or len(ws) == 2
                    and int(ws[0]) <= int(weight) <= int(ws[1])
                )
            ):
                matches.append(f)
        if not matches:
            raise ValueError(
                "Configured font weight/style unavailable: "
                + role
                + " "
                + r["family"]
                + " "
                + weight
            )
        r["faces"] = []
        for f in matches:
            fp = (base / f["file"]).resolve()
            lic = (base / f["licenseFile"]).resolve()
            if not fp.is_file() or fp.suffix.lower() not in {".woff2", ".woff", ".ttf", ".otf"}:
                raise ValueError(
                    "Font file missing or unsupported; export TTC collections to a face in the environment first"
                )
            if not lic.is_file() or not lic.read_text(encoding="utf-8").strip():
                raise ValueError("Font license/use statement is required")
            face = {
                "path": str(fp),
                "licensePath": str(lic),
                "weight": str(f.get("weight", "400")),
                "style": r["style"],
                "unicodeRange": f.get("unicodeRange", ""),
                "source": f.get("source", "environment font resource"),
                "sha256": hashlib.sha256(fp.read_bytes()).hexdigest(),
            }
            r["faces"].append(face)
    return {"mode": mode, "origin": origin, "roles": roles}


def package_fonts(config, plan, out):
    config = json.loads(json.dumps(config))
    records = []
    for role, r in config["roles"].items():
        for f in r.get("faces", []):
            source = Path(f.pop("path"))
            license = Path(f.pop("licensePath"))
            dst = out / "fonts" / (f["sha256"][:20] + source.suffix.lower())
            dst.parent.mkdir(exist_ok=True)
            shutil.copyfile(source, dst)
            ldst = dst.with_suffix(".license.txt")
            shutil.copyfile(license, ldst)
            f["src"] = str(dst.relative_to(out))
            f["license"] = str(ldst.relative_to(out))
        records.append(
            {
                "role": role,
                "family": r["family"],
                "weight": r["weight"],
                "source": config["mode"],
                "faces": r.get("faces", []),
            }
        )

    def strings(x):
        if isinstance(x, str):
            return x
        if isinstance(x, list):
            return "".join(strings(v) for v in x)
        if isinstance(x, dict):
            return "".join(strings(v) for v in x.values())
        return ""

    config["sample"] = "".join(dict.fromkeys(strings(plan)))
    (out / "font-resolution.json").write_text(
        json.dumps(
            {"origin": config["origin"], "mode": config["mode"], "roles": records},
            ensure_ascii=False,
            indent=2,
        )
    )
    return config

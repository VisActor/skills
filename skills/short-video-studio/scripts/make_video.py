#!/usr/bin/env python3
"""Unified entry for every short-video template.

Usage:
  python3 scripts/make_video.py --list
  python3 scripts/make_video.py --show tier-list
  python3 scripts/make_video.py --template tier-list SPEC.json --out OUT_DIR [--tts auto] [--render] [-- extra engine args]

The template id is the routing unit (see references/template-catalog.md). This
script resolves it to its engine and mechanism, injects/validates the mechanism
in the spec, then runs the engine's own compiler. Engines keep their full
spec/plan formats; nothing here rewrites authored copy.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "references/template-registry.json"


def load_registry() -> dict:
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


def find(reg: dict, tid: str) -> dict:
    for t in reg["templates"]:
        if t["id"] == tid or t["mechanism"] == tid:
            return t
    ids = ", ".join(t["id"] for t in reg["templates"])
    raise SystemExit(f"Unknown template '{tid}'. Available: {ids}")


def cmd_list(reg: dict) -> None:
    levels = reg["bindingLevels"]
    groups = {g["id"]: g["label"] for g in reg["groups"]}
    for g in reg["groups"]:
        rows = [t for t in reg["templates"] if t["group"] == g["id"]]
        if not rows:
            continue
        print(f"\n## {groups[g['id']]}")
        for t in rows:
            print(
                f"  {t['id']:<20} {t['name']:<14} [{levels[t['binding']]['label']}] {t['aspect']:<10} 适用：{' / '.join(t['fits'][:4])}"
            )


def cmd_show(reg: dict, tid: str) -> None:
    t = find(reg, tid)
    eng = reg["engines"][t["engine"]]
    out = dict(t)
    out["bindingRule"] = reg["bindingLevels"][t["binding"]]["rule"]
    out["engineDoc"] = eng["doc"]
    print(json.dumps(out, ensure_ascii=False, indent=2))


def get_plan_mechanism(data: dict) -> str | None:
    return (data.get("presentation") or {}).get("primaryMechanism")


def run(reg: dict, args: argparse.Namespace, extra: list[str]) -> int:
    t = find(reg, args.template)
    eng = reg["engines"][t["engine"]]
    edir = ROOT / eng["dir"]
    spec_path = Path(args.spec).resolve()
    data = json.loads(spec_path.read_text(encoding="utf-8"))
    out_dir = Path(args.out).resolve()
    py = sys.executable or "python3"
    tmp_spec: Path | None = None

    if eng["cli"] in ("spec", "launch"):
        current = data.get("mechanism")
        if current and current != t["mechanism"]:
            raise SystemExit(
                f"Spec mechanism '{current}' does not match template '{t['id']}' ({t['mechanism']})."
            )
        if not current:
            data["mechanism"] = t["mechanism"]
            # Keep the resolved copy beside the source so relative asset paths still work.
            fd, name = tempfile.mkstemp(prefix=".resolved-", suffix=".json", dir=spec_path.parent)
            os.close(fd)
            Path(name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp_spec = Path(name)
        use_spec = tmp_spec or spec_path
        if eng["cli"] == "spec":
            cmd = [
                py,
                str(edir / "scripts/prepare_video.py"),
                str(use_spec),
                "--out",
                str(out_dir),
                "--tts",
                args.tts,
            ]
            if args.install:
                cmd.append("--install")
            if args.render:
                cmd.append("--render")
        else:
            cmd = [
                py,
                str(edir / "scripts/prepare_video.py"),
                "--spec",
                str(use_spec),
                "--out",
                str(out_dir),
                "--tts",
                args.tts,
            ]
            if args.render:
                cmd += ["--render", str(out_dir / "film.mp4")]
    else:
        current = get_plan_mechanism(data)
        if t["engine"] == "geo-route" and current != t["mechanism"]:
            raise SystemExit(
                f"Plan presentation.primaryMechanism must be '{t['mechanism']}' for template '{t['id']}' (found {current!r}). See {eng['doc']}."
            )
        if t["engine"] == "photo-story" and current not in (None, t["mechanism"]):
            raise SystemExit(
                f"Plan presentation.primaryMechanism is '{current}', expected '{t['mechanism']}' for template '{t['id']}'."
            )
        tts = args.tts if args.tts in ("auto", "qwen-mlx", "remote", "edge") else "auto"
        cmd = [
            py,
            str(edir / "scripts/prepare_video.py"),
            str(spec_path),
            "--out",
            str(out_dir),
            "--tts",
            tts,
        ]
        if args.install:
            cmd.append("--install")
        if args.render:
            print(
                "Note: geo/photo engines render in a second step, see the engine doc:",
                eng["doc"],
                file=sys.stderr,
            )

    cmd += extra
    print("$", " ".join(cmd), file=sys.stderr)
    try:
        return subprocess.call(cmd)
    finally:
        if tmp_spec and tmp_spec.exists():
            tmp_spec.unlink()


def main() -> int:
    argv = sys.argv[1:]
    extra: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1 :]
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--list", action="store_true", help="List all templates grouped by presentation form"
    )
    ap.add_argument("--show", metavar="TEMPLATE", help="Print one template's routing card as JSON")
    ap.add_argument(
        "--template", help="Template id, e.g. tier-list / chat-simulation / transit-route-3d"
    )
    ap.add_argument("spec", nargs="?", help="Spec / plan JSON")
    ap.add_argument("--out", help="Output project directory")
    ap.add_argument(
        "--tts",
        default="auto",
        help="Voice backend passed to the engine (auto / edge / remote / none ...)",
    )
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--render", action="store_true")
    args = ap.parse_args(argv)
    reg = load_registry()
    if args.list:
        cmd_list(reg)
        return 0
    if args.show:
        cmd_show(reg, args.show)
        return 0
    if not (args.template and args.spec and args.out):
        ap.error("--template, SPEC and --out are required (or use --list / --show)")
    return run(reg, args, extra)


if __name__ == "__main__":
    raise SystemExit(main())

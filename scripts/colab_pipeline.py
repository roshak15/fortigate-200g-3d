#!/usr/bin/env python3
"""Sequential Colab orchestrator for FortiGate 200G (previews, glbs, renders, qa)."""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/antigravity/blender-studio")
import blender_client as bc

ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = Path("/tmp/blender-renders/fortigate-200g-3d/textures")
SCRATCH = Path("/tmp/blender-renders/fortigate-200g-3d")
SCRATCH.mkdir(parents=True, exist_ok=True)


def compose_script(target_mode: str, for_glb: bool = False, extra_tail: str = "") -> Path:
    textures = {}
    for p in sorted(TEX_DIR.glob("*.png")):
        textures[p.stem] = base64.b64encode(p.read_bytes()).decode("ascii")
    header = (
        f"TARGET_MODE = {target_mode!r}\n"
        f"FOR_GLB_EXPORT = {for_glb!r}\n"
        f"EMBEDDED_TEXTURES = {json.dumps(textures)}\n"
    )
    body = (ROOT / "scripts" / "build_fortigate_200g_assets.py").read_text(encoding="utf-8")
    out = SCRATCH / f"run_{target_mode}{'_glb' if for_glb else ''}.py"
    out.write_text(header + "\n" + body + "\n" + extra_tail, encoding="utf-8")
    return out


def _print_res(res: dict) -> None:
    out = {k: res.get(k) for k in ("status", "duration_sec", "warnings", "local_files")}
    if res.get("traceback"):
        out["traceback_tail"] = "\n".join(str(res["traceback"]).splitlines()[-40:])
    print(json.dumps(out, indent=1))


def run_preview(target: str) -> None:
    script = compose_script(target, for_glb=False)
    sid = f"fg200g_{target}"
    res = bc.BlenderWorkerClient(timeout=120).render(
        session_id=sid, script_file=script, mode="preview", reset_scene=True, width=960, height=540, samples=16
    )
    _print_res(res)


def run_final(target: str, samples: int = 192) -> None:
    sid = f"fg200g_{target}"
    res = bc.BlenderWorkerClient(timeout=120).render(
        session_id=sid, script_file=None, mode="final", reset_scene=False, width=1920, height=1080, samples=samples
    )
    _print_res(res)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("previews")
    p.add_argument("--target", default="assembled", choices=["assembled", "exploded", "rear", "ports"])
    r = sub.add_parser("renders")
    r.add_argument("--target", default="assembled", choices=["assembled", "exploded", "rear", "ports"])
    r.add_argument("--samples", type=int, default=192)
    a = ap.parse_args()
    if a.cmd == "previews":
        run_preview(a.target)
    elif a.cmd == "renders":
        run_final(a.target, a.samples)


if __name__ == "__main__":
    main()

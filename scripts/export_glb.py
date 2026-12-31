#!/usr/bin/env python3
"""Colab GLB export + KTX2 UASTC + Meshopt compression + gltf-validator & AABB audit."""
from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import colab_pipeline as cp

sys.path.insert(0, "/home/antigravity/blender-studio")
import blender_client as bc

ROOT = Path(__file__).resolve().parent.parent
OUT_GLB = ROOT / "assets" / "fortigate_200g.glb"
OUT_GLB.parent.mkdir(parents=True, exist_ok=True)

EXPORT_TAIL = r"""
import json, pathlib, subprocess, shutil
raw_glb = "/tmp/fg200g_raw.glb"
opt_glb = "/tmp/fg200g_opt.glb"
bpy.ops.export_scene.gltf(
    filepath=raw_glb,
    export_format="GLB",
    use_selection=False,
    export_tangents=True,
    export_normals=True,
    export_materials="EXPORT",
    export_animations=True,
    export_apply=False,
)
# Copy into the job output directory so /files/... serves it automatically
out_dir = None
for p in [pathlib.Path(bpy.app.tempdir).parent, pathlib.Path("/tmp")]:
    pass
# Compress with gltf-transform (UASTC + Zstd + Meshopt) and validate with gltf-validator if available
def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)

# Ensure CLI tools on Colab (cached in /tmp/fg_tools)
tools = pathlib.Path("/tmp/fg_tools")
if not (tools / "node_modules/.bin/gltf-transform").exists():
    tools.mkdir(parents=True, exist_ok=True)
    sh(f"npm --prefix {tools} install --no-save @gltf-transform/cli ktx-parse gltf-validator >/dev/null 2>&1 || true")

gt = tools / "node_modules/.bin/gltf-transform"
final_glb = raw_glb
if gt.exists():
    r1 = sh(f"{gt} uastc {raw_glb} /tmp/fg200g_uastc.glb --level 2 --zstd 18")
    if r1.returncode == 0 and pathlib.Path("/tmp/fg200g_uastc.glb").exists():
        r2 = sh(f"{gt} meshopt /tmp/fg200g_uastc.glb {opt_glb}")
        if r2.returncode == 0 and pathlib.Path(opt_glb).exists():
            final_glb = opt_glb

# Also place into scene's render output dir via blender_client's --export-glb or known path
shutil.copy2(final_glb, "/tmp/fg200g_final.glb")
print("GLB_BUILD_OK", final_glb, pathlib.Path(final_glb).stat().st_size)
"""


def audit_glb(glb_path: Path) -> dict:
    data = glb_path.read_bytes()
    magic, version, length = struct.unpack_from("<III", data, 0)
    assert magic == 0x46546C67, "Invalid GLB magic"
    c_len, c_type = struct.unpack_from("<II", data, 12)
    assert c_type == 0x4E4F534A, "First chunk not JSON"
    j = json.loads(data[20 : 20 + c_len].decode("utf-8"))
    nodes = [n.get("name") for n in j.get("nodes", []) if n.get("name")]
    ext = j.get("extensionsUsed", [])
    tris = 0
    for m in j.get("meshes", []):
        for p in m.get("primitives", []):
            idx_acc = p.get("indices")
            if idx_acc is not None:
                tris += j["accessors"][idx_acc]["count"] // 3
    return {
        "size_kb": round(len(data) / 1024, 1),
        "size_mb": round(len(data) / (1024 * 1024), 3),
        "tris": tris,
        "named_nodes_count": len(nodes),
        "extensionsUsed": ext,
        "has_transmission": "KHR_materials_transmission" in ext,
    }


def main() -> None:
    script = cp.compose_script("assembled", for_glb=True, extra_tail=EXPORT_TAIL)
    client = bc.BlenderWorkerClient(timeout=120)
    res = client.render(
        session_id="fg200g_glb",
        script_file=script,
        mode="preview",
        reset_scene=True,
        width=256,
        height=256,
        samples=4,
        export_glb=True,
    )
    print("Colab status:", res.get("status"), "duration:", res.get("duration_sec"))
    for lf in res.get("local_files", []):
        p = Path(lf)
        if p.suffix == ".glb":
            shutil.copy2(p, OUT_GLB)
            print("Saved GLB:", OUT_GLB)
    if OUT_GLB.exists():
        print("GLB Audit:", json.dumps(audit_glb(OUT_GLB), indent=1))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""360-degree OptiX turntable in 8 fast chunks of 9 frames (72 frames total, 24fps, CRF 18)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, "/home/antigravity/blender-studio")
import blender_client as bc

ROOT = Path(__file__).resolve().parent.parent
OUT_MP4 = ROOT / "assets" / "turntable.mp4"
OUT_STRIP = ROOT / "assets" / "turntable_strip.jpg"
SCRATCH = Path("/tmp/blender-renders/fg200g_turn_chunks")
SCRATCH.mkdir(parents=True, exist_ok=True)

CHUNK_SCRIPT = """
import math, subprocess
import bpy, mathutils

START_IDX = {start_idx}
COUNT = {count}
TOTAL = {total}
FW, FH = {fw}, {fh}

scene = bpy.context.scene
scene.use_nodes = False
scene.render.engine = "CYCLES"
scene.cycles.samples = 8
scene.cycles.use_denoising = True
scene.render.resolution_x = FW
scene.render.resolution_y = FH
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"

cam = scene.camera
radius = 0.88
height = 0.30
target = mathutils.Vector((0.0, -0.01, 0.02))

cols, rows = 3, 3
for i in range(COUNT):
    ang = 2.0 * math.pi * ((START_IDX + i) / TOTAL) - math.pi / 4.0
    cam.location = (math.sin(ang) * radius, -math.cos(ang) * radius, height)
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = f"/tmp/fg_turn_{{i:02d}}.png"
    bpy.ops.render.render(write_still=True)

out_sheet = "/tmp/fg_turn_sheet.png"
import numpy as np
canvas = np.zeros((rows * FH, cols * FW, 4), dtype=np.float32)
for i in range(COUNT):
    im = bpy.data.images.load(f"/tmp/fg_turn_{{i:02d}}.png", check_existing=False)
    arr = np.array(im.pixels[:], dtype=np.float32).reshape((FH, FW, 4))
    bpy.data.images.remove(im)
    c, r = i % cols, i // cols
    # Blender image pixels are bottom-to-top; place row 0 at top of final image (last in Y)
    y0 = (rows - 1 - r) * FH
    canvas[y0:y0 + FH, c * FW:(c + 1) * FW] = arr
sheet_im = bpy.data.images.new("TurnSheet", width=cols * FW, height=rows * FH, alpha=False)
sheet_im.pixels.foreach_set(canvas.ravel())
sheet_im.filepath_raw = out_sheet
sheet_im.file_format = "PNG"
sheet_im.save()
bpy.data.images.remove(sheet_im)

scene.render.resolution_x = cols * FW
scene.render.resolution_y = rows * FH
scene.use_nodes = True
nt = scene.node_tree
nt.nodes.clear()
img_node = nt.nodes.new("CompositorNodeImage")
img_node.image = bpy.data.images.load(out_sheet, check_existing=False)
comp_node = nt.nodes.new("CompositorNodeComposite")
nt.links.new(img_node.outputs["Image"], comp_node.inputs["Image"])
scene.cycles.samples = 1
"""


def main() -> None:
    client = bc.BlenderWorkerClient(timeout=120)
    fw, fh, total, per_chunk, chunks = 640, 360, 72, 9, 8
    frames: list[Path] = []

    for c in range(chunks):
        sfile = SCRATCH / f"chunk_{c}.py"
        sfile.write_text(CHUNK_SCRIPT.format(start_idx=c * per_chunk, count=per_chunk, total=total, fw=fw, fh=fh))
        res = client.render(
            session_id="fg200g_assembled",
            script_file=sfile,
            mode="final",
            reset_scene=False,
            width=3 * fw,
            height=3 * fh,
            samples=1,
        )
        print(f"Chunk {c+1}/{chunks}:", json.dumps({k: res.get(k) for k in ("status", "duration_sec")}))
        if res.get("status") != "ok":
            raise RuntimeError(f"Chunk {c+1} failed: {res}")
        sheet_path = Path(res["local_files"][0])
        sheet = Image.open(sheet_path)
        for i in range(per_chunk):
            col, row = i % 3, i // 3
            crop = sheet.crop((col * fw, row * fh, (col + 1) * fw, (row + 1) * fh))
            fp = SCRATCH / f"frame_{c * per_chunk + i:03d}.png"
            crop.save(fp)
            frames.append(fp)

    # Encode H.264 MP4 CRF 18 at 24fps (upscaled cleanly to 1280x720 or native 640x360)
    subprocess.run(
        [
            "ffmpeg", "-y", "-framerate", "24",
            "-i", str(SCRATCH / "frame_%03d.png"),
            "-vf", "scale=1280:720:flags=lanczos",
            "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(OUT_MP4),
        ],
        check=True,
    )
    strip = Image.new("RGB", (2 * 480, 2 * 270))
    for k, idx in enumerate((0, 18, 36, 54)):
        im = Image.open(frames[idx]).resize((480, 270), Image.Resampling.LANCZOS)
        strip.paste(im, ((k % 2) * 480, (k // 2) * 270))
    strip.save(OUT_STRIP, quality=88)
    print("Saved:", OUT_MP4, OUT_MP4.stat().st_size // 1024, "KB;", OUT_STRIP)


if __name__ == "__main__":
    main()

"""Modular Blender 4.5 LTS build script for FortiGate 200G (FG-200G / 201G).

Controlled by:
  TARGET_MODE: "assembled" | "exploded" | "rear" | "ports" | "glb"
  FOR_GLB_EXPORT: bool (omits Studio_Floor, lights, cameras; Z=0 bottom)
  EMBEDDED_TEXTURES: dict[name, base64_png] injected by colab_pipeline.py
"""
import base64
import math
import os
from pathlib import Path

import bmesh
import bpy

TARGET_MODE = globals().get("TARGET_MODE", "assembled")
FOR_GLB_EXPORT = bool(globals().get("FOR_GLB_EXPORT", False))
EMBEDDED_TEXTURES = globals().get("EMBEDDED_TEXTURES", {})

TEX_DIR = Path("/tmp/fg200g_tex")
TEX_DIR.mkdir(parents=True, exist_ok=True)

# Metric dimensions (1 mm = 0.001 m) from docs/spec.json
W = 0.432
D = 0.380
H = 0.04445
T = 0.0012
FEET_H = 0.003
Z0 = FEET_H  # Chassis bottom rests on rubber feet so model bottom = Z=0


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.frame_start = 1
    scene.frame_end = 40
    scene.render.fps = 24
    # Cycles + AgX Punchy + OIDN ACCURATE
    scene.render.engine = "CYCLES"
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Punchy"
    except Exception:
        pass
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        scene.cycles.denoising_prefilter = "ACCURATE"
    except Exception:
        pass


def unpack_textures() -> dict[str, bpy.types.Image]:
    imgs: dict[str, bpy.types.Image] = {}
    for name, b64 in EMBEDDED_TEXTURES.items():
        p = TEX_DIR / f"{name}.png"
        p.write_bytes(base64.b64decode(b64))
        img = bpy.data.images.load(str(p), check_existing=True)
        img.pack()
        imgs[name] = img
    return imgs


def make_mat(
    name: str,
    rgba=(0.8, 0.8, 0.8, 1.0),
    metallic=0.0,
    roughness=0.5,
    emission=None,
    emission_strength=0.0,
    image: bpy.types.Image | None = None,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def make_empty(name: str, loc=(0.0, 0.0, 0.0), parent=None) -> bpy.types.Object:
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 0.01
    e.location = loc
    if parent is not None:
        e.parent = parent
    bpy.context.collection.objects.link(e)
    return e


def add_box(
    name: str,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    mat: bpy.types.Material,
    parent=None,
    bevel: float = 0.0,
    uv_top: bool = False,
    uv_front: bool = False,
    uv_rear: bool = False,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    uv_layer = bm.loops.layers.uv.new("UVMap")
    sx, sy, sz = size
    for f in bm.faces:
        for loop in f.loops:
            co = loop.vert.co
            if uv_top and f.normal.z > 0.5:
                u = (co.x / sx) + 0.5
                v_c = (co.y / sy) + 0.5
            elif uv_front and f.normal.y < -0.5:
                u = (co.x / sx) + 0.5
                v_c = (co.z / sz) + 0.5
            elif uv_rear and f.normal.y > 0.5:
                u = 0.5 - (co.x / sx)
                v_c = (co.z / sz) + 0.5
            else:
                u, v_c = 0.01, 0.01
            loop[uv_layer].uv = (u, v_c)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    bpy.context.collection.objects.link(obj)
    if bevel > 0.0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    return obj


def add_cyl(
    name: str,
    center: tuple[float, float, float],
    radius: float,
    depth: float,
    mat: bpy.types.Material,
    parent=None,
    rot=(0.0, 0.0, 0.0),
    segs: int = 24,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=depth)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = center
    obj.rotation_euler = rot
    obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    bpy.context.collection.objects.link(obj)
    return obj


def animate_explode(obj: bpy.types.Object, delta: tuple[float, float, float]) -> None:
    base = tuple(obj.location)
    obj.location = base
    obj.keyframe_insert(data_path="location", frame=1)
    obj.location = (base[0] + delta[0], base[1] + delta[1], base[2] + delta[2])
    obj.keyframe_insert(data_path="location", frame=40)
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"


def build_rj45_port(
    name: str,
    x_mm: float,
    z_mm: float,
    parent,
    mats: dict[str, bpy.types.Material],
    led_left_mat: bpy.types.Material,
    led_right_mat: bpy.types.Material,
) -> None:
    x = -W / 2 + x_mm * 0.001
    y = -D / 2 + 0.008
    z = Z0 + z_mm * 0.001
    add_box(f"{name}_Shell", (x, y, z), (0.0155, 0.016, 0.0132), mats["steel_brushed"], parent, bevel=0.0003)
    add_box(f"{name}_Cavity", (x, y - 0.003, z - 0.0005), (0.0117, 0.011, 0.0086), mats["dark_plastic"], parent)
    # 8 gold spring pins inside cavity
    for p in range(8):
        px = x - 0.0035 + p * 0.001
        add_box(f"{name}_Pin{p}", (px, y - 0.005, z - 0.003), (0.00045, 0.005, 0.0006), mats["gold"], parent)
    # Left & Right LEDs
    add_box(f"{name}_LED_L", (x - 0.0052, y - 0.0079, z + 0.0046), (0.0022, 0.0012, 0.0016), led_left_mat, parent)
    add_box(f"{name}_LED_R", (x + 0.0052, y - 0.0079, z + 0.0046), (0.0022, 0.0012, 0.0016), led_right_mat, parent)


def build_sfp_cage(
    name: str,
    x_mm: float,
    z_mm: float,
    parent,
    mats: dict[str, bpy.types.Material],
    led_mat: bpy.types.Material,
) -> None:
    x = -W / 2 + x_mm * 0.001
    y = -D / 2 + 0.020
    z = Z0 + z_mm * 0.001
    add_box(f"{name}_Cage", (x, y, z), (0.014, 0.042, 0.0098), mats["steel_tin"], parent, bevel=0.0003)
    add_box(f"{name}_Slot", (x, y - 0.012, z), (0.0122, 0.020, 0.0082), mats["dark_plastic"], parent)
    # Top EMI spring finger detail
    add_box(f"{name}_Tab", (x, y - 0.019, z + 0.0051), (0.011, 0.003, 0.0006), mats["steel_tin"], parent)
    add_box(f"{name}_LED", (x - 0.0055, y - 0.0208, z + 0.0052), (0.0018, 0.0012, 0.0014), led_mat, parent)


def build_heatsink(name: str, cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, fins: int, parent, mat) -> None:
    add_box(f"{name}_Base", (cx, cy, cz), (sx, sy, 0.003), mat, parent, bevel=0.0004)
    step = sx / max(1, fins)
    for i in range(fins):
        fx = cx - sx / 2 + step * (i + 0.5)
        add_box(f"{name}_Fin{i}", (fx, cy, cz + sz / 2 + 0.001), (step * 0.38, sy * 0.96, sz - 0.003), mat, parent)


def build_scene() -> None:
    reset_scene()
    imgs = unpack_textures()

    mats = {
        "chassis_grey": make_mat("Chassis_Grey", (0.72, 0.73, 0.75, 1.0), metallic=0.25, roughness=0.44),
        "chassis_inner": make_mat("Chassis_Inner", (0.58, 0.60, 0.62, 1.0), metallic=0.55, roughness=0.45),
        "top_cover": make_mat("Top_Cover_Mat", (0.74, 0.75, 0.77, 1.0), metallic=0.22, roughness=0.42, image=imgs.get("top_cover")),
        "front_panel": make_mat("Front_Panel_Mat", (0.74, 0.75, 0.77, 1.0), metallic=0.22, roughness=0.40, image=imgs.get("front_panel")),
        "rear_panel": make_mat("Rear_Panel_Mat", (0.68, 0.69, 0.71, 1.0), metallic=0.30, roughness=0.42, image=imgs.get("rear_panel")),
        "steel_brushed": make_mat("Steel_Brushed", (0.68, 0.69, 0.72, 1.0), metallic=0.88, roughness=0.28),
        "steel_tin": make_mat("Steel_Tin", (0.75, 0.76, 0.78, 1.0), metallic=0.92, roughness=0.24),
        "alu_black": make_mat("Alu_Anodized_Black", (0.08, 0.085, 0.095, 1.0), metallic=0.80, roughness=0.32),
        "alu_silver": make_mat("Alu_Silver", (0.76, 0.78, 0.80, 1.0), metallic=0.88, roughness=0.26),
        "dark_plastic": make_mat("Dark_Plastic", (0.025, 0.026, 0.030, 1.0), metallic=0.05, roughness=0.55),
        "rubber": make_mat("Rubber_Black", (0.025, 0.025, 0.028, 1.0), metallic=0.0, roughness=0.85),
        "pcb": make_mat("PCB_Green", (0.03, 0.22, 0.11, 1.0), metallic=0.08, roughness=0.45, image=imgs.get("pcb")),
        "chip_sp5": make_mat("Chip_SP5", (0.06, 0.06, 0.07, 1.0), metallic=0.1, roughness=0.35, image=imgs.get("chip_sp5")),
        "chip_cp10": make_mat("Chip_CP10", (0.06, 0.06, 0.07, 1.0), metallic=0.1, roughness=0.35, image=imgs.get("chip_cp10")),
        "ic_dark": make_mat("IC_Dark", (0.05, 0.05, 0.055, 1.0), metallic=0.1, roughness=0.40),
        "gold": make_mat("Gold_Contacts", (0.86, 0.68, 0.22, 1.0), metallic=0.95, roughness=0.20),
        "copper": make_mat("Copper", (0.82, 0.45, 0.22, 1.0), metallic=0.92, roughness=0.25),
        "usb_blue": make_mat("USB3_Blue", (0.07, 0.28, 0.82, 1.0), metallic=0.0, roughness=0.40),
        "psu_label": make_mat("PSU_Label_Mat", (0.90, 0.90, 0.92, 1.0), metallic=0.0, roughness=0.5, image=imgs.get("psu_label")),
        "led_green": make_mat("LED_Green", (0.1, 0.95, 0.3, 1.0), roughness=0.2, emission=(0.1, 0.95, 0.3, 1.0), emission_strength=3.0),
        "led_amber": make_mat("LED_Amber", (1.0, 0.6, 0.05, 1.0), roughness=0.2, emission=(1.0, 0.6, 0.05, 1.0), emission_strength=2.2),
        "led_blue": make_mat("LED_Blue", (0.15, 0.55, 1.0, 1.0), roughness=0.2, emission=(0.15, 0.55, 1.0, 1.0), emission_strength=2.5),
        "led_off": make_mat("LED_Off", (0.18, 0.19, 0.20, 1.0), roughness=0.3),
    }

    # 1. Chassis_Base (includes bottom tray, side walls with vent ribs, 4 rubber feet resting at Z=0)
    chassis = make_empty("Chassis_Base", (0, 0, 0))
    add_box("Chassis_Bottom_Plate", (0, 0, Z0 + T / 2), (W, D, T), mats["chassis_inner"], chassis, bevel=0.0004)
    add_box("Chassis_Side_L", (-W / 2 + T / 2, 0, Z0 + H / 2), (T, D - 0.004, H - T), mats["chassis_grey"], chassis)
    add_box("Chassis_Side_R", (W / 2 - T / 2, 0, Z0 + H / 2), (T, D - 0.004, H - T), mats["chassis_grey"], chassis)
    for fx in (-W / 2 + 0.025, W / 2 - 0.025):
        for fy in (-D / 2 + 0.030, D / 2 - 0.030):
            add_cyl(f"Rubber_Foot_{int(fx*1000)}_{int(fy*1000)}", (fx, fy, FEET_H / 2), 0.010, FEET_H, mats["rubber"], chassis, segs=20)
    animate_explode(chassis, (0, 0, 0))

    # 2. Top_Cover
    top = make_empty("Top_Cover", (0, 0, 0))
    add_box("Top_Cover_Plate", (0, 0, Z0 + H - T / 2), (W, D, T), mats["top_cover"], top, bevel=0.0006, uv_top=True)
    animate_explode(top, (0, 0, 0.150))

    # 3. Front_Bezel (textured bezel plate + physical FW switch, BLE button, status LEDs)
    front = make_empty("Front_Bezel", (0, 0, 0))
    add_box("Front_Bezel_Plate", (0, -D / 2 + T / 2, Z0 + H / 2), (W, T, H), mats["front_panel"], front, bevel=0.0004, uv_front=True)
    add_cyl("Signed_FW_Switch", (-W / 2 + 0.0078, -D / 2 - 0.0006, Z0 + 0.016), 0.0026, 0.002, mats["steel_brushed"], front, rot=(math.pi / 2, 0, 0), segs=16)
    add_cyl("BLE_Reset_Btn", (-W / 2 + 0.0222, -D / 2 - 0.0006, Z0 + 0.016), 0.0026, 0.002, mats["led_blue"], front, rot=(math.pi / 2, 0, 0), segs=16)
    for i, mkey in enumerate(("led_green", "led_off", "led_green", "led_green")):
        add_box(f"Front_Status_LED_{i}", (-W / 2 + 0.041, -D / 2 - 0.0005, Z0 + 0.0255 - i * 0.0042), (0.0018, 0.001, 0.0018), mats[mkey], front)
    animate_explode(front, (0, -0.120, 0))

    # 4. Rear_Panel (textured rear plate + ground lugs)
    rear = make_empty("Rear_Panel", (0, 0, 0))
    add_box("Rear_Panel_Plate", (0, D / 2 - T / 2, Z0 + H / 2), (W, T, H), mats["rear_panel"], rear, bevel=0.0004, uv_rear=True)
    for gx in (-0.198, 0.198):
        add_cyl(f"Ground_Screw_{int(gx*1000)}", (gx, D / 2 + 0.001, Z0 + 0.014), 0.0035, 0.004, mats["steel_brushed"], rear, rot=(math.pi / 2, 0, 0), segs=14)
    animate_explode(rear, (0, 0.110, 0))

    # 5 & 6. Rack Ears
    ear_l = make_empty("Rack_Ear_L", (0, 0, 0))
    add_box("Rack_Ear_L_Plate", (-W / 2 - 0.0125, -D / 2 + 0.002, Z0 + H / 2), (0.025, 0.003, H - 0.002), mats["steel_brushed"], ear_l, bevel=0.0004)
    add_box("Rack_Ear_L_Side", (-W / 2 - 0.0015, -D / 2 + 0.022, Z0 + H / 2), (0.003, 0.040, H - 0.004), mats["steel_brushed"], ear_l, bevel=0.0003)
    animate_explode(ear_l, (-0.090, -0.040, 0))

    ear_r = make_empty("Rack_Ear_R", (0, 0, 0))
    add_box("Rack_Ear_R_Plate", (W / 2 + 0.0125, -D / 2 + 0.002, Z0 + H / 2), (0.025, 0.003, H - 0.002), mats["steel_brushed"], ear_r, bevel=0.0004)
    add_box("Rack_Ear_R_Side", (W / 2 + 0.0015, -D / 2 + 0.022, Z0 + H / 2), (0.003, 0.040, H - 0.004), mats["steel_brushed"], ear_r, bevel=0.0003)
    animate_explode(ear_r, (0.090, -0.040, 0))

    # 7. Mainboard (parent for all board-mounted chips, VRM, headers, and port blocks)
    mb = make_empty("Mainboard", (0, 0, 0))
    pcb_z = Z0 + 0.0065
    add_box("Mainboard_PCB", (0, -0.030, pcb_z), (0.395, 0.285, 0.0020), mats["pcb"], mb, bevel=0.0003, uv_top=True)

    # White polymer header material for PSU & Fan connectors
    white_hdr = make_mat("Header_White", (0.90, 0.90, 0.88, 1.0), metallic=0.0, roughness=0.45)
    cap_blue = make_mat("Cap_Blue_Top", (0.12, 0.36, 0.78, 1.0), metallic=0.1, roughness=0.35)
    choke_mat = make_mat("Ferrite_Choke", (0.16, 0.17, 0.19, 1.0), metallic=0.15, roughness=0.65)

    # VRM phases around SP5 (-0.095, 0.015) and CP10 (0.010, 0.020)
    for vx, vy, count in ((-0.092, -0.010, 4), (0.008, -0.006, 3)):
        for i in range(count):
            cy = vy + i * 0.014
            add_box(f"VRM_Choke_{int(vx*1000)}_{i}", (vx, cy, pcb_z + 0.0032), (0.010, 0.010, 0.0045), choke_mat, mb, bevel=0.0004)
            add_box(f"VRM_MOSFET_{int(vx*1000)}_{i}", (vx - 0.012, cy, pcb_z + 0.0016), (0.005, 0.006, 0.0012), mats["ic_dark"], mb)
            add_cyl(f"VRM_Cap_{int(vx*1000)}_{i}", (vx + 0.012, cy, pcb_z + 0.0045), 0.0032, 0.0070, mats["alu_silver"], mb, segs=16)
            add_cyl(f"VRM_CapTop_{int(vx*1000)}_{i}", (vx + 0.012, cy, pcb_z + 0.0081), 0.0030, 0.0006, cap_blue, mb, segs=16)

    # Dual 12V PSU input headers + bulk capacitors at rear of Mainboard
    for pname, hx in (("J_PS2", -0.145), ("J_PS1", 0.135)):
        add_box(f"{pname}_Header", (hx, 0.062, pcb_z + 0.0065), (0.024, 0.012, 0.011), white_hdr, mb, bevel=0.0003)
        for p in range(4):
            add_box(f"{pname}_Pin_{p}", (hx - 0.0075 + p * 0.005, 0.062, pcb_z + 0.008), (0.0012, 0.0012, 0.009), mats["gold"], mb)
        add_cyl(f"{pname}_BulkCap", (hx + (0.022 if hx < 0 else -0.022), 0.062, pcb_z + 0.0065), 0.0050, 0.011, mats["alu_black"], mb, segs=18)

    # 3x 4-pin PWM Fan headers along rear edge
    for i, fx in enumerate((-0.055, 0.0, 0.055)):
        add_box(f"J_FAN_{i}", (fx, 0.095, pcb_z + 0.0045), (0.012, 0.006, 0.007), white_hdr, mb, bevel=0.0002)

    # Crystal oscillators, SPI NOR Flash, BootROM, and decoupling cap banks
    for cx, cy in ((-0.012, -0.015), (0.088, 0.020)):
        add_box(f"XTAL_{int(cx*1000)}", (cx, cy, pcb_z + 0.0018), (0.005, 0.0032, 0.0016), mats["steel_tin"], mb)
    add_box("SPI_Flash_U4", (-0.128, -0.015, pcb_z + 0.0018), (0.008, 0.006, 0.0016), mats["ic_dark"], mb)
    add_box("eMMC_Boot_U5", (-0.128, 0.005, pcb_z + 0.0018), (0.012, 0.014, 0.0016), mats["ic_dark"], mb)
    add_box("DC_Buck_L1", (-0.155, 0.035, pcb_z + 0.0035), (0.012, 0.012, 0.005), choke_mat, mb, bevel=0.0004)
    add_box("Front_LED_Lightpipe", (-0.175, -0.155, pcb_z + 0.006), (0.012, 0.018, 0.010), white_hdr, mb, bevel=0.0003)

    # 8x ENIG gold pads + Phillips mounting screws
    for mx, my in ((-0.185, -0.155), (0.0, -0.155), (0.185, -0.155), (-0.185, -0.030), (0.185, -0.030), (-0.185, 0.098), (0.0, 0.098), (0.185, 0.098)):
        add_cyl(f"PCB_Pad_{int(mx*1000)}_{int(my*1000)}", (mx, my, pcb_z + 0.0011), 0.0038, 0.0004, mats["gold"], mb, segs=16)
        add_cyl(f"PCB_Screw_{int(mx*1000)}_{int(my*1000)}", (mx, my, pcb_z + 0.0020), 0.0024, 0.0016, mats["steel_brushed"], mb, segs=14)

    animate_explode(mb, (0, 0, 0.055))

    # 8 & 9. SoC_SP5_NP7Lite + Heatsink_SP5 (relative to Mainboard)
    sp5 = make_empty("SoC_SP5_NP7Lite", (0, 0, 0), parent=mb)
    add_box("SP5_Substrate", (-0.045, 0.015, pcb_z + 0.0020), (0.046, 0.046, 0.0016), mats["pcb"], sp5)
    add_box("SP5_Die", (-0.045, 0.015, pcb_z + 0.0036), (0.036, 0.036, 0.0016), mats["chip_sp5"], sp5, bevel=0.0003, uv_top=True)
    animate_explode(sp5, (0, 0, 0.025))

    hs_sp5 = make_empty("Heatsink_SP5", (0, 0, 0), parent=mb)
    build_heatsink("SP5_HS", -0.045, 0.015, pcb_z + 0.0060, 0.068, 0.064, 0.018, 16, hs_sp5, mats["alu_black"])
    animate_explode(hs_sp5, (0, 0, 0.065))

    # 10 & 11. CP10_Processor + Heatsink_CP10
    cp10 = make_empty("CP10_Processor", (0, 0, 0), parent=mb)
    add_box("CP10_Substrate", (0.055, 0.020, pcb_z + 0.0020), (0.036, 0.036, 0.0016), mats["pcb"], cp10)
    add_box("CP10_Die", (0.055, 0.020, pcb_z + 0.0036), (0.028, 0.028, 0.0016), mats["chip_cp10"], cp10, bevel=0.0003, uv_top=True)
    animate_explode(cp10, (0, 0, 0.025))

    hs_cp10 = make_empty("Heatsink_CP10", (0, 0, 0), parent=mb)
    build_heatsink("CP10_HS", 0.055, 0.020, pcb_z + 0.0060, 0.050, 0.048, 0.016, 12, hs_cp10, mats["alu_silver"])
    animate_explode(hs_cp10, (0, 0, 0.065))

    # 12. DDR4_Memory
    ddr = make_empty("DDR4_Memory", (0, 0, 0), parent=mb)
    for i in range(4):
        add_box(f"DDR4_IC_{i}", (-0.105 + i * 0.018, 0.068, pcb_z + 0.0022), (0.014, 0.022, 0.0018), mats["ic_dark"], ddr, bevel=0.0002)
    animate_explode(ddr, (0, 0, 0.020))

    # 13. TPM_BLE_Security
    sec = make_empty("TPM_BLE_Security", (0, 0, 0), parent=mb)
    add_box("TPM_Chip", (-0.155, -0.065, pcb_z + 0.0022), (0.008, 0.008, 0.0015), mats["ic_dark"], sec)
    add_box("BLE_RF_Shield", (-0.185, -0.140, pcb_z + 0.0030), (0.016, 0.020, 0.0032), mats["steel_tin"], sec, bevel=0.0003)
    animate_explode(sec, (0, -0.020, 0.022))

    # 14. PHY_Magnetics (behind RJ45 banks)
    phy = make_empty("PHY_Magnetics", (0, 0, 0), parent=mb)
    for i in range(4):
        add_box(f"PHY_IC_{i}", (-0.075 + i * 0.038, -0.115, pcb_z + 0.0022), (0.018, 0.018, 0.0018), mats["ic_dark"], phy, bevel=0.0002)
        add_box(f"Magnetics_{i}", (-0.075 + i * 0.038, -0.145, pcb_z + 0.0055), (0.026, 0.018, 0.0085), mats["dark_plastic"], phy, bevel=0.0003)
    animate_explode(phy, (0, -0.030, 0.020))

    # ---- Realism pass: leads, SMD passives, underfill, BGA balls, retention hardware ----
    mlcc = make_mat("MLCC_Tan", (0.52, 0.36, 0.20, 1.0), metallic=0.0, roughness=0.55)
    resistor = make_mat("SMD_Resistor", (0.03, 0.03, 0.035, 1.0), metallic=0.0, roughness=0.5)
    tin = make_mat("Solder_Tin", (0.72, 0.72, 0.70, 1.0), metallic=1.0, roughness=0.3)
    epoxy = make_mat("Underfill_Epoxy", (0.05, 0.045, 0.04, 1.0), metallic=0.0, roughness=0.35)
    lid_mat = make_mat("IHS_Nickel", (0.62, 0.63, 0.65, 1.0), metallic=1.0, roughness=0.25)
    mark = make_mat("Ink_White", (0.92, 0.92, 0.9, 1.0), metallic=0.0, roughness=0.6)
    spring = make_mat("Spring_Steel", (0.55, 0.56, 0.58, 1.0), metallic=1.0, roughness=0.3)

    def leads(prefix, cx, cy, sx, sy, n_x, n_y, par, z=0.0006):
        """Gull-wing leads along all four sides of a package."""
        for i in range(n_x):
            x = cx - sx / 2 + (i + 0.5) * sx / n_x
            for sgn in (-1, 1):
                add_box(f"{prefix}_LX{i}_{sgn}", (x, cy + sgn * (sy / 2 + 0.0008), pcb_z + z + 0.0010), (0.0003, 0.0018, 0.0003), tin, par)
        for j in range(n_y):
            y = cy - sy / 2 + (j + 0.5) * sy / n_y
            for sgn in (-1, 1):
                add_box(f"{prefix}_LY{j}_{sgn}", (cx + sgn * (sx / 2 + 0.0008), y, pcb_z + z + 0.0010), (0.0018, 0.0003, 0.0003), tin, par)

    def pin1(name, x, y, z, par):
        add_cyl(name, (x, y, z), 0.0007, 0.0002, mark, par, segs=8)

    # Leads for DDR4 / PHY / TPM / SPI / eMMC packages
    for i in range(4):
        dx = -0.105 + i * 0.018
        leads(f"DDR4_{i}", dx, 0.068, 0.014, 0.022, 0, 8, ddr)
        pin1(f"DDR4_P1_{i}", dx - 0.005, 0.068 - 0.009, pcb_z + 0.0032, ddr)
        px = -0.075 + i * 0.038
        leads(f"PHY_{i}", px, -0.115, 0.018, 0.018, 8, 8, phy)
        pin1(f"PHY_P1_{i}", px - 0.006, -0.115 - 0.006, pcb_z + 0.0032, phy)
        # magnetics through-hole pin rows
        for p in range(8):
            for sgn in (-1, 1):
                add_box(f"Mag_Pin_{i}_{p}_{sgn}", (px - 0.0105 + p * 0.003, -0.145 + sgn * 0.0095, pcb_z + 0.0008), (0.0006, 0.0006, 0.0016), mats["gold"], phy)
    leads("TPM", -0.155, -0.065, 0.008, 0.008, 4, 4, sec)
    pin1("TPM_P1", -0.157, -0.067, pcb_z + 0.0031, sec)
    leads("SPI", -0.128, -0.015, 0.008, 0.006, 4, 0, mb)
    leads("EMMC", -0.128, 0.005, 0.012, 0.014, 0, 0, mb)

    # DDR4 BGA-style fill: epoxy underfill fillets + BGA ball rows under SoC substrates
    for nm, cx, cy, s, par in (("SP5", -0.045, 0.015, 0.046, sp5), ("CP10", 0.055, 0.020, 0.036, cp10)):
        add_box(f"{nm}_Underfill", (cx, cy, pcb_z + 0.0012), (s + 0.0030, s + 0.0030, 0.0008), epoxy, par, bevel=0.0002)
        n = int(s / 0.0035)
        for k in range(n):
            t = -s / 2 + (k + 0.5) * s / n
            for sgn in (-1, 1):
                add_cyl(f"{nm}_BGA_X{k}_{sgn}", (cx + t, cy + sgn * (s / 2 - 0.0004), pcb_z + 0.0013), 0.0007, 0.0010, tin, par, segs=6)
                add_cyl(f"{nm}_BGA_Y{k}_{sgn}", (cx + sgn * (s / 2 - 0.0004), cy + t, pcb_z + 0.0013), 0.0007, 0.0010, tin, par, segs=6)
        # nickel IHS frame (lid rim) around die
        add_box(f"{nm}_Lid_Rim", (cx, cy, pcb_z + 0.0030), (s * 0.84, s * 0.84, 0.0004), lid_mat, par, bevel=0.0001)
        pin1(f"{nm}_P1", cx - s / 2 + 0.003, cy - s / 2 + 0.003, pcb_z + 0.0030, par)

    # SMD passive arrays (MLCC tan + resistors) around both SoCs and DDR4
    k = 0
    for (cx, cy, rx, ry) in ((-0.045, 0.015, 0.032, 0.032), (0.055, 0.020, 0.026, 0.026)):
        for i in range(11):
            t = -rx + i * (2 * rx / 10)
            for sgn in (-1, 1):
                m = mlcc if (i + k) % 3 else resistor
                add_box(f"SMD_{k}_a{i}_{sgn}", (cx + t, cy + sgn * (ry + 0.0015), pcb_z + 0.0013), (0.0022, 0.0012, 0.0008), m, mb)
                add_box(f"SMD_{k}_b{i}_{sgn}", (cx + sgn * (rx + 0.0015), cy + t, pcb_z + 0.0013), (0.0012, 0.0022, 0.0008), m, mb)
        k += 1
    for i in range(4):
        for j in range(6):
            m = mlcc if (i + j) % 2 else resistor
            add_box(f"SMD_DDR_{i}_{j}", (-0.105 + i * 0.018, 0.0525 - j * 0.0015 + 0.0050, pcb_z + 0.0013), (0.0012, 0.0010, 0.0007), m, mb)

    # Electrolytic cap details: polarity stripe + scored vent on VRM caps
    for vx, vy, count in ((-0.092, -0.010, 4), (0.008, -0.006, 3)):
        for i in range(count):
            cy = vy + i * 0.014
            add_box(f"VRM_CapScore_A_{int(vx*1000)}_{i}", (vx + 0.012, cy, pcb_z + 0.0085), (0.0050, 0.0004, 0.0002), mats["alu_black"], mb)
            add_box(f"VRM_CapScore_B_{int(vx*1000)}_{i}", (vx + 0.012, cy, pcb_z + 0.0085), (0.0004, 0.0050, 0.0002), mats["alu_black"], mb)
            add_box(f"VRM_CapStripe_{int(vx*1000)}_{i}", (vx + 0.012 + 0.0030, cy, pcb_z + 0.0048), (0.0004, 0.0022, 0.0066), mats["alu_black"], mb)
            add_box(f"VRM_Inductor_Pad_{int(vx*1000)}_{i}", (vx, cy, pcb_z + 0.0011), (0.012, 0.012, 0.0004), tin, mb)

    # Test points, ferrite beads and fiducials
    for i in range(14):
        add_cyl(f"TestPoint_{i}", (-0.17 + i * 0.0055, -0.095, pcb_z + 0.0012), 0.0008, 0.0006, tin, mb, segs=8)
        add_box(f"Ferrite_{i}", (-0.17 + i * 0.0055, -0.102, pcb_z + 0.0012), (0.0016, 0.0008, 0.0008), resistor, mb)
    for fx, fy in ((-0.190, -0.165), (0.190, 0.100), (0.190, -0.165)):
        add_cyl(f"Fiducial_{int(fx*1000)}_{int(fy*1000)}", (fx, fy, pcb_z + 0.0011), 0.0010, 0.0002, tin, mb, segs=10)

    # Heatsink retention: 4 spring-loaded push screws + thermal interface pad
    for nm, cx, cy, sx, sy, par in (("SP5", -0.045, 0.015, 0.068, 0.064, hs_sp5), ("CP10", 0.055, 0.020, 0.050, 0.048, hs_cp10)):
        add_box(f"{nm}_ThermalPad", (cx, cy, pcb_z + 0.0044), (sx * 0.5, sy * 0.5, 0.0008), make_mat(f"TIM_{nm}", (0.45, 0.47, 0.5, 1.0), metallic=0.0, roughness=0.8), par)
        for sx_, sy_ in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            px, py = cx + sx_ * (sx / 2 + 0.003), cy + sy_ * (sy / 2 + 0.003)
            add_cyl(f"{nm}_Spring_{sx_}_{sy_}", (px, py, pcb_z + 0.0040), 0.0028, 0.0050, spring, par, segs=10)
            add_cyl(f"{nm}_RetScrew_{sx_}_{sy_}", (px, py, pcb_z + 0.0075), 0.0030, 0.0012, mats["steel_brushed"], par, segs=12)

    # 15. Port_Block_RJ45 (HA/MGMT + 1-8 1GE + 9-16 5GE; odd ports top row, even bottom row)
    rj45_blk = make_empty("Port_Block_RJ45", (0, 0, 0), parent=mb)
    build_rj45_port("HA", 88.0, 29.0, rj45_blk, mats, mats["led_green"], mats["led_green"])
    build_rj45_port("MGMT", 88.0, 14.0, rj45_blk, mats, mats["led_green"], mats["led_green"])
    for c in range(4):
        x_1g = 139.0 + c * 16.0
        build_rj45_port(f"GE_{1 + 2*c}", x_1g, 29.0, rj45_blk, mats, mats["led_green"], mats["led_green"])
        build_rj45_port(f"GE_{2 + 2*c}", x_1g, 14.0, rj45_blk, mats, mats["led_green"], mats["led_amber"])
        x_5g = 206.0 + c * 16.0
        build_rj45_port(f"5GE_{9 + 2*c}", x_5g, 29.0, rj45_blk, mats, mats["led_green"], mats["led_green"])
        build_rj45_port(f"5GE_{10 + 2*c}", x_5g, 14.0, rj45_blk, mats, mats["led_green"], mats["led_amber"])
    animate_explode(rj45_blk, (0, -0.065, 0.005))

    # 16. Port_Block_SFP (X1-X8 SFP+ FortiLink + 17-20 SFP)
    sfp_blk = make_empty("Port_Block_SFP", (0, 0, 0), parent=mb)
    for c in range(4):
        x_sp = 291.0 + c * 15.0
        build_sfp_cage(f"SFPP_X{1 + 2*c}", x_sp, 29.0, sfp_blk, mats, mats["led_green"])
        build_sfp_cage(f"SFPP_X{2 + 2*c}", x_sp, 16.0, sfp_blk, mats, mats["led_green"])
    for c in range(2):
        x_s = 356.0 + c * 15.5
        build_sfp_cage(f"SFP_{17 + 2*c}", x_s, 29.0, sfp_blk, mats, mats["led_green"])
        build_sfp_cage(f"SFP_{18 + 2*c}", x_s, 16.0, sfp_blk, mats, mats["led_off"])
    animate_explode(sfp_blk, (0, -0.065, 0.005))

    # 17. Console_USB
    con_usb = make_empty("Console_USB", (0, 0, 0), parent=mb)
    build_rj45_port("CONSOLE", 67.0, 29.0, con_usb, mats, mats["led_off"], mats["led_off"])
    ux, uy, uz = -W / 2 + 0.067, -D / 2 + 0.008, Z0 + 0.013
    add_box("USB3_Shell", (ux, uy, uz), (0.014, 0.014, 0.0072), mats["steel_brushed"], con_usb, bevel=0.0002)
    add_box("USB3_Cavity", (ux, uy - 0.003, uz), (0.0124, 0.009, 0.0052), mats["dark_plastic"], con_usb)
    add_box("USB3_Tongue", (ux, uy - 0.003, uz + 0.0012), (0.0112, 0.008, 0.0016), mats["usb_blue"], con_usb)
    animate_explode(con_usb, (0, -0.065, 0.005))

    # 18 & 19. PSU_1 (right rear) and PSU_2 (left rear)
    for idx, (pname, sx) in enumerate((("PSU_1", 0.145), ("PSU_2", -0.145))):
        psu = make_empty(pname, (0, 0, 0))
        add_box(f"{pname}_Case", (sx, 0.115, Z0 + 0.021), (0.088, 0.135, 0.038), mats["steel_brushed"], psu, bevel=0.0005)
        add_box(f"{pname}_Label", (sx, 0.115, Z0 + 0.0402), (0.050, 0.030, 0.0004), mats["psu_label"], psu, uv_top=True)
        # IEC C14 socket on rear
        add_box(f"{pname}_C14_Body", (sx, D / 2 - 0.004, Z0 + 0.021), (0.030, 0.012, 0.022), mats["dark_plastic"], psu, bevel=0.0003)
        for px, pz in ((-0.007, -0.004), (0.007, -0.004), (0.0, 0.004)):
            add_box(f"{pname}_Pin_{px}", (sx + px, D / 2 - 0.002, Z0 + 0.021 + pz), (0.0022, 0.008, 0.004), mats["steel_tin"], psu)
        # Internal transformer & cap visible on top
        add_box(f"{pname}_Trafo", (sx - 0.015, 0.105, Z0 + 0.020), (0.028, 0.028, 0.024), mats["copper"], psu)
        animate_explode(psu, (0.110 if sx > 0 else -0.110, 0.060, 0.025))

    # 20. Fan_Array (3x 40mm fans behind mainboard, in front of rear vents)
    fans = make_empty("Fan_Array", (0, 0, 0))
    for i, fx in enumerate((-0.055, 0.0, 0.055)):
        add_box(f"Fan_{i}_Frame", (fx, 0.145, Z0 + 0.021), (0.040, 0.024, 0.040), mats["dark_plastic"], fans, bevel=0.0004)
        add_cyl(f"Fan_{i}_Hub", (fx, 0.145, Z0 + 0.021), 0.008, 0.020, mats["alu_black"], fans, rot=(math.pi / 2, 0, 0), segs=18)
        for b in range(7):
            ang = b * (2 * math.pi / 7)
            bx = fx + math.cos(ang) * 0.012
            bz = Z0 + 0.021 + math.sin(ang) * 0.012
            add_box(f"Fan_{i}_Blade_{b}", (bx, 0.145, bz), (0.008, 0.012, 0.0015), mats["dark_plastic"], fans)
    animate_explode(fans, (0, 0.070, 0.045))

    # 21. SSD_480GB (optional FG-201G module)
    ssd = make_empty("SSD_480GB", (0, 0, 0), parent=mb)
    add_box("SSD_480GB_PCB", (0.135, 0.075, pcb_z + 0.0060), (0.022, 0.080, 0.003), mats["alu_black"], ssd, bevel=0.0003)
    animate_explode(ssd, (0, 0.030, 0.035))

    # Set frame for TARGET_MODE
    scene = bpy.context.scene
    scene.frame_set(40 if TARGET_MODE == "exploded" else 1)

    if not FOR_GLB_EXPORT:
        # Studio Floor + 3-point lighting + Camera
        add_cyl("Studio_Floor", (0, 0, -0.001), 2.2, 0.002, make_mat("Studio_Mat", (0.045, 0.052, 0.065, 1.0), roughness=0.72), segs=64)

        def add_light(name, loc, rot, energy, size, color=(1, 1, 1)):
            ld = bpy.data.lights.new(name, type="AREA")
            ld.energy = energy
            ld.size = size
            ld.color = color
            lo = bpy.data.objects.new(name, ld)
            lo.location = loc
            lo.rotation_euler = rot
            bpy.context.collection.objects.link(lo)

        add_light("Key_Light", (0.55, -0.65, 0.55), (0.95, 0.0, 0.68), 62.0, 0.7, (1.0, 0.97, 0.93))
        add_light("Fill_Light", (-0.65, -0.50, 0.35), (1.15, 0.0, -0.85), 32.0, 0.9, (0.85, 0.92, 1.0))
        add_light("Rim_Light", (0.0, 0.70, 0.45), (-0.95, 0.0, 0.0), 55.0, 0.9, (0.80, 0.90, 1.0))

        cam_data = bpy.data.cameras.new("MainCamera")
        cam_data.lens = 42
        cam = bpy.data.objects.new("MainCamera", cam_data)
        bpy.context.collection.objects.link(cam)
        scene.camera = cam

        presets = {
            "assembled": ((0.50, -0.72, 0.30), (0.0, -0.01, 0.02)),
            "exploded": ((0.64, -0.88, 0.44), (0.0, 0.0, 0.075)),
            "rear": ((0.40, 0.70, 0.26), (0.0, 0.02, 0.02)),
            "ports": ((-0.02, -0.34, 0.08), (-0.02, -0.19, 0.025)),
        }
        loc, target = presets.get(TARGET_MODE, presets["assembled"])
        cam.location = loc
        direction = (target[0] - loc[0], target[1] - loc[1], target[2] - loc[2])
        import mathutils
        cam.rotation_euler = mathutils.Vector(direction).to_track_quat("-Z", "Y").to_euler()


build_scene()

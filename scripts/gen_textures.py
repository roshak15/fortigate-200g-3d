#!/usr/bin/env python3
"""Local Pillow UV textures for the FortiGate 200G model (no GPU needed).

Front panel: 2048 px for 432 mm (4.74 px/mm). Layout comes from docs/spec.json.
Output: /tmp/blender-renders/fortigate-200g-3d/textures/*.png
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "docs" / "spec.json").read_text())
OUT = Path("/tmp/blender-renders/fortigate-200g-3d/textures")
OUT.mkdir(parents=True, exist_ok=True)

W_MM, H_MM = SPEC["chassis"]["width"], SPEC["chassis"]["height"]
PX = 2048 / W_MM
W, H = 2048, round(H_MM * PX)
BODY = (217, 218, 220)
INK = (38, 40, 44)
RED = (218, 41, 28)
GREEN = (44, 190, 80)


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for base in ("/usr/share/fonts/truetype/dejavu/", ""):
        try:
            return ImageFont.truetype(base + name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def mm(x: float) -> int:
    return round(x * PX)


def fortinet_mark(d: ImageDraw.ImageDraw, x: int, y: int, s: int) -> None:
    """Fortinet-style 3x3 brick mark: red bricks with the middle row hollow."""
    g = max(1, s // 14)
    cw, ch = (s - 2 * g) // 3, (s * 2 // 3 - 2 * g) // 3 + 1
    for r in range(3):
        for c in range(3):
            if r == 1 and c == 1:
                continue
            x0, y0 = x + c * (cw + g), y + r * (ch + g)
            d.rectangle([x0, y0, x0 + cw, y0 + ch], fill=RED)


def front_panel() -> Image.Image:
    im = Image.new("RGB", (W, H), BODY)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W - 1, H - 1], outline=(150, 152, 156), width=2)
    # brand block
    for i in range(3):
        d.rectangle([mm(4) + i * mm(2.2), mm(4), mm(4) + i * mm(2.2) + mm(1.1), mm(10)], fill=GREEN)
    fortinet_mark(d, mm(15), mm(4.5), mm(5))
    d.text((mm(22), mm(3.6)), "FORTINET", font=font(mm(5.4)), fill=INK)
    d.text((mm(15), mm(11)), "FortiGate 200G", font=font(mm(3.4), False), fill=INK)
    # leds + labels
    for i, lab in enumerate(["STATUS", "ALARM", "HA", "POWER"]):
        y = mm(18 + i * 4.2)
        d.ellipse([mm(40), y, mm(41.8), y + mm(1.8)], fill=(120, 124, 128), outline=INK)
        d.text((mm(43), y - mm(0.4)), lab, font=font(mm(2.0)), fill=INK)
    for x, lab in ((5, "SIGNED FW"), (19.5, "BLE/RESET")):
        d.ellipse([mm(x), mm(25.5), mm(x + 5.5), mm(31)], fill=(150, 152, 156), outline=INK, width=2)
        d.text((mm(x - 1.5), mm(32.8)), lab, font=font(mm(1.65)), fill=INK)
    d.text((mm(59), mm(4.2)), "CONSOLE", font=font(mm(1.9)), fill=INK)
    d.text((mm(60), mm(37)), "USB", font=font(mm(1.9)), fill=INK)
    d.text((mm(82), mm(4.2)), "HA", font=font(mm(2.0)), fill=INK)
    d.text((mm(80), mm(37)), "MGMT", font=font(mm(1.9)), fill=INK)
    # slot vents (horizontal elongated slots per Fortinet datasheet/QSG)
    def vents(x0: float, cols: int) -> None:
        for c in range(cols):
            for r in range(11):
                x_left = mm(x0 + c * 5.6)
                y_top = mm(7.5 + r * 2.8)
                d.rounded_rectangle([x_left, y_top, x_left + mm(3.6), y_top + mm(1.3)], radius=2, fill=(36, 38, 42))
    vents(104, 3)
    vents(266, 2)
    # port numbering
    def numbers(x0: float, first: int, cols: int, step: float, prefix: str = "") -> None:
        for c in range(cols):
            x = x0 + c * step
            d.text((mm(x + 5), mm(2.6)), f"{prefix}{first + 2 * c}", font=font(mm(1.9)), fill=INK)
            d.text((mm(x + 5), mm(39.6)), f"{prefix}{first + 2 * c + 1}", font=font(mm(1.9)), fill=INK)
    numbers(131, 1, 4, 16, "")
    numbers(198, 9, 4, 16, "")
    d.text((mm(222), mm(0.2)), "5G", font=font(mm(1.9)), fill=INK)
    for c in range(4):
        x = 284 + c * 15
        d.text((mm(x + 4), mm(2.6)), f"X{1 + 2 * c}", font=font(mm(1.9)), fill=INK)
        d.text((mm(x + 4), mm(39.6)), f"X{2 + 2 * c}", font=font(mm(1.9)), fill=INK)
    for c in range(2):
        x = 349 + c * 15.5
        d.text((mm(x + 4), mm(2.6)), f"{17 + 2 * c}", font=font(mm(1.9)), fill=INK)
        d.text((mm(x + 4), mm(39.6)), f"{18 + 2 * c}", font=font(mm(1.9)), fill=INK)
    return im


def top_cover() -> Image.Image:
    s = 2048
    im = Image.new("RGB", (s, s * 380 // 432), BODY)
    d = ImageDraw.Draw(im)
    cx, cy = im.width // 2, im.height // 2
    # big wordmark as seen on the datasheet hero image
    f = font(210)
    txt = "FORTINET"
    tw = d.textlength(txt, font=f)
    d.text((cx - tw / 2 + 80, cy - 120), txt, font=f, fill=INK)
    fortinet_mark(d, int(cx - tw / 2 - 150), cy - 100, 200)
    # vent slots near the edges
    for r in range(14):
        for side in (140, im.width - 300):
            d.rounded_rectangle([side, 120 + r * 60, side + 160, 150 + r * 60], radius=12, fill=(44, 46, 50))
    return im


def rear_panel() -> Image.Image:
    im = Image.new("RGB", (W, H), (205, 206, 209))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W - 1, H - 1], outline=(140, 142, 146), width=2)
    for x0 in (62, 196):  # honeycomb vent fields (hex-ish round holes)
        for r in range(9):
            for c in range(34):
                ox = (r % 2) * mm(1.4)
                d.ellipse([mm(x0 + c * 2.8) + ox - mm(0.9) + mm(42 if x0 == 62 else 0), mm(5 + r * 3.4), mm(x0 + c * 2.8) + ox + mm(0.9) + mm(42 if x0 == 62 else 0), mm(5 + r * 3.4) + mm(1.8)], fill=(30, 32, 36))
    return im


def psu_labels() -> Image.Image:
    im = Image.new("RGB", (512, 256), (235, 236, 238))
    d = ImageDraw.Draw(im)
    d.text((16, 12), "AC LINE", font=font(30), fill=INK)
    d.text((16, 56), "100-240V AC", font=font(26, False), fill=INK)
    d.text((16, 92), "50-60Hz 2.5-1.1A", font=font(26, False), fill=INK)
    d.text((16, 150), "FG-200G-PS", font=font(24, False), fill=INK)
    return im


def pcb() -> Image.Image:
    import random
    random.seed(200)
    im = Image.new("RGB", (2048, 1820), (12, 70, 44))
    d = ImageDraw.Draw(im)
    for _ in range(900):  # traces
        x, y = random.randrange(2048), random.randrange(1820)
        for _ in range(random.randint(2, 5)):
            nx, ny = x + random.choice((-1, 0, 1)) * random.randint(30, 200), y + random.choice((-1, 0, 1)) * random.randint(30, 200)
            d.line([x, y, nx, ny], fill=(22, 105, 66), width=random.choice((3, 4, 6)))
            x, y = nx, ny
    for _ in range(300):  # vias
        x, y = random.randrange(2048), random.randrange(1820)
        d.ellipse([x, y, x + 9, y + 9], fill=(205, 170, 70))
    d.text((60, 1740), "FG-200G MAIN BOARD  REV A", font=font(54), fill=(235, 235, 220))
    return im


def chip(name: str, line2: str, size: int = 512) -> Image.Image:
    im = Image.new("RGB", (size, size), (22, 22, 24))
    d = ImageDraw.Draw(im)
    d.rectangle([6, 6, size - 7, size - 7], outline=(70, 70, 74), width=3)
    d.ellipse([22, 22, 50, 50], fill=(48, 48, 52))
    fortinet_mark(d, 70, 60, 70)
    d.text((70, 170), name, font=font(size // 7), fill=(200, 200, 204))
    d.text((70, 250), line2, font=font(size // 14, False), fill=(150, 150, 156))
    d.text((70, 330), "FORTINET  2024", font=font(size // 16, False), fill=(120, 120, 126))
    return im


def main() -> None:
    items = {
        "front_panel": front_panel(), "top_cover": top_cover(), "rear_panel": rear_panel(),
        "psu_label": psu_labels(), "pcb": pcb(),
        "chip_sp5": chip("SP5", "NP7Lite  SOC5"), "chip_cp10": chip("CP10", "Content Proc."),
    }
    for k, im in items.items():
        im.save(OUT / f"{k}.png", optimize=True)
        print(k, im.size, (OUT / f"{k}.png").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()

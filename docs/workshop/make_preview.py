"""Draw the 512x512 Workshop preview from the submarine's own embedded image.

Usage: python docs/workshop/make_preview.py <output.png>
Needs Pillow, and BAROTRAUMA_DIR for the game's Bebas Neue font.
"""

import base64
import gzip
import io
import math
import os
import random
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
NAME = "The Plague Rat - H&H Updated"
SIZE = 1024  # drawn at twice the final size
SUB_WIDTH = 900
SUB_POS = (104, 330)
Colour = tuple[int, int, int]


def submarine() -> Image.Image:
    """Return the sub's embedded preview, cut out of its flat background."""
    xml = gzip.open(ROOT / NAME / f"{NAME}.sub").read().decode("utf-8-sig")
    match = re.search(r'previewimage="([^"]*)"', xml)
    if match is None:
        raise SystemExit("the submarine has no embedded preview image")
    image = Image.open(io.BytesIO(base64.b64decode(match.group(1)))).convert("RGB")
    flooded = image.copy()
    for corner in ((0, 0), (639, 0), (0, 360), (639, 360)):
        ImageDraw.floodfill(flooded, corner, (255, 0, 255), thresh=14)
    difference = ImageChops.difference(flooded, Image.new("RGB", image.size, (255, 0, 255))).split()
    mask = ImageChops.lighter(ImageChops.lighter(difference[0], difference[1]), difference[2])
    mask = mask.point(lambda v: 255 if v else 0)
    mask.paste(0, (0, 362, 640, 368))
    box = mask.getbbox()
    image = ImageEnhance.Contrast(ImageEnhance.Brightness(image).enhance(1.55)).enhance(1.08)
    image.putalpha(mask)
    image = image.crop(box)
    return image.resize((SUB_WIDTH, image.height * SUB_WIDTH // image.width), Image.Resampling.LANCZOS)


def background() -> Image.Image:
    """Return murky green water with a glow behind the sub."""
    rng = random.Random(7)
    base = Image.new("RGB", (SIZE, SIZE), (7, 16, 12))
    glow = Image.new("RGB", base.size)
    draw = ImageDraw.Draw(glow)
    draw.ellipse((60, 190, 964, 790), fill=(74, 112, 26))
    draw.ellipse((260, 320, 764, 680), fill=(128, 168, 40))
    base = ImageChops.add(base, glow.filter(ImageFilter.GaussianBlur(120)))
    fog = Image.frombytes("L", (9, 9), rng.randbytes(81)).resize(base.size, Image.Resampling.BICUBIC)
    base = ImageChops.multiply(base, Image.merge("RGB", [fog.point(lambda v: min(255, 150 + v * 2 // 5))] * 3))
    spores = Image.new("RGB", base.size)
    draw = ImageDraw.Draw(spores)
    for _ in range(90):
        x, y, r = rng.randrange(SIZE), rng.randrange(SIZE), rng.choice((2, 2, 3, 4, 6))
        level = rng.uniform(0.25, 0.8)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=tuple(int(c * level) for c in (170, 215, 80)))
    return ImageChops.add(base, spores.filter(ImageFilter.GaussianBlur(1.6)))


def tail(canvas: Image.Image) -> None:
    """Draw a ringed rat's tail from the stern, sweeping under the sub."""
    segments = (
        ((150, 590), (20, 590), (10, 800), (190, 792)),
        ((190, 792), (400, 782), (560, 690), (760, 742)),
        ((760, 742), (880, 774), (975, 770), (990, 690)),
    )
    points = []
    for p0, p1, p2, p3 in segments:
        for i in range(400):
            t = i / 400
            u = 1 - t
            weights = (u**3, 3 * u * u * t, 3 * u * t * t, t**3)
            points.append(tuple(sum(w * p[k] for w, p in zip(weights, (p0, p1, p2, p3), strict=True)) for k in (0, 1)))
    layer = Image.new("RGBA", canvas.size)
    draw = ImageDraw.Draw(layer)
    count = len(points)

    def radius(i: int) -> float:
        return 19 * (1 - i / count) ** 0.75 + 2.5

    for grow, shift, colour in ((5, 0, (14, 10, 10)), (0, 0, (128, 82, 78)), (-0.45, -0.3, (190, 132, 122))):
        for i, (x, y) in enumerate(points):
            r = radius(i)
            size = r + grow if grow >= 0 else r * (1 + grow)
            cy = y + shift * r
            draw.ellipse((x - size, cy - size, x + size, cy + size), fill=colour)
    for i in range(12, count - 60, 15):
        (x, y), (x2, y2) = points[i], points[i + 1]
        angle = math.atan2(y2 - y, x2 - x) + math.pi / 2
        dx, dy = math.cos(angle) * radius(i), math.sin(angle) * radius(i)
        draw.line((x - dx, y - dy, x + dx, y + dy), fill=(96, 58, 56), width=3)
    canvas.paste(layer, (0, 0), layer)


def text(canvas: Image.Image, label: str, size: int, y: int, colour: Colour, width: int = 0) -> None:
    """Draw centred text with a dark edge; `width` shrinks or grows it to fit."""
    font_path = Path(os.environ["BAROTRAUMA_DIR"]) / "Content/Fonts/BebasNeue-Regular.otf"
    font = ImageFont.truetype(str(font_path), size)
    if width:
        font = ImageFont.truetype(str(font_path), int(size * width / font.getlength(label)))
    ImageDraw.Draw(canvas).text(
        (SIZE // 2, y), label, font=font, fill=colour, anchor="mt", stroke_width=9, stroke_fill=(8, 14, 9)
    )


def main() -> None:
    """Compose the preview and save it."""
    canvas = background()
    sub = submarine()
    halo = Image.new("L", canvas.size)
    halo.paste(sub.getchannel("A"), SUB_POS)
    halo = halo.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.75))
    canvas.paste((176, 224, 70), (0, 0), halo)
    tail(canvas)
    canvas.paste(sub, SUB_POS, sub)
    text(canvas, "The Plague Rat", 200, 56, (214, 236, 120), width=930)
    text(canvas, "H&H Updated", 124, 838, (240, 232, 214))
    canvas.resize((512, 512), Image.Resampling.LANCZOS).save(sys.argv[1], optimize=True)


if __name__ == "__main__":
    main()

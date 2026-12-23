#!/usr/bin/env python3
"""Generate avatar.png: original simple artwork (candles over a cash ballast).

512x512 PNG, well under 512 KiB. Requires Pillow; the generated PNG is
committed, so this script is only for reproducibility.
"""
import os

from PIL import Image, ImageDraw

SIZE = 512
BG = (13, 27, 48)        # deep navy
GREEN = (46, 204, 143)   # up candle
RED = (235, 87, 87)      # down candle
BALLAST = (240, 185, 11) # cash-ballast gold
GRID = (38, 58, 92)


def main():
    img = Image.new("RGB", (SIZE, SIZE), BG)
    d = ImageDraw.Draw(img)
    # faint grid
    for i in range(1, 5):
        pos = i * SIZE // 5
        d.line([(pos, 40), (pos, 400)], fill=GRID, width=2)
        d.line([(40, pos), (472, pos)], fill=GRID, width=2)
    # candlesticks drifting up, modest slope (steady, not moonshot)
    candles = [  # (x, open_y, close_y, high_y, low_y)
        (80, 320, 285, 265, 340),
        (150, 290, 310, 270, 330),
        (220, 305, 255, 235, 320),
        (290, 260, 225, 205, 280),
        (360, 230, 250, 210, 270),
        (425, 245, 190, 170, 260),
    ]
    for x, open_y, close_y, high_y, low_y in candles:
        color = GREEN if close_y < open_y else RED
        d.line([(x, high_y), (x, low_y)], fill=color, width=6)
        top, bottom = min(open_y, close_y), max(open_y, close_y)
        d.rounded_rectangle([x - 22, top, x + 22, bottom], radius=6, fill=color)
    # cash ballast: gold bar the candles rest on
    d.rounded_rectangle([56, 408, 456, 452], radius=22, fill=BALLAST)
    d.ellipse([226, 416, 286, 444], fill=BG)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "avatar.png")
    img.save(out, optimize=True)
    print(out, os.path.getsize(out), "bytes")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Assemble preview contact sheets from rendered PNGs (system Python + Pillow)."""
from __future__ import annotations

import pathlib
from PIL import Image, ImageDraw

STAGE = pathlib.Path(__file__).resolve().parent.parent
PREV = STAGE / "Previews"


def fit(im, w, h):
    im = im.convert("RGB")
    im.thumbnail((w, h), Image.Resampling.LANCZOS)
    bg = Image.new("RGB", (w, h), (26, 26, 28))
    bg.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return bg


def main():
    names = ["01_front.png", "02_three_quarter.png", "03_side.png", "04_back.png",
             "05_shoulder_closeup.png", "06_waist_knot_sword_closeup.png",
             "07_hem_boots_closeup.png", "08_fur_back_closeup.png", "09_box_mount_channel.png"]
    tiles = [(n, PREV / n) for n in names if (PREV / n).exists()]
    if tiles:
        cw, ch = 420, 560
        cols = 3
        rows = (len(tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cw, rows * (ch + 26)), (18, 18, 20))
        dr = ImageDraw.Draw(sheet)
        for i, (n, p) in enumerate(tiles):
            x, y = (i % cols) * cw, (i // cols) * (ch + 26)
            sheet.paste(fit(Image.open(p), cw, ch), (x, y))
            dr.text((x + 8, y + ch + 5), n, fill=(225, 225, 225))
        sheet.save(PREV / "00_contact_sheet.jpg", quality=92)
        print("preview contact sheet", sheet.size)
    mdir = PREV / "Motion"
    mfiles = sorted(mdir.glob("motion_f*.png"))
    if mfiles:
        cw, ch = 420, 560
        sheet = Image.new("RGB", (cw * len(mfiles), ch + 26), (18, 18, 20))
        dr = ImageDraw.Draw(sheet)
        for i, p in enumerate(mfiles):
            sheet.paste(fit(Image.open(p), cw, ch), (i * cw, 0))
            dr.text((i * cw + 8, ch + 5), p.stem, fill=(225, 225, 225))
        sheet.save(mdir / "00_motion_contact_sheet.jpg", quality=92)
        print("motion contact sheet", sheet.size)


if __name__ == "__main__":
    main()

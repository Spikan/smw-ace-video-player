"""Extract authentic Yoshi's Island scenery (bushes + grass/dirt) from the real SMW level screenshot
into 2bpp BG3 tiles (3 colours + transparent) for the SNES player. Backdrop = real forest green."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "smw_level_test.png"
OUT = ROOT / "smw_video_test"
SHIFT_ROWS = 4          # source row 23 (grass top) -> dest row 19
BACKDROP = (65, 121, 0)

BG_COLORS = [(65, 121, 0), (32, 105, 0), (98, 141, 0), (139, 165, 0), (255, 255, 255)]
BLACK, LGREEN, MGREEN = (0, 0, 0), (0, 206, 0), (0, 133, 0)
TEAL, BROWN, TAN, YELLOW = (0, 121, 74), (123, 105, 24), (205, 157, 90), (230, 198, 82)
PALS = [  # c1,c2,c3 (c0 transparent)
    [BLACK, LGREEN, MGREEN],     # 0 bush
    [BLACK, LGREEN, BROWN],      # 1 grass top
    [TAN, YELLOW, BROWN],        # 2 dirt
]
DARK = 0.62
PAL3 = [tuple(int(c * DARK) for c in col) for col in PALS[2]]  # darker dirt for the HUD text rows


def rgb555(c) -> int:
    r, g, b = c
    return ((b >> 3) << 10) | ((g >> 3) << 5) | (r >> 3)


def d2(a, b) -> int:
    return sum((int(x) - int(y)) ** 2 for x, y in zip(a, b))


def encode_tile(t: np.ndarray) -> bytes:
    out = bytearray()
    for y in range(8):
        p0 = p1 = 0
        for x in range(8):
            v = int(t[y, x])
            p0 |= (v & 1) << (7 - x)
            p1 |= ((v >> 1) & 1) << (7 - x)
        out += bytes([p0, p1])
    return bytes(out)


def quant_tile(px: np.ndarray, allow_bg: bool) -> tuple[np.ndarray, int, int]:
    """Return (index tile 8x8, palette, error)."""
    best = None
    for pi, pal in enumerate(PALS):
        idx = np.zeros((8, 8), np.uint8)
        err = 0
        for y in range(8):
            for x in range(8):
                c = tuple(int(v) for v in px[y, x])
                is_bg = any(d2(c, b) < 400 for b in BG_COLORS)
                if is_bg and allow_bg:
                    idx[y, x] = 0
                    continue
                ds = [d2(c, pc) for pc in pal]
                k = int(np.argmin(ds))
                idx[y, x] = k + 1
                err += ds[k]
        if best is None or err < best[2]:
            best = (idx, pi, err)
    return best


def main() -> None:
    if SRC.exists():
        im = np.array(Image.open(SRC).convert("RGB"))
    else:
        im = np.zeros((224, 256, 3), dtype=np.uint8)
        im[:] = BACKDROP
        # Two simple green hills for left/right bush rects + grass/dirt floor
        yy, xx = np.ogrid[:224, :256]
        im[((xx - 48) ** 2) / 1600.0 + ((yy - 184) ** 2) / 4096.0 <= 1.0] = LGREEN
        im[((xx - 232) ** 2) / 900.0 + ((yy - 184) ** 2) / 2500.0 <= 1.0] = LGREEN
        im[184:192, :] = LGREEN
        im[192:, :] = TAN
        im[192::4, ::8] = YELLOW
        im[194::4, 4::8] = BROWN
    # hide Mario (stands in front of the bush): paint light green behind him
    im[164:184, 16:33] = np.array(LGREEN)
    tiles: list[bytes] = []
    tidx: list[np.ndarray] = []
    tpal: list[int] = []
    index: dict[tuple[bytes, int], int] = {}

    def tid(px: np.ndarray, allow_bg=True, force_pal=None) -> tuple[int, int]:
        idx, pi, err = quant_tile(px, allow_bg)
        if force_pal is not None and pi != force_pal:
            pal = PALS[force_pal]
            idx = np.zeros((8, 8), np.uint8)
            for y in range(8):
                for x in range(8):
                    c = tuple(int(v) for v in px[y, x])
                    ds = [d2(c, pc) for pc in pal]
                    idx[y, x] = int(np.argmin(ds)) + 1
            pi = force_pal
        key = (encode_tile(idx), pi)
        if key not in index:
            index[key] = len(tiles)
            tiles.append(key[0])
            tidx.append(idx)
            tpal.append(pi)
        return index[key], pi

    blank = np.zeros((8, 8), np.uint8)
    solid_id = None

    def cell(r: int, c: int, allow_bg=True, force=None):
        px = im[r * 8:(r + 1) * 8, c * 8:(c + 1) * 8]
        if allow_bg and all(any(d2(tuple(int(v) for v in p), b) < 400 for b in BG_COLORS) for p in px.reshape(-1, 3)):
            return None
        if allow_bg:
            ngreen = sum(1 for p in px.reshape(-1, 3) if min(d2(tuple(int(v) for v in p), LGREEN), d2(tuple(int(v) for v in p), MGREEN)) < 900)
            if ngreen < 6:
                return None  # falling-leaf decorations / stray dark specks
        return tid(px, allow_bg, force)

    # ground: grass top (src row 23), dirt rows 24, 25, 26 (cols 0,1 repeat every 16px)
    ground_ids = []
    for r, force in ((23, 1), (24, 2), (25, 2), (26, 2)):
        ground_ids.append([cell(r, 0, False, force), cell(r, 1, False, force)])
    # bushes
    def rect(c0, c1, r0, r1):
        rows = []
        for r in range(r0, r1 + 1):
            rows.append([cell(r, c) for c in range(c0, c1 + 1)])
        return rows

    left = rect(0, 14, 12, 22)      # src rows 12..22 -> dest 8..18
    right = rect(25, 31, 9, 22)
    SC_BASE = 1
    N1 = 31

    def map_id(i):
        return (1 + i) if i < N1 else (0x64 + i - N1)

    def inv_id(t):
        return (t - 1) if t < 0x40 else (N1 + t - 0x64)

    def ent(c, pal=None):
        if c is None:
            return 0
        i, p = c
        return map_id(i) | ((p if pal is None else pal) << 10)

    # solid plate tile for BG2 (colour index 1)
    solid = np.ones((8, 8), np.uint8)
    tiles.append(encode_tile(solid)); tidx.append(solid); tpal.append(0)
    solid_id = map_id(len(tiles) - 1)

    def bbox(rows):
        ys = [y for y, r in enumerate(rows) if any(c is not None for c in r)]
        xs = [x for r in rows for x, c in enumerate(r) if c is not None]
        return min(ys), max(ys), min(xs), max(xs)

    rects = []
    for rows, c0, r0 in ((left, 0, 12), (right, 25, 9)):
        y0, y1, x0, x1 = bbox(rows)
        sub = [r[x0:x1 + 1] for r in rows[y0:y1 + 1]]
        dest_row = r0 + y0 - SHIFT_ROWS
        dest_col = c0 + x0
        rects.append((0x4800 + dest_row * 32 + dest_col, x1 - x0 + 1, y1 - y0 + 1, sub))
        print("rect", dest_col, dest_row, x1 - x0 + 1, "x", y1 - y0 + 1)

    g = ground_ids
    ground_rows = [(19, g[0], 1), (20, g[1], 2)] + [(21 + i, g[2 + (i % 2)], 3) for i in range(7)]

    lines = ["; auto-generated by gen_scenery_v23.py (authentic SMW Yoshi's Island art)",
             f"!SC_BASE  = ${SC_BASE:02X}", f"!SC_N1BYTES = {N1*16}", "!SC_BASE2 = $64", f"!SC_SOLID = ${solid_id:02X}",
             "!SC_GRASS = $01", "!SC_DIRT  = $02"]
    (ROOT / "v22_scenery_defs.inc").write_text("\n".join(lines) + "\n", encoding="utf-8")

    d = ["SceneryTiles:"]
    for t in tiles:
        d.append("    db " + ",".join(f"${b:02X}" for b in t))
    d.append("SceneryTilesEnd:")
    d.append("SceneryPal:")
    for p in PALS + [PAL3]:
        d.append("    dw $0000," + ",".join(f"${rgb555(c):04X}" for c in p))
    d.append("GroundRows:")
    for row, (a, b), pal in ground_rows:
        d.append(f"    dw ${0x4800 + row * 32:04X},${ent(a, pal):04X},${ent(b, pal):04X}")
    d.append("SceneryRects:")
    for addr, w, h, sub in rects:
        d.append(f"    dw ${addr:04X},{w},{h}")
        for r in sub:
            d.append("    dw " + ",".join(f"${ent(c):04X}" for c in r))
    (ROOT / "v22_scenery_data.inc").write_text("\n".join(d) + "\n", encoding="utf-8")

    # preview: composite the BG3 layer exactly as the SNES will draw it
    allp = PALS + [PAL3]
    prev = np.zeros((224, 256, 3), np.uint8); prev[:] = BACKDROP

    def blit(entry, row, col):
        if entry == 0:
            return
        i = inv_id(entry & 0x3FF); pal = entry >> 10
        for y in range(8):
            for x in range(8):
                v = int(tidx[i][y, x])
                if v:
                    prev[row * 8 + y, col * 8 + x] = allp[pal][v - 1]

    for row, (a, b), pal in ground_rows:
        for c in range(32):
            blit(ent((a, b)[c % 2], pal), row, c)
    for addr, w, h, sub in rects:
        base = addr - 0x4800
        for y, r in enumerate(sub):
            for x, c in enumerate(r):
                blit(ent(c), base // 32 + y, base % 32 + x)
    if OUT.exists():
        Image.fromarray(prev).resize((768, 672), Image.NEAREST).save(OUT / "v23_scenery_preview.png")
    data_bytes = len("\n".join(d))
    print(f"{len(tiles)} tiles ({len(tiles)*16} B); rect cells={sum(w*h for _,w,h,_ in rects)}")


if __name__ == "__main__":
    main()



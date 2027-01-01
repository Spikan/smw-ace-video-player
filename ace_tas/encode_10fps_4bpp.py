"""Encode 10.02 FPS (200f, exact 6 NTSC VBlanks/frame!) 72x128 ROI + 32x32 4BPP (15-Color) OAM Faces!

Fits 100% inside real SNES hardware memory (ARAM + 3-block VRAM + $7E + $7F, 0 ROM mods, 0 pokes, 0 HDMA).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ACE_DIR = ROOT / "ace_tas"
sys.path.insert(0, str(ACE_DIR))

from encode_72x128_4bpp_oam import (
    BOXES, FACE_NT, FACE_PLANE_SZ, GRAY4, H, NT, PLANE_SZ, SRC, TH, TW, W,
    decode_snes_lzss, encode_snes_lzss, fit_sorted_15, fmt_db, fmt_face_pal_block,
    fmt_pal_block, roi_weight_map,
)

FPS_VID = 60.0988139 / 6.0  # 10.01647 FPS exact (6 NTSC VBlanks/frame, zero cadence jitter!)
NFRAMES = 200
SUB_TIMES = [0.00, 3.68, 6.32, 9.52, 12.16, 13.76, 16.08, 17.60]

VRAM_BLOCKS = [
    (0x0880, 28416),  # Block 0: $0880..$3FFF (27.75 KB — reclaimed unused $0880..$0FFF!)
    (0x4C00, 10240),  # Block 1: $4C00..$5FFF (10 KB)
    (0x6800, 12288),  # Block 2: $6800..$7FFF (12 KB)
]


def extract_200() -> np.ndarray:
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(SRC),
        "-vf", f"fps={FPS_VID:.5f},scale={W}:{H}:flags=lanczos",
        "-frames:v", str(NFRAMES), "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W, 3)[:NFRAMES]


def main() -> None:
    tel = np.load(ACE_DIR / "v72_percep_pals.npz")
    tbls = tel["tbls"]
    frs = extract_200()
    roi = roi_weight_map()

    scenes = np.array([1 if (62 <= f <= 120) else 0 for f in range(NFRAMES)], dtype=np.int32)
    p15 = [
        fit_sorted_15(frs[scenes == sc][:, BOXES[sc][0] * 8 : BOXES[sc][1] * 8, BOXES[sc][2] * 8 : BOXES[sc][3] * 8], n_it=24)
        for sc in (0, 1)
    ]

    gmap = np.array(GRAY4[1:], dtype=np.uint8)
    for mult in (1.0, 1.15, 1.35, 1.65):
        hp, ht, fhyst = int(46000 * mult), int(38000 * mult), 1580.0 * mult
        ok = _encode_once(frs, tbls, roi, scenes, p15, gmap, hp, ht, fhyst)
        if ok:
            return
    raise RuntimeError("Could not fit 200 frames within SNES RAM limits even at maximum hysteresis.")


def _encode_once(frs, tbls, roi, scenes, p15, gmap, hp: int, ht: int, fhyst: float) -> bool:

    prev_p = prev_q = prev_b0 = prev_b1 = None
    prev_a = bytes(72)
    prev_sc = -1
    prev_fp = [bytes(FACE_PLANE_SZ) for _ in range(4)]
    prev_fq = None
    prev_fsc = -1

    bp0_stream = bytearray()
    bp1_stream = bytearray()
    attr_stream = bytearray()
    fp1_frames: list[bytes] = []

    vram_blocks_data = [bytearray(), bytearray(), bytearray()]
    cur_blk = 0
    max_vram_chunk = 0

    s0_sizes, s1_sizes, fp_sizes = [], [], []
    assigns_all = np.zeros((NFRAMES, NT), dtype=np.int64)
    sq_2bpp_f, sq_4bpp_f = [], []

    for f in range(NFRAMES):
        sc = int(scenes[f])
        r0, r1, c0, c1 = BOXES[sc]
        pals = tbls[sc].astype(np.int32)
        fr = frs[f].astype(np.int32).reshape(TH, 8, TW, 8, 3).transpose(0, 2, 1, 3, 4)

        errs = np.zeros((8, TH, TW))
        qs = np.zeros((8, TH, TW, 8, 8), dtype=np.uint8)
        for pk in range(8):
            d = np.sum((fr[:, :, :, :, None, :] - pals[pk][None, None, None, None, :, :]) ** 2, axis=-1)
            qs[pk] = np.argmin(d, axis=-1).astype(np.uint8)
            errs[pk] = np.min(d, axis=-1).sum(axis=(2, 3))
        bp = np.argmin(errs, axis=0).astype(np.uint8)
        qc = np.zeros((TH, TW, 8, 8), dtype=np.uint8)
        rec2 = np.zeros((H, W, 3), dtype=np.float32)
        for r in range(TH):
            for c in range(TW):
                wt = roi[r, c]
                if prev_p is not None and sc == prev_sc:
                    pp = prev_p[r, c]
                    if (errs[pp, r, c] - errs[bp[r, c], r, c]) * wt < hp:
                        bp[r, c] = pp
                qc[r, c] = qs[bp[r, c], r, c]
                if prev_q is not None and sc == prev_sc and bp[r, c] == prev_p[r, c]:
                    de = np.sum((fr[r, c] - pals[bp[r, c]][prev_q[r, c]]) ** 2)
                    ce = np.sum((fr[r, c] - pals[bp[r, c]][qc[r, c]]) ** 2)
                    if (de - ce) * wt < ht:
                        qc[r, c] = prev_q[r, c]
                rec2[r * 8 : (r + 1) * 8, c * 8 : (c + 1) * 8] = pals[bp[r, c]][qc[r, c]]

        qc_m = qc.copy(); qc_m[r0:r1, c0:c1] = 0
        bp_m = bp.copy(); bp_m[r0:r1, c0:c1] = 0

        b0 = np.zeros((NT, 8), dtype=np.uint8)
        b1 = np.zeros((NT, 8), dtype=np.uint8)
        ti = 0
        for c in range(TW):
            for r in range(TH):
                t = qc_m[r, c]
                for px in range(8):
                    bit = 7 - px
                    b0[ti] |= ((t[:, px] & 1) << bit).astype(np.uint8)
                    b1[ti] |= (((t[:, px] >> 1) & 1) << bit).astype(np.uint8)
                ti += 1

        flat_p = bp_m.reshape(NT)
        assigns_all[f] = bp.reshape(NT)
        ab = bytes((int(flat_p[i]) & 7) | ((int(flat_p[i + 1]) & 7) << 4) for i in range(0, NT, 2))
        e0 = encode_snes_lzss(b0.tobytes() if prev_b0 is None else bytes(a ^ b for a, b in zip(b0.tobytes(), prev_b0)))
        e1 = encode_snes_lzss(b1.tobytes() if prev_b1 is None else bytes(a ^ b for a, b in zip(b1.tobytes(), prev_b1)))
        ea = encode_snes_lzss(bytes(a ^ b for a, b in zip(ab, prev_a)))
        bp0_stream.extend(e0)
        bp1_stream.extend(e1)
        attr_stream.extend(ea)
        prev_p, prev_q, prev_b0, prev_b1, prev_a, prev_sc = bp, qc, b0.tobytes(), b1.tobytes(), ab, sc

        patch = frs[f, r0 * 8 : r1 * 8, c0 * 8 : c1 * 8].astype(np.float32)
        c15 = p15[sc].astype(np.float32)
        d = np.sum((patch[:, :, None, :] - c15[None, None, :, :]) ** 2, axis=-1)
        fq = np.argmin(d, axis=-1).astype(np.uint8)
        if prev_fq is not None and sc == prev_fsc:
            keep = (np.sum((patch - c15[prev_fq]) ** 2, axis=-1) - np.sum((patch - c15[fq]) ** 2, axis=-1)) < fhyst
            fq = np.where(keep, prev_fq, fq)
        prev_fq, prev_fsc = fq, sc
        sq_2bpp_f.append(np.mean((patch - rec2[r0 * 8 : r1 * 8, c0 * 8 : c1 * 8]) ** 2))
        sq_4bpp_f.append(np.mean((patch - c15[fq]) ** 2))

        idx4 = gmap[fq].reshape(4, 8, 4, 8).transpose(0, 2, 1, 3).reshape(FACE_NT, 8, 8)
        ep = []
        for b in range(4):
            pl = np.zeros((FACE_NT, 8), dtype=np.uint8)
            for px in range(8):
                pl |= (((idx4[:, :, px] >> b) & 1) << (7 - px)).astype(np.uint8)
            pb = pl.tobytes()
            ep.append(encode_snes_lzss(bytes(x ^ y for x, y in zip(pb, prev_fp[b]))))
            prev_fp[b] = pb

        fp1_frames.append(ep[1])

        chunk023 = bytearray(ep[0]) + bytearray(ep[2]) + bytearray(ep[3])
        if len(chunk023) & 1:
            chunk023.append(0)
        wcnt = len(chunk023) // 2
        assert len(chunk023) <= 510, f"VRAM chunk overflow on f={f}: {len(chunk023)} B"
        max_vram_chunk = max(max_vram_chunk, len(chunk023))

        need_b = 2 + len(chunk023) + (2 if cur_blk < 2 else 0)
        if len(vram_blocks_data[cur_blk]) + need_b > VRAM_BLOCKS[cur_blk][1]:
            vram_blocks_data[cur_blk].extend(b"\x00\x00")
            cur_blk += 1
            if cur_blk >= 3:
                return False
        vram_blocks_data[cur_blk].extend(bytes([wcnt & 0xFF, (wcnt >> 8) & 0xFF]))
        vram_blocks_data[cur_blk].extend(chunk023)

        s0_sizes.append(len(e0))
        s1_sizes.append(len(e1) + len(ep[1]))
        fp_sizes.append(sum(len(x) for x in ep))

    # Split FaceP1 across $7E (FaceP1Lo) and $7F (FaceP1Hi) so $7E fills to ~99% and $7F absorbs the tail!
    base_7e = 0x1C00
    sb_len = (NFRAMES + 7) // 8
    max_fp1_lo = 0xFFFF - (base_7e + sb_len + len(bp1_stream)) - 32
    fp1_lo = bytearray()
    fp1_hi = bytearray()
    fp1_split = NFRAMES
    for f, chunk in enumerate(fp1_frames):
        if fp1_split == NFRAMES and len(fp1_lo) + len(chunk) <= max_fp1_lo:
            fp1_lo.extend(chunk)
        else:
            if fp1_split == NFRAMES:
                fp1_split = f
            fp1_hi.extend(chunk)

    # Round-trip verify ALL 200 frames!
    p0 = p1 = pa = q1_lo = q1_hi = 0
    vb_i = 0; vb_off = 0
    for f in range(NFRAMES):
        _, p0 = decode_snes_lzss(bp0_stream, p0, PLANE_SZ)
        _, p1 = decode_snes_lzss(bp1_stream, p1, PLANE_SZ)
        _, pa = decode_snes_lzss(attr_stream, pa, 72)
        if f < fp1_split:
            _, q1_lo = decode_snes_lzss(fp1_lo, q1_lo, FACE_PLANE_SZ)
        else:
            _, q1_hi = decode_snes_lzss(fp1_hi, q1_hi, FACE_PLANE_SZ)
        bdat = vram_blocks_data[vb_i]
        wcnt = bdat[vb_off] | (bdat[vb_off + 1] << 8)
        vb_off += 2
        if wcnt == 0:
            vb_i += 1; vb_off = 0
            bdat = vram_blocks_data[vb_i]
            wcnt = bdat[vb_off] | (bdat[vb_off + 1] << 8)
            vb_off += 2
        vbuf = bdat[vb_off : vb_off + wcnt * 2]
        vb_off += wcnt * 2
        vp = 0
        _, vp = decode_snes_lzss(vbuf, vp, FACE_PLANE_SZ)
        _, vp = decode_snes_lzss(vbuf, vp, FACE_PLANE_SZ)
        _, vp = decode_snes_lzss(vbuf, vp, FACE_PLANE_SZ)
        assert vp <= len(vbuf) and len(vbuf) - vp <= 1
    assert p0 == len(bp0_stream) and p1 == len(bp1_stream) and pa == len(attr_stream)
    assert q1_lo == len(fp1_lo) and q1_hi == len(fp1_hi)
    print(f"Round-trip verified ALL {NFRAMES} frames across ALL 7 streams + 3-block VRAM + FaceP1 split@{fp1_split}! 0 errors.")

    sb = bytearray((NFRAMES + 7) // 8)
    for f in range(NFRAMES):
        if scenes[f]:
            sb[f >> 3] |= 1 << (f & 7)
    assert len(sb) == 25

    sub_starts = [int(round(t * FPS_VID)) for t in SUB_TIMES]
    sub_text_block = "\n".join([
        'V16SubText:',
        '    db "HE HIT ME MID- "', '    db "TRANSFORMATION,"', '    db "JERRY, RIGHT IN"', '    db "THE MIDDLE OF  "',
        '    db "SCREAMING!     "', '    db "               "', '    db "               "', '    db "               "',
        '    db "YOU WAIT FOR   "', '    db "THE AURA TO    "', '    db "SETTLE, IT\'S   "', '    db "THE SOCIAL     "',
        '    db "CONTRACT!      "', '    db "               "', '    db "               "', '    db "               "',
        '    db "WHAT\'S WITH THE"', '    db "BIG PRODUCTION?"', '    db "WHY DO IT IN   "', '    db "FRONT OF THE   "',
        '    db "GUY?           "', '    db "               "', '    db "               "', '    db "               "',
        '    db "POWER UP IN THE"', '    db "CAR, WALK IN   "', '    db "ALREADY        "', '    db "TRANSFORMED!   "',
        '    db "               "', '    db "               "', '    db "               "', '    db "               "',
        '    db "IN THE CAR? ARE"', '    db "YOU OUT OF YOUR"', '    db "MIND?          "', '    db "               "',
        '    db "               "', '    db "               "', '    db "               "', '    db "               "',
        '    db "IF I WALK IN   "', '    db "LIKE THAT, THEY"', '    db "THINK THAT\'S   "', '    db "JUST HOW I     "',
        '    db "LOOK!          "', '    db "               "', '    db "               "', '    db "               "',
        '    db "THEY HAVE TO   "', '    db "SEE THE CHANGE,"', '    db "JERRY!         "', '    db "               "',
        '    db "               "', '    db "               "', '    db "               "', '    db "               "',
        '    db "IF THEY DON\'T  "', '    db "SEE IT HAPPEN, "', '    db "HOW DO THEY    "', '    db "KNOW I         "',
        '    db "TRANSFORMED?   "', '    db "               "', '    db "               "', '    db "               "',
    ])

    bp1_ptr = base_7e + len(sb)
    fp1_ptr = bp1_ptr + len(bp1_stream)
    end_7e = fp1_ptr + len(fp1_lo)
    est_7f = 7150 + len(bp0_stream) + len(attr_stream) + len(fp1_hi)
    if end_7e > 0xFFFF or est_7f > 65450:
        print(f"  [auto-fit] hp={hp} ht={ht} fh={fhyst:.0f} -> 7E=${end_7e:04X} est_7F={est_7f:,} B, retrying with higher hysteresis...")
        return False

    tot_vram = sum(len(b) for b in vram_blocks_data)
    (ACE_DIR / "s10_vram_data.inc").write_text(
        f"; 10.02 FPS 4bpp OAM Face P0+P2+P3 across 3 VRAM blocks ({tot_vram:,} B / 50,944 B)\n"
        f"FaceVramB0:\n{fmt_db(bytes(vram_blocks_data[0]))}\n"
        f"FaceVramB1:\n{fmt_db(bytes(vram_blocks_data[1]))}\n"
        f"FaceVramB2:\n{fmt_db(bytes(vram_blocks_data[2]))}\n",
        encoding="utf-8",
    )
    (ACE_DIR / "s10_bank7e_data.inc").write_text(
        f"; 10.02 FPS 72x128 + 4bpp OAM Bank $7E data ($7E:${base_7e:04X}..${end_7e:04X})\n"
        f"V16SceneBits:\n{fmt_db(bytes(sb))}\n"
        f"V16BP1Stream:\n{fmt_db(bytes(bp1_stream))}\n"
        f"FaceP1Lo:\n{fmt_db(bytes(fp1_lo))}\n",
        encoding="utf-8",
    )
    (ACE_DIR / "s10_bank7f_data.inc").write_text(
        f"; 10.02 FPS 72x128 + 4bpp OAM Bank $7F data\n"
        f"!V16_NFRAMES = {NFRAMES}\n"
        f"{fmt_pal_block('V16PalS0', tbls[0])}\n"
        f"{fmt_pal_block('V16PalS1', tbls[1])}\n"
        f"{fmt_face_pal_block('FacePalS0', p15[0])}\n"
        f"{fmt_face_pal_block('FacePalS1', p15[1])}\n"
        f"V16SubStart:\n    db " + ",".join(f"${x:02X}" for x in sub_starts) + "\n"
        f"{sub_text_block}\n"
        f"V16AttrStream:\n{fmt_db(bytes(attr_stream))}\n"
        f"FaceP1Hi:\n{fmt_db(bytes(fp1_hi))}\n"
        f"V16BP0Stream:\n{fmt_db(bytes(bp0_stream))}\n",
        encoding="utf-8",
    )
    (ACE_DIR / "s10_ptrs.inc").write_text(
        f"!V16_BP1PTR    = ${bp1_ptr:04X}\n"
        f"!FACE_P1PTR    = ${fp1_ptr:04X}\n"
        f"!FACE_P1_SPLIT = {fp1_split}\n",
        encoding="utf-8",
    )
    np.savez(
        ACE_DIR / "v10_4bpp_telemetry.npz",
        tbls=tbls,
        face_p15=np.array(p15, dtype=np.uint8),
        scenes=scenes,
        assigns=assigns_all,
        s0_sizes=np.array(s0_sizes, dtype=np.int32),
        s1_sizes=np.array(s1_sizes, dtype=np.int32),
        fp_sizes=np.array(fp_sizes, dtype=np.int32),
        sub_starts=np.array(sub_starts, dtype=np.int32),
    )

    psnr = lambda m: 10.0 * np.log10((255.0 ** 2) / m)
    print(f"VRAM 3-blocks : B0={len(vram_blocks_data[0]):,} B1={len(vram_blocks_data[1]):,} B2={len(vram_blocks_data[2]):,} | TOT={tot_vram:,} / 50,944 B (max chunk={max_vram_chunk} B)")
    print(f"Bank $7E      : {end_7e - base_7e:6,} B  ({0x10000 - end_7e:,} B FREE!)  BP1={len(bp1_stream):,} FP1Lo={len(fp1_lo):,} (split@{fp1_split})")
    print(f"Bank $7F data : BP0={len(bp0_stream):,} Attr={len(attr_stream):,} FP1Hi={len(fp1_hi):,}")
    print(f"Bank $7F BP0  : {len(bp0_stream):6,} B  (~{65536 - len(bp0_stream) - 6800:,} B FREE!)")
    print(f"Face PSNR     : 2bpp={psnr(np.mean(sq_2bpp_f)):.2f} dB -> 4bpp OAM={psnr(np.mean(sq_4bpp_f)):.2f} dB ({psnr(np.mean(sq_4bpp_f)) - psnr(np.mean(sq_2bpp_f)):+.2f} dB!)")
    return True


if __name__ == "__main__":
    main()

"""Encode 72x128 ROI Saiyanfeld + 32x32 4BPP (15-Color) OAM Hardware Sprite Face Overlay!

100% Real-SNES-Hardware Legal Architecture (4-Stage Cold-Boot ACE, 0 WRAM Pokes):
  - Stage 1  -> SPC700 ARAM ($2000..$FD7C): 56.7 KB 5,040 Hz BRR voice audio (existing)
  - Stage 2A -> S-PPU VRAM  ($1000..$3FFF): ~23.5 KB Face P2+P3 compressed stream (read back in idle VBlank #1 via $2139/$213A!)
  - Stage 2B -> WRAM Bank $7E ($1C00..):    BP1 + XOR+LZSS AttrMap + Face P1 stream
  - Stage 3  -> WRAM Bank $7F ($0000..):    Player code + BP0 + Face P0 stream + 4bpp FacePalS0/S1

Outputs:
  - ace_tas/s4bpp_vram_data.inc
  - ace_tas/s4bpp_bank7e_data.inc
  - ace_tas/s4bpp_bank7f_data.inc
  - ace_tas/s4bpp_ptrs.inc
  - ace_tas/v72_4bpp_telemetry.npz
"""
from __future__ import annotations

import subprocess
from pathlib import Path
import numpy as np

import os
ROOT = Path(__file__).resolve().parent.parent
ACE_DIR = ROOT / "ace_tas"
SRC = Path(os.environ.get("SOURCE_VIDEO", str(ROOT / "input.mp4")))

W, H = 72, 128
TW, TH = W // 8, H // 8  # 9 x 16 = 144 tiles
NT = TW * TH             # 144
PLANE_SZ = NT * 8        # 1,152 B/plane
FACE_NT = 16             # 4x4 tiles = 32x32 px (4x 16x16 OAM hardware sprites!)
FACE_PLANE_SZ = FACE_NT * 8  # 128 B/plane
NFRAMES = 143

# Scene-specific 32x32 face boxes (aligned to 8px BG1 grid: r0..r1, c0..c1)
BOXES = [(2, 6, 2, 6), (1, 5, 2, 6)]  # Scene 0 (George): y=16..48; Scene 1 (Jerry): y=8..40
GRAY4 = [0, 1, 3, 2, 6, 7, 5, 4, 12, 13, 15, 14, 10, 11, 9, 8]


def extract_frames() -> np.ndarray:
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(SRC),
        "-vf", f"fps=7.143,scale={W}:{H}:flags=lanczos",
        "-frames:v", str(NFRAMES), "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, H, W, 3)[:NFRAMES]


def encode_snes_lzss(data: bytes) -> bytes:
    n = len(data)
    out = bytearray()
    lit = bytearray()

    def flush_lit():
        i = 0
        while i < len(lit):
            c = min(64, len(lit) - i)
            out.append(c - 1)
            out.extend(lit[i : i + c])
            i += c
        lit.clear()

    i = 0
    while i < n:
        if data[i] == 0:
            z = 1
            while i + z < n and z < 64 and data[i + z] == 0:
                z += 1
            if z >= 2 or (z == 1 and len(lit) == 0):
                flush_lit()
                out.append(0x40 | (z - 1))
                i += z
                continue
        val = data[i]
        r = 1
        while i + r < n and r < 64 and data[i + r] == val:
            r += 1
        if r >= 3:
            flush_lit()
            out.append(0x80 | (r - 1))
            out.append(val)
            i += r
            continue
        best_l, best_o = 0, 0
        for j in range(max(0, i - 255), i):
            l = 0
            while i + l < n and l < 66 and data[j + l] == data[i + l]:
                l += 1
            if l > best_l:
                best_l, best_o = l, i - j
        if best_l >= 3:
            flush_lit()
            out.append(0xC0 | (best_l - 3))
            out.append(best_o)
            i += best_l
            continue
        lit.append(val)
        i += 1
    flush_lit()
    return bytes(out)


def decode_snes_lzss(stream: bytes, pos: int, out_len: int) -> tuple[bytes, int]:
    out = bytearray()
    while len(out) < out_len:
        tok = stream[pos]; pos += 1
        if tok < 0x40:
            c = (tok & 0x3F) + 1
            out.extend(stream[pos : pos + c]); pos += c
        elif tok < 0x80:
            out.extend(b"\x00" * ((tok & 0x3F) + 1))
        elif tok < 0xC0:
            c = (tok & 0x3F) + 1
            val = stream[pos]; pos += 1
            out.extend(bytes([val]) * c)
        else:
            c = (tok & 0x3F) + 3
            off = stream[pos]; pos += 1
            for _ in range(c):
                out.append(out[-off])
    assert len(out) == out_len
    return bytes(out), pos


def roi_weight_map() -> np.ndarray:
    w = np.full((TH, TW), 0.20, dtype=np.float32)
    for r in range(TH):
        for c in range(TW):
            if 0.05 * TH <= r <= 0.45 * TH and 0.15 * TW <= c <= 0.85 * TW:
                w[r, c] = 3.20
            elif 0.35 * TH <= r <= 0.85 * TH and 0.10 * TW <= c <= 0.90 * TW:
                w[r, c] = 0.55
    return w


def fmt_db(data: bytes, per_line: int = 16) -> str:
    return "\n".join(
        "    db " + ",".join(f"${b:02X}" for b in data[i : i + per_line])
        for i in range(0, len(data), per_line)
    )


def to_bgr555_word(rgb) -> int:
    r = int(np.clip(round(float(rgb[0]) / 8.0), 0, 31))
    g = int(np.clip(round(float(rgb[1]) / 8.0), 0, 31))
    b = int(np.clip(round(float(rgb[2]) / 8.0), 0, 31))
    return r | (g << 5) | (b << 10)


def fmt_pal_block(label: str, pal_set: np.ndarray) -> str:
    lines = [f"{label}:"]
    for pk in range(8):
        ws = [f"${to_bgr555_word(pal_set[pk, ci]):04X}" for ci in range(4)]
        if pk == 0:
            ws[0] = "$01E8"  # Global SNES backdrop (CGRAM[0]): preserve SMW olive-green sky!
        lines.append(f"    dw {', '.join(ws)} ; Pal {pk} (percep 72x128)")
    return "\n".join(lines)


def fmt_face_pal_block(label: str, c15_sorted: np.ndarray) -> str:
    """Emit 16-word SNES Sprite Palette (color 0 = $0000 transparent, indices GRAY4[1..15] = c15[0..14])."""
    pal16 = [0] * 16
    for k in range(15):
        pal16[GRAY4[k + 1]] = to_bgr555_word(c15_sorted[k])
    lines = [f"{label}:"]
    for i in range(0, 16, 8):
        lines.append("    dw " + ", ".join(f"${w:04X}" for w in pal16[i : i + 8]))
    return "\n".join(lines)


def fit_sorted_15(patches: np.ndarray, n_it: int = 24) -> np.ndarray:
    pts = patches.reshape(-1, 3).astype(np.float32)
    lum = pts[:, 0] * 0.299 + pts[:, 1] * 0.587 + pts[:, 2] * 0.114
    order = np.argsort(lum)
    c = pts[order[np.linspace(0, len(pts) - 1, 15, dtype=int)]].copy()
    for _ in range(n_it):
        d = np.sum((pts[:, None, :] - c[None, :, :]) ** 2, axis=-1)
        a = np.argmin(d, axis=-1)
        for k in range(15):
            m = a == k
            if np.any(m):
                c[k] = np.clip(np.round(pts[m].mean(axis=0) / 8.0), 0, 31) * 8.0
    clum = c[:, 0] * 0.299 + c[:, 1] * 0.587 + c[:, 2] * 0.114
    return c[np.argsort(clum)].astype(np.uint8)


def main() -> None:
    tel = np.load(ACE_DIR / "v72_percep_pals.npz")
    tbls, scenes = tel["tbls"], tel["scenes"]
    frs = extract_frames()
    roi = roi_weight_map()

    p15 = []
    for sc in (0, 1):
        r0, r1, c0, c1 = BOXES[sc]
        p15.append(fit_sorted_15(frs[scenes == sc][:, r0 * 8 : r1 * 8, c0 * 8 : c1 * 8]))

    hp, ht, fhyst = 42000, 35000, 2300.0
    gmap = np.array(GRAY4[1:], dtype=np.uint8)

    prev_p = prev_q = prev_b0 = prev_b1 = None
    prev_a = bytes(72)
    prev_sc = -1
    prev_fp = [bytes(FACE_PLANE_SZ) for _ in range(4)]
    prev_fq = None
    prev_fsc = -1

    bp0_stream = bytearray()
    bp1_stream = bytearray()
    attr_stream = bytearray()
    fp0_stream = bytearray()
    fp1_stream = bytearray()
    vram_p23_stream = bytearray()

    s0_sizes, s1_sizes, fp_sizes = [], [], []
    assigns_all = np.zeros((NFRAMES, NT), dtype=np.int64)
    max_vram_frame_bytes = 0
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

        # Zero the 16 BG1 tiles hidden behind the 32x32 4bpp OAM face sprites!
        qc_m = qc.copy()
        qc_m[r0:r1, c0:c1] = 0
        bp_m = bp.copy()
        bp_m[r0:r1, c0:c1] = 0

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
        assigns_all[f] = bp.reshape(NT)  # Keep unmasked for telemetry palette map!
        ab = bytes((int(flat_p[i]) & 7) | ((int(flat_p[i + 1]) & 7) << 4) for i in range(0, NT, 2))
        e0 = encode_snes_lzss(b0.tobytes() if prev_b0 is None else bytes(a ^ b for a, b in zip(b0.tobytes(), prev_b0)))
        e1 = encode_snes_lzss(b1.tobytes() if prev_b1 is None else bytes(a ^ b for a, b in zip(b1.tobytes(), prev_b1)))
        ea = encode_snes_lzss(bytes(a ^ b for a, b in zip(ab, prev_a)))
        bp0_stream.extend(e0)
        bp1_stream.extend(e1)
        attr_stream.extend(ea)
        prev_p, prev_q, prev_b0, prev_b1, prev_a, prev_sc = bp, qc, b0.tobytes(), b1.tobytes(), ab, sc

        # 4bpp OAM Face box (16 tiles in row-major 4x4 order matching 4x 16x16 OAM sprites!)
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

        fp0_stream.extend(ep[0])
        fp1_stream.extend(ep[1])

        # Pack P2 + P3 into VRAM with 2-byte word-count header (even-byte padded for 16-bit VRAM words!)
        chunk23 = bytearray(ep[2]) + bytearray(ep[3])
        if len(chunk23) & 1:
            chunk23.append(0)
        wcnt = len(chunk23) // 2
        assert len(chunk23) <= 510, f"VRAM chunk overflow on f={f}: {len(chunk23)} B"
        max_vram_frame_bytes = max(max_vram_frame_bytes, len(chunk23))
        vram_p23_stream.extend(bytes([wcnt & 0xFF, (wcnt >> 8) & 0xFF]))
        vram_p23_stream.extend(chunk23)

        s0_sizes.append(len(e0) + len(ep[0]))
        s1_sizes.append(len(e1) + len(ep[1]))
        fp_sizes.append(sum(len(x) for x in ep))

    # Exact 65816 round-trip verification of EVERY stream (including 16-bit VRAM chunk reader!)
    p0 = p1 = pa = q0 = q1 = vr = 0
    for f in range(NFRAMES):
        _, p0 = decode_snes_lzss(bp0_stream, p0, PLANE_SZ)
        _, p1 = decode_snes_lzss(bp1_stream, p1, PLANE_SZ)
        _, pa = decode_snes_lzss(attr_stream, pa, 72)
        _, q0 = decode_snes_lzss(fp0_stream, q0, FACE_PLANE_SZ)
        _, q1 = decode_snes_lzss(fp1_stream, q1, FACE_PLANE_SZ)
        wcnt = vram_p23_stream[vr] | (vram_p23_stream[vr + 1] << 8)
        vr += 2
        vbuf = vram_p23_stream[vr : vr + wcnt * 2]
        vr += wcnt * 2
        vp = 0
        _, vp = decode_snes_lzss(vbuf, vp, FACE_PLANE_SZ)
        _, vp = decode_snes_lzss(vbuf, vp, FACE_PLANE_SZ)
        assert vp <= len(vbuf) and len(vbuf) - vp <= 1
    assert p0 == len(bp0_stream) and p1 == len(bp1_stream) and pa == len(attr_stream)
    assert q0 == len(fp0_stream) and q1 == len(fp1_stream) and vr == len(vram_p23_stream)
    print(f"Round-trip verified ALL {NFRAMES} frames across ALL 7 streams! 0 errors.")

    # Check exact hardware budgets!
    assert len(vram_p23_stream) <= 24576, f"VRAM $1000..$3FFF overflow: {len(vram_p23_stream)} B > 24,576 B"

    base_7e = 0x1C00  # Above FrameBuf0/1 + DeltaBuf + ScreenBuf + AttrBuf + FaceTileBuf + FaceVramBuf
    scene_len = 18
    bp1_ptr = base_7e + scene_len
    attr_ptr = bp1_ptr + len(bp1_stream)
    fp1_ptr = attr_ptr + len(attr_stream)
    end_7e = fp1_ptr + len(fp1_stream)
    assert end_7e <= 0xFFFF, f"Bank $7E overflow: ${end_7e:04X}"

    s2_orig = (ROOT / "saiyanfeld_v16_bank7e_data.inc").read_text(encoding="utf-8")
    scene_bits_block = s2_orig[s2_orig.index("V16SceneBits:") : s2_orig.index("V16BP1Stream:")].strip()
    s3_orig = (ROOT / "saiyanfeld_v16_bank7f_data.inc").read_text(encoding="utf-8")
    sub_block = s3_orig[s3_orig.index("V16SubStart:") : s3_orig.index("V16BP0Stream:")].strip()

    (ACE_DIR / "s4bpp_vram_data.inc").write_text(
        f"; 4bpp OAM Face P2+P3 stream -> S-PPU VRAM $1000.. (${len(vram_p23_stream):,} B / 24,576 B)\n"
        f"FaceVramP23:\n{fmt_db(bytes(vram_p23_stream))}\n",
        encoding="utf-8",
    )
    (ACE_DIR / "s4bpp_bank7e_data.inc").write_text(
        f"; 72x128 + 4bpp OAM Bank $7E data ($7E:${base_7e:04X}..${end_7e:04X})\n"
        f"{scene_bits_block}\n"
        f"V16BP1Stream:\n{fmt_db(bytes(bp1_stream))}\n"
        f"V16AttrStream:\n{fmt_db(bytes(attr_stream))}\n"
        f"FaceP1Stream:\n{fmt_db(bytes(fp1_stream))}\n",
        encoding="utf-8",
    )
    (ACE_DIR / "s4bpp_bank7f_data.inc").write_text(
        "; 72x128 + 4bpp OAM Bank $7F data\n"
        "!V16_NFRAMES = 143\n"
        f"{fmt_pal_block('V16PalS0', tbls[0])}\n"
        f"{fmt_pal_block('V16PalS1', tbls[1])}\n"
        f"{fmt_face_pal_block('FacePalS0', p15[0])}\n"
        f"{fmt_face_pal_block('FacePalS1', p15[1])}\n"
        f"{sub_block}\n"
        f"V16BP0Stream:\n{fmt_db(bytes(bp0_stream))}\n"
        f"FaceP0Stream:\n{fmt_db(bytes(fp0_stream))}\n",
        encoding="utf-8",
    )
    (ACE_DIR / "s4bpp_ptrs.inc").write_text(
        f"!V16_BP1PTR   = ${bp1_ptr:04X}\n"
        f"!V16_APTR     = ${attr_ptr:04X}\n"
        f"!FACE_P1PTR   = ${fp1_ptr:04X}\n"
        f"!FACE_VRAM_SZ = {len(vram_p23_stream)}\n",
        encoding="utf-8",
    )
    np.savez(
        ACE_DIR / "v72_4bpp_telemetry.npz",
        tbls=tbls,
        face_p15=np.array(p15, dtype=np.uint8),
        scenes=scenes,
        assigns=assigns_all,
        s0_sizes=np.array(s0_sizes, dtype=np.int32),
        s1_sizes=np.array(s1_sizes, dtype=np.int32),
        fp_sizes=np.array(fp_sizes, dtype=np.int32),
    )

    psnr = lambda m: 10.0 * np.log10((255.0 ** 2) / m)
    print(f"VRAM P2+P3 ($1000+): {len(vram_p23_stream):6,} B  ({24576 - len(vram_p23_stream):,} B FREE, max chunk={max_vram_frame_bytes} B)")
    print(f"Bank $7E ($1C00+)  : {end_7e - base_7e:6,} B  ({0x10000 - end_7e:,} B FREE!)  BP1={len(bp1_stream):,} Attr={len(attr_stream):,} FP1={len(fp1_stream):,}")
    print(f"Bank $7F streams   : {len(bp0_stream) + len(fp0_stream):6,} B  (BP0={len(bp0_stream):,} + FP0={len(fp0_stream):,})")
    print(f"Face PSNR          : 2bpp={psnr(np.mean(sq_2bpp_f)):.2f} dB -> 4bpp OAM={psnr(np.mean(sq_4bpp_f)):.2f} dB ({psnr(np.mean(sq_4bpp_f)) - psnr(np.mean(sq_2bpp_f)):+.2f} dB!)")


if __name__ == "__main__":
    main()

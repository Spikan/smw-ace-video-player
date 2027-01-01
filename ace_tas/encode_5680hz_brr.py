"""Self-contained 5,680 Hz mono S-DSP BRR voice audio encoder + contiguous ARAM blob builder.

Encodes a 20.00s source video's audio track to 63,900 B of SNES BRR (Filters 0..3) and writes:
  - ace_tas/s5680_stage1_data.inc (for audio capture / inspection)
  - ace_tas/s5680_aram_blob.bin   (contiguous $0500..$FF9B image: DIR@$0500 + player@$0510 + BRR@$0600)

Usage:
  Place your source video at `input.mp4` (or set SOURCE_VIDEO=/path/to/video.mp4), then run:
      python ace_tas/encode_5680hz_brr.py
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ACE_DIR = ROOT / "ace_tas"

AUDIO_SR = 5680
N_BLOCKS = 7100                                       # 7,100 * 9 = 63,900 B -> 113,600 samples = 20.000s exact
N_SAMPLES = N_BLOCKS * 16                             # 113,600
PITCH_REG = int(round((AUDIO_SR / 32000.0) * 4096.0)) # 727 = $02D7


def resolve_source_video() -> Path:
    env = os.environ.get("SOURCE_VIDEO")
    if env:
        p = Path(env)
        if p.exists():
            return p
    p = ROOT / "input.mp4"
    if p.exists():
        return p
    raise FileNotFoundError("Source video not found. Place `input.mp4` in the repo root or set SOURCE_VIDEO=/path/to/video.mp4.")


def fmt_db(data: bytes, per_line: int = 16) -> list[str]:
    return [
        "    db " + ",".join(f"${b:02X}" for b in data[i : i + per_line])
        for i in range(0, len(data), per_line)
    ]


def encode_brr_mono(samples_i16: np.ndarray, loop: bool = False) -> bytes:
    """Exact S-DSP BRR encoder with Filters 0..3 and 15-bit accumulator wrap guard."""
    rem = len(samples_i16) % 16
    if rem:
        samples_i16 = np.pad(samples_i16, (0, 16 - rem))
    n_blocks = len(samples_i16) // 16
    out = bytearray()
    p1 = p2 = 0

    for bi in range(n_blocks):
        blk = samples_i16[bi * 16 : bi * 16 + 16].astype(np.int32)
        best_err = 10**30
        best_hdr = 0
        best_nib = None
        best_p1 = best_p2 = 0

        for flt in (0, 1, 2, 3):
            for sh in range(12):
                q1, q2 = p1, p2
                nib = []
                err = 0
                ok = True
                for s in blk:
                    s_i = int(s)
                    if flt == 0:
                        pred = 0
                    elif flt == 1:
                        pred = q1 + ((-q1) >> 4)
                    elif flt == 2:
                        pred = (q1 << 1) + ((-((q1 << 1) + q1)) >> 5) - q2 + (q2 >> 4)
                    else:
                        pred = (q1 << 1) + ((-(q1 + (q1 << 2) + (q1 << 3))) >> 6) - q2 + (((q2 << 1) + q2) >> 4)
                    tgt15 = s_i >> 1
                    diff15 = tgt15 - pred
                    if sh == 0:
                        q = max(-8, min(7, diff15 << 1))
                        d = q >> 1
                    else:
                        hs = max(1 << (sh - 1), 1)
                        q = int(round(diff15 / hs))
                        q = max(-8, min(7, q))
                        d = (q << sh) >> 1
                    acc = pred + d
                    if acc > 16383 or acc < -16384:
                        ok = False
                        break
                    q2, q1 = q1, acc
                    e = s_i - (acc << 1)
                    err += e * e
                    nib.append(q & 0xF)
                if ok and err < best_err:
                    best_err = err
                    best_hdr = (sh << 4) | (flt << 2)
                    best_nib = nib
                    best_p1, best_p2 = q1, q2

        if bi == n_blocks - 1:
            best_hdr |= 0x01 | (0x02 if loop else 0x00)
        out.append(best_hdr)
        for i in range(0, 16, 2):
            out.append((best_nib[i] << 4) | best_nib[i + 1])
        p1, p2 = best_p1, best_p2

    return bytes(out)


def build_spc_firmware(dir_page: int, pitch_reg: int) -> bytes:
    """SPC700 firmware with cmd 1=PLAY(KON), cmd 2=PAUSE(V0PITCH=0), cmd 3=RESUME(V0PITCH=pitch)."""
    def emit_dsp(reg: int, val: int) -> list[int]:
        return [0x8F, reg, 0xF2, 0x8F, val, 0xF3]

    c = bytearray()
    c += bytes([0xCD, 0xCF, 0xBD])       # mov x,#$CF; mov sp,x
    c += bytes([0x8F, 0x00, 0x00])       # mov $00,#$00
    c += bytes([0x8F, 0x00, 0xF4])       # mov $F4,#$00
    for r, v in [
        (0x6C, 0x20), (0x0C, 0x7F), (0x1C, 0x7F), (0x2C, 0x00), (0x3C, 0x00),
        (0x4C, 0x00), (0x5C, 0xFF), (0x2D, 0x00), (0x3D, 0x00), (0x4D, 0x00),
        (0x5D, dir_page), (0x7D, 0x00), (0x5C, 0x00),
        (0x00, 0x7F), (0x01, 0x7F),
        (0x02, pitch_reg & 0xFF), (0x03, (pitch_reg >> 8) & 0xFF),
        (0x04, 0x00), (0x05, 0x8F), (0x06, 0xE0),
    ]:
        c += bytes(emit_dsp(r, v))

    loop_off = len(c)
    c += bytes([0xE4, 0xF4, 0x64, 0x00, 0xF0, 0xFA, 0xC4, 0x00, 0xE4, 0xF5])
    c += bytes([0x68, 0x01])
    bne2 = len(c); c += bytes([0xD0, 0x00])
    c += bytes(emit_dsp(0x02, pitch_reg & 0xFF))
    c += bytes(emit_dsp(0x03, (pitch_reg >> 8) & 0xFF))
    c += bytes(emit_dsp(0x5C, 0x00))
    c += bytes(emit_dsp(0x4C, 0x01))
    bra_ack1 = len(c); c += bytes([0x2F, 0x00])

    c[bne2 + 1] = len(c) - (bne2 + 2)
    c += bytes([0x68, 0x02])
    bne3 = len(c); c += bytes([0xD0, 0x00])
    c += bytes(emit_dsp(0x02, 0x00))
    c += bytes(emit_dsp(0x03, 0x00))
    bra_ack2 = len(c); c += bytes([0x2F, 0x00])

    c[bne3 + 1] = len(c) - (bne3 + 2)
    c += bytes([0x68, 0x03])
    bne_ack = len(c); c += bytes([0xD0, 0x00])
    c += bytes(emit_dsp(0x02, pitch_reg & 0xFF))
    c += bytes(emit_dsp(0x03, (pitch_reg >> 8) & 0xFF))

    ack = len(c)
    c[bra_ack1 + 1] = ack - (bra_ack1 + 2)
    c[bra_ack2 + 1] = ack - (bra_ack2 + 2)
    c[bne_ack + 1] = ack - (bne_ack + 2)
    c += bytes([0xE4, 0x00, 0xC4, 0xF4])
    c += bytes([0x2F, (loop_off - (len(c) + 2)) & 0xFF])
    return bytes(c)


def main() -> None:
    video_path = resolve_source_video()
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(video_path),
        "-ac", "1", "-ar", str(AUDIO_SR),
        "-af", "highpass=f=110,lowpass=f=2700,dynaudnorm=f=120:g=11:p=0.92",
        "-f", "s16le", "-",
    ])
    pcm = np.frombuffer(raw, dtype=np.int16)
    if len(pcm) >= N_SAMPLES:
        pcm = pcm[:N_SAMPLES]
    else:
        pcm = np.pad(pcm, (0, N_SAMPLES - len(pcm)))

    brr = encode_brr_mono(pcm, loop=False)
    assert len(brr) == N_BLOCKS * 9 == 63900

    # 1. Write s5680_stage1_data.inc (DIR=$02 for standalone audio capture)
    spc_code_02 = build_spc_firmware(dir_page=0x02, pitch_reg=PITCH_REG)
    inc = (
        f"; Stage 1 5,680 Hz BRR audio: {len(spc_code_02)} B player + {len(brr)} B BRR (@$0600..${0x0600+len(brr):04X})\n"
        f"S1SPCCode:\n" + "\n".join(fmt_db(spc_code_02)) + "\n"
        f"S1BRR:\n" + "\n".join(fmt_db(brr)) + "\n"
    )
    (ACE_DIR / "s5680_stage1_data.inc").write_text(inc, encoding="utf-8")

    # 2. Write contiguous ARAM blob ($0500..$FF9B = 64,156 B) for Stage 1 custom $0400 uploader!
    spc_code_05 = build_spc_firmware(dir_page=0x05, pitch_reg=PITCH_REG)
    blob = bytearray(0x100)
    blob[0:4] = bytes([0x00, 0x06, 0x00, 0x06])       # DIR entry 0 at $0500 -> sample at $0600
    blob[0x10 : 0x10 + len(spc_code_05)] = spc_code_05
    blob.extend(brr)
    assert len(blob) == 64156
    (ACE_DIR / "s5680_aram_blob.bin").write_bytes(blob)
    print(f"5,680 Hz BRR: {len(brr):,} B, pitch=${PITCH_REG:04X} -> saved s5680_stage1_data.inc & s5680_aram_blob.bin ({len(blob):,} B)")


if __name__ == "__main__":
    main()

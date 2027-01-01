"""Assemble & splice the 10.02 FPS (200f) + 3-Block VRAM 4bpp OAM 4-Stage Real-ACE movie:
  ace_tas/saiyanfeld_real_ace_10fps_4bpp.lsmv
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ACE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ACE_DIR))
from build_real_ace_lsmv import BLANK, SRC_LSMV, asar_build, emit_8b_payload, pack_8bytes

OUT_LSMV = ACE_DIR / "saiyanfeld_real_ace_10fps_4bpp.lsmv"


def main() -> None:
    s3_bin, s3_sym = ACE_DIR / "s10_stage3.bin", ACE_DIR / "s10_stage3.sym"
    asar_build(ACE_DIR / "saiyanfeld_10fps_stage3.asm", s3_bin, s3_sym)
    s3_bytes = s3_bin.read_bytes()
    assert len(s3_bytes) <= 65536, f"Stage 3 overflow: {len(s3_bytes)} B"
    print(f"Stage 3  ($7F player+BP0)     : {len(s3_bytes):6,} B  ({65536 - len(s3_bytes):,} B free!)")

    s2b_bin, s2b_sym = ACE_DIR / "s10_stage2b.bin", ACE_DIR / "s10_stage2b.sym"
    asar_build(ACE_DIR / "saiyanfeld_10fps_stage2b.asm", s2b_bin, s2b_sym, [f"-DS3_LEN={len(s3_bytes)}"])
    s2b_bytes = s2b_bin.read_bytes()
    assert len(s2b_bytes) <= 65536, f"Stage 2B overflow: {len(s2b_bytes)} B"
    print(f"Stage 2B ($7E BP1+Attr+FP1)   : {len(s2b_bytes):6,} B  ({65536 - len(s2b_bytes):,} B free!)")

    s2a_bin, s2a_sym = ACE_DIR / "s10_stage2a.bin", ACE_DIR / "s10_stage2a.sym"
    asar_build(ACE_DIR / "saiyanfeld_10fps_stage2a.asm", s2a_bin, s2a_sym, [f"-DS2B_LEN={len(s2b_bytes)}"])
    s2a_bytes = s2a_bin.read_bytes()
    assert len(s2a_bytes) <= 65536, f"Stage 2A overflow: {len(s2a_bytes)} B"
    print(f"Stage 2A (3-blk VRAM FP023)   : {len(s2a_bytes):6,} B")

    s1_bin, s1_sym = ACE_DIR / "s10_stage1.bin", ACE_DIR / "s10_stage1.sym"
    asar_build(ACE_DIR / "saiyanfeld_5680_stage1.asm", s1_bin, s1_sym, [f"-DS2_LEN={len(s2a_bytes)}"])
    s1_bytes = s1_bin.read_bytes()
    assert len(s1_bytes) <= 65536, f"Stage 1 overflow: {len(s1_bytes)} B"
    print(f"Stage 1  (5,680 Hz SPC ARAM)  : {len(s1_bytes):6,} B  ({65536 - len(s1_bytes):,} B free!)")

    bl_bin, bl_sym = ACE_DIR / "s10_boot.bin", ACE_DIR / "s10_boot.sym"
    asar_build(ACE_DIR / "bootloader_ntsc_8b.asm", bl_bin, bl_sym, [f"-DPAYLOAD_LEN={len(s1_bytes)}"])
    bl_bytes = bl_bin.read_bytes()
    print(f"Bootloader (92 B)             : {len(bl_bytes):6,} B")

    tot = len(bl_bytes) + len(s1_bytes) + len(s2a_bytes) + len(s2b_bytes) + len(s3_bytes)
    print(f"TOTAL 4-STAGE PAYLOAD         : {tot:6,} B ({tot/1024:.2f} KB)")

    with zipfile.ZipFile(SRC_LSMV, "r") as zin:
        src_entries = {name: zin.read(name) for name in zin.namelist()}
    src_lines = src_entries["input"].decode("utf-8").splitlines()
    out_lines = list(src_lines[:2504])

    for i, b in enumerate(bl_bytes):
        addr = 0x1F00 + i
        out_lines.append(pack_8bytes(bytes([0xEA, 0xA9, b, 0x64, 0x10, 0xCB, 0x80, 0xF8])))
        out_lines.append(pack_8bytes(bytes([0x8D, addr & 0xFF, addr >> 8, 0x64, 0x10, 0xCB, 0x80, 0xF8])))
    boot_jump_line = len(out_lines)
    out_lines.append(pack_8bytes(bytes([0x5C, 0x00, 0x1F, 0x7E, 0xEA, 0xCB, 0x80, 0xF8])))

    for _ in range(10):
        out_lines.append(BLANK)
    s1_start, s1_end = emit_8b_payload(out_lines, s1_bytes)
    for _ in range(160):
        out_lines.append(BLANK)
    s2a_start, s2a_end = emit_8b_payload(out_lines, s2a_bytes)
    for _ in range(30):
        out_lines.append(BLANK)
    s2b_start, s2b_end = emit_8b_payload(out_lines, s2b_bytes)
    for _ in range(30):
        out_lines.append(BLANK)
    s3_start, s3_end = emit_8b_payload(out_lines, s3_bytes)
    for _ in range(1260):
        out_lines.append(BLANK)

    import hashlib
    src_entries["input"] = ("\n".join(out_lines) + "\n").encode("utf-8")
    src_entries["authors"] = (
        "Grickus AI|grickusai (ACE video payload)\n"
        "CEB|Doomsday31415 (3989M ACE setup)\n"
        "Bruno Visnadi|BrunoVisnadi (3989M ACE setup)\n"
        "Julian N.|Masterjun (3989M ACE setup)\n"
    ).encode("utf-8")
    src_entries["projectid"] = hashlib.sha1(b"grickusai-smw-ace-10fps-4bpp-v1").hexdigest().encode("utf-8")
    src_entries["rerecords"] = b"0"
    with zipfile.ZipFile(OUT_LSMV, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in src_entries.items():
            zout.writestr(name, data)

    man = {
        "mode": "10fps_72x128_4bpp",
        "boot_len": len(bl_bytes),
        "s1_len": len(s1_bytes),
        "s2a_len": len(s2a_bytes),
        "s2b_len": len(s2b_bytes),
        "s3_len": len(s3_bytes),
        "boot_pump_start": 2504,
        "boot_jump_line": boot_jump_line,
        "s1_start": s1_start, "s1_end": s1_end,
        "s2a_start": s2a_start, "s2a_end": s2a_end,
        "s2b_start": s2b_start, "s2b_end": s2b_end,
        "s3_start": s3_start, "s3_end": s3_end,
        "play_start": s3_end + 4,
        "total_frames": len(out_lines),
        "hw_upload_seconds": round((s3_end - 2504) / 60.0988139, 1),
    }
    (ACE_DIR / "saiyanfeld_10fps_manifest.json").write_text(json.dumps(man, indent=2), encoding="utf-8")
    print(f"Saved {OUT_LSMV.name}: {len(out_lines):,} frames ({OUT_LSMV.stat().st_size:,} B), hw_upload={man['hw_upload_seconds']}s")


if __name__ == "__main__":
    main()

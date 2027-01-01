"""Build the 100% genuine, zero-poke, real-hardware-reproducible NTSC Saiyanfeld SMW ACE movie!

Assembles:
  - bootloader_ntsc_8b.asm      (8-B/frame multitap16 auto-joypad loader -> $7E:1F00)
  - saiyanfeld_ntsc_stage1.asm  (5,040 Hz BRR audio -> SPC700 ARAM + Stage 2 8-B/f recv)
  - saiyanfeld_ntsc_stage2.asm  (SMW Mario OAM + Bank $7E bp1/8-pal + Stage 3 8-B/f recv)
  - saiyanfeld_ntsc_stage3.asm  (NTSC 60.0988 Hz 8/9-cadence player + Yoshi's Island + subs)

Splices directly onto TASVideos 3989M frames 0..2503 (verified on real SNES hardware!)
to produce `ace_tas/saiyanfeld_real_ace.lsmv` — ZERO WRAM pokes, ZERO ROM modifications!
"""
from __future__ import annotations

import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ACE_DIR = ROOT / "ace_tas"
ASAR = ROOT / "tools" / "asar" / "asar.exe"
SRC_LSMV = ACE_DIR / "3989M.lsmv"
OUT_LSMV = ACE_DIR / "saiyanfeld_real_ace.lsmv"
BTNS = "BYsSudlrAXLR0123"

import re


def parse_syms(sym_path: Path) -> dict[str, int]:
    syms: dict[str, int] = {}
    for ln in sym_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"([0-9A-Fa-f]{2}):([0-9A-Fa-f]{4})\s+(\S+)", ln.strip())
        if m:
            syms[m.group(3)] = (int(m.group(1), 16) << 16) | int(m.group(2), 16)
    return syms


def encode_word(w: int) -> str:
    return "".join(BTNS[i] if (w & (1 << (15 - i))) else "." for i in range(16))


def pack_8bytes(b: bytes) -> str:
    assert len(b) == 8
    # lsnes multitap16 layout -> SNES auto-joypad registers $4218..$421F:
    #   $4218/$4219 = slot 1 (P1a)
    #   $421A/$421B = slot 5 (P2a)
    #   $421C/$421D = slot 2 (P1b)
    #   $421E/$421F = slot 6 (P2b)
    w_p1a = b[0] | (b[1] << 8)
    w_p2a = b[2] | (b[3] << 8)
    w_p1b = b[4] | (b[5] << 8)
    w_p2b = b[6] | (b[7] << 8)
    slots = [
        encode_word(w_p1a), encode_word(w_p1b), "." * 16, "." * 16,
        encode_word(w_p2a), encode_word(w_p2b), "." * 16, "." * 16,
    ]
    return "F. 0 0|" + "|".join(slots)


BLANK = "F. 0 0|" + "|".join(["." * 16] * 8)
SYNC_FRAME = pack_8bytes(bytes([0x5A, 0xA5, 0, 0, 0, 0, 0, 0]))


def asar_build(asm: Path, out_bin: Path, sym_path: Path, defines: list[str] | None = None) -> dict[str, int]:
    out_bin.write_bytes(b"")
    cmd = [str(ASAR), "--no-title-check"]
    if defines:
        cmd.extend(defines)
    cmd.extend(["--symbols=wla", f"--symbols-path={sym_path}", str(asm), str(out_bin)])
    subprocess.run(cmd, cwd=ACE_DIR, check=True)
    return parse_syms(sym_path)


def emit_8b_payload(out_lines: list[str], payload: bytes) -> tuple[int, int]:
    out_lines.append(SYNC_FRAME)
    start = len(out_lines)
    n = len(payload)
    for i in range(0, n, 8):
        chunk = payload[i : i + 8]
        if len(chunk) < 8:
            chunk = chunk + bytes(8 - len(chunk))
        out_lines.append(pack_8bytes(chunk))
    end = len(out_lines)
    return start, end


def main() -> None:
    # Pass 1: Stage 2 offsets in Bank $7E
    s2_tmp = ACE_DIR / "ntsc_s2_tmp.bin"
    s2_sym = ACE_DIR / "ntsc_s2.sym"
    syms2 = asar_build(ACE_DIR / "saiyanfeld_ntsc_stage2.asm", s2_tmp, s2_sym, ["-DS3_LEN=100"])
    data_base = syms2["V16Bank7EData"]
    bp1_7e = 0x1480 + (syms2["V16BP1Stream"] - data_base)
    aptr_7e = 0x1480 + (syms2["V16AttrMap"] - data_base)
    print(f"Bank $7E offsets: SceneBits=$1480, BP1Stream=${bp1_7e:04X}, AttrMap=${aptr_7e:04X}")

    # Stage 3 (Bank $7F player + bp0)
    s3_full = ACE_DIR / "ntsc_s3_full.bin"
    s3_sym = ACE_DIR / "ntsc_s3.sym"
    syms3 = asar_build(
        ACE_DIR / "saiyanfeld_ntsc_stage3.asm", s3_full, s3_sym,
        [f"-DV16_BP1PTR={bp1_7e}", f"-DV16_APTR={aptr_7e}"],
    )
    s3_len = syms3["S3PayloadEnd"]
    s3_payload = s3_full.read_bytes()[:s3_len]
    (ACE_DIR / "saiyanfeld_ntsc_stage3.bin").write_bytes(s3_payload)
    s3_full.unlink(missing_ok=True)
    print(f"Stage 3 NTSC Bank $7F: {s3_len:,} B ({s3_len/1024:.2f} KB) | FREE={65536 - s3_len:,} B")
    assert s3_len <= 65536

    # Stage 2 (final with exact S3_LEN)
    syms2 = asar_build(ACE_DIR / "saiyanfeld_ntsc_stage2.asm", s2_tmp, s2_sym, [f"-DS3_LEN={s3_len}"])
    s2_len = syms2["S2PayloadEnd"]
    s2_payload = s2_tmp.read_bytes()[:s2_len]
    (ACE_DIR / "saiyanfeld_ntsc_stage2.bin").write_bytes(s2_payload)
    s2_tmp.unlink(missing_ok=True)
    print(f"Stage 2 NTSC Bank $7E: {s2_len:,} B ({s2_len/1024:.2f} KB)")

    # Stage 1 (ARAM BRR + Stage 2 8-B/f recv)
    s1_full = ACE_DIR / "ntsc_s1_full.bin"
    s1_sym = ACE_DIR / "ntsc_s1.sym"
    syms1 = asar_build(ACE_DIR / "saiyanfeld_ntsc_stage1.asm", s1_full, s1_sym, [f"-DS2_LEN={s2_len}"])
    s1_len = syms1["S1PayloadEnd"]
    s1_payload = s1_full.read_bytes()[:s1_len]
    (ACE_DIR / "saiyanfeld_ntsc_stage1.bin").write_bytes(s1_payload)
    s1_full.unlink(missing_ok=True)
    print(f"Stage 1 NTSC ARAM    : {s1_len:,} B ({s1_len/1024:.2f} KB)")

    # Bootloader (8-B/f multitap16 -> Stage 1)
    boot_full = ACE_DIR / "ntsc_boot_full.bin"
    boot_sym = ACE_DIR / "ntsc_boot.sym"
    symsb = asar_build(ACE_DIR / "bootloader_ntsc_8b.asm", boot_full, boot_sym, [f"-DPAYLOAD_LEN={s1_len}"])
    boot_payload = boot_full.read_bytes()
    boot_len = len(boot_payload)
    (ACE_DIR / "bootloader_ntsc_8b.bin").write_bytes(boot_payload)
    boot_full.unlink(missing_ok=True)
    tot = boot_len + s1_len + s2_len + s3_len
    print(f"Bootloader 8B/f      : {boot_len:,} B | GRAND TOTAL = {tot:,} B ({tot/1024:.2f} KB)")

    # Build the complete .lsmv movie starting from 3989M lines 0..2503!
    with zipfile.ZipFile(SRC_LSMV) as zin:
        items = {n: zin.read(n) for n in zin.namelist()}

    base_lines = items["input"].decode("utf-8").splitlines()
    out_lines = list(base_lines[:2504])

    # Phase 1: Controller-register bootstrap (2 frames/byte, idempotent, STZ $10!)
    boot_pump_start = len(out_lines)
    for i, byte in enumerate(boot_payload):
        addr = 0x1F00 + i
        out_lines.append(pack_8bytes(bytes([0xEA, 0xA9, byte, 0x64, 0x10, 0xCB, 0x80, 0xF8])))
        out_lines.append(pack_8bytes(bytes([0x8D, addr & 0xFF, (addr >> 8) & 0xFF, 0x64, 0x10, 0xCB, 0x80, 0xF8])))
    boot_jump_line = len(out_lines)
    out_lines.append(pack_8bytes(bytes([0x5C, 0x00, 0x1F, 0x7E, 0xEA, 0xCB, 0x80, 0xF8])))
    out_lines.extend([BLANK] * 10)

    # Phase 2: Stage 1 upload (8 B/frame -> $7F:0000+, then ARAM upload!)
    s1_start, s1_end = emit_8b_payload(out_lines, s1_payload)
    # Wait 140 blank frames for SPC700 IPL upload (measured 101 frames on bsnes v085!)
    out_lines.extend([BLANK] * 140)

    # Phase 3: Stage 2 upload (8 B/frame -> $7F:0000+, then Mario OAM + mvn -> $7E:1480)
    s2_start, s2_end = emit_8b_payload(out_lines, s2_payload)
    out_lines.extend([BLANK] * 30)

    # Phase 4: Stage 3 upload (8 B/frame -> $7F:0000+, then live NTSC playback!)
    s3_start, s3_end = emit_8b_payload(out_lines, s3_payload)
    play_start = s3_end + 4
    out_lines.extend([BLANK] * 1260)  # ~21.0s @ 60.0988 Hz (full 20.0s video + audio!)

    items["input"] = ("\n".join(out_lines) + "\n").encode("utf-8")
    with zipfile.ZipFile(OUT_LSMV, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in items.items():
            zout.writestr(name, data)

    manifest = {
        "rom_sha256": "0838e531fe22c077528febe14cb3ff7c492f1f5fa8de354192bdff7137c27f5b",
        "rom_crc32": "B19ED489",
        "boot_len": boot_len, "s1_len": s1_len, "s2_len": s2_len, "s3_len": s3_len,
        "boot_pump_start": boot_pump_start, "boot_jump_line": boot_jump_line,
        "s1_start": s1_start, "s1_end": s1_end,
        "s2_start": s2_start, "s2_end": s2_end,
        "s3_start": s3_start, "s3_end": s3_end,
        "play_start": play_start, "total_frames": len(out_lines),
        "hw_upload_seconds": round((s3_end - boot_pump_start) / 60.0988139, 1),
    }
    (ACE_DIR / "saiyanfeld_real_ace_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nWrote {OUT_LSMV.name}: {len(out_lines):,} total frames ({OUT_LSMV.stat().st_size:,} B zipped)")
    print(f"  Real-SNES upload time (8 B/frame multitap16): {manifest['hw_upload_seconds']}s ({manifest['hw_upload_seconds']/60:.2f} min!)")
    print(f"  Line milestones: boot_jump={boot_jump_line}, s1={s1_start}..{s1_end}, s2={s2_start}..{s2_end}, s3={s3_start}..{s3_end}, play={play_start}..{len(out_lines)}")


if __name__ == "__main__":
    main()

"""Capture genuine 32,040 Hz S-DSP stereo int16 PCM of our 5,680 Hz BRR audio (`s5680_stage1_data.inc`)
using `snes9x_libretro` via a minimal standalone SPC player ROM (for exact synced audio in MP4 renders).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ACE_DIR = ROOT / "ace_tas"
sys.path.insert(0, str(ROOT))

from snes_emu import SNESEmu

ASM = r"""
lorom
org $008000
Reset:
    sei : clc : xce
    rep #$10 : sep #$20
    lda #$00 : pha : plb
    rep #$20 : lda #$01FF : tcs : lda #$0000 : tcd : sep #$20
    lda #$80 : sta $2100

    ; Wait for SPC700 IPL ROM ($AA, $BB)
.wi:
    lda $2140 : cmp #$AA : bne .wi
    lda $2141 : cmp #$BB : bne .wi
    lda #$CC : sta $0A

    ; Upload DIR ($0600, $0600) -> $0200
    lda #$00 : sta $2142 : lda #$02 : sta $2143
    rep #$20 : lda.w #S1Dir : sta $00 : lda.w #4 : sta $02 : sep #$20
    lda #$00 : sta $04
    jsr Upload

    ; Upload S1SPCCode (209 B) -> $0300
    lda #$00 : sta $2142 : lda #$03 : sta $2143
    rep #$20 : lda.w #S1SPCCode : sta $00 : lda.w #209 : sta $02 : sep #$20
    lda #$00 : sta $04
    jsr Upload

    ; Upload 63,900 B BRR from Banks $01:$8000 (32,768 B) + $02:$8000 (31,132 B) -> ARAM $0600..$FF9B
    rep #$20 : lda.w #$0600 : sta $06 : sep #$20
    lda #$01 : sta $04
    rep #$20 : lda.w #$8000 : sta $00 : lda.w #32768 : sta $0C : sep #$20
    jsr UploadBig
    lda #$02 : sta $04
    rep #$20 : lda.w #$8000 : sta $00 : lda.w #31132 : sta $0C : sep #$20
    jsr UploadBig

    ; Jump SPC700 to $0300 and wait for $2140 == 0
    lda #$00 : sta $2142 : lda #$03 : sta $2143
    lda #$00 : sta $2141
    lda $0A : sta $2140
.wb:
    lda $2140 : bne .wb

    ; Trigger play command ($01) on sequence 1!
    lda #$01 : sta $2141
    lda #$01 : sta $2140
.wp:
    lda $2140 : cmp #$01 : bne .wp
.halt:
    wai
    bra .halt

UploadBig:
.bl:
    rep #$20
    lda $0C : beq .bd
    cmp.w #128 : bcc .blast
    lda.w #128
.blast:
    sta $02
    lda $06
    sep #$20
    sta $2142 : xba : sta $2143
    jsr Upload
    rep #$20
    lda $00 : clc : adc $02 : sta $00
    lda $06 : clc : adc $02 : sta $06
    lda $0C : sec : sbc $02 : sta $0C
    sep #$20
    bra .bl
.bd:
    sep #$20 : rts

Upload:
    lda #$01 : sta $2141
    lda $0A : sta $2140
.ack:
    cmp $2140 : bne .ack
    stz $08
    ldy.w #0
    lda $04 : pha : plb
.lp:
    lda ($00),y : sta $002141
    lda $08 : sta $002140
.w:
    cmp $002140 : bne .w
    inc $08 : iny : cpy $02 : bcc .lp
    lda #$00 : pha : plb
    lda $08 : clc : adc #$02 : bne .knz : inc
.knz:
    sta $0A : rts

S1Dir:
    dw $0600, $0600
incsrc "s5680_spc_only.inc"

org $00FFC0
    db "AUDIO5680            "
    db $20, $00, $09, $00, $00, $00, $00, $00
    dw $0000, $FFFF
org $00FFFC
    dw Reset
org $018000
    incbin "s5680_brr_lo.bin"
org $028000
    incbin "s5680_brr_hi.bin"
"""


def main() -> None:
    import re
    inc = (ACE_DIR / "s5680_stage1_data.inc").read_text(encoding="utf-8")
    spc_part, brr_part = inc.split("S1BRR:")
    (ACE_DIR / "s5680_spc_only.inc").write_text(spc_part, encoding="utf-8")
    brr = bytes(int(h, 16) for h in re.findall(r"\$([0-9A-Fa-f]{2})", brr_part))
    assert len(brr) == 63900, f"Expected 63900 B BRR, got {len(brr)}"
    (ACE_DIR / "s5680_brr_lo.bin").write_bytes(brr[:32768])
    (ACE_DIR / "s5680_brr_hi.bin").write_bytes(brr[32768:])

    asm_p = ACE_DIR / "tmp_cap_5680.asm"
    sfc_p = ACE_DIR / "tmp_cap_5680.sfc"
    asm_p.write_text(ASM, encoding="utf-8")
    asar = ROOT / "tools" / "asar" / "asar.exe"
    subprocess.check_call([str(asar), str(asm_p), str(sfc_p)])

    emu = SNESEmu(rom_path=sfc_p)
    try:
        sr = int(round(emu.sample_rate))
        emu.record_audio = True
        emu.audio_chunks.clear()
        for _ in range(1380):
            emu.tick(1)
        emu.record_audio = False
        raw = b"".join(emu.audio_chunks)
        pcm = np.frombuffer(raw, dtype=np.int16).reshape(-1, 2)
    finally:
        emu.close()

    # Trim leading silence before S-DSP triggers
    nz = np.where(np.abs(pcm).max(axis=1) > 120)[0]
    assert len(nz) > 0, "Captured 5,680 Hz audio is silent!"
    play_pcm = pcm[nz[0]:].copy()
    spf = sr / 60.0988139
    need = int(round(1210 * spf))
    if len(play_pcm) < need:
        play_pcm = np.concatenate([play_pcm, np.zeros((need - len(play_pcm), 2), dtype=np.int16)], axis=0)
    else:
        play_pcm = play_pcm[:need]
    np.savez(ACE_DIR / "audio_play_5680_ntsc.npz", sr=sr, pcm=play_pcm)
    print(f"Saved audio_play_5680_ntsc.npz: sr={sr}, samples={len(play_pcm):,} ({len(play_pcm)/sr:.2f}s), peak={int(np.max(np.abs(play_pcm)))}, lead_trim={nz[0]}")

    for p in [asm_p, sfc_p, ACE_DIR / "s5680_spc_only.inc", ACE_DIR / "s5680_brr_lo.bin", ACE_DIR / "s5680_brr_hi.bin"]:
        p.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

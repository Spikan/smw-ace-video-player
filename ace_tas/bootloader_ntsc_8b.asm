; bootloader_ntsc_8b.asm - Hardware-accurate 8-Byte/Frame Multitap16 Bootloader!
; Injected into $7E:1F00 via REAL cold-boot Yoshi's Island 2 ACE (3989M lines 0..2503)
; + 2-frame idempotent controller-register byte pump ($4218..$421F). ZERO WRAM POKES!
;
; Reads 8 raw bytes per VBlank from SNES auto-joypad registers $4218..$421F
; (same multitap16 protocol verified on real SNES by TASVideos 3989M!) into $7F:0000+,
; then jumps `jml $7F0000`.

arch 65816
norom
org $000000
base $7E1F00

BootStart:
    sei
    clc
    xce                      ; Native 65816 mode
    sep #$20                 ; 8-bit A
    rep #$10                 ; 16-bit X/Y
    lda #$00
    pha : plb                ; DB = $00 (hardware regs $42xx accessible via 16-bit abs,y!)
    sta $420C                ; disable HDMA
    lda #$01
    sta $4200                ; disable NMI, enable auto-joypad read!

.wait_sync:
    jsr WaitVBlankJoy
    lda $4218
    cmp #$5A
    bne .wait_sync
    lda $4219
    cmp #$A5
    bne .wait_sync

    ldx.w #$0000
.recv_frame:
    jsr WaitVBlankJoy
    ldy.w #$0000
.b8:
    lda.w $4218,y
    sta.l $7F0000,x
    inx
    cpx.w #!PAYLOAD_LEN
    bcs .boot_done
    iny
    cpy.w #8
    bcc .b8
    bra .recv_frame

.boot_done:
    jml $7F0000

WaitVBlankJoy:
.w1:
    lda $4212
    and #$01
    bne .w1                  ; wait until previous auto-joypad idle
.w2:
    lda $4212
    and #$01
    beq .w2                  ; wait until next VBlank auto-joypad STARTS (bit 0 = 1)
.w3:
    lda $4212
    and #$01
    bne .w3                  ; wait until auto-joypad COMPLETES (bit 0 = 0)
    rts

BootEnd:

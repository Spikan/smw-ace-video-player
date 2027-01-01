; saiyanfeld_857_stage2a.asm - Stage 2A Real-ACE Loader (46.4 KB 4bpp Face P0+P2+P3 -> 3 S-PPU VRAM blocks!)
;   Block 0: VRAM $1000..$3FFF (24 KB)
;   Block 1: VRAM $4C00..$5FFF (10 KB)
;   Block 2: VRAM $6800..$7FFF (12 KB)

arch 65816
norom
org $000000
base $7F0000

S2AEntry:
    sei : clc : xce
    rep #$10 : sep #$20
    lda #$7F : pha : plb
    rep #$20 : lda #$01FF : tcs : lda #$0000 : tcd : sep #$20
    lda #$00 : sta $00420C : sta $004200
    lda #$80 : sta $002100

    lda #$80 : sta $002115
    lda #$01 : sta $004300
    lda #$18 : sta $004301
    lda #$7F : sta $004304

    ; DMA Block 0 -> VRAM $0880 ($0880..$3FFF = 27.75 KB!)
    rep #$20
    lda.w #$0880 : sta $002116
    lda.w #FaceVramB0 : sta $004302
    lda.w #(FaceVramB1-FaceVramB0) : sta $004305
    sep #$20
    lda #$01 : sta $00420B

    ; DMA Block 1 -> VRAM $4C00
    rep #$20
    lda.w #$4C00 : sta $002116
    lda.w #FaceVramB1 : sta $004302
    lda.w #(FaceVramB2-FaceVramB1) : sta $004305
    sep #$20
    lda #$01 : sta $00420B

    ; DMA Block 2 -> VRAM $6800
    rep #$20
    lda.w #$6800 : sta $002116
    lda.w #FaceVramB2 : sta $004302
    lda.w #(S2APayloadEnd-FaceVramB2) : sta $004305
    sep #$20
    lda #$01 : sta $00420B

    ; Copy 8-B/frame receiver to $7E:0200 and receive Stage 2B into $7F:0000+
    ldx.w #0
.cpr:
    lda S2BRecvCode,x : sta.l $7E0200,x
    inx : cpx.w #S2BRecvEnd-S2BRecvCode : bcc .cpr
    jml $7E0200

S2BRecvCode:
    sei : clc : xce : rep #$10 : sep #$20
    lda #$00 : pha : plb
    sta $420C
    lda #$01 : sta $4200
.wsync:
.wv0a: lda $4212 : and #$01 : bne .wv0a
.wv0b: lda $4212 : and #$01 : beq .wv0b
.wv0c: lda $4212 : and #$01 : bne .wv0c
    lda $4218 : cmp #$5A : bne .wsync
    lda $4219 : cmp #$A5 : bne .wsync

    ldx.w #0
.rx:
.wv1a: lda $4212 : and #$01 : bne .wv1a
.wv1b: lda $4212 : and #$01 : beq .wv1b
.wv1c: lda $4212 : and #$01 : bne .wv1c
    ldy.w #0
.b8:
    lda.w $4218,y
    sta.l $7F0000,x
    inx
    cpx.w #!S2B_LEN
    bcs .done
    iny
    cpy.w #8
    bcc .b8
    bra .rx
.done:
    jml $7F0000
S2BRecvEnd:

incsrc "s10_vram_data.inc"
S2APayloadEnd:

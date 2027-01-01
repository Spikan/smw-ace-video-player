; saiyanfeld_857_stage2b.asm - Stage 2B Real-ACE Loader (8.57 FPS BP1 + AttrLZ + FaceP1 -> $7E:1C00)

arch 65816
norom
org $000000
base $7F0000

S2BEntry:
    sei : clc : xce
    rep #$10 : sep #$20
    lda #$7F : pha : plb
    rep #$20 : lda #$01FF : tcs : lda #$0000 : tcd : sep #$20
    lda #$00 : sta $00420C : sta $004200
    lda #$80 : sta $002100

    jsr InitSMWMarioOAM

    rep #$30
    ldx.w #V16Bank7EData
    ldy.w #$1C00
    lda.w #S2BPayloadEnd-V16Bank7EData-1
    mvn $7E, $7F
    sep #$20
    lda #$7F : pha : plb

    ldx.w #0
.cpr:
    lda S3RecvCode,x : sta.l $7E0200,x
    inx : cpx.w #S3RecvEnd-S3RecvCode : bcc .cpr
    jml $7E0200

InitSMWMarioOAM:
    lda #$80 : sta $002115
    rep #$20 : lda.w #$6000 : sta $002116 : sep #$20
    ldx.w #0
.cv: lda #$00 : sta $002118 : sta $002119 : inx : cpx.w #$0800 : bcc .cv
    ldx.w #0
.mt:
    rep #$20
    lda MarioTbl,x : sta $002116
    lda MarioTbl+2,x : sta $004302
    lda.w #$0040 : sta $004305
    sep #$20
    lda #$01 : sta $004300 : lda #$18 : sta $004301
    lda #$7E : sta $004304 : lda #$01 : sta $00420B
    inx : inx : inx : inx : cpx.w #24 : bcc .mt
    rts

MarioTbl:
    dw $6000, $3600
    dw $6100, $3C40
    dw $6200, $3E40
    dw $6020, $3600
    dw $6120, $3800
    dw $6220, $3A00

S3RecvCode:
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
    cpx.w #!S3_LEN
    bcs .done
    iny
    cpy.w #8
    bcc .b8
    bra .rx
.done:
    jml $7F0000
S3RecvEnd:

V16Bank7EData:
incsrc "s10_bank7e_data.inc"
S2BPayloadEnd:

; saiyanfeld_5680_stage1.asm - Stage 1 Real-ACE Loader (63,900 B @ 5,680 Hz BRR -> SPC700 ARAM $0600..$FF9B!)
; Installs a 51-byte custom SPC700 uploader at ARAM $0400 via SMW's $0550 trampoline, immediately
; disables S-DSP echo writes ($6C=$20) + clears P flag, then streams contiguous $0500..$FF9B (64,156 B:
; DIR@$0500 + S1SPCCode@$0510 + 63,900 B BRR@$0600..$FF9B) and jumps cleanly to $0510!

arch 65816
norom
org $000000
base $7F0000

!S1_BLOB_LEN = 64156
!DP_PTR  = $00
!DP_LEN  = $02
!DP_IDX  = $08
!DP_KICK = $0A

S1Entry:
    sei : clc : xce
    rep #$10 : sep #$20
    lda #$7F : pha : plb
    rep #$20 : lda #$01FF : tcs : lda #$0000 : tcd : sep #$20
    lda #$00 : sta $00420C : sta $004200
    lda #$80 : sta $002100

    ; Drop SMW sound driver into its built-in uploader
    lda #$FF : sta $002141
.wi:
    lda $002140 : cmp #$AA : bne .wi
    lda $002141 : cmp #$BB : bne .wi
    lda #$CC : sta !DP_KICK

    ; Block 1: Custom 51-byte SPC700 uploader -> ARAM $0400..$0432
    lda #$00 : sta $002142 : lda #$04 : sta $002143
    rep #$20 : lda.w #S1CustomUp : sta !DP_PTR : lda.w #(S1CustomUpEnd-S1CustomUp) : sta !DP_LEN : sep #$20
    jsr S1Upload

    ; Block 2: 6-byte SMW trampoline -> ARAM $0550 (jumps to $0400!)
    lda #$50 : sta $002142 : lda #$05 : sta $002143
    rep #$20 : lda.w #S1Stub : sta !DP_PTR : lda.w #6 : sta !DP_LEN : sep #$20
    jsr S1Upload

    ; Launch custom uploader at $0400 via SMW's $0550 trampoline!
    lda #$50 : sta $002142 : lda #$05 : sta $002143
    lda #$00 : sta $002141
    lda !DP_KICK : sta $002140

    ; Wait for custom uploader ready signature ($2140 == $55, $2141 == $AA)
.wcu:
    lda $002140 : cmp #$55 : bne .wcu
    lda $002141 : cmp #$AA : bne .wcu

    ; Stream contiguous 64,156 B ($0500..$FF9B: DIR + S1SPCCode + 63,900 B BRR)
    ldx.w #0
    stz !DP_IDX
.brr_lp:
    lda S1Blob,x : sta $002141
    lda !DP_IDX : sta $002140
.brr_w:
    cmp $002140 : bne .brr_w
    inc !DP_IDX
    inx
    cpx.w #!S1_BLOB_LEN
    bcc .brr_lp

    ; Zero $2140/$2141 before S1SPCCode enters its command loop so it sees $F4 == $00 (idle)
    lda #$00 : sta $002140 : sta $002141

    ; Custom uploader jumps to $0510 (S1SPCCode), which sets $2140 == 0!
.wb:
    lda $002140 : bne .wb

    ; Copy 8-B/frame receiver to $7E:0200 and receive Stage 2A into $7F:0000+
    ldx.w #0
.cp:
    lda S2RecvCode,x : sta.l $7E0200,x
    inx : cpx.w #S2RecvEnd-S2RecvCode : bcc .cp
    jml $7E0200

S1Upload:
    lda #$01 : sta $002141
    lda !DP_KICK : sta $002140
.ack:
    cmp $002140 : bne .ack
    stz !DP_IDX
    ldy.w #0
.lp:
    lda (!DP_PTR),y : sta $002141
    lda !DP_IDX : sta $002140
.w:
    cmp $002140 : bne .w
    inc !DP_IDX : iny : cpy !DP_LEN : bcc .lp
    lda !DP_IDX : clc : adc #$02 : bne .knz : inc
.knz:
    sta !DP_KICK
    rts

S2RecvCode:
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
    cpx.w #!S2_LEN
    bcs .done
    iny
    cpy.w #8
    bcc .b8
    bra .rx
.done:
    jml $7F0000
S2RecvEnd:

S1CustomUp:
    db $20,$8F,$6C,$F2,$8F,$20,$F3,$8F,$00,$00,$8F,$05,$01,$8D,$00,$CD,$00,$8F,$55,$F4,$8F,$AA,$F5,$3E,$F4,$D0,$FC,$E4,$F5,$D7,$00,$D8,$F4,$3D,$FC,$D0,$02,$AB,$01,$78,$FF,$01,$D0,$EB,$AD,$9C,$D0,$E7,$5F,$10,$05
S1CustomUpEnd:

S1Stub:
    db $00,$00,$00,$5F,$00,$04   ; jumps to $0400 custom uploader!

S1Blob:
    incbin "s5680_aram_blob.bin"
S1PayloadEnd:

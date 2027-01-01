; saiyanfeld_4bpp_stage3.asm - Stage 3 ACE: 72x128 2bpp + 32x32 4BPP (15-Color) OAM Sprite Faces!
; 100% Real-SNES-Hardware Legal 4-Stage Cold-Boot ACE on UNMODDED Super Mario World (USA) Rev 0:
;   - Stage 1  -> SPC700 ARAM ($2000..$FD7C): 56.7 KB 5,040 Hz BRR audio
;   - Stage 2A -> S-PPU VRAM  ($1000..$3FFF): ~24.5 KB 4bpp Face P2+P3 (read back in idle VBlank #1 via $2139/$213A!)
;   - Stage 2B -> Bank $7E    ($1C00..):      ~50.4 KB SceneBits + BP1 + XOR+LZSS Attr + Face P1
;   - Stage 3  -> Bank $7F    ($0000..):      ~64.5 KB Player + BP0 + Face P0 + 4bpp FacePalS0/S1

arch 65816
norom
org $000000
base $7F0000

!V16_NFRAMES = 200
incsrc "../v22_scenery_defs.inc"
incsrc "s10_ptrs.inc"

!DP_PTR      = $00
!DP_FRAME    = $02
!DP_TICK     = $04
!DP_PAUSED   = $06
!DP_PAL      = $08
!DP_MOSAIC   = $0A
!DP_JOY      = $0C
!DP_PJOY     = $0E
!DP_NEWJOY   = $10
!DP_CNT      = $12
!DP_ATTR     = $14
!DP_TMP      = $16
!DP_BOB      = $18
!DP_SPCSEQ   = $1A
!DP_ROW      = $1E
!DP_SCENE    = $20
!DP_BP1PTR   = $22
!DP_MTP      = $24
!DP_APTR     = $26
!DP_RSTART   = $28
!DP_SUBCUR   = $29
!DP_CAD      = $2A
!DP_SUBDIRTY = $2B
!DP_FP0PTR   = $2C
!DP_FP1PTR   = $2E
!DP_VRAMPTR  = $30
!DP_VBUF_PTR = $32
!DP_VREAD    = $34
!DP_FEND     = $36
!DP_FUP      = $38

!FrameBuf0   = $0300   ; 1,152 B ($0300..$077F)
!FrameBuf1   = $0780   ; 1,152 B ($0780..$0BFF)
!DeltaBuf    = $0C00   ; 1,152 B ($0C00..$107F) - also holds 512 B interleaved 4bpp face tiles on Tick 4..VBlank 0!
!ScreenBuf   = $1080   ; 1,792 B ($1080..$177F)
!AttrBuf     = $1780   ;    72 B ($1780..$17C7) - decoded XOR state for compressed V16AttrStream!
!AttrUnpack  = $0200   ;   144 B ($0200..$028F) - pre-unpacked BG1 high-bytes (reuses dead receiver RAM!)
!FaceP0Buf   = $1800   ;   128 B ($1800..$187F)
!FaceP1Buf   = $1880   ;   128 B ($1880..$18FF)
!FaceP2Buf   = $1900   ;   128 B ($1900..$197F)
!FaceP3Buf   = $1980   ;   128 B ($1980..$19FF)
!FaceVramBuf = $1A00   ;   256 B ($1A00..$1AFF) - compressed P2+P3 chunk read from VRAM $1000..$3FFF!
!SceneBits7E = $1C00   ;    18 B ($1C00..$1C11)

S3Entry:
    sei : clc : xce
    rep #$10 : sep #$20
    lda #$7E : pha : plb
    rep #$20 : lda #$01FF : tcs : lda #$0000 : tcd : sep #$20

    lda #$80 : sta $002100
    lda #$00
    sta $004200 : sta $00420C : sta $002105
    lda #$40 : sta $002107
    lda #$44 : sta $002108
    lda #$00
    sta $00210B
    sta $00210D : sta $00210D
    sta $00210E : sta $00210E
    sta $00210F : sta $00210F
    sta $002110 : sta $002110
    lda #$03 : sta $002101
    lda #$00 : sta $00210C
    lda #$48 : sta $002109
    lda #$00 : sta $002111 : sta $002111 : sta $002112 : sta $002112
    lda #$17 : sta $00212C
    lda #$00
    sta $00212D : sta $002106
    sta $002123 : sta $002124 : sta $002125
    sta $002130 : sta $002131 : sta $002133

    lda #$80 : sta $002115
    rep #$20 : lda.w #$4000 : sta $002116 : sep #$20
    ldx.w #1024
.cvm1:
    lda #$20 : sta $002118 : lda #$00 : sta $002119 : dex : bne .cvm1

    rep #$20 : lda.w #$4400 : sta $002116 : sep #$20
    ldx.w #1024
.cvm2:
    lda #$20 : sta $002118 : lda #$00 : sta $002119 : dex : bne .cvm2

    rep #$20 : lda.w #$0400 : sta $002116 : sep #$20
    ldx.w #1152
.cvd:
    lda #$00 : sta $002118 : sta $002119 : dex : bne .cvd

    lda #$00 : sta $002121
    ldx.w #0
.cpal1:
    lda.l V16PalS0,x : sta $002122 : inx : cpx.w #64 : bcc .cpal1

    lda #32 : sta $002121
    ldx.w #0
.cpal2:
    lda.l BG2Pal,x : sta $002122 : inx : cpx.w #24 : bcc .cpal2

    rep #$20 : lda.w #$0000 : sta $002116 : sep #$20
    ldx.w #0
.cf:
    lda.l Font1bpp,x : sta $002118 : lda #$00 : sta $002119 : inx : cpx.w #768 : bcc .cf

    rep #$20 : lda.w #$0300 : sta $002116 : sep #$20
    ldx.w #0
.cb:
    lda.l BezelTiles,x : sta $002118 : lda.l BezelTiles+1,x : sta $002119
    inx : inx : cpx.w #64 : bcc .cb

    ; Clear all 128 OAM sprites + set High OAM: sprites 0..5 = 16x16 ($AA, $0A)!
    lda #$00 : sta $002102 : sta $002103
    ldx.w #0
.co: lda #$00 : sta $002104 : lda #$F0 : sta $002104 : lda #$00 : sta $002104 : lda #$00 : sta $002104 : inx : cpx.w #128 : bcc .co
    lda #$AA : sta $002104           ; OAM 0,1 (Mario) + OAM 2,3 (Face top) = 16x16!
    lda #$0A : sta $002104           ; OAM 4,5 (Face bot) = 16x16!
    ldx.w #2
.ch: lda #$00 : sta $002104 : inx : cpx.w #32 : bcc .ch
    lda #$00 : jsr WriteSMWMarioOAM

    lda #$01 : sta !DP_SPCSEQ
    jsr ResetPlayback
    stz !DP_PAUSED : stz !DP_PAL : stz !DP_MOSAIC : stz !DP_BOB
    lda #$FF : sta !DP_SCENE

    jsr InitBG1VideoMapColMajor
    jsr InitScenery
    jsr DrawSceneBG2
    ; Decode & upload initial frame 0 (while in forced blank, VRAM reads/writes are instant!)
    jsr ReadFaceChunkFromVRAM
    jsr DecodeNextBP0
    jsr DecodeNextBP1
    jsr DecodeAttr
    jsr DecodeFaceP1
    jsr DecodeFaceP023
    jsr InterleaveFace4BPP
    jsr ApplyScenePalette
    jsr UploadVideoTiles2BPP
    jsr UploadFaceOAM4BPP
    jsr UploadV16AttrMap
    jsr PrepareSubtitle
    jsr DrawDynamicHUD
    jsr FlushScreenDMA
    stz !DP_FUP
    lda #$01 : sta !DP_VREAD         ; Queue VRAM read for frame 1 on VBlank #1!

    lda #$0F : sta $002100
    lda #$01 : jsr SendSPCCmd

MainLoop:
    jsr WaitVBlank
    lda !DP_PAUSED : bne .nup
    lda !DP_CAD : rep #$20 : and.w #$00FF : tax : sep #$20
    lda !DP_TICK : cmp.l NTSCTicks,x : bcc .nup
    stz !DP_TICK
    lda !DP_CAD : inc : cmp #5 : bcc .cad_ok : lda #$00
.cad_ok: sta !DP_CAD
    jsr ApplyScenePalette
    jsr UploadVideoTiles2BPP
    jsr UploadFaceOAM4BPP
    jsr UploadV16AttrMap
    lda #$01 : sta !DP_VREAD         ; Queue next frame's VRAM read + digit update on idle VBlank #1!
    lda !DP_RSTART : beq .nup_done
    stz !DP_RSTART
    lda #$01 : jsr SendSPCCmd
    bra .nup_done
.nup:
    lda !DP_VREAD : beq .chk_sub
    stz !DP_VREAD
    jsr ReadFaceChunkFromVRAM
    jsr UpdateFrameDigitsVRAM
    bra .nup_done
.chk_sub:
    lda !DP_SUBDIRTY : beq .nup_done
    stz !DP_SUBDIRTY
    jsr FlushSubtitleDMA
.nup_done:
    jsr ReadJoy1

    lda !DP_NEWJOY : and #$10 : beq .no_st
    lda !DP_PAUSED : eor #$01 : sta !DP_PAUSED
    beq .sr
    lda #$02 : jsr SendSPCCmd : bra .sh
.sr:
    lda #$03 : jsr SendSPCCmd
.sh:
    jsr DrawDynamicHUD : jsr FlushScreenDMA
.no_st:
    lda !DP_NEWJOY : and #$20 : beq .no_sel
    lda !DP_PAL : inc : cmp #5 : bcc .sp : lda #$00
.sp:
    sta !DP_PAL : lda #$FF : sta !DP_SCENE
    jsr ApplyScenePalette
    jsr DrawDynamicHUD : jsr FlushScreenDMA
.no_sel:
    lda !DP_NEWJOY : and #$40 : beq .no_y
    lda !DP_MOSAIC : inc : cmp #3 : bcc .ym : lda #$00
.ym:
    sta !DP_MOSAIC : jsr ApplyMosaic
    jsr DrawDynamicHUD : jsr FlushScreenDMA
.no_y:
    lda !DP_NEWJOY+1 : and #$30 : beq .no_lr
    jsr ResetPlayback
    lda #$FF : sta !DP_SCENE
    jsr WaitVBlank : jsr ReadFaceChunkFromVRAM
    jsr DecodeNextBP0
    jsr DecodeNextBP1 : jsr DecodeAttr : jsr DecodeFaceP1
    jsr DecodeFaceP023 : jsr InterleaveFace4BPP
    jsr WaitVBlank : jsr ApplyScenePalette : jsr UploadVideoTiles2BPP : jsr UploadFaceOAM4BPP : jsr UploadV16AttrMap
    jsr PrepareSubtitle
    jsr DrawDynamicHUD : jsr FlushScreenDMA
    lda #$01 : sta !DP_VREAD
    lda #$01 : jsr SendSPCCmd
.no_lr:

    inc !DP_BOB
    lda !DP_BOB : and #$0F : bne .nb
    ; Run Mario bob OAM update ONLY on totally idle ticks (!DP_TICK == 2) well inside VBlank!
    lda !DP_TICK : cmp #2 : bne .nb
    lda !DP_BOB : and #$10 : beq .b0
    lda #$01 : bra .bg
.b0: lda #$00
.bg: jsr WriteSMWMarioOAM
.nb:

    lda !DP_PAUSED : beq .pl
    jmp MainLoop
.pl:
    inc !DP_TICK
    lda !DP_TICK
    cmp #1 : bne .p2
    lda !DP_FRAME : cmp #!V16_NFRAMES : bcc .p1_dec
    jsr ResetPlayback
    lda #$00 : sta !DP_TICK
    lda #$01 : sta !DP_RSTART : sta !DP_VREAD
    jmp MainLoop
.p1_dec:
    jsr DecodeNextBP0
    jmp MainLoop
.p2:
    cmp #2 : bne .p3
    jsr DecodeNextBP1
    jsr DecodeAttr
    jmp MainLoop
.p3:
    cmp #3 : bne .p4
    jsr DecodeFaceP1
    jmp MainLoop
.p4:
    cmp #4 : bne .p5
    jsr DecodeFaceP023
    jmp MainLoop
.p5:
    cmp #5 : bne .p6
    jsr InterleaveFace4BPP
    jsr PrepareSubtitle
.p6:
    jmp MainLoop

SendSPCCmd:
    sta $002141
    lda !DP_SPCSEQ : sta $002140
.sw: cmp $002140 : bne .sw
    inc !DP_SPCSEQ : bne .snz : inc !DP_SPCSEQ
.snz: rts

ResetPlayback:
    rep #$20
    lda.w #V16BP0Stream : sta !DP_PTR
    lda.w #!V16_BP1PTR : sta !DP_BP1PTR
    lda.w #V16AttrStream : sta !DP_APTR
    lda.w #!FACE_P1PTR : sta !DP_FP1PTR
    lda.w #$0880 : sta !DP_VRAMPTR
    sep #$20
    stz !DP_FRAME : stz !DP_TICK : stz !DP_RSTART : stz !DP_CAD : stz !DP_SUBDIRTY : stz !DP_VREAD : stz !DP_FUP
    lda #$FF : sta !DP_SUBCUR
    ldx.w #0 : lda #$00
.cf0: sta !FrameBuf0,x : sta !FrameBuf1,x : inx : cpx.w #1152 : bcc .cf0
    ldx.w #0
.cfa: sta !AttrBuf,x : inx : cpx.w #72 : bcc .cfa
    ldx.w #0
.cff: sta !FaceP0Buf,x : sta !FaceP1Buf,x : sta !FaceP2Buf,x : sta !FaceP3Buf,x : inx : cpx.w #128 : bcc .cff
    rts

; --- Hardware-exact 3-block SNES VRAM readback ($2139/$213A) with $0000 sentinel wrap ---
ReadFaceChunkFromVRAM:
    lda #$80 : sta $002115
.vr_retry:
    rep #$20
    lda !DP_VRAMPTR : sta $002116
    sep #$20
    lda $002139 : lda $00213A        ; 1-word SNES VRAM prefetch dummy read!
    lda $002139 : sta !DP_TMP
    lda $00213A : sta !DP_TMP+1      ; wcnt (0 = jump to next VRAM block!)
    rep #$20
    lda !DP_TMP : bne .vr_ok
    lda !DP_VRAMPTR : cmp.w #$4C00 : bcs .vr_b2
    lda.w #$4C00 : sta !DP_VRAMPTR : sep #$20 : bra .vr_retry
.vr_b2:
    lda.w #$6800 : sta !DP_VRAMPTR : sep #$20 : bra .vr_retry
.vr_ok:
    lda !DP_VRAMPTR : sec : adc !DP_TMP : sta !DP_VRAMPTR  ; advance by (1 + wcnt) words!
    lda !DP_TMP : asl : sta !DP_CNT  ; byte count = wcnt * 2
    sep #$20
.vrl:
    ; Hardware B-bus->A-bus DMA ($2139/$213A -> !FaceVramBuf): 14x faster (2.2 scanlines max!)
    rep #$20
    lda.w #!FaceVramBuf : sta $004302
    lda !DP_CNT : sta $004305
    sep #$20
    lda #$81 : sta $004300           ; B-bus->A-bus, mode 1 ($2139, $213A)
    lda #$39 : sta $004301           ; $2139 (VMDATALREAD / VMDATAHREAD)
    lda #$7E : sta $004304
    lda #$01 : sta $00420B
    rts

; --- Generic Bank $7F LZSS decoder: X = src ptr, !DP_FEND = out len -> fills !DeltaBuf, returns X ---
DecodeLZSS7F:
    ldy.w #0
.dl:
    cpy !DP_FEND : bcs .dd
    lda.l $7F0000,x : bmi .hi1
    inx
    bit #$40 : bne .zskip
    and #$3F : inc : sta !DP_CNT
.dlit:
    lda.l $7F0000,x : inx : sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .dlit : bra .dl
.zskip:
    and #$3F : inc : sta !DP_CNT : lda #$00
.zlp:
    sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .zlp : bra .dl
.hi1:
    inx
    bit #$40 : bne .lzss
    and #$3F : inc : sta !DP_CNT
    lda.l $7F0000,x : inx
.rlp:
    sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .rlp : bra .dl
.lzss:
    and #$3F : clc : adc #3 : sta !DP_CNT
    lda.l $7F0000,x : inx
    rep #$20
    and.w #$00FF : sta !DP_TMP
    tya : sec : sbc !DP_TMP : sta !DP_MTP
    sep #$20
    phx
    ldx !DP_MTP
.mlp:
    lda !DeltaBuf,x : inx
    sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .mlp
    plx
    bra .dl
.dd:
    rts

; --- Generic Bank $7E LZSS decoder: X = src ptr, !DP_FEND = out len -> fills !DeltaBuf, returns X ---
DecodeLZSS7E:
    ldy.w #0
.bl:
    cpy !DP_FEND : bcs .bd
    lda $0000,x : bmi .bhi1
    inx
    bit #$40 : bne .bzskip
    and #$3F : inc : sta !DP_CNT
.blit:
    lda $0000,x : inx : sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .blit : bra .bl
.bzskip:
    and #$3F : inc : sta !DP_CNT : lda #$00
.bzlp:
    sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .bzlp : bra .bl
.bhi1:
    inx
    bit #$40 : bne .blzss
    and #$3F : inc : sta !DP_CNT
    lda $0000,x : inx
.brlp:
    sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .brlp : bra .bl
.blzss:
    and #$3F : clc : adc #3 : sta !DP_CNT
    lda $0000,x : inx
    rep #$20
    and.w #$00FF : sta !DP_TMP
    tya : sec : sbc !DP_TMP : sta !DP_MTP
    sep #$20
    phx
    ldx !DP_MTP
.bmlp:
    lda !DeltaBuf,x : inx
    sta !DeltaBuf,y : iny
    dec !DP_CNT : bne .bmlp
    plx
    bra .bl
.bd:
    rts

DecodeNextBP0:
    rep #$20 : lda.w #1152 : sta !DP_FEND : sep #$20
    ldx !DP_PTR : jsr DecodeLZSS7F : stx !DP_PTR
    inc !DP_FRAME
    rep #$20 : ldy.w #0
.x0:
    lda !FrameBuf0,y : eor !DeltaBuf,y : sta !FrameBuf0,y
    iny : iny : cpy.w #1152 : bcc .x0
    sep #$20 : rts

DecodeNextBP1:
    rep #$20 : lda.w #1152 : sta !DP_FEND : sep #$20
    ldx !DP_BP1PTR : jsr DecodeLZSS7E : stx !DP_BP1PTR
    rep #$20 : ldy.w #0
.x1:
    lda !FrameBuf1,y : eor !DeltaBuf,y : sta !FrameBuf1,y
    iny : iny : cpy.w #1152 : bcc .x1
    sep #$20 : rts

DecodeAttr:
    rep #$20 : lda.w #72 : sta !DP_FEND : sep #$20
    ldx !DP_APTR : jsr DecodeLZSS7F : stx !DP_APTR
    rep #$20 : ldy.w #0
.xa:
    lda !AttrBuf,y : eor !DeltaBuf,y : sta !AttrBuf,y
    iny : iny : cpy.w #72 : bcc .xa
    sep #$20
    ; Pre-unpack 72 packed attr bytes -> 144 BG1 high-bytes in !AttrUnpack ($7E:0200..$028F) outside VBlank!
    ldx.w #!AttrBuf
    ldy.w #0
    lda #8 : sta !DP_ROW
.up_pair:
    lda #4 : sta !DP_MTP
.up_e4:
    lda $0000,x : inx : sta !DP_CNT
    asl : asl : and #$1C : sta !AttrUnpack,y : iny
    lda !DP_CNT : lsr : lsr : and #$1C : sta !AttrUnpack,y : iny
    dec !DP_MTP : bne .up_e4
    lda $0000,x : inx : sta !DP_ATTR
    asl : asl : and #$1C : ora #$01 : sta !AttrUnpack,y : iny
    lda !DP_ATTR : lsr : lsr : and #$1C : sta !AttrUnpack,y : iny
    lda #3 : sta !DP_MTP
.up_o3:
    lda $0000,x : inx : sta !DP_CNT
    asl : asl : and #$1C : sta !AttrUnpack,y : iny
    lda !DP_CNT : lsr : lsr : and #$1C : sta !AttrUnpack,y : iny
    dec !DP_MTP : bne .up_o3
    lda $0000,x : inx : sta !DP_CNT
    asl : asl : and #$1C : sta !AttrUnpack,y : iny
    lda !DP_CNT : lsr : lsr : and #$1C : ora #$01 : sta !AttrUnpack,y : iny
    dec !DP_ROW : bne .up_pair
    rts

DecodeFaceP1:
    rep #$20 : lda.w #128 : sta !DP_FEND : sep #$20
    lda !DP_FRAME : cmp #(!FACE_P1_SPLIT+1) : bcc .fp1_7e
    bne .fp1_7f
    rep #$20 : lda.w #FaceP1Hi : sta !DP_FP1PTR : sep #$20
.fp1_7f:
    ldx !DP_FP1PTR : jsr DecodeLZSS7F : stx !DP_FP1PTR
    bra .fp1_xor
.fp1_7e:
    ldx !DP_FP1PTR : jsr DecodeLZSS7E : stx !DP_FP1PTR
.fp1_xor:
    rep #$20 : ldy.w #0
.xf1:
    lda !FaceP1Buf,y : eor !DeltaBuf,y : sta !FaceP1Buf,y
    iny : iny : cpy.w #128 : bcc .xf1
    sep #$20 : rts

DecodeFaceP023:
    rep #$20 : lda.w #128 : sta !DP_FEND : sep #$20
    ldx.w #!FaceVramBuf : jsr DecodeLZSS7E : stx !DP_VBUF_PTR
    rep #$20 : ldy.w #0
.xf0:
    lda !FaceP0Buf,y : eor !DeltaBuf,y : sta !FaceP0Buf,y
    iny : iny : cpy.w #128 : bcc .xf0
    sep #$20
    ldx !DP_VBUF_PTR : jsr DecodeLZSS7E : stx !DP_VBUF_PTR
    rep #$20 : ldy.w #0
.xf2:
    lda !FaceP2Buf,y : eor !DeltaBuf,y : sta !FaceP2Buf,y
    iny : iny : cpy.w #128 : bcc .xf2
    sep #$20
    ldx !DP_VBUF_PTR : jsr DecodeLZSS7E
    rep #$20 : ldy.w #0
.xf3:
    lda !FaceP3Buf,y : eor !DeltaBuf,y : sta !FaceP3Buf,y
    iny : iny : cpy.w #128 : bcc .xf3
    sep #$20 : rts

; Interleave 16 8x8 tiles from FaceP0..P3Buf (4x128B) -> SNES 4bpp layout (512B) in !DeltaBuf!
; Tile t (0..15): 16B of (P0,P1) followed by 16B of (P2,P3) = 32B/tile!
InterleaveFace4BPP:
    ldx.w #0                         ; src index into FaceP0..P3Buf (0..127)
    ldy.w #0                         ; dst index into !DeltaBuf (0..511)
    lda #16 : sta !DP_ROW            ; 16 tiles
.tile:
    lda #8 : sta !DP_CNT
.p01:
    lda !FaceP0Buf,x : sta !DeltaBuf,y : iny
    lda !FaceP1Buf,x : sta !DeltaBuf,y : iny
    inx : dec !DP_CNT : bne .p01
    rep #$20 : txa : sec : sbc.w #8 : tax : sep #$20
    lda #8 : sta !DP_CNT
.p23:
    lda !FaceP2Buf,x : sta !DeltaBuf,y : iny
    lda !FaceP3Buf,x : sta !DeltaBuf,y : iny
    inx : dec !DP_CNT : bne .p23
    dec !DP_ROW : bne .tile
    rts

UploadVideoTiles2BPP:
    lda #$00 : sta $002115
    rep #$20
    lda.w #$0400 : sta $002116
    lda.w #!FrameBuf0 : sta $004302
    lda.w #1152 : sta $004305
    sep #$20
    lda #$00 : sta $004300
    lda #$18 : sta $004301
    lda #$7E : sta $004304
    lda #$01 : sta $00420B

    lda #$80 : sta $002115
    rep #$20
    lda.w #$0400 : sta $002116
    lda.w #!FrameBuf1 : sta $004302
    lda.w #1152 : sta $004305
    sep #$20
    lda #$00 : sta $004300
    lda #$19 : sta $004301
    lda #$7E : sta $004304
    lda #$01 : sta $00420B
    rts

; DMA 4 rows x 128 B (512 B total = 3 scanlines!) of 4bpp OAM face tiles -> VRAM $6400,$6500,$6600,$6700!
UploadFaceOAM4BPP:
    lda #$80 : sta $002115
    lda #$01 : sta $004300
    lda #$18 : sta $004301
    lda #$7E : sta $004304
    rep #$20
    lda.w #$6400 : sta !DP_TMP
    lda.w #!DeltaBuf : sta !DP_MTP
    sep #$20
    lda #4 : sta !DP_ROW
.uf:
    rep #$20
    lda !DP_TMP : sta $002116
    clc : adc.w #$0100 : sta !DP_TMP
    lda !DP_MTP : sta $004302
    clc : adc.w #128 : sta !DP_MTP
    lda.w #128 : sta $004305
    sep #$20
    lda #$01 : sta $00420B
    dec !DP_ROW : bne .uf
    rts

UploadV16AttrMap:
    ; Ultra-fast VBlank DMA of 16 rows x 9 pre-unpacked BG1 high-bytes from !AttrUnpack ($7E:0200) -> $4090!
    lda #$80 : sta $002115
    lda !DP_PAL : beq .va_go : jmp .va_mono
.va_go:
    lda #$00 : sta $004300           ; A->B, 1-byte increment
    lda #$19 : sta $004301           ; $2119 (VMDATAH)
    lda #$7E : sta $004304
    rep #$20
    lda.w #$4090 : sta !DP_TMP
    lda.w #!AttrUnpack : sta !DP_MTP
    sep #$20
    lda #16 : sta !DP_ROW
.va_dma:
    rep #$20
    lda !DP_TMP : sta $002116
    clc : adc.w #$0020 : sta !DP_TMP
    lda !DP_MTP : sta $004302
    clc : adc.w #9 : sta !DP_MTP
    lda.w #9 : sta $004305
    sep #$20
    lda #$01 : sta $00420B
    dec !DP_ROW : bne .va_dma
    rts
.va_mono:
    rep #$20 : lda.w #$4090 : sta !DP_TMP : sep #$20
    lda #16 : sta !DP_ROW
.va_mr:
    rep #$20
    lda !DP_TMP : sta $002116
    clc : adc.w #$0020 : sta !DP_TMP
    sep #$20
    lda #$00
    sta $002119 : sta $002119 : sta $002119 : sta $002119
    sta $002119 : sta $002119 : sta $002119 : sta $002119
    sta $002119
    dec !DP_ROW : bne .va_mr
    rts

ApplyScenePalette:
    lda !DP_PAL : beq .ap_go : jmp .alt_pal
.ap_go:
    lda !DP_FRAME : beq .sc0
    dec
    pha
    lsr : lsr : lsr
    rep #$20 : and.w #$001F : tax : sep #$20
    lda !SceneBits7E,x : sta !DP_TMP
    pla : and #$07 : beq .sb_done
    tay
.sb_sh:
    lsr !DP_TMP : dey : bne .sb_sh
.sb_done:
    lda !DP_TMP : and #$01
    bra .sc_check
.sc0:
    lda #$00
.sc_check:
    cmp !DP_SCENE : beq .same
    sta !DP_SCENE
    lda #$00 : sta $002121
    lda !DP_SCENE : bne .load_s1
    ldx.w #0
.ls0: lda.l V16PalS0,x : sta $002122 : inx : cpx.w #64 : bcc .ls0
    ; Load 4bpp George Face Palette -> Sprite Palette 1 (CGRAM 144..159)!
    lda #144 : sta $002121
    ldx.w #0
.lf0: lda.l FacePalS0,x : sta $002122 : inx : cpx.w #32 : bcc .lf0
    lda #47 : jmp WriteFaceOAM       ; George face: y = 32 + 2*8 - 1 = 47
.load_s1:
    ldx.w #0
.ls1: lda.l V16PalS1,x : sta $002122 : inx : cpx.w #64 : bcc .ls1
    ; Load 4bpp Jerry Face Palette -> Sprite Palette 1 (CGRAM 144..159)!
    lda #144 : sta $002121
    ldx.w #0
.lf1: lda.l FacePalS1,x : sta $002122 : inx : cpx.w #32 : bcc .lf1
    lda #39 : jmp WriteFaceOAM       ; Jerry face: y = 32 + 1*8 - 1 = 39
.same:
    rts
.alt_pal:
    lda #$01 : sta $002121
    lda !DP_PAL : dec
    rep #$20 : and.w #$0007 : asl : asl : asl : inx : inx : tax : sep #$20
    ldy.w #6
.mp: lda.l TVPalettes,x : sta $002122 : inx : dey : bne .mp
    rts

; Position 4x 16x16 OAM Face Sprites (OAM 2..5) at x=144, y=A (attr=$32: prio 3, Sprite Pal 1!)
WriteFaceOAM:
    sta !DP_TMP
    lda #$04 : sta $002102 : lda #$00 : sta $002103  ; word 4 = OAM sprite 2!
    ; Sprite 2 (TL): x=144, y=fy, tile=$40, attr=$32
    lda #144 : sta $002104 : lda !DP_TMP : sta $002104 : lda #$40 : sta $002104 : lda #$32 : sta $002104
    ; Sprite 3 (TR): x=160, y=fy, tile=$42, attr=$32
    lda #160 : sta $002104 : lda !DP_TMP : sta $002104 : lda #$42 : sta $002104 : lda #$32 : sta $002104
    lda !DP_TMP : clc : adc #16 : sta !DP_TMP
    ; Sprite 4 (BL): x=144, y=fy+16, tile=$60, attr=$32
    lda #144 : sta $002104 : lda !DP_TMP : sta $002104 : lda #$60 : sta $002104 : lda #$32 : sta $002104
    ; Sprite 5 (BR): x=160, y=fy+16, tile=$62, attr=$32
    lda #160 : sta $002104 : lda !DP_TMP : sta $002104 : lda #$62 : sta $002104 : lda #$32 : sta $002104
    rts

UpdateFrameDigitsVRAM:
    lda #$00 : sta !DP_ATTR : ldy.w #1352
    lda !DP_FRAME : jsr PrintDec3
    lda #$80 : sta $002115
    rep #$20 : lda.w #$46A4 : sta $002116 : sep #$20
    ldx.w #0
.ufd:
    lda !ScreenBuf+1352,x : sta $002118
    lda !ScreenBuf+1353,x : sta $002119
    inx : inx : cpx.w #6 : bcc .ufd
    rts

InitBG1VideoMapColMajor:
    lda #$80 : sta $002115
    rep #$20
    lda.w #$0080 : sta !DP_CNT
    lda.w #$4090 : sta !DP_ROW
    sep #$20
    lda #9 : sta !DP_ATTR
.col:
    rep #$20
    lda !DP_ROW : sta !DP_TMP
    inc : sta !DP_ROW
    sep #$20
    ldx.w #16
.row:
    rep #$20
    lda !DP_TMP : sta $002116
    clc : adc.w #$0020 : sta !DP_TMP
    lda !DP_CNT : sta $002118
    inc : sta !DP_CNT
    sep #$20
    dex : bne .row
    dec !DP_ATTR : bne .col
    rts

WriteSMWMarioOAM:
    pha : lda #$00 : sta $002102 : sta $002103 : pla : bne .wt
    lda #84 : sta $002104 : lda #120 : sta $002104 : lda #$00 : sta $002104 : lda #$70 : sta $002104
    lda #84 : sta $002104 : lda #136 : sta $002104 : lda #$20 : sta $002104 : lda #$70 : sta $002104
    rts
.wt:
    lda #84 : sta $002104 : lda #118 : sta $002104 : lda #$02 : sta $002104 : lda #$70 : sta $002104
    lda #84 : sta $002104 : lda #134 : sta $002104 : lda #$22 : sta $002104 : lda #$70 : sta $002104
    rts

DrawSceneBG2:
    ldx.w #0
.csb: lda #$20 : sta !ScreenBuf,x : lda #$00 : sta !ScreenBuf+1,x : inx : inx : cpx.w #1792 : bcc .csb
    lda #$04 : sta !DP_ATTR : ldx.w #StrTitle : ldy.w #68 : jsr PrintStr
    lda #$08 : sta !DP_ATTR : ldx.w #StrSub : ldy.w #132 : jsr PrintStr
    ldy.w #222 : ldx.w #11
.tvt: lda #$61 : sta !ScreenBuf,y : lda #$08 : sta !ScreenBuf+1,y : iny : iny : dex : bne .tvt
    ldy.w #1310 : ldx.w #11
.tvb: lda #$61 : sta !ScreenBuf,y : lda #$08 : sta !ScreenBuf+1,y : iny : iny : dex : bne .tvb
    ldy.w #286 : ldx.w #16
.tvs: lda #$61 : sta !ScreenBuf,y : lda #$08 : sta !ScreenBuf+1,y
    lda #$61 : sta !ScreenBuf+20,y : lda #$08 : sta !ScreenBuf+21,y
    rep #$20 : tya : clc : adc.w #$0040 : tay : sep #$20 : dex : bne .tvs
    ldy.w #288 : lda #16 : sta !DP_ROW
.plr:
    lda #9 : sta !DP_CNT
.plc: lda #!SC_SOLID : sta !ScreenBuf,y : lda #$0C : sta !ScreenBuf+1,y : iny : iny : dec !DP_CNT : bne .plc
    rep #$20 : tya : clc : adc.w #46 : tay : sep #$20
    dec !DP_ROW : bne .plr
    lda #$08 : sta !DP_ATTR
    ldx.w #StrCtrl1 : ldy.w #1476 : jsr PrintStr
    ldx.w #StrCtrl2 : ldy.w #1540 : jsr PrintStr
    rts

DrawDynamicHUD:
    lda #$00 : sta !DP_ATTR : ldx.w #StrFLbl : ldy.w #1348 : jsr PrintStr
    lda !DP_FRAME : ldy.w #1352 : jsr PrintDec3
    ldx.w #StrFEnd : ldy.w #1358 : jsr PrintStr
    lda #$04 : sta !DP_ATTR : ldx.w #StrFps : ldy.w #1374 : jsr PrintStr
    lda #$04 : sta !DP_ATTR : ldx.w #StrPlay : ldy.w #1412 : jsr PrintStr
    rts

ApplyMosaic:
    lda !DP_MOSAIC : rep #$20 : and #$0003 : tax : sep #$20
    lda.l MosaicTbl,x : sta $002106 : rts

PrintStr:
.ps: lda.l $7F0000,x : beq .pd : sta !ScreenBuf,y : lda !DP_ATTR : sta !ScreenBuf+1,y : inx : iny : iny : bra .ps
.pd: rts

PrintDec3:
    pha : ldx.w #0
.p1: cmp #100 : bcc .p1d : sec : sbc #100 : inx : bra .p1
.p1d: pha : txa : clc : adc #'0' : sta !ScreenBuf,y : lda !DP_ATTR : sta !ScreenBuf+1,y : iny : iny : pla
    ldx.w #0
.p2: cmp #10 : bcc .p2d : sec : sbc #10 : inx : bra .p2
.p2d: pha : txa : clc : adc #'0' : sta !ScreenBuf,y : lda !DP_ATTR : sta !ScreenBuf+1,y : iny : iny : pla
    clc : adc #'0' : sta !ScreenBuf,y : lda !DP_ATTR : sta !ScreenBuf+1,y : pla : rts

FlushScreenDMA:
    jsr WaitVBlank
    lda #$80 : sta $002115
    rep #$20
    lda.w #$4400 : sta $002116
    lda.w #!ScreenBuf : sta $004302
    lda.w #1792 : sta $004305
    sep #$20
    lda #$01 : sta $004300
    lda #$18 : sta $004301
    lda #$7E : sta $004304
    lda #$01 : sta $00420B
    rts

PrepareSubtitle:
    lda !DP_FRAME : beq .ps_z : dec : bra .ps_go
.ps_z:
    lda #$00
.ps_go:
    sta !DP_TMP
    ldx.w #0
.us1:
    cpx.w #7 : bcs .us2
    lda.l V16SubStart+1,x
    cmp !DP_TMP : beq .adv : bcc .adv : bra .us2
.adv:
    inx : bra .us1
.us2:
    txa : cmp !DP_SUBCUR : bne .us3 : rts
.us3:
    sta !DP_SUBCUR
    rep #$20
    lda.w #0
    cpx.w #0 : beq .mul0
.mul:
    clc : adc.w #120 : dex : bne .mul
.mul0:
    tax
    sep #$20
    ldy.w #384 : lda #8 : sta !DP_ROW
.srow:
    lda #15 : sta !DP_CNT
.sch:
    lda.l V16SubText,x : sta !ScreenBuf,y : lda #$00 : sta !ScreenBuf+1,y
    inx : iny : iny : dec !DP_CNT : bne .sch
    rep #$20 : tya : clc : adc.w #34 : tay : sep #$20
    dec !DP_ROW : bne .srow
    lda #$01 : sta !DP_SUBDIRTY
    rts

FlushSubtitleDMA:
    lda #$80 : sta $002115
    rep #$20
    lda.w #$44C0 : sta $002116
    lda.w #!ScreenBuf+384 : sta $004302
    lda.w #512 : sta $004305
    sep #$20
    lda #$01 : sta $004300
    lda #$18 : sta $004301
    lda #$7E : sta $004304
    lda #$01 : sta $00420B
    rts

InitScenery:
    lda #$80 : sta $002115
    ldx.w #0
.gl:
    rep #$20 : lda.l ExtraGlyphs,x : sta $002116 : sep #$20 : inx : inx
    ldy.w #8
.gl2: lda.l ExtraGlyphs,x : sta $002118 : lda #$00 : sta $002119 : inx : dey : bne .gl2
    cpx.w #40 : bcc .gl
    rep #$20 : lda.w #(!SC_BASE*8) : sta $002116 : sep #$20
    ldx.w #0
.st: lda.l SceneryTiles,x : sta $002118 : lda.l SceneryTiles+1,x : sta $002119 : inx : inx : cpx.w #!SC_N1BYTES : bcc .st
    rep #$20 : lda.w #(!SC_BASE2*8) : sta $002116 : sep #$20
.st2: lda.l SceneryTiles,x : sta $002118 : lda.l SceneryTiles+1,x : sta $002119 : inx : inx : cpx.w #(SceneryTilesEnd-SceneryTiles) : bcc .st2
    rep #$20 : lda.w #$4800 : sta $002116 : sep #$20
    ldx.w #1024
.sm: lda #$00 : sta $002118 : sta $002119 : dex : bne .sm
    ldx.w #0
    lda #9 : sta !DP_ROW
.gr:
    rep #$20
    lda.l GroundRows,x : sta $002116 : inx : inx
    lda.l GroundRows,x : sta !DP_TMP : inx : inx
    lda.l GroundRows,x : sta !DP_MTP : inx : inx
    phx
    ldx.w #16
.gp: lda !DP_TMP : sta $002118 : lda !DP_MTP : sta $002118 : dex : bne .gp
    plx
    sep #$20
    dec !DP_ROW : bne .gr
    ldx.w #0
    jsr DrawRect
    jsr DrawRect
    lda #64 : sta $002121
    ldx.w #0
.sc: lda.l SceneryPal,x : sta $002122 : inx : cpx.w #32 : bcc .sc
    lda #44 : sta $002121
    lda #$00 : sta $002122 : sta $002122
    lda #$42 : sta $002122 : lda #$10 : sta $002122
    lda #$42 : sta $002122 : lda #$10 : sta $002122
    lda #$42 : sta $002122 : lda #$10 : sta $002122
    rts

DrawRect:
    rep #$20
    lda.l SceneryRects,x : sta !DP_TMP : inx : inx
    lda.l SceneryRects,x : sta !DP_MTP : inx : inx
    lda.l SceneryRects,x : sta !DP_ROW : inx : inx
.dr:
    lda !DP_TMP : sta $002116
    clc : adc.w #32 : sta !DP_TMP
    lda !DP_MTP : sta !DP_CNT
.dc:
    lda.l SceneryRects,x : sta $002118 : inx : inx
    dec !DP_CNT : bne .dc
    dec !DP_ROW : bne .dr
    sep #$20
    rts

WaitVBlank:
.wv1: lda $004212 : bmi .wv1
.wv2: lda $004212 : bpl .wv2
    rts

ReadJoy1:
    lda #$01 : sta $004016 : lda #$00 : sta $004016
    stz !DP_JOY : stz !DP_JOY+1
    ldx.w #16
.rj: lda $004016 : lsr : rol !DP_JOY+1 : rol !DP_JOY : dex : bne .rj
    rep #$20
    lda !DP_PJOY : eor #$FFFF : and !DP_JOY : sta !DP_NEWJOY
    lda !DP_JOY : sta !DP_PJOY : sep #$20 : rts

BG2Pal:
    dw $1042,$7FFF,$7FFF,$7FFF, $1042,$2F7F,$2F7F,$7F7F, $1042,$67DF,$67DF,$67DF
TVPalettes:
    dw $1042,$0CE2,$673F,$261D
    dw $0CE3,$2208,$63F4,$42A8
    dw $1042,$39CE,$7FFF,$5AD6
    dw $1042,$418A,$77DF,$62D5
TVPalNames:
    db "FITTED  WARM    GAMEBOY GRAY4   COOL    "
MosaicTbl:
    db $00, $11, $31
NTSCTicks:
    db 5, 6, 6, 6, 6
BezelTiles:
    db $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    db $FF,$00,$FF,$00,$FF,$00,$FF,$00,$FF,$00,$FF,$00,$FF,$00,$FF,$00
    db $FF,$00,$FF,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00
    db $00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00,$00

StrTitle:   db "UNMODDED SUPER MARIO WORLD  ",0
StrSub:     db "PLAYING VIDEO VIA GLITCH!   ",0
StrFLbl:    db "F:",0
StrFEnd:    db "-200",0
StrFps:     db "10 FPS VIDEO  ",0
StrPlay:    db "NO MODS, NO CHEATS!         ",0
StrCtrl1:   db "LOADED VIA BUTTON PRESSES   ",0
StrCtrl2:   db "232 KB IN SNES MEMORY!      ",0

ExtraGlyphs:
    dw $0108 : db $18,$18,$18,$18,$18,$00,$18,$00   ; !
    dw $0138 : db $18,$18,$18,$30,$00,$00,$00,$00   ; '
    dw $0160 : db $00,$00,$00,$00,$00,$18,$18,$30   ; ,
    dw $01F8 : db $7C,$C6,$06,$1C,$30,$00,$30,$00   ; ?
incsrc "../sprite_diff_font.inc"
incsrc "../v22_scenery_data.inc"
incsrc "s10_bank7f_data.inc"
S3PayloadEnd:

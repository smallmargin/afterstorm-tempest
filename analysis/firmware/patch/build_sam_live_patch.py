#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH13 = FLASH12 (build_sam_drums_patch.py) + the end of a sounding note follows the end point and the length. Flashes nothing.

Bn 68h/69h (end point) and Bn 6Ch (length) still set the values for the next note. New: the voice that is sounding on that channel gets
the new end at once. Which voices: forward, played once (a silent loop at the end), no loop setting on the channel. Reverse, sustained
sounds and repeated ones stay as they are until the next note, like the start point and the random start, which only mean something
at a note start.

The end is worked out as at a note start: the same share of the sound, the same table of lengths, the same search for a zero crossing.
One more rule: an end that the voice has already passed, or is about to, becomes the next zero crossing a little ahead of where it is
(512 samples, then at most 512 more; 512 samples are 12 ms as recorded and 3 ms at the highest pitch, time for the control CPU to finish),
but never later than the end the voice has at that moment. A message with the value the channel already has does nothing, so the sound stops without a click instead of being cut where it stands. Without an end point and length the voice
plays on to its own end again, if it has not stopped yet.

How, without a half-done change ever being heard: the control CPU never writes the end of a running voice. It puts the new end in a
word of its own and changes one word of the voice's program to a jump to PICK, 12 new words per voice behind EXT. The voice runs PICK
once, within one sample: if it is already in its silence it only puts the normal instruction back; otherwise it takes the new end and
goes on with EXT (build_sam_trim_patch.py), which compares it with the position in the same sample.
A second change before the voice has run PICK just replaces the first.
Left alone: a voice whose note the DSP has not taken over yet (the first word of its program is not "running"; the DSP sets that word
and makes the addresses of the note relative in the same sample).
Not covered: a note that has to take over a voice that is still sounding, because all 63 are (stock 1271h, block 05E8h). The DSP moves
such a note into the voice by itself some time later, and a change worked on in between would be for the old note. The Tempest cannot
get there: the Main OS sends All Sound Off (Bn 78h) on a channel before every note, so 12 voices at most are sounding.
A voice that started without an end point gets the two words of EXT (where its silence is, how long) from its own loop first.

The share of the sound counts from the start in the sound's record, which a note with a start point no longer has in its voice. So
the length of the sound is kept per channel at such a note start (NLEN, 32 words of RAM), and forgotten at a program change.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "../../../tools")]
os.environ["DRUMS"] = "12"
import build_sam_drums_patch as DR, p24asm
T, B, F, LP, C = DR.T, DR.B, DR.F, DR.LP, DR.C; OUT = B.OUT.replace("FLASH4", "FLASH14" if DR.COMPACT else "FLASH13"); change = LP.change        # COMPACT=1: FLASH14, the same with the DSP program of the engines kept once
ARMED, FLAG, FULL, LOPAGE, NEW, LOOP, LEN = DR.ARMED, DR.FLAG, DR.FULL, DR.LOPAGE, DR.NEW, DR.LOOP, F.LEN       # for the tests of the parts taken over
PICK, PLEN, NLEN, AHEAD = T.EXT + 7 * T.ELEN, 12, 0x1160, 0x0200       # the new DSP words; the kept lengths, two words per channel; how far ahead of the position
def pick():
    """The added DSP code: 12 words for each of the 7 voices, as 24-bit words for address PICK."""
    out = []
    for k in range(7):
        c, d = 0x43 * k, 0x4C * k; ext = T.EXT + T.ELEN * k; at = PICK + PLEN * k
        w = p24asm.assemble("""
    L R3,%03Xh              ; loop start: 0 = the voice is in its silence already (R6 = 0 here, as for EXT)
    JA R3,R6,take
    L R2,%03Xh              ; the normal instruction, kept in EXT
    S R2,%03Xh
    JMP %03Xh
take:
    L R2,%03Xh              ; the new end
    S R2,%03Xh
    L R2,%03Xh              ; EXT from now on
    S R2,%03Xh
    JMP %03Xh
""" % (0x3BF + d, ext + 14, 0x195 + c, 0x1A0 + c, at + 10, 0x3BE + d, at + 11, 0x195 + c, ext), at)[0]
        assert len(w) == 10; out += w + [0, 0x30A800 | ext]
    return out
LIVE = """
live:                       ; a new end point or length: channel at R3+2 of the message. Keeps R0, R3, R4, R5, DP0, DP1
    PUSH R0
    PUSH R3
    PUSH R4
    PUSH R5
    PUSH DP0
    PUSH DP1
    LX R6,DP0+R3+2
    ANI R6,0Fh
    LIW DP0H,0900h
    LIW DP0L,{VAR}
    STX R6,DP0+12           ; channel
    LW R3,R6
    ADI R3,{LOOPREL}
    LX R7,DP0+R3
    JRNZ R7,@lout           ; a repeated sound: at the next note
    SHL R6,3
    LI R4,1Bh               ; each voice of the channel, as stock does for its own controllers (1CB1h)
    LW R7,[93h]
    LI R5,F8h
lnext:
    LCALL 1921h
    JRZ R7,@lout
    .same 1CDBh 7 38deb04b935f261f   ; the four registers are kept and the voice's block is found (R4 = its DSP, R3 = its block): as the original starts each round of its own walk through the voices
    LCALL @live1
    POP R7
    POP R6
    POP R5
    POP R4
    DJNZ R7,@lnext
lout:
    POP DP1
    POP DP0
    POP R5
    POP R4
    POP R3
    POP R0
    RET
rdw:                        ; R6:R5 = word R3 of the voice's DSP
    LX R4,DP0+9
    RDSAM
    LBB R5H,R6L
    SHR R6,8
    RET
live1:                      ; one voice. Uses the 16 words at VAR: 0/1 silence length (not armed) or the end it has now (armed), 2/3 the sound's end,
    STW R3,[9Bh]            ; 4/5 its start as played, 6/7 length, then the end wanted, 8 page, 9 DSP, 10 distance in the program, 11 EXT, 13 "not armed", 14 PICK, 15 length setting
    STW R4,[9Ch]
    STX R4,DP0+9
    CLRW R0
    CLRW R1
    CLRW R2
lslot:
    CPI R3,03B8h
    JZ @lslotok
    SBI R3,4Ch
    ADI R0,04h
    ADI R1,43h
    ADI R2,0Fh
    SJMP @lslot
lslotok:
    STX R1,DP0+10
    ADI R2,{EXT}
    STX R2,DP0+11
    LW R3,R0                ; 4 * slot
    SHL R0,1
    ADD R0,R3
    ADI R0,{PICK}
    STX R0,DP0+14
    ADI R3,05CCh
    STX R3,DP0+8            ; (where the start address is, until the page takes this place)
    LX R3,DP0+10            ; first of all: is the voice running? A note that the DSP has not taken over yet has
    ADI R3,0163h            ; addresses in its words that mean something else; the DSP changes this word and them in one sample
    LCALL @rdw
    CPI R6,0030h
    JNZ @lret
    LX R0,DP0+10
    ADI R0,A972h
    CMP R5,R0
    JNZ @lret
    LX R3,DP0+8
    LCALL @rdw
    STX R6,DP0+4            ; the start as played
    STX R5,DP0+5
    LX R3,DP0+10
    ADI R3,0195h
    LCALL @rdw
    CPI R6,0030h
    JNZ @lret               ; Reverse
    LX R0,DP0+11
    ADI R0,A800h
    CMP R5,R0
    JZ @larmed
    LX R0,DP0+14            ; the change before this one has not been taken yet: EXT has its two words in that case too
    ADI R0,A800h
    CMP R5,R0
    JZ @lpend
    LX R0,DP0+10
    ADI R0,A9A0h
    CMP R5,R0
    JNZ @lret
    LI R2,07h               ; not armed: the loop start, counted from the start
    LCALL @get
    STX R6,DP0+2            ; (0 after a cut, in the silence: then nothing below finds an end ahead of the voice, and PICK would not take one)
    STX R5,DP0+3
    LI R2,06h
    LCALL @get
    LX R0,DP0+2
    LX R1,DP0+3
    LCALL @minus
    JRNZ R6,@lret           ; a loop of 64 samples or more: a sustained sound, left alone
    CPI R5,0040h
    JC @lret
    STX R6,DP0              ; silence length = loop end - loop start
    STX R5,DP0+1
    LX R6,DP0+2
    LX R5,DP0+3
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @plus
    STX R6,DP0+2            ; the sound's end as an address
    STX R5,DP0+3
    LI R7,01h
    STX R7,DP0+13
    SJMP @lboth
lpend:
    LX R3,DP0+14
    ADI R3,0Ah
    LCALL @rdw              ; the end it is about to take
    SJMP @larmed1
larmed:
    LI R2,06h
    LCALL @get              ; the end it has
larmed1:
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @plus
    STX R6,DP0
    STX R5,DP0+1
    LX R3,DP0+11
    ADI R3,0Dh
    LCALL @rdw
    JRNZ R6,@lret           ; sustained, see above
    CPI R5,0040h
    JC @lret
    JRZ R5,@lret            ; not armed for this note
    LX R3,DP0+11
    ADI R3,0Ch
    LCALL @rdw
    STX R6,DP0+2
    STX R5,DP0+3
    CLRW R7
    STX R7,DP0+13
lboth:
    LI R2,05h
    LCALL @get
    STX R5,DP0+8            ; page
    LX R3,DP0+12            ; the sound's length: kept at a note start with a start point, or what the voice has
    SHL R3,1
    ADI R3,{NREL}
    LX R6,DP0+R3
    INCW R3
    LX R5,DP0+R3
    CPI R6,FFFFh
    JNZ @lhave
    LX R6,DP0+2
    LX R5,DP0+3
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @minus
lhave:
    JRNZ R6,@llong
    CPI R5,{LONG}
    JC @llenok
lret:
    RET
llong:
    CPI R6,0100h
    JC @lret
llenok:
    STX R6,DP0+6
    STX R5,DP0+7
    LX R3,DP0+12
    ADI R3,{LENREL}
    LX R7,DP0+R3
    STX R7,DP0+15
    LX R3,DP0+12
    ADI R3,{ENDREL}
    LX R2,DP0+R3
    LCALL @part
    LX R6,DP0+2
    LX R5,DP0+3
    LCALL @minus            ; the end point
    LCALL @length           ; or start + length, if that comes first
    LX R0,DP0+2
    LX R1,DP0+3
    LCALL @after
    JNC @lcut
    LX R6,DP0+2             ; nothing to cut: an armed voice plays to the end of the sound again; one that is not armed has that end already
    LX R5,DP0+3
    SJMP @lsame
lcut:
    STX R6,DP0+6
    STX R5,DP0+7
    LI R2,04h               ; where the voice is, and a little more (so the rule of a note start, not before start + 64, is kept by itself)
    LCALL @get
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @plus
    CLRW R0
    LI R1,{AHEAD}
    LCALL @plus
    LX R0,DP0+6
    LX R1,DP0+7
    LCALL @after
    JNC @lsnap              ; the end wanted is ahead of that: R0:R1
    LCALL @lnow             ; too late for it: the next zero crossing ahead, but never later than the end the voice has now
    LCALL @after
    JC @lret
    LW R0,R6
    LW R1,R5
    LCALL @lsnap1
    LCALL @lnow
    LCALL @after
    JC @lret
    SJMP @lapply
lnow:                       ; R0:R1 = the end the voice has now
    LX R0,DP0
    LX R1,DP0+1
    LX R7,DP0+13
    JRZ R7,@lnow1
    LX R0,DP0+2
    LX R1,DP0+3
lnow1:
    RET
lsnap1:                     ; R6:R5 = R0:R1 moved on to a zero crossing, up to and including the loop start, as at a note start
    LX R6,DP0+2
    LX R5,DP0+3
    ADI R5,01h
    JNC @lsnap2
    INCW R6
lsnap2:
    LJMP @snap
lsnap:
    LCALL @lsnap1
lsame:                      ; the end it has already: nothing to write
    LCALL @lnow
    CMP R6,R0
    JNZ @lapply
    CMP R5,R1
    JZ @lret
lapply:
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @minus            ; counted from the start, as the voice does
    PUSH R6
    PUSH R5
    LX R7,DP0+13
    JRZ R7,@lwrite
    LX R6,DP0+2             ; where the silence is and how long, for EXT
    LX R5,DP0+3
    LX R4,DP0+9
    LX R3,DP0+11
    ADI R3,0Ch
    LCALL @put2
    LX R6,DP0
    LX R5,DP0+1
    LX R4,DP0+9
    LX R3,DP0+11
    ADI R3,0Dh
    LCALL @put2
lwrite:
    POP R5
    POP R6
    LX R4,DP0+9
    LX R3,DP0+14
    ADI R3,0Ah
    LCALL @put2             ; the new end, for PICK
    LX R5,DP0+14
    LX R3,DP0+10
    ADI R3,0195h
    LJMP @jump              ; and the voice goes there once
"""
def rel(a): return (a - T.VAR) & 0xFFFF
def source():
    s = LP_SOURCE()
    s = change(s, """    OR R7,R6
    STX R7,DP0+R2
    POP R1
    LJMP 1F7Ch
cother:""", """    OR R7,R6
    LW R6,R7
    LX R7,DP0+R2
    CMP R6,R7
    JZ @cset9               ; the value it has: nothing to do
    LW R7,R6
    STX R7,DP0+R2
    JRZ R1,@cset9           ; the end point: also for the voice that is sounding
    LCALL @live
cset9:
    POP R1
    LJMP 1F7Ch
cother:""")
    s = change(s, """    ANI R7,7Fh
    STX R7,DP0+R2
    POP R1
    LJMP 1F7Ch
cloop:""", """    ANI R7,7Fh
    LW R6,R7
    LX R7,DP0+R2
    CMP R6,R7
    JZ @clen9
    LW R7,R6
    STX R7,DP0+R2
    JRNZ R1,@clen9          ; the length, not the random start
    LCALL @live
clen9:
    POP R1
    LJMP 1F7Ch
cloop:""")
    s = change(s, """    LI R1,{TRIM}
    ADD R1,R4
    CLRW R2
""", """    LW R1,R4                ; the kept length of the sound is another sound's now
    SHL R1,1
    ADI R1,%04Xh
    LI R2,FFFFh
    STX R2,DP0+R1
    LI R1,{TRIM}
    ADD R1,R4
    CLRW R2
""" % NLEN)
    s = change(s, """lenok:
    STX R6,DP0+6            ; length
    STX R5,DP0+7
""", """lenok:
    STX R6,DP0+6            ; length
    STX R5,DP0+7
    LW R2,[7Eh]             ; kept for this channel
    ANI R2,F8h
    SHR R2,2
    ADI R2,%04Xh
    LW R7,R6
    STX R7,DP0+R2
    INCW R2
    LW R7,R5
    STX R7,DP0+R2
""" % rel(NLEN))
    s = change(s, "loader:", LIVE.replace("{LOOPREL}", "%04Xh" % rel(LOOP)).replace("{NREL}", "%04Xh" % rel(NLEN)).replace("{LENREL}", "%04Xh" % rel(LEN)).replace("{ENDREL}", "%04Xh" % rel(T.TRIM + 16))
               .replace("{PICK}", "%04Xh" % PICK).replace("{AHEAD}", "%04Xh" % AHEAD) + "loader:")
    s = change(s, """    PUSH DP0
    CLRW DP0H
    LIW DP0L,{TABLE}
""", """    PUSH DP0
    LIW DP0H,0900h          ; no length kept yet
    LIW DP0L,%04Xh
    LI R1,20h
    LI R6,FFFFh
load0:
    STX R6,DP0
    INCW DP0L
    DJNZ R1,@load0
    CLRW DP0H
    LIW DP0L,{TABLE}
""" % NLEN)
    return s.replace("{COUNT}", "%04Xh" % (7 * T.ELEN + 7 * PLEN))
LP_SOURCE, EXT0 = LP.source, T.ext
def ext(): return EXT0() + pick()
def build():
    """The image, labels, listing and code of the drum part (the note-start part is inside the image)."""
    LP.source, T.ext = source, ext
    try: return DR.build()
    finally: LP.source, T.ext = LP_SOURCE, EXT0
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out)
    print("live %04Xh, live1 %04Xh; drum part %04Xh-%04Xh; %d words of room left; sha256 %s" % (lab["live"], lab["live1"], lab["dhook"], lab["dhook"] + len(code) - 1, F.LENS - lab["dhook"] - len(code), hashlib.sha256(out).hexdigest()))

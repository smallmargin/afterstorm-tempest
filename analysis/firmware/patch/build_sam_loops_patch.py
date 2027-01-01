#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH15 = FLASH14 (build_sam_live_patch.py with COMPACT=1) + a repeating note follows Loop Start, the end point and the length
while it sounds. Flashes nothing.

FLASH13 leaves a voice alone when its channel has a loop setting (Bn 6Eh/6Fh not 0). Here such a voice gets a new loop start and a
new end when one of the three settings changes: end point (Bn 68h/69h), length (Bn 6Ch) and loop (Bn 6Eh/6Fh, now also compared with
the value the channel has). Which voices: forward, running, repeating by our loop setting (its loop is 64 samples or more), started
since the last program change of the channel. Reverse and a voice that was started without the loop setting stay as they are, and so
does a voice of a note that plays once when the loop setting is switched on under it. Switching the loop off does nothing to the
sounding voice either: it goes on repeating until it is stopped.

The two values are worked out as a note start does it (round and forw in build_sam_loop_patch.py), from the start the voice was played
from: the end of the part from end point and length, the loop start as a share of the part, moved on to a zero crossing, and the end
moved to where the wave joins it. The end of the sound itself is not in the voice any more (the voice has the end of the part there),
so a note start with a loop keeps it per channel (NEND, 32 words of RAM behind NLEN).

No new DSP code. The voice tests its end with one instruction, LOOP (1A0h + c): position >= end -> position - end + loop start. The
control CPU writes the new loop start, then the new end, one DSP word each. In this order a sample that falls between the two writes
uses the old end with the new loop start: it either plays on or jumps to the new loop start, both inside the old or the new part.
(The other order can throw the position forward past the old end, when the new end lies before the old loop start.)
A position that lies behind a new end comes back by one loop length per sample; the loop is 64 samples or more, so it comes back at
every pitch the Tempest can ask for, and on the way it plays places between the new loop start and where it was.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "../../../tools")]
os.environ["COMPACT"] = "1"
import build_sam_live_patch as V
DR, T, B, F, LP, C = V.DR, V.T, V.B, V.F, V.LP, V.C; OUT = B.OUT.replace("FLASH4", "FLASH15"); change, rel = V.change, V.rel
NLEN, LOOP, LEN = V.NLEN, V.LOOP, V.LEN; NEND = NLEN + 0x20          # the end of the sound, two words per channel, FFFFh = none kept
LLOOP = """
lfork:                      ; from live1, R6:R5 = the word at 195h+c. A channel that repeats: its voice is done here
    LX R3,DP0+12
    ADI R3,{LOOPREL}
    LX R7,DP0+R3
    JRNZ R7,@lfork1
    RET
lfork1:
    LCALL @lloop
    CLRW R5                 ; live1 finds none of its three cases with this and returns
    RET
lloop:                      ; a repeating voice of this channel: R7 = the loop setting, R5 = low part of the word at 195h+c
    DECW R7
    STX R7,DP0+13           ; loop start in 1/256 of the part
    LX R0,DP0+10
    ADI R0,A9A0h
    CMP R5,R0
    JNZ @lloop9             ; an armed end: a note that plays once
    LI R2,07h
    LCALL @get
    STX R6,DP0
    STX R5,DP0+1
    LI R2,06h
    LCALL @get
    LX R0,DP0
    LX R1,DP0+1
    LCALL @minus
    JRNZ R6,@lloop1         ; the loop it has: under 64 samples = the silence of a note that plays once
    CPI R5,0040h
    JNC @lloop9
lloop1:
    LI R2,05h
    LCALL @get
    STX R5,DP0+8            ; page
    LX R3,DP0+12            ; the end of the sound, kept when the note started
    SHL R3,1
    ADI R3,{NENDREL}
    LX R6,DP0+R3
    INCW R3
    LX R5,DP0+R3
    CPI R6,FFFFh
    JZ @lloop9
    STX R6,DP0+2
    STX R5,DP0+3
    LX R3,DP0+12            ; and its length
    SHL R3,1
    ADI R3,{NREL}
    LX R6,DP0+R3
    INCW R3
    LX R5,DP0+R3
    CPI R6,FFFFh
    JZ @lloop9
    STX R6,DP0+6
    STX R5,DP0+7
    LX R3,DP0+12
    ADI R3,{LENREL}
    LX R7,DP0+R3
    STX R7,DP0+15
    LX R3,DP0+12
    ADI R3,{ENDREL}
    LX R2,DP0+R3
    OR R7,R2
    JRZ R7,@lloopall        ; no end point, no length: up to the end of the sound
    LCALL @part
    LX R6,DP0+2
    LX R5,DP0+3
    LCALL @minus            ; the end point
    LCALL @length           ; or start + length, if that comes first
    LX R0,DP0+2
    LX R1,DP0+3
    LCALL @after
    JC @lloopall            ; nothing to cut
    STX R6,DP0+6
    STX R5,DP0+7
    LX R6,DP0+4             ; not before start + 64, as at a note start
    LX R5,DP0+5
    CLRW R0
    LI R1,40h
    LCALL @plus
    LX R0,DP0+6
    LX R1,DP0+7
    LCALL @after
    JNC @lround
    LW R0,R6
    LW R1,R5
    SJMP @lround
lloop9:
    RET
lloopall:
    LX R0,DP0+2
    LX R1,DP0+3
lround:                     ; R0:R1 = end of the part. From here on as forw at a note start
    STX R0,DP0
    STX R1,DP0+1
    LX R2,DP0+13
    JRNZ R2,@lforw1
    LX R6,DP0+4             ; the whole part
    LX R5,DP0+5
    SJMP @lforw3
lforw1:
    LCALL @inside
    LX R6,DP0+4
    LX R5,DP0+5
    LCALL @plus
    PUSH R6
    PUSH R5
    LX R6,DP0               ; at least 64 samples
    LX R5,DP0+1
    CLRW R0
    LI R1,40h
    LCALL @minus
    POP R1
    POP R0
    LCALL @after
    JC @lforw2
    LW R0,R6
    LW R1,R5
lforw2:
    LCALL @minus
    LI R7,0400h
    LCALL @snapin
lforw3:
    STX R6,DP0+6            ; loop start
    STX R5,DP0+7
    LCALL @joint
    STX R6,DP0              ; the end
    STX R5,DP0+1
    LX R6,DP0+6             ; both counted from the start, as the voice does. The loop start first
    LX R5,DP0+7
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @minus
    LI R2,07h
    LCALL @put
    LX R6,DP0
    LX R5,DP0+1
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @minus
    LI R2,06h
    LJMP @put
"""
def source():
    s = LIVE_SOURCE()
    s = change(s, """    LW R3,R6
    ADI R3,%04Xh
    LX R7,DP0+R3
    JRNZ R7,@lout           ; a repeated sound: at the next note
""" % rel(LOOP), "")
    s = change(s, """    LCALL @rdw
    CPI R6,0030h
    JNZ @lret               ; Reverse
""", """    LCALL @rdw
    CPI R6,0030h
    JNZ @lret               ; Reverse
    LCALL @lfork            ; a repeating sound is done there
""")
    s = change(s, """round:                      ; R0:R1 = end of the part (not moved yet), DP0+4/5 its start, DP0+2/3 the end of the sound
    STX R0,DP0
    STX R1,DP0+1
""", """round:                      ; R0:R1 = end of the part (not moved yet), DP0+4/5 its start, DP0+2/3 the end of the sound
    STX R0,DP0
    STX R1,DP0+1
    LW R2,[7Eh]             ; the end of the sound, kept for this channel
    ANI R2,F8h
    SHR R2,2
    ADI R2,%04Xh
    LX R7,DP0+2
    STX R7,DP0+R2
    INCW R2
    LX R7,DP0+3
    STX R7,DP0+R2
""" % rel(NEND))
    s = change(s, """    ADI R1,%04Xh
    LI R2,FFFFh
    STX R2,DP0+R1
""" % NLEN, """    ADI R1,%04Xh
    LI R2,FFFFh
    STX R2,DP0+R1
    ADI R1,20h              ; and its end
    STX R2,DP0+R1
""" % NLEN)
    s = change(s, """    LI R1,20h
    LI R6,FFFFh
load0:
""", """    LI R1,40h
    LI R6,FFFFh
load0:
""")
    s = change(s, """    ANI R6,01h
    OR R7,R6
    STX R7,DP0+R2
    POP R1
    LJMP 1F7Ch
cstart:""", """    ANI R6,01h
    OR R7,R6
    LW R6,R7
    LX R7,DP0+R2
    CMP R6,R7
    JZ @cloop9              ; the value it has: nothing to do
    LW R7,R6
    STX R7,DP0+R2
    LCALL @live             ; also for the voice that is sounding
cloop9:
    POP R1
    LJMP 1F7Ch
cstart:""")
    return change(s, "loader:", LLOOP.replace("{LOOPREL}", "%04Xh" % rel(LOOP)).replace("{NENDREL}", "%04Xh" % rel(NEND)).replace("{NREL}", "%04Xh" % rel(NLEN)).replace("{LENREL}", "%04Xh" % rel(LEN)).replace("{ENDREL}", "%04Xh" % rel(T.TRIM + 16)) + "loader:")
LIVE_SOURCE = V.source
def build():
    """The image, labels, listing and code of the drum part, as build_sam_live_patch.build()."""
    V.source = source
    try: return V.build()
    finally: V.source = LIVE_SOURCE
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out)
    print("live %04Xh, lloop %04Xh; drum part %04Xh-%04Xh; %d words of room left; sha256 %s" % (lab["live"], lab["lloop"], lab["dhook"], lab["dhook"] + len(code) - 1, F.LENS - lab["dhook"] - len(code), hashlib.sha256(out).hexdigest()))

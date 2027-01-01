#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH9 = FLASH5 (build_sam_trim_patch.py) + length and random start (as in FLASH7) + a loop with its own start. Flashes nothing.

New controllers, per MIDI channel, cleared by a program change like start and end; they act on the next note:
  Bn 6Ch v      length: 0 = off, 1-127 = 3 ms to 10 s of the recording, counted from the start point (see build_sam_length_patch.py)
  Bn 6Dh v      random start: every note starts up to v/128 of the sound later than the start point, by chance
  Bn 6Eh/6Fh v  loop = v*2 + (controller & 1): 0 = off, 1 = repeat the whole part between the start and the end of the note, up to
                255 = play it once and then repeat only what comes after (loop-1)/256 of it. Until the voice is stopped.
Without the bitcrush of FLASH6 and FLASH7.

Forward: the voice's loop start and loop end are set, the stock voice program does the rest. Reverse: DSI's code after the voice's
196h plays the sound once and goes to silence. One changed word there (JMP 1A0h) sends the voice to the normal LOOP instruction
instead. The position counts up from 0 in Reverse too, so the sound runs backwards to the start point and then repeats its last part.
A sustained sound (own loop of 64 samples or more) is treated the same way, in the place of its own loop.
Where it joins: the loop start moves on to a zero crossing (at most 400h samples), the end to where the wave passes zero the same way (at
most 400h samples), so it does not click. In a slow wave without a zero crossing near the loop start, the end takes its level instead. Without an end point or length the end stays where it is: the sound keeps its exact length.
Sounds shorter than 256 samples are not changed. A note that has to wait for a voice (all 63 busy) is played without cuts and loop.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_sam_length_patch as L
T, B = L.T, L.B; OUT = B.OUT.replace("FLASH4", "FLASH9"); LEN, RND, SEED, LENS, LOOP = L.LEN, L.RND, L.SEED, L.LENS, 0x10E0; change, lengths = L.change, L.lengths
ARMED, FLAG, FULL, LOPAGE, NEW = T.ARMED, T.FLAG, T.FULL, T.LOPAGE, T.NEW                      # for the tests of the parts taken over
def source():
    s = change(L.source(), """    OR R0,R2
    JRZ R0,@done
    JRZ R2,@nornd
""", """    OR R0,R2
    ADI R3,20h
    LX R7,DP0+R3            ; loop
    OR R0,R7
    JRZ R0,@done
    JRZ R2,@nornd
""")
    s = change(s, """held:                       ; a loop of 64 samples or more is a sustained sound: cut up to the loop end, no end point
    CLRW R6
    STX R6,DP0+14
    STX R6,DP0+15
""", """held:                       ; a loop of 64 samples or more is a sustained sound: cut up to the loop end, no end point
    LCALL @looped
    JRNZ R7,@held2          ; (unless the sound is to be repeated as a whole)
    CLRW R6
    STX R6,DP0+14
    STX R6,DP0+15
held2:
""")
    s = change(s, """endok2:
    LCALL @snap
""", """endok2:
    LCALL @looped
    JRZ R7,@endok3
    LJMP @round
endok3:
    LCALL @snap
""")
    s = change(s, """done2:                      ; a sustained sound""", """done2:
    LCALL @looped
    JRZ R7,@done2a
    LX R0,DP0+2             ; no end point: repeat up to the end of the sound
    LX R1,DP0+3
    LJMP @round
done2a:                     ; a sustained sound""")
    s = change(s, """last:                       ; R0:R1 = new end. Reverse starts there; forward stops there
""", """looped:                     ; R7 = loop of this channel; changes R2, R3
    LW R2,[7Eh]
    ANI R2,F8h
    SHR R2,3
    ADI R2,{LOOPAT}
    LX R7,DP0+R2
    RET
snapend:                    ; R6:R5 = R0:R1, moved on (at most 400h samples, and before R6:R5) to where the wave can go on at DP0+6/7:
    LCALL @minus            ; it passes the level it has there, the same way. That level is 0 if the place lies on a zero crossing
    LI R7,0400h
    JRNZ R6,@snapend1
    CMP R5,R7
    JC @snapend1
    LW R7,R5
snapend1:
    LW R6,R0
    LW R5,R1
    JRZ R7,@snapend9
    JRZ R5,@snapend9
    PUSH R7
    PUSH R6
    PUSH R5
    LX R6,DP0+6
    LX R5,DP0+7
    LCALL @look
    LX R1,DP1+R2
    LW R0,R1
    JRZ R2,@snapend10       ; first of a 64K page: there is no sample before
    DECW R2
    LX R0,DP1+R2++          ; the sample before
snapend10:
    INCW R2
    LX R4,DP1+R2            ; and the one after
    LW R3,R0
    ANI R3,8000h
    LW R0,R1
    ANI R0,8000h
    ADD R3,R0
    JRZ R3,@snapend2
    CLRW R1                 ; a zero crossing
snapend2:
    ADI R1,8000h            ; R1 = level; from here on all values are 8000h higher, so that they compare without a sign
    ADI R4,8000h
    CLRW R3
    CMP R4,R1
    JNC @snapend3
    INCW R3                 ; R3 = 1: the wave goes up there
snapend3:
    POP R5
    POP R6
    PUSH R3
    LCALL @look
    POP R3
    POP R7
    DECW R2
    LX R0,DP1+R2++
    ADI R0,8000h
snapend4:
    LX R4,DP1+R2
    ADI R4,8000h
    CMP R4,R1
    JZ @snapend8
    JC @snapend5
    JRNZ R3,@snapend6       ; below the level
    CMP R0,R1
    JC @snapend8            ; and the one before was not: going down
    SJMP @snapend6
snapend5:
    JRZ R3,@snapend6        ; above
    CMP R0,R1
    JNC @snapend8           ; going up
snapend6:
    LW R0,R4
    INCW R2
    JRZ R2,@snapend9        ; end of a 64K page
    DJNZ R7,@snapend4
snapend9:
    RET
snapend8:
    LW R5,R2
    RET
round:                      ; R0:R1 = end of the part (not moved yet), DP0+4/5 its start, DP0+2/3 the end of the sound
    STX R0,DP0
    STX R1,DP0+1
    LCALL @looped
    DECW R7
    STX R7,DP0+13           ; loop start in 1/256 of the part
    LCALL @reverse
    JRZ R7,@forw
    LJMP @backw
forw:
    LX R2,DP0+13
    JRNZ R2,@forw1
    LX R6,DP0+4             ; the whole part
    LX R5,DP0+5
    SJMP @forw3
forw1:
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
    POP R0                  ; R0:R1 = loop start, R6:R5 = the latest possible one
    LCALL @after
    JC @forw2
    LW R0,R6
    LW R1,R5
forw2:
    LCALL @minus
    LI R7,0400h
    LCALL @snapin
forw3:
    STX R6,DP0+6            ; loop start
    STX R5,DP0+7
    LCALL @joint
    LI R2,06h
    LCALL @put
    LX R6,DP0+6
    LX R5,DP0+7
    LI R2,07h
    LCALL @put
    LJMP @done
backw:                      ; from the end down to the start, then from the end less the loop start down to the start again
    LX R0,DP0+4
    LX R1,DP0+5
    STX R0,DP0+6
    STX R1,DP0+7
    LCALL @joint            ; (as if it were the whole part)
    STX R6,DP0
    STX R5,DP0+1
    LI R2,06h
    LCALL @put
    LX R0,DP0
    LX R1,DP0+1
    LX R2,DP0+13
    JRZ R2,@backw3          ; the whole part
    LCALL @inside
    LX R6,DP0
    LX R5,DP0+1
    LCALL @minus
    PUSH R6
    PUSH R5
    LX R6,DP0+4             ; at least 64 samples
    LX R5,DP0+5
    CLRW R0
    LI R1,40h
    LCALL @plus
    POP R1
    POP R0
    LCALL @after
    JNC @backw1
    LW R0,R6
    LW R1,R5
backw1:
    LX R6,DP0+4             ; it has to join the start
    LX R5,DP0+5
    STX R6,DP0+6
    STX R5,DP0+7
    LX R6,DP0
    LX R5,DP0+1
    ADI R5,01h
    JNC @backw2
    INCW R6
backw2:
    LCALL @snapend
    LW R0,R6
    LW R1,R5
backw3:                     ; R0:R1 = where the repeated part begins; loop start = start + end - this
    LX R6,DP0
    LX R5,DP0+1
    LCALL @minus
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @plus
    LI R2,07h
    LCALL @put
    LX R4,DP0+9
    LX R3,DP0+11
    ADI R3,0Dh
    CLRW R6
    LI R5,01h
    LCALL @put2             ; not 0: this slot's program is changed
    LX R5,DP0+10
    LI R3,0196h
    ADD R3,R5
    ADI R5,01A0h
    LCALL @jump
    LJMP @done
inside:                     ; R0:R1 = R2 / 256 of the part; uses DP0+6/7
    LX R6,DP0
    LX R5,DP0+1
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @minus
    STX R6,DP0+6
    STX R5,DP0+7
    LJMP @part
joint:                      ; R6:R5 = the end of the part, moved so that it joins DP0+6/7; the end of the sound itself stays
    LX R0,DP0
    LX R1,DP0+1
    LX R6,DP0+2
    LX R5,DP0+3
    CMP R0,R6
    JNZ @joint1
    CMP R1,R5
    JZ @joint9
joint1:
    ADI R5,01h
    JNC @joint2
    INCW R6
joint2:
    LJMP @snapend
joint9:
    RET
last:                       ; R0:R1 = new end. Reverse starts there; forward stops there
""")
    s = change(s, """    LW R1,R6
    ANI R1,02h
    JRNZ R1,@cother
    LW R1,R6
    ANI R1,01h
    SHL R1,4
""", """    LW R1,R6
    ANI R1,02h
    JRNZ R1,@cloop
    LW R1,R6
    ANI R1,01h
    SHL R1,4
""")
    s = change(s, """cstart:
    CLRW R1
""", """cloop:                      ; 6Eh, 6Fh
    LX R2,DP0+R3+2
    ANI R2,0Fh
    ADI R2,{LOOPCH}
    LX R7,DP0+R3+3
    ANI R7,7Fh
    SHL R7,1
    ANI R6,01h
    OR R7,R6
    STX R7,DP0+R2
    POP R1
    LJMP 1F7Ch
cstart:
    CLRW R1
""")
    s = change(s, """    ADI R1,20h
    STX R2,DP0+R1
    ADI R1,10h
    STX R2,DP0+R1
    LI R1,0BE7h
""", """    ADI R1,20h
    STX R2,DP0+R1
    ADI R1,10h
    STX R2,DP0+R1
    ADI R1,20h
    STX R2,DP0+R1
    LI R1,0BE7h
""")
    s = change(s, """    LI R7,0200h
    JRNZ R6,@snapfar
""", """    LI R7,0200h
snapin:                     ; R7 = how far to look at most
    JRNZ R6,@snapfar
""")
    return s.replace("{LOOPAT}", "%04Xh" % (LOOP - T.VAR)).replace("{LOOPCH}", "%04Xh" % LOOP)
def build():
    """The image, labels, listing and code."""
    keep = T.SRC; T.SRC = source()
    try: img, lab, items, code = T.build()
    finally: T.SRC = keep
    o = lambda a: a + 0x80; t = lengths(); assert not any(img[o(LENS):o(LENS) + 128]) and LENS + 128 <= B.LIMIT, "no room for the table"; img[o(LENS):o(LENS) + 128] = t; return img, lab, items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); new = lab["trim"]
    print("code %04Xh-%04Xh, table at %04Xh; sha256 %s" % (new, new + len(code) - 1, LENS, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - new:a - new + n]), l))

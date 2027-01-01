#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH7 = FLASH6 (build_sam_crush_patch.py) + length and random start for each sample oscillator. Flashes nothing.

New controllers, per MIDI channel, cleared by a program change like start and end; they act on the next note:
  Bn 6Ch v   length: 0 = off, 1-127 = 3 ms to 10 s of the recording (table `lengths`), counted from the start point.
             The sound ends there or at its end point, whichever comes first, on the next zero crossing.
  Bn 6Dh v   random start: every note starts up to v/128 of the sound later than the start point, by chance
With a short length and a random start, a roll plays small pieces from all over a sound (faux granular).
The length is measured in the recording, so it gets shorter in time when the sound is played higher, like the sound itself.
Built by changing the source text of FLASH5, so that everything about the note start stays in one place.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_sam_crush_patch as C
T, B = C.T, C.B; OUT = B.OUT.replace("FLASH4", "FLASH7"); LEN, RND, SEED, LENS = 0x10B0, 0x10C0, 0x10D0, 0x3F00; OLD = T.SRC
def lengths(): return [0] + [round(44.1 * 3 * (10000 / 3) ** (k / 126) / 8) for k in range(127)]        # in steps of 8 samples
def change(s, old, new): assert s.count(old) == 1, (s.count(old), old); return s.replace(old, new)
def source():
    s = change(OLD, """    STX R0,DP0+13
    STX R1,DP0+14
    OR R0,R1
    JRZ R0,@done
""", """    STX R0,DP0+13
    STX R1,DP0+14
    LI R2,20h
    ADD R3,R2
    LX R7,DP0+R3            ; length
    STX R7,DP0+15
    OR R0,R1
    OR R0,R7
    ADI R3,10h
    LX R2,DP0+R3            ; random start
    OR R0,R2
    JRZ R0,@done
    JRZ R2,@nornd
    LCALL @random
nornd:
""")
    s = change(s, """    LX R2,DP0+14
    JRZ R2,@done2
""", """    LX R2,DP0+14
    LX R7,DP0+15
    OR R2,R7
    JRZ R2,@done2
    LX R2,DP0+14
""")
    s = change(s, """    SCALL @minus            ; new end
""", """    SCALL @minus            ; new end
    LCALL @length
    LX R0,DP0+2
    LX R1,DP0+3
    LCALL @after
    JC @done2               ; nothing to cut
""")
    s = change(s, """done3:
    LJMP @done
""", """done3:
    LJMP @done
length:                     ; R6:R5 = the lower one of R6:R5 and start + length
    LX R7,DP0+15
    JRZ R7,@length9
    PUSH R6
    PUSH R5
    PUSH DP0
    CLRW DP0H
    LIW DP0L,{LENS}
    LW R3,R7
    LX R1,DP0+R3
    POP DP0
    LW R0,R1
    SHR R0,13
    SHL R1,3
    LX R6,DP0+4
    LX R5,DP0+5
    LCALL @plus
    POP R1
    POP R0                  ; R0:R1 = the end so far
    LCALL @after
    JNC @length9
    LW R6,R0
    LW R5,R1
length9:
    RET
random:                     ; start = start + chance * R2 / 128, at most 255
    LI R1,{SEEDAT}
    LX R7,DP0+R1
    LI R3,05h
random1:                    ; five times n = 5 n + 1C9Dh: n runs through all 65536 values
    LW R0,R7
    SHL R0,2
    ADD R7,R0
    ADI R7,1C9Dh
    DJNZ R3,@random1
    STX R7,DP0+R1
    SHR R7,8
    UMUL R2
    SHR R7,7
    LX R0,DP0+13
    ADD R7,R0
    CPI R7,0100h
    JNC @random2
    LI R7,FFh
random2:
    STX R7,DP0+13
    RET
""")
    s = change(s, """    CPI R1,B068h            ; 68h-6Bh
    JNZ @cother
""", """    CPI R1,B068h            ; 68h-6Bh
    JNZ @ctrl3
""")
    s = change(s, """cstart:
    CLRW R1
""", """ctrl3:
    CPI R1,B06Ch            ; 6Ch-6Fh
    JNZ @cother
    LW R1,R6
    ANI R1,02h
    JRNZ R1,@cother
    LW R1,R6
    ANI R1,01h
    SHL R1,4
    LX R2,DP0+R3+2
    ANI R2,0Fh
    ADD R2,R1
    ADI R2,{LEN}
    LX R7,DP0+R3+3
    ANI R7,7Fh
    STX R7,DP0+R2
    POP R1
    LJMP 1F7Ch
cstart:
    CLRW R1
""")
    s = change(s, """    ADI R1,10h
    STX R2,DP0+R1
    LI R1,0BE7h
""", """    ADI R1,10h
    STX R2,DP0+R1
    ADI R1,20h
    STX R2,DP0+R1
    ADI R1,10h
    STX R2,DP0+R1
    LI R1,0BE7h
""")
    for n, v in dict(LENS=LENS, LEN=LEN, SEEDAT=SEED - T.VAR).items(): s = s.replace("{%s}" % n, "%04Xh" % v)
    return s.replace("SCALL @", "LCALL @")               # the longer code puts some routines out of reach of the short call
ARMED, FLAG, FULL, LOPAGE, NEW = T.ARMED, T.FLAG, T.FULL, T.LOPAGE, T.NEW                      # for the tests of the parts taken over
def build():
    T.SRC = source()
    try: img, lab, items, code = C.build()
    finally: T.SRC = OLD
    o = lambda a: a + 0x80; t = lengths(); assert max(t) < 65536 and not any(img[o(LENS):o(LENS) + 128]) and LENS + 128 <= B.LIMIT, "no room for the table"; img[o(LENS):o(LENS) + 128] = t; return img, lab, items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); last = max(a for a in range(LENS) if img[a + 0x80])
    print("code up to %04Xh of %04Xh; sha256 %s" % (last, LENS, hashlib.sha256(out).hexdigest())); print("lengths in ms:", [round(8 * v / 44.1, 1) for v in lengths()[1::14]])

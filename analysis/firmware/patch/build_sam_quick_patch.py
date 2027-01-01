#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH26 = FLASH25 (build_sam_filter_patch.py) + quicker searches for a quiet place. Flashes nothing. What is found is the same, sample for sample.

A start, end or loop point moves on to a place where the wave passes zero (`snap`, at most 512 samples on), and a loop's end to where the wave passes the
level of the loop's start in the same direction (`snapend`, at most 1,024). While a note sounds, every change of a point does that again. One change could
cost the control processor up to 22,000 instructions, about 5 ms; a macro pad or an LFO on Trim Start sends a hundred changes a second for each voice.
Both loops did about eleven instructions a sample, because they looked at the sample before as well. But as long as nothing is found, the sample before
is known to lie on one side: one short loop for each side, four to six instructions a sample.

  qsnap  in the place of snap's loop           qend  in the place of snapend's loop
Two words in place at each, LJMP to the new code behind the filter's. The end of a 64K page still ends a search: the count is cut to it beforehand.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sam_filter_patch as I
from build_sam_filter_patch import B, T, END, KSTART
from build_sam_filter_patch import *                       # the constants, for the tests
OUT = B.OUT.replace("FLASH4", "FLASH26")
SRC_QUICK = """
qsnap:                      ; R2 = first place, R7 = how many, R5 = low part to change
    DECW R2
    LX R0,DP1+R2++          ; the sample before
    LCALL @qpage
    ANI R0,8000h
    JRNZ R0,@qneg
qpos:                       ; it is not negative: on to a zero or a negative one
    LX R4,DP1+R2++
    JRZ R4,@qyes
    ANI R4,8000h
    JRNZ R4,@qyes
    DJNZ R7,@qpos
    RET
qneg:                       ; it is negative: on to one that is not
    LX R4,DP1+R2++
    ANI R4,8000h
    JRZ R4,@qyes
    DJNZ R7,@qneg
    RET
qyes:
    DECW R2
    LW R5,R2
    RET
qpage:                      ; no further than the end of the 64K page
    LW R4,R2
    NEG R4
    CMP R4,R7
    JC @qpage1
    LW R7,R4
qpage1:
    RET
qend:                       ; the same, R1 = the level + 8000h, R3 = 1: the wave goes up there
    DECW R2
    LX R0,DP1+R2++
    ADI R0,8000h
    LCALL @qpage
    JRZ R3,@qdown
    CMP R0,R1
    JNC @qulow
quhigh:                     ; at the level or above: only the level itself, or on once it is below
    LX R4,DP1+R2++
    ADI R4,8000h
    CMP R4,R1
    JZ @qyes
    JNC @qulow1
    DJNZ R7,@quhigh
    RET
qulow1:
    DJNZ R7,@qulow
    RET
qulow:                      ; below: on to the level or above
    LX R4,DP1+R2++
    ADI R4,8000h
    CMP R4,R1
    JC @qyes
    DJNZ R7,@qulow
    RET
qdown:
    CMP R0,R1
    JC @qdhigh
qdlow:                      ; below: only the level itself, or on once it is above
    LX R4,DP1+R2++
    ADI R4,8000h
    CMP R4,R1
    JZ @qyes
    JC @qdhigh1
    DJNZ R7,@qdlow
    RET
qdhigh1:
    DJNZ R7,@qdhigh
    RET
qdhigh:                     ; at the level or above: on to the level or below
    LX R4,DP1+R2++
    ADI R4,8000h
    CMP R4,R1
    JZ @qyes
    JNC @qyes
    DJNZ R7,@qdhigh
    RET
"""
def build():
    img, lab, items0, code0 = I.build(); img = list(img); o = lambda a: a + 0x80
    new = max(a for a in range(END) if img[o(a)]) + 1; code, lb, items = T.assemble(list(img), new, SRC_QUICK, {}); assert new + len(code) <= END and not any(img[o(new):o(new) + len(code)])
    head = T.assemble(list(img), new, "x:\n    DECW R2\n    LX R0,DP1+R2++\n", {})[0]; one = T.assemble(list(img), new, "x:\n    LX R4,DP1+R2\n", {})[0]; add = T.assemble(list(img), new, "x:\n    ADI R0,8000h\n", {})[0]
    find = lambda pat: [a for a in range(0x2000, new) if img[o(a):o(a) + len(pat)] == pat]
    a, b = find(head + one), find(head + add + one); assert len(a) == len(b) == 1, ([hex(x) for x in a], [hex(x) for x in b])
    for at, to in ((a[0], "qsnap"), (b[0], "qend")): img[o(at):o(at) + 2] = [0xD0CE, lb[to]]                    # LJMP
    img[o(new):o(new) + len(code)] = code
    return img, dict(lab, **{"q_" + k: v for k, v in lb.items()}, quickcode=new, quicksites=(a[0], b[0])), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(END) if img[a + 0x80])
    print("%d words at %04Xh, two words in place at %s; %d words of room left below 3F00h; sha256 %s" % (len(code), lab["quickcode"], " and ".join("%04Xh" % a for a in lab["quicksites"]), END - 1 - top, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - lab["quickcode"]:a - lab["quickcode"] + n]), l))

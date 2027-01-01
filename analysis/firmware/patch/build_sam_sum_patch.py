#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH17 = FLASH16 (build_sam_starts_patch.py) + the chip adds up what it has stored. Flashes nothing.

Operations 1 to 7 (top nibble of the pointer, as the others in build_sam_bulk_patch.py): in the place of 64 words of memory the
chip sends 32 pairs of sums over the memory from the pointer on. Operation k: each pair covers 8 << k words (16, 32, ... 1024), so
one block of 64 words answers for 512 to 32,768 words. A pair is (A, B), each 16 bits: for every word w in turn A += w, B += A
(Fletcher's sums; a changed word, two swapped words and a missing or doubled word change them).
The pointer goes on by the words covered, into the next page where needed, and the operation stays in it: the eight blocks of
one read command (53h) are eight blocks of sums, 4,096 to 262,144 words. A plain read needs its address set again, which the tools always do.
What it is for: checking a sound after writing it without reading it all back over USB.
Why the size is the computer's choice: how long the control CPU needs for 1,024 words is not known, and the Main OS waits only so
long for a block. The tool starts small and uses what the unit answers.
The address must be a multiple of the words one block covers (32 * 8 << k): the index runs in 16 bits inside one 64K page.
Like every operation but read and echo it uses up an open load. On older firmware operations 1 to 7 send the load buffer.
The control CPU does nothing else while it adds up one block, like a plain read: the same loop, with more memory reads per byte.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ["COMPACT"] = "1"
import build_sam_starts_patch as W
T, B = W.T, W.B; OUT = B.OUT.replace("FLASH4", "FLASH17"); END = 0x3F00; PAIRS = 32
SRC = """
ops:                        ; from the operation switch: R4 = operation, DP1 = the pointer without it, R1 = PTR
    CPI R4,B000h
    JNZ @notprog
    LJMP {PROG}
notprog:
    LW R0,R4
    ANI R0,8000h
    JRZ R0,@sum             ; 1000h-7000h
    LJMP {SENDBUF}
sum:
    LI R3,{ACC}
    STX R4,DP0+R3           ; kept: the operation goes back into the pointer
    SHR R4,8
    SHR R4,4
    LI R7,08h
sum0:
    SHL R7,1
    DJNZ R4,@sum0
    LI R3,{CNT}
    STX R7,DP0+R3           ; words in one pair of sums: 8 << operation
    CLRW R2
    LI R1,{PAIRS}
sum1:
    LI R3,{CNT}
    LX R7,DP0+R3
    CLRW R0
    CLRW R3
sum2:
    LX R6,DP1+R2++
    ADD R0,R6               ; A += word
    ADD R3,R0               ; B += A
    DJNZ R7,@sum2
    LW R7,R3
    LW R6,R0
    SCALL @put
    JRZ R5,@sum9
    LW R6,R7
    SCALL @put
    JRZ R5,@sum9
    DJNZ R1,@sum1
    LI R1,{PTR}
    LX R6,DP0+R1+3          ; the operation, kept above
    LX R3,DP0+R1+1          ; the pointer goes on by the words covered
    ADD R3,R2
    JNC @sum8
    INCW R6                 ; into the next page
sum8:
    STX R3,DP0+R1+1
    LX R3,DP0+R1            ; and keeps the operation
    ADD R3,R6
    STX R3,DP0+R1
sum9:
    LJMP {STOP}
put:                        ; send R6, low byte first; R5 = 0 when the port did not take it. Keeps R1, R2, R7
    LW R3,R6
    ANI R3,FFh
    LCALL {SEND}
    JRZ R5,@put9
    LW R3,R6
    SHR R3,8
    LCALL {SEND}
put9:
    RET
"""
def sums(words, k):
    """What operation k sends for these words: pairs (A, B) as a flat list, one pair per 8 << k words."""
    n = 8 << k; out = []
    for i in range(0, len(words) - n + 1, n):
        a = b = 0
        for w in words[i:i + n]: a = (a + w) & 0xFFFF; b = (b + a) & 0xFFFF
        out += [a, b]
    return out
def build():
    img, lab, items0, code0 = W.build(); img = list(img); o = lambda a: a + 0x80; sw = lab["sendbuf"] - 3
    assert img[o(sw):o(sw) + 3] == [0xD449, 0xB000, 0xE200 | (lab["prog"] - lab["sendbuf"]) & 0xFF], "the operation switch is not where it was"
    new = max(a for a in range(END) if img[o(a)]) + 1
    sym = dict(PROG=lab["prog"], SENDBUF=lab["sendbuf"], SEND=lab["send"], STOP=lab["stop"], PTR=B.PTR, CNT=B.CNT, ACC=B.ACC, PAIRS=PAIRS); assert B.ACC == B.PTR + 3 and B.CNT == B.PTR + 2
    code, lab17, items = T.assemble(list(img), new, SRC, sym); assert new + len(code) <= END and not any(img[o(new):o(new) + len(code)]), "area not empty"
    img[o(new):o(new) + len(code)] = code; img[o(sw):o(sw) + 2] = [0xD0CE, lab17["ops"]]
    return img, dict(lab, **{"s_" + k: v for k, v in lab17.items()}, switch=sw, sumcode=new), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(END) if img[a + 0x80])
    print("%d words at %04Xh; %d words of room left; sha256 %s" % (len(code), lab["sumcode"], END - 1 - top, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - lab["sumcode"]:a - lab["sumcode"] + n]), l))

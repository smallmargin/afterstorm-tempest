#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH21 = FLASH20 (build_sam_pict_patch.py) with the added voice routines kept once in the flash. Nothing to hear. Flashes nothing.

The seven voices of a sample DSP each have their own copy of three added routines: EXT (end point, 15 words), PICK (a new end during a
note, 12) and MOVE (a new part of a looped note, 18). They differ only in addresses. FLASH16 keeps MOVE once and the loader makes the
seven; EXT and PICK were still stored seven times, 189 DSP words = 378 words of flash. Here all three are kept once and one loader loop
makes them, going through the table once and writing each word to all seven voices:
  block:  number of words, 0, then for each word: its upper 16 bits; its lower 8 bits, and in the byte above them what one voice adds
  end:    0, FFh (not 0: the builders put the next piece behind the last word that is not 0)
After power-on every word in every DSP is the same as with FLASH20 (tested in emulation). Register use as in DSI's code: a write to a DSP
leaves R3, R5 and R6 as they are (13F2h-13F4h of the stock image writes one value to two places that way).
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sam_pict_patch as PI, build_sam_starts_patch as W
B, R, T, V = PI.B, PI.R, PI.T, W.V; OUT = B.OUT.replace("FLASH4", "FLASH21"); END = R.END
BLOCKS = (T.ELEN, V.PLEN, W.MLEN)
def templates():
    """[(words of voice 0, what one voice adds to each)] for the three routines."""
    all_ = W.EXT1() + W.move(); out = []; at = 0
    for n in BLOCKS:
        seven = all_[at:at + 7 * n]; w0 = seven[:n]; step = [b - a for a, b in zip(w0, seven[n:2 * n])]; at += 7 * n
        assert all(0 <= x < 256 for x in step) and all(seven[n * k + i] == w0[i] + k * step[i] for k in range(7) for i in range(n)); out.append((w0, step))
    assert at == len(all_); return out
def ext(): return [x for w0, _ in templates() for x in [len(w0) << 8] + w0] + [0xFF]
LOAD = """    PUSH R2
    PUSH R7
onceb:
    LX R2,DP0               ; words in this block = distance from voice to voice; 0 = all done
    INCW DP0L
    INCW DP0L
    JRZ R2,@oncee
    LW R1,R2
oncew:
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    LW R0,R5
    SHR R0,8                ; what one voice adds
    ANI R5,FFh
    PUSH R1
    PUSH R3
    LI R1,07h
onces:
    WRSAM
    ADD R3,R2
    ADD R5,R0
    LW R7,R5
    SHR R7,8
    ADD R6,R7
    ANI R5,FFh
    DJNZ R1,@onces
    POP R3
    POP R1
    INCW R3
    DJNZ R1,@oncew
    SHL R2,1                ; over the six other voices, to the next block
    ADD R3,R2
    SHL R2,1
    ADD R3,R2
    SJMP @onceb
oncee:
    POP R7
    POP R2
    POP DP0
"""
SOURCE16 = W.source
def source():
    s = SOURCE16(); i = s.index("    LI R1,%04Xh\nload1:" % (7 * T.ELEN + 7 * V.PLEN)); tail = "    JNZ @lgen0\n    POP R7\n    POP DP0\n"; j = s.index(tail, i) + len(tail)
    return s[:i] + LOAD + s[j:]
def build():
    keep = W.source, W.ext, W.template; three = templates()
    # FLASH16's builder looks for its one template in the image and puts the steps in; here that is done for the three below
    W.source, W.ext, W.template = source, ext, lambda: (three[2][0][:15], [0] * 15)
    try: img, lab, items, code = PI.build()
    finally: W.source, W.ext, W.template = keep
    img = list(img); t = [x for w in ext() for x in (w >> 8, w & 255)]; at = [a for a in range(len(img) - len(t)) if img[a:a + len(t)] == t]; assert len(at) == 1, at; k = at[0]
    for w0, step in three:
        k += 2
        for x in step: img[k + 1] |= x << 8; k += 2
    return img, dict(lab, mtab=at[0] - 0x80), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(END) if img[a + 0x80])
    print("table at %04Xh; last word %04Xh; %d words of room below 3F00h; sha256 %s" % (lab["mtab"], top, END - 1 - top, hashlib.sha256(out).hexdigest()))

#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH6 = FLASH5 (build_sam_trim_patch.py) + bitcrush and lower sample rate for the digital oscillators. Flashes nothing.

Where: the small DSP of each voice (program 2A5Dh), after its two sample oscillators are added and before Pre/Post Filter.
New controllers, on either of the voice's two MIDI channels (channel 0/1 = voice 1 ... 10/11 = voice 6):
  Bn 6Ah v   bits: v / 8 = bits taken away, 0-14 (16 bits down to 2, which is three levels)
  Bn 6Bh v   sample rate: 44100 Hz / 2^(v / 18), so 0 = unchanged, 36 = 11 kHz, 127 = 332 Hz
A program change on the even channel sets both to 0, before the note (as FLASH5 does with start and end).
With both at 0 the DSP runs DSI's program word for word: one word (01Ch) is changed to switch the effect on.

DSP code: a counter takes a new sample each time it passes ONE and holds the last one otherwise. The bits are taken from the
size without the sign, rounded, so silence stays silence and positive and negative halves are treated alike.
X0 is never used: in the interrupt it holds the way back (IRET).
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "../../../tools")]
import build_sam_trim_patch as T, p24asm
B = T.B; OUT = B.OUT.replace("FLASH4", "FLASH6"); CTRL, PROG, LOADER = T.CTRL, T.PROG, 0x2A5A
CNT, STEP, HOLD, MASK, HALF, ONE, CRUSH = 0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x30; UNIT = 0x400000
DSP = """
    L R1,CNT
    ADA R1,STEP
    L R2,ONE
    JA R2,R1,hold
    SBA R1,ONE
    S R0,X1
    LW X3,X1
    JBZ X1,15,pos
    NEG X1
pos:
    LW X2,HALF
    ADD X1,X2
    LW X2,MASK
    AND X1,X2
    JBZ X1,15,small
    LI X1,7FFFh
small:
    JBZ X3,15,plus
    NEG X1
plus:
    L R0,X1
    S R0,HOLD
hold:
    S R1,CNT
    L R0,HOLD
    MUL R0,008h
    JMP 01Dh
"""
NAMES = "".join("%s = %02Xh\n" % (n, globals()[n]) for n in ("CNT", "STEP", "HOLD", "MASK", "HALF", "ONE"))
def dsp(): return p24asm.assemble(NAMES + DSP, CRUSH)[0]
def words():
    """All words from CNT to the end of the added code; the effect starts neutral."""
    w = [0] * (CRUSH - CNT) + dsp(); w[STEP - CNT] = w[ONE - CNT] = UNIT; w[MASK - CNT] = 0xFFFF00; return w
def steps(): return [round((UNIT >> 8) * 2 ** (-v / 18)) for v in range(128)]
STOCK, ON = 0xE0E008, 0x30A800 | CRUSH                      # word 01Ch: MUL R0,008h or JMP to the added code
SRC = """
cctrl:                      ; at 1F78h, before FLASH5's: R6 = status and controller, channel at R3+2, value at R3+3
    PUSH R1
    LW R1,R6
    ANI R1,FFFEh
    CPI R1,B06Ah
    JNZ @cother2
    LX R1,DP0+R3+2
    CPI R1,0Ch
    JC @cother2             ; only channels 0-11 have a sample voice
    LX R7,DP0+R3+3
    ANI R7,7Fh
    SHR R1,1
    ANI R6,01h
    JRNZ R6,@crate
    LCALL @cbits
    SJMP @cdone
crate:
    LCALL @crates
cdone:
    POP R1
    LJMP 1F7Ch
cother2:
    POP R1
    LJMP {OLDCTRL}
voice:                      ; R4 = DSP of voice R1
    ADI R1,0BF7h
    LX R4,DP0+R1
    LI R4H,08h
    RET
cbits:                      ; R7 = 0-127
    PUSH R0
    PUSH R2
    PUSH R3
    PUSH R4
    PUSH R5
    PUSH R7
    SCALL @voice
    LW R1,R7
    SHR R1,3
    CPI R1,0Fh
    JNZ @cb1
    LI R1,0Eh
cb1:
    LI R6,FFFFh
    CLRW R0                 ; half of the smallest step
    JRZ R1,@cb3
    LI R0,0001h
    LI R6,FFFEh
    DECW R1
    JRZ R1,@cb3
cb2:
    SHL R0,1
    SHL R6,1
    DJNZ R1,@cb2
cb3:
    CLRW R5
    LI R3,{MASK}
    WRSAM
    LW R6,R0
    LI R3,{HALF}
    WRSAM
    SCALL @onoff
cback:
    POP R7
    POP R5
    POP R4
    POP R3
    POP R2
    POP R0
    RET
crates:
    PUSH R0
    PUSH R2
    PUSH R3
    PUSH R4
    PUSH R5
    PUSH R7
    SCALL @voice
    LI R2,{STEPS}
    ADD R2,R7
    PUSH DP0
    CLRW DP0H
    CLRW DP0L
    LX R6,DP0+R2
    POP DP0
    CLRW R5
    LI R3,{STEP}
    WRSAM
    SCALL @onoff
    SJMP @cback
onoff:                      ; effect on if bits or rate is not neutral
    LI R3,{MASK}
    RDSAM
    INCW R6
    JRNZ R6,@on
    LI R3,{STEP}
    RDSAM
    CPI R6,{UNITH}
    JNZ @on
    LI R6,{STOCKH}
    LI R5L,{STOCKL}
    SJMP @put3
on:
    LI R6,{ONH}
    LI R5L,{ONL}
put3:
    LI R3,1Ch
    WRSAM
    RET
cprog:                      ; at 07DDh: R4 = channel. Even channel: both off
    PUSH R1
    PUSH R6
    PUSH R7
    LW R1,R4
    CPI R1,0Ch
    JC @cp1
    ANI R1,01h
    JRNZ R1,@cp1
    LW R1,R4
    SHR R1,1
    CLRW R7
    PUSH R1
    PUSH DP0
    LIW DP0H,0900h
    CLRW DP0L
    LCALL @cbits
    POP DP0
    POP R1
    PUSH DP0
    LIW DP0H,0900h
    CLRW DP0L
    LCALL @crates
    POP DP0
cp1:
    POP R7
    POP R6
    POP R1
    LJMP {OLDPROG}
cload:                      ; at 2A5Ah: put the added code into the DSP before it starts
    PUSH R1
    PUSH R3
    PUSH R5
    PUSH R6
    PUSH DP0
    CLRW DP0H
    LIW DP0L,{TABLE}
    LI R3,{CNT}
    LI R1,{COUNT}
    LI R4H,08h
cl1:
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    WRSAM
    INCW R3
    DJNZ R1,@cl1
    LI R4H,00h
    POP DP0
    POP R6
    POP R5
    POP R3
    POP R1
    ROM 04h
    LW R0,R4
    RET
"""
SRC = SRC.replace("{STOCKL}", "%02Xh" % (STOCK & 255)).replace("{ONL}", "%02Xh" % (ON & 255))
def build():
    img, lab5, _, code5 = T.build(); o = lambda a: a + 0x80; new = B.NEW
    while any(img[o(new):o(B.LIMIT)]): new += 1              # first free word after FLASH5
    table = [x for w in words() for x in (w >> 8, w & 255)]
    sym = dict(OLDCTRL=img[o(CTRL) + 1], OLDPROG=img[o(PROG) + 1], MASK=MASK, HALF=HALF, STEP=STEP, CNT=CNT, UNITH=UNIT >> 8, STOCKH=STOCK >> 8, ONH=ON >> 8, COUNT=len(table) // 2, TABLE=0x1234, STEPS=0x1234); stock = list(img)
    n = len(T.assemble(stock, new, SRC, sym)[0]); sym["TABLE"], sym["STEPS"] = new + n, new + n + len(table); code, lab, items = T.assemble(stock, new, SRC, sym); assert len(code) == n; code += table + steps()
    assert new + len(code) <= B.LIMIT and not any(img[o(new):o(new) + len(code)]), "target area not empty"
    for at, old, to in ((CTRL, [0xD0CE, sym["OLDCTRL"]], [0xD0CE, lab["cctrl"]]), (PROG, [0xD0CF, sym["OLDPROG"]], [0xD0CF, lab["cprog"]]), (LOADER, [0xE704, 0x8004], [0xD0CF, lab["cload"]])):
        assert img[o(at):o(at) + 2] == old, "unexpected code at %04Xh: %s" % (at, [hex(x) for x in img[o(at):o(at) + 2]]); img[o(at):o(at) + 2] = to
    img[o(new):o(new) + len(code)] = code; return img, dict(lab5, **{k: v for k, v in lab.items() if k not in lab5}), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); new = lab["cctrl"]; out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out)
    print("%d words at %04Xh, %d of them DSP code; sha256 %s" % (len(code), new, len(dsp()), hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - new:a - new + n]), l))

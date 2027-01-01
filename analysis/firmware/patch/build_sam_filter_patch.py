#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH25 = FLASH22 (build_sam_where_patch.py) + a filter for each digital oscillator. Flashes nothing.
(An earlier build was called FLASH23 and had three more drum engines. FLASH24 is another trial.)

Every voice of the chip has a filter (low-pass, band-pass, high-pass, each with one or two stages), and the stock control program has nearly all it
takes: controllers 4Ah (cutoff) and 47h (resonance), a value kept per channel, live changes, and a cutoff that glides to its new value in 512 samples.
Two things were in the way: the controllers move it by a little only (from 7350 Hz down to about 170 Hz in rough steps, 14 to 114 counts), and the type
comes with the sound's record (sounds 1, 20 and 384-464 of the display have a low-pass there, fully open, which is transparent; the others have none).

  Bn 4A c    cutoff, 0-127: 29 Hz * 2^(c / 16), 127 = 7350 Hz (the filter's top; without resonance a low-pass is exactly transparent there)
  Bn 47 v    v = kind * 16 + resonance (0-15).  kind 0 = off: the sound plays as its record says, all as before.
             1 low-pass, 2 band-pass, 3 high-pass (one stage), 5, 6, 7 the same with two stages; 4 = off
n = MIDI channel (Tempest: osc 3 of voice v = 2v, osc 4 = 2v + 1). Cutoff and resonance also change a note that sounds; kind counts from the next note.
A program change switches the channel's filter off (the main system sends one at every note, so a sound without a filter needs no message).
Damping = 2^(-resonance / 4) with one stage, 2^(-resonance / 8) in each of two: 0 to 22.6 dB more at the cutoff.
The level in front of the filter is halved, and goes down further with the resonance (-6.0 to -11.6 dB), so that the filter does not reach full scale:
measured on 48 factory sounds, 8 cutoffs, 16 resonances (they are recorded at full scale); with it nine out of ten combinations stay below it.

Code: the body of the stock scaling routine 19A7h (the filter alone uses it) is replaced where it stands, 21 words; three words at the two controllers keep
the seven bits as they come; four calls lead to new code behind FLASH22's. Nothing is added for the DSP: its three filter steps run in every voice anyway.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, math, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sam_where_patch as H
from build_sam_where_patch import B, T, END, KSTART           # (KSTART: the livestart test asks the build for it)
OUT = B.OUT.replace("FLASH4", "FLASH25"); SCALE, SCALE_END = 0x19A7, 0x19BC
KINDS = {0: "off", 1: "low-pass", 2: "band-pass", 3: "high-pass", 5: "low-pass, two stages", 6: "band-pass, two stages", 7: "high-pass, two stages"}
STEPS = [round(0x7FFF * 2 ** ((k - 15) / 16)) for k in range(16)]                # one octave; the last one is fully open
SRC_SCALE = """
scale:                      ; R5H: 08h = cutoff, 0Ch = damping, else nothing. R0 = the channel's word: cutoff, kind and resonance above it. R7 = the
    JBNZ R5H,3,@s1          ; value of the sound's record -> the value to use. All else is kept
    RET
s1:
    PUSH R4
    PUSH R6
    LW R4,R0
    SHR R4,8
    LW R6,R4
    ANI R6,30h
    JZ @soff
    LJMP {SCALE2}
soff:                       ; off: as the stock routine leaves it for the value 0
    TSTI R7L,FFh
    JNZ @sout
    LI R7L,FFh
sout:
    POP R6
    POP R4
    RET
"""
SRC = """
scale2:
    LW R6,R0
    ANI R6,7Fh
    JBZ R5H,2,@sexp         ; cutoff: the step itself
    LW R6,R4                ; damping: four steps less for each step of resonance, two with two stages
    ANI R6,0Fh
    SHL R6,1
    JBNZ R4L,6,@sone
    SHL R6,1
sone:
    NEG R6
    ADI R6,7Fh
sexp:
    SCALL @expo
    LJMP {SOUT}
expo:                       ; R7 = 7FFFh * 2^((R6 - 127) / 16), R6 = 0-127
    PUSH DP1
    PUSH R2
    CLRW DP1H
    LIW DP1L,{TABLE}
    LW R2,R6
    ANI R2,0Fh
    LX R7,DP1+R2
    SHR R6,4
e1:
    CPI R6,07h
    JZ @e2
    SHR R7,1
    INCW R6
    SJMP @e1
e2:
    POP R2
    POP DP1
    RET
kind:                       ; at a note start, R6 = the voice's flags: with a filter set, its kind in the place of the one in the sound's record
    LW R4,[89h]
    SHR R4,10
    ANI R4,1Ch
    TSTI R4L,0Ch
    JZ @k9
    ANI R6,E3h
    OR R6,R4
k9:
    LIW DP0H,0900h
    RET
level:                      ; R7 = the level in front of the filter if one is set (carry says so): half, and a step less for each step of resonance;
    LW R4,[89h]             ; one stage of low-pass or band-pass turns the wave upside down, a negative level turns it back
    SHR R4,8
    LW R6,R4
    ANI R6,30h
    JZ @l9
    LW R6,R4
    ANI R6,0Fh
    NEG R6
    ADI R6,6Fh
    SCALL @expo
    ANI R4,70h
    CPI R4,30h
    JC @l8
    NEG R7
l8:
    STC
    RET
l9:
    CLC
    RET
first:                      ; at a note start, behind both damping (R3 = 0Dh) and level (0Bh)
    CPI R3,0Bh
    JNZ @f9
    SCALL @level
f9:
    ADD R3,[9Bh]
    LW R4,[9Ch]
    RET
live:                       ; a controller, for each voice that sounds: behind the damping also the level
    SCALL @level
    JNC @v9
    LW R6,R7
    LW R3,[9Bh]
    LW R4,DP0H              ; its DSP: here the stock code has it in the data pointer only
    ADI R3,0Bh
    WRSAM
v9:
    LIW DP0H,0900h
    RET
prog:                       ; a program change switches the channel's filter off, like all other settings of ours. R4 = channel; R1, R2 as the
    LCALL {CPROG}           ; stock code behind it wants them, DP0L = 0
    PUSH R1
    LW R1,R4
    SHL R1,4
    ADI R1,45h              ; the cell with cutoff, kind and resonance: 3Bh + 16 * channel + 0Ah
    STX R2,DP0+R1
    POP R1
    RET
"""
def build():
    img, lab, items0, code0 = H.build(); img = list(img); o = lambda a: a + 0x80
    new = max(a for a in range(END) if img[o(a)]) + 1
    sym = dict(SCALE2=0x1234, SOUT=0x1234, TABLE=0x1234, CPROG=lab["cprog"]); a, la, _ = T.assemble(list(img), SCALE, SRC_SCALE, sym); sym["SOUT"] = la["sout"]
    n = len(T.assemble(list(img), new, SRC, sym)[0]); sym["TABLE"] = new + n; code, lb, items = T.assemble(list(img), new, SRC, sym); sym["SCALE2"] = lb["scale2"]; scale, la, itemsa = T.assemble(list(img), SCALE, SRC_SCALE, sym)
    assert len(code) == n and len(scale) <= SCALE_END - SCALE, len(scale); code = code + STEPS; assert new + len(code) <= END and not any(img[o(new):o(new) + len(code)]), (hex(new), len(code))
    place = lambda at, old, to: (img[o(at):o(at) + len(old)] == old or sys.exit("unexpected code at %04Xh" % at)) and img.__setitem__(slice(o(at), o(at) + len(old)), to)
    place(SCALE, [0xEBB0, 0xD1CA, 0xC54D, 0xC44D], [0] * 4); img[o(SCALE):o(SCALE_END)] = scale + [0] * (SCALE_END - SCALE - len(scale))
    place(0x0C32, [0xE6E0], [0xE6ED]); place(0x0C35, [0xE6DD, 0xC7CA], [0xE6EA, 0x1F7F])                                 # SCALL 0C13h -> 0C20h (no limits, no centre), NEG R7 -> ANI R7,7Fh
    for at, old, to in ((0x1319, [0x7909, 0x0900], "kind"), (0x1526, [0x939B, 0x849C], "first"), (0x1CFD, [0x7909, 0x0900], "live"), (0x07DD, [0xD0CF, lab["cprog"]], "prog")): place(at, old, [0xD0CF, lb[to]])
    img[o(new):o(new) + len(code)] = code
    return img, dict(lab, **{"f_" + k: v for k, v in {**lb, **la}.items()}, filtercode=new, filtertable=sym["TABLE"]), items, code
def cutoff(v): return STEPS[v & 15] >> 7 - (v >> 4)                               # word 3C8h (its upper 16 bits)
def hertz(v): return 44100 / math.pi * math.asin(cutoff(v) / 0x8000 / 2)
def damping(kind, res): return cutoff(127 - (2 if kind & 4 else 4) * res)
def level(kind, res): v = cutoff(111 - res); return -v if kind in (1, 2) else v
def message(ch, cut=None, kind=0, res=0): return [(0xB0 | ch, 0x4A, cut)] * (cut is not None) + [(0xB0 | ch, 0x47, kind << 4 | res)]
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(END) if img[a + 0x80])
    print("%d words at %04Xh, table at %04Xh, %d words in place; %d words of room left below 3F00h; sha256 %s" % (len(code), lab["filtercode"], lab["filtertable"], SCALE_END - SCALE + 10, END - 1 - top, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - lab["filtercode"]:a - lab["filtercode"] + n]), l))

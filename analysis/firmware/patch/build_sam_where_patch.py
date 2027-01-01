#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH22 = FLASH21 (build_sam_once_patch.py) + a question: where in its sound is the voice of a channel now? Flashes nothing.

  F0 01 28 6c F7   c = MIDI channel 0-15 (Tempest: osc 3 of voice v = 2v, osc 4 = 2v + 1)
  answer           A5h, place (4 bytes, lowest first), length of the sound (4 bytes), low byte of their sum: 10 bytes.
                   Place and length in samples, counted from the start of the whole sound whatever the trim settings; place < length.
                   Both 0: nothing sounds there (no voice, a note not begun yet, the sound is over)
Earlier builds do not know the message and stay silent. It changes nothing in the chip: only words of the voice's DSP are read.

A forward voice is at start word (5CCh + 4 * slot) + position (3BCh + 4Ch * slot), a reversed one at start word - position (its
instruction at 173h + 43h * slot is SBA, bit 11 set, in place of ADA). Which start the place is counted from:
  notes with a trim, length or loop setting: the length of the sound is kept per channel since FLASH13 (NLEN); the sound's start is now kept
    next to it (KSTART, 32 words of RAM behind the cells of FLASH19), by 9 words behind the place where NLEN is stored
  notes without: the voice's own words. End (3BEh) and loop start (3BFh) count from the start word there; the sound is as long as the loop
    start says, or as the end if the loop is 64 samples or more; reversed, the start word is the sound's end
    (a reversed one in its loop: the chip has forgotten the part in front of the loop then, so place and length are those in the loop)
  a one-shot that is over sits in its silent loop: place = length, which counts as nothing
Several voices on one channel (an old note still fading): the last one the chip's own search finds.
A change of the sound on that channel while a trimmed note rings makes the answer count from the note's trimmed start: the kept words are gone.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sam_once_patch as Q
from build_sam_once_patch import B, R, T, W, V, END
NLEN = W.NLEN; KSTART = 0x11D0; assert KSTART > R.SLEFT + 2 and KSTART + 32 <= 0x1200
OUT = B.OUT.replace("FLASH4", "FLASH22"); CODE, rel = 0x0660, V.rel
SRC = """
keep:                       ; at a note start with settings, in the place of LJMP cut: DP0/DP0+1 = the sound's start, R2 = the second word of NLEN
    ADI R2,{KDIST}
    LX R7,DP0
    STX R7,DP0+R2
    INCW R2
    LX R7,DP0+1
    STX R7,DP0+R2
    LJMP {CUT}
where:                      ; in the place of LJMP EXIT behind the raw question: R5 = packet type and command
    LW R4,R5
    ANI R4,FFF0h
    CPI R4,{CODE}
    JZ @hq
    LJMP {EXIT}
hq:
    PUSH DP0
    ANI R5,0Fh
    LIW DP0H,0900h
    LIW DP0L,{VAR}
    STX R5,DP0+12           ; channel
    CLRW R6
    STX R6,DP0              ; the answer: nothing sounds
    STX R6,DP0+1
    STX R6,DP0+2
    STX R6,DP0+3
    LW R6,R5
    SHL R6,3
    LI R4,1Bh               ; each voice of the channel, as `live` does
    LW R7,[93h]
    LI R5,F8h
hnext:
    LCALL 1921h
    JRZ R7,@hsend
    .same 1CDBh 7 38deb04b935f261f   ; the four registers are kept and the voice's block is found (R4 = its DSP, R3 = its block): as the original starts each round of its own walk through the voices
    SCALL @hvoice
    POP R7
    POP R6
    POP R5
    POP R4
    DJNZ R7,@hnext
hsend:
    POP DP0
    LIW DP1H,0900h
    LIW DP1L,{VAR}
    LI R2,FFFFh             ; the sending loop steps on before the first word
    LI R7,04h
    LI R3,A5h
    LCALL {SEND}
    LJMP {SUM}              ; sends R7 words from DP1+R2, low byte first, then the sum; then DP1 back to 0
hvoice:                     ; 0-3 the answer, 4/5 start word, 6/7 position, 8 block, 9 DSP, 10 4 * slot, 11 43h * slot, 12 channel, 13 0 = forward, 14/15 length
    STX R4,DP0+9
    STX R3,DP0+8
    CLRW R0
    CLRW R1
hslot:
    CPI R3,03B8h
    JZ @hslotok
    SBI R3,4Ch
    ADI R0,04h
    ADI R1,43h
    SJMP @hslot
hslotok:
    STX R0,DP0+10
    STX R1,DP0+11
    LW R3,R1
    ADI R3,0163h            ; is it running? (as in live1)
    LCALL {RDW}
    CPI R6,0030h
    JNZ @hret
    LX R0,DP0+11
    ADI R0,A972h
    CMP R5,R0
    JNZ @hret
    LX R3,DP0+10
    ADI R3,05CCh
    LCALL {RDW}
    STX R6,DP0+4
    STX R5,DP0+5
    LX R3,DP0+8
    ADI R3,04h
    LCALL {RDW}
    STX R6,DP0+6
    STX R5,DP0+7
    LX R3,DP0+11
    ADI R3,0173h            ; the instruction that adds the position to the start word, or takes it off: bit 11 tells
    LCALL {RDW}
    ANI R5,0800h
    STX R5,DP0+13
    LX R3,DP0+12
    SHL R3,1
    ADI R3,{NLENREL}
    LX R6,DP0+R3
    CPI R6,FFFFh
    JZ @hplain
    INCW R3                 ; kept at the note start
    LX R5,DP0+R3
    STX R6,DP0+14
    STX R5,DP0+15
    ADI R3,{KDIST}
    LX R6,DP0+R3
    INCW R3
    LX R5,DP0+R3
    SJMP @hoff
hret:
    RET
hplain:
    LX R3,DP0+8
    ADI R3,07h
    LCALL {RDW}
    STX R6,DP0+14           ; loop start = length of the sound
    STX R5,DP0+15
    LX R3,DP0+8
    ADI R3,06h
    LCALL {RDW}
    PUSH R6
    PUSH R5
    LX R0,DP0+14
    LX R1,DP0+15
    LCALL {MINUS}           ; end - loop start: 64 or more = a sustained sound, its length goes to the end; below 0 = an end point moved it
    LW R7,R6
    LW R3,R5
    POP R5
    POP R6
    JBNZ R7H,7,@hshort
    JRNZ R7,@hheld
    CPI R3,0040h
    JNC @hshort
hheld:
    STX R6,DP0+14
    STX R5,DP0+15
hshort:
    LW R0,R6                ; R0:R1 = the end
    LW R1,R5
    LX R6,DP0+4
    LX R5,DP0+5
    LX R7,DP0+13
    JRZ R7,@hoff            ; forward: the start word is the sound's start
    LCALL {MINUS}
hoff:                       ; R6:R5 = the sound's start
    LW R0,R6
    LW R1,R5
    LX R6,DP0+4
    LX R5,DP0+5
    LCALL {MINUS}
    LX R0,DP0+6
    LX R1,DP0+7
    LX R7,DP0+13
    JRZ R7,@hfwd
    LCALL {MINUS}
    SJMP @hcmp
hfwd:
    LCALL {PLUS}
hcmp:
    LX R0,DP0+14
    LX R1,DP0+15
    LCALL {AFTER}
    JC @hret                ; behind the end (or in front of the start: the difference has a borrow): nothing to show
    STX R5,DP0
    STX R6,DP0+1
    STX R1,DP0+2
    STX R0,DP0+3
    RET
"""
def build():
    img, lab, items0, code0 = Q.build(); img = list(img); o = lambda a: a + 0x80
    new = max(a for a in range(END) if img[o(a)]) + 1; assert new < END - 200
    # the trim routine's LJMP cut behind the two words of NLEN; the raw question's exit
    at = [a for a in range(lab["lenok"], lab["jump"]) if img[o(a)] == 0xD0CE and img[o(a) + 1] == lab["cut"]]; assert len(at) == 1 and img[o(at[0]) - 1] == 0xCFA0 and img[o(at[0]) - 3] == 0x7C02, [hex(a) for a in at]
    no = lab["r_rawno"]; assert img[o(no):o(no) + 2] == [0xD0CE, B.EXIT]
    sym = dict(CUT=lab["cut"], EXIT=B.EXIT, CODE=CODE, VAR=T.VAR, SEND=lab["send"], SUM=lab["found"] + 3, RDW=lab["rdw"], NLENREL=rel(NLEN), KDIST=KSTART - NLEN - 1, MINUS=lab["minus"], PLUS=lab["plus"], AFTER=lab["after"])
    code, labh, items = T.assemble(list(img), new, SRC, sym); assert new + len(code) <= END and not any(img[o(new):o(new) + len(code)])
    img[o(new):o(new) + len(code)] = code; img[o(at[0]) + 1] = labh["keep"]; img[o(no) + 1] = labh["where"]
    return img, dict(lab, **{"h_" + k: v for k, v in labh.items()}, wherecode=new, wheresites=(at[0] + 1, no + 1)), items, code
def question(ch): return bytes([0xF0, 1, 0x28, 0x60 | ch, 0xF7])
def answer(place, length):
    """The ten bytes the chip sends."""
    b = struct.pack("<2I", place, length); return b"\xA5" + b + bytes([sum(b) & 255])
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(END) if img[a + 0x80])
    print("%d words at %04Xh, two words in place (%s); %d words of room left below 3F00h; sha256 %s" % (len(code), lab["wherecode"], " ".join("%04X" % a for a in lab["wheresites"]), END - 1 - top, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - lab["wherecode"]:a - lab["wherecode"] + n]), l))

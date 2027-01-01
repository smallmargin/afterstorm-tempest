#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH5 = FLASH4 (build_sam_bulk_patch.py) + a start and an end point for each sound channel. Flashes nothing.

New controllers, per MIDI channel (one Tempest sample oscillator of one voice each), 0-255 in steps of 1/256 of the sound:
  Bn 66h/67h v   start = v*2 + (controller & 1): cut this much from the beginning
  Bn 68h/69h v   end   = v*2 + (controller & 1): cut this much from the end
A program change sets both back to 0, as stock does with Reverse (controller 19h). They act on the next note.
"The sound" is from its start to its loop start; the loop of a one-shot is silence (8-16 samples in the
factory sounds, 9 in ours). A sound with a loop of 64 samples or more is a sustained one: "the sound" is then from its start
to its loop end, so it can start inside the loop too, and the end point is ignored. The voice program counts from the start
address; a loop start before it would be negative there. So such a note plays to the loop end once and then goes on with the
loop as a sound of its own, by the same added code as an end point.
Both points move to the next zero crossing (at most 512 samples on; none there = no change), so they do not click.

Start: the note-start code writes a later start address. End: the voice program has no way to stop at a point and jump to
silence further on, except in Reverse, where DSI's code (196h-19Fh of voice 0) does that once and then puts the normal loop
instruction back. EXT below is the same idea for any point, once per voice, in the unused part of each DSP's memory. The
control CPU selects it for a note by changing one word of the voice's program: 16Bh (forward; the start code copies it to
195h) or 196h (Reverse). A sound with no end point runs the stock voice program, word for word.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_sam_bulk_patch as B
from build_sam_bulk_patch import *                         # the constants of FLASH4, for the tests
OUT = B.OUT.replace("FLASH4", "FLASH5")
VAR, TRIM, EXT, ELEN, CTRL, PROG, LOADER, PAGE = 0x10A0, 0x1080, 0x640, 15, 0x1F78, 0x07DD, 0x2A1F, 0x1304
LONG = 0x0100                                              # shorter sounds are not cut
def ext():
    """The added DSP code: 15 words for each of the 7 voices, as 24-bit words for address EXT."""
    out = []
    for k in range(7):
        c, d, b = 0x43 * k, 0x4C * k, 4 * k; at = EXT + ELEN * k
        out += [0x002000 | 0x3BC + d,      # L R2,position
                0x003000 | 0x3BE + d,      # L R3,end
                0x20D200 | 8,              # JA R3,R2,out
                0x002000 | at + 12,        # L R2,silence address
                0x602000 | 0x5CC + b,      # S R2,base
                0x606000 | 0x3BC + d,      # S R6,position   (R6 = 0 here, as in the stock code)
                0x606000 | 0x3BF + d,      # S R6,loop start
                0x002000 | at + 13,        # L R2,silence length
                0x602000 | 0x3BE + d,      # S R2,end
                0x002000 | at + 14,        # L R2,the normal instruction
                0x602000 | 0x195 + c,      # S R2,195h
                0x30A800 | 0x1A1 + c,      # out: JMP 1A1h
                0, 0, 0x30A800 | 0x1A0 + c]
    return out
SRC = """
trim:                       ; called at 1304h in the place of FLASH3's "page"; returns the same R6, keeps the rest
    LCALL {PAGEFN}
    PUSH R0
    PUSH R1
    PUSH R2
    PUSH R3
    PUSH R4
    PUSH R5
    PUSH R7
    PUSH R6
    PUSH DP0
    PUSH DP1
    LIW DP0H,0900h
    LIW DP0L,{VAR}
    ANI R6,07h
    SHL R6,8
    STX R6,DP0+8            ; sample address bits 24-26 as page bits
    LW R4,[99h]             ; voice number
    LCALL 192Ah             ; R4 = its DSP, R3 = its block, 3B8h + 4Ch * slot
    STX R4,DP0+9
    STX R3,DP0+12
    CLRW R1
    CLRW R2
slot:
    CPI R3,03B8h
    JZ @slotok
    SBI R3,4Ch
    ADI R1,43h
    ADI R2,0Fh
    SJMP @slot
slotok:
    STX R1,DP0+10           ; 43h * slot: distance in the voice program
    ADI R2,{EXT}
    STX R2,DP0+11           ; the added code of this slot
    LW R3,R2                ; silence length there: not 0 = this slot's program was changed
    ADI R3,0Dh
    RDSAM
    LBB R5H,R6L
    JRNZ R5,@undo
    SHR R6,8
    JRZ R6,@clean
undo:
    SCALL @normal
clean:
    LW R2,[7Eh]             ; channel * 8
    ANI R2,F8h
    SHR R2,3
    LW R3,R2
    ADI R3,{TRIM}
    LI R2,{VAR}
    SUB R3,R2               ; (DP0 = VAR)
    LX R0,DP0+R3
    ADI R3,10h
    LX R1,DP0+R3
    STX R0,DP0+13
    STX R1,DP0+14
    OR R0,R1
    JRZ R0,@done
    LW R7,[9Bh]             ; a note that waits for a voice to fade out is played whole
    CPI R7,05E8h
    JZ @done
    LI R2,04h
    SCALL @get
    STX R6,DP0              ; start
    STX R5,DP0+1
    LI R2,07h
    SCALL @get
    STX R6,DP0+2            ; loop start
    STX R5,DP0+3
    LI R2,06h
    SCALL @get
    STX R6,DP0+4            ; loop end
    STX R5,DP0+5
    LX R0,DP0+2
    LX R1,DP0+3
    SCALL @minus
    JRNZ R6,@held
    CPI R5,0040h
    JNC @once
held:                       ; a loop of 64 samples or more is a sustained sound: cut up to the loop end, no end point
    CLRW R6
    STX R6,DP0+14
    STX R6,DP0+15
    LX R6,DP0+4
    LX R5,DP0+5
    STX R6,DP0+2
    STX R5,DP0+3
once:
    LX R6,DP0+2
    LX R5,DP0+3
    LX R0,DP0
    LX R1,DP0+1
    SCALL @minus            ; R6:R5 = length
    JRNZ R6,@long
    CPI R5,{LONG}
    JC @lenok
done:
    POP DP1
    POP DP0
    POP R6
    POP R7
    POP R5
    POP R4
    POP R3
    POP R2
    POP R1
    POP R0
    RET
long:
    CPI R6,0100h
    JC @done                ; the start is not before the end
lenok:
    STX R6,DP0+6            ; length
    STX R5,DP0+7
    LJMP @cut
normal:                     ; put the stock words back in this slot's program
    LX R1,DP0+10
    LW R5,R1
    ADI R5,01A0h
    LI R3,016Bh
    ADD R3,R1
    SCALL @jump
    LX R5,DP0+12
    ADI R5,04h
    LX R3,DP0+10
    ADI R3,0196h
    LI R6,0020h             ; L R2,position
    SCALL @code
    LX R3,DP0+11
    ADI R3,0Dh
    CLRW R6
    CLRW R5
    LX R4,DP0+9
    WRSAM
    RET
jump:                       ; write "JMP R5" to R3 of the voice's DSP
    LI R6,30A8h
code:                       ; write opcode R6 with address R5
    LW R7,R5
    SHR R7,8
    OR R6,R7
    LX R4,DP0+9
    WRSAM
    RET
get:                        ; R6:R5 = 24-bit word R2 of the note's block
    LW R4,[9Ch]
    LW R3,[9Bh]
    ADD R3,R2
    RDSAM
    LBB R5H,R6L
    SHR R6,8
    RET
put:                        ; the other way
    LW R4,[9Ch]
    LW R3,[9Bh]
    ADD R3,R2
put2:
    SHL R6,8
    LBB R6L,R5H
    WRSAM
    RET
minus:                      ; R6:R5 -= R0:R1
    SUB R5,R1
    JC @minus2
    DECW R6
minus2:
    SUB R6,R0
    RET
plus:                       ; R6:R5 += R0:R1
    ADD R5,R1
    JNC @plus2
    INCW R6
plus2:
    ADD R6,R0
    RET
part:                       ; R0:R1 = length * R2 / 256
    LX R0,DP0+6             ; high: product goes up by 8 bits
    LW R7,R0
    UMUL R2
    LW R0,R7
    SHR R0,8
    LW R1,R7
    SHL R1,8
    LX R7,DP0+7             ; middle
    SHR R7,8
    UMUL R2
    ADD R1,R7
    JNC @part2
    INCW R0
part2:
    LX R7,DP0+7             ; low
    ANI R7,FFh
    UMUL R2
    SHR R7,8
    ADD R1,R7
    JNC @part3
    INCW R0
part3:
    RET
cut:
    LX R2,DP0+13
    SCALL @part
    LX R6,DP0
    LX R5,DP0+1
    SCALL @plus             ; new start
    STX R6,DP0+4            ; (loop end is read again below)
    STX R5,DP0+5
    LX R6,DP0+2             ; at least 64 samples must be left
    LX R5,DP0+3
    CLRW R0
    LI R1,40h
    SCALL @minus
    LX R0,DP0+4
    LX R1,DP0+5
    SCALL @after            ; R6:R5 >= R0:R1 ?
    JC @startok
    STX R6,DP0+4
    STX R5,DP0+5
    LW R0,R6
    LW R1,R5
startok:
    LX R2,DP0+13
    JRZ R2,@startw
    LCALL @snap             ; between there and 64 samples before the end
    STX R6,DP0+4
    STX R5,DP0+5
    LI R2,04h
    SCALL @put
startw:
    LX R2,DP0+14
    JRZ R2,@done2
    SCALL @part
    LX R6,DP0+2
    LX R5,DP0+3
    SCALL @minus            ; new end
    STX R6,DP0+6
    STX R5,DP0+7
    LX R6,DP0+4             ; not before start + 64
    LX R5,DP0+5
    CLRW R0
    LI R1,40h
    SCALL @plus
    LX R0,DP0+6
    LX R1,DP0+7
    SCALL @after
    JC @endok               ; R6:R5 = the later of the two
    LX R6,DP0+6
    LX R5,DP0+7
endok:
    LW R0,R6
    LW R1,R5
    LX R6,DP0+2             ; up to and including the loop start
    LX R5,DP0+3
    ADI R5,01h
    JNC @endok2
    INCW R6
endok2:
    SCALL @snap
    LW R0,R6
    LW R1,R5
    LJMP @last
done2:                      ; a sustained sound that starts behind its loop start? Reverse can do that by itself
    LI R2,07h
    LCALL @get
    LX R0,DP0+4
    LX R1,DP0+5
    SCALL @after
    JC @done3
    STX R6,DP0+2            ; the loop start again
    STX R5,DP0+3
    LCALL @reverse
    JRNZ R7,@done3
    LI R2,06h
    LCALL @get
    LW R0,R6
    LW R1,R5
    LJMP @last              ; to the loop end once, then the loop from its start
done3:
    LJMP @done
reverse:                    ; R7 = Reverse of this channel
    LW R2,[7Eh]
    ANI R2,F8h
    SHR R2,3
    ADI R2,0BE7h
    LI R3,{VAR}
    SUB R2,R3
    LX R7,DP0+R2
    RET
after:                      ; carry = R6:R5 >= R0:R1; both kept
    CMP R6,R0
    JNZ @after2
    CMP R5,R1
after2:
    RET
look:                       ; DP1 + R2 = the sample at R6:R5
    LX R7,DP0+8
    OR R7,R6
    STW R7,DP1H
    CLRW DP1L
    LW R2,R5
    RET
snap:                       ; R6:R5 = R0:R1, moved on to a zero crossing before R6:R5 if one is near
    LCALL @minus
    LI R7,0200h
    JRNZ R6,@snapfar
    CMP R5,R7
    JC @snapfar
    LW R7,R5
snapfar:
    LW R6,R0
    LW R5,R1
    JRZ R7,@snapno
    JRZ R5,@snapno
    LW R3,R7
    SCALL @look
    LW R7,R3
    DECW R2
    LX R0,DP1+R2++
snaploop:
    LX R4,DP1+R2
    JRZ R4,@snapyes
    LW R3,R4
    ANI R3,8000h
    ANI R0,8000h
    ADD R3,R0
    JRNZ R3,@snapyes
    LW R0,R4
    INCW R2
    JRZ R2,@snapno          ; end of a 64K page
    DJNZ R7,@snaploop
snapno:
    RET
snapyes:
    LW R5,R2
    RET
last:                       ; R0:R1 = new end. Reverse starts there; forward stops there
    LI R2,06h               ; the loop end from the block, before it is changed
    LCALL @get
    STX R6,DP0+4
    STX R5,DP0+5
    LW R6,R0
    LW R5,R1
    LI R2,06h
    LCALL @put
    LX R6,DP0+4             ; silence length = loop end - loop start
    LX R5,DP0+5
    LX R0,DP0+2
    LX R1,DP0+3
    LCALL @minus
    LX R4,DP0+9
    LX R3,DP0+11
    ADI R3,0Dh
    LCALL @put2
    LX R6,DP0+2             ; silence address: loop start, or the loop end for Reverse
    LX R5,DP0+3
    LI R1,016Bh             ; and the word to change
    LCALL @reverse
    JRZ R7,@forward
    LX R6,DP0+4
    LX R5,DP0+5
    LI R1,0196h
forward:
    LX R4,DP0+9
    LX R3,DP0+11
    ADI R3,0Ch
    LCALL @put2
    LX R5,DP0+11
    LX R3,DP0+10
    ADD R3,R1
    LCALL @jump
    LJMP @done
ctrl:                       ; at 1F78h: any other message. R6 = status and controller, channel at R3+2, value at R3+3
    PUSH R1
    LW R1,R6
    ANI R1,FFFCh
    CPI R1,B064h            ; 64h-67h
    JNZ @ctrl2
    LW R1,R6
    ANI R1,02h
    JRNZ R1,@cstart
    SJMP @cother
ctrl2:
    CPI R1,B068h            ; 68h-6Bh
    JNZ @cother
    LW R1,R6
    ANI R1,02h
    JRNZ R1,@cother
    LI R1,10h
    SJMP @cset
cstart:
    CLRW R1
cset:
    LX R2,DP0+R3+2
    ANI R2,0Fh
    ADD R2,R1
    ADI R2,{TRIM}
    LX R7,DP0+R3+3
    ANI R7,7Fh
    SHL R7,1
    ANI R6,01h
    OR R7,R6
    STX R7,DP0+R2
    POP R1
    LJMP 1F7Ch
cother:                     ; displaced
    POP R1
    LW R6,R0
    LX R7,DP0+R3+7
    LJMP 1F7Ah
prog:                       ; at 07DDh, program change: R1 = 0BE7h, R4 = channel; Reverse and both points off
    LI R1,{TRIM}
    ADD R1,R4
    CLRW R2
    STX R2,DP0+R1
    ADI R1,10h
    STX R2,DP0+R1
    LI R1,0BE7h
    ADD R1,R4
    RET
loader:                     ; at 2A1Fh: load the voice program into DSP R4, add EXT, start it
    ROM 02h
    PUSH R0
    PUSH R1
    PUSH DP0
    CLRW DP0H
    LIW DP0L,{TABLE}
    LI R3,{EXT}
    LI R1,{COUNT}
load1:
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    WRSAM
    INCW R3
    DJNZ R1,@load1
    POP DP0
    POP R1
    POP R0
    ROM 04h
    RET
"""
def assemble(stock, new, src, sym):
    """build_sam_bulk_patch's assembler, for another source and address."""
    keep = B.SRC, B.NEW; B.SRC, B.NEW = re.sub(r"\{(\w+)\}", lambda m: "%04Xh" % sym[m[1]], src), new
    try: return B.assemble(stock)
    finally: B.SRC, B.NEW = keep
def build():
    img, lab4, _, code4 = B.build(); o = lambda a: a + 0x80; new = B.NEW + len(code4); table = [x for w in ext() for x in (w >> 8, w & 255)]
    sym = dict(PAGEFN=lab4["page"], VAR=VAR, TRIM=TRIM, EXT=EXT, LONG=LONG, COUNT=7 * ELEN, TABLE=0x1234); stock = list(img)
    n = len(assemble(stock, new, SRC, sym)[0]); sym["TABLE"] = new + n; code, lab, items = assemble(stock, new, SRC, sym); assert len(code) == n; code += table
    assert new + len(code) <= B.LIMIT and not any(img[o(new):o(new) + len(code)]), "target area not empty"
    for at, old, to in ((PAGE, [0xD0CF, lab4["page"]], [0xD0CF, lab["trim"]]), (CTRL, [0x8600, 0xC7B7], [0xD0CE, lab["ctrl"]]), (PROG, [0x7A02, 0x9104], [0xD0CF, lab["prog"]]), (LOADER, [0xE702, 0xE704], [0xD0CF, lab["loader"]])):
        assert img[o(at):o(at) + 2] == old, "unexpected code at %04Xh" % at; img[o(at):o(at) + 2] = to
    img[o(new):o(new) + len(code)] = code; return img, dict(lab4, **{k: v for k, v in lab.items() if k not in lab4}), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); new = lab["trim"]; out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out)
    print("%d words at %04Xh; sha256 %s" % (len(code), new, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - new:a - new + n]), l))

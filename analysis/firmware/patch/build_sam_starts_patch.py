#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH16 = FLASH15 (build_sam_loops_patch.py) + a repeating note follows Trim Start while it sounds. Flashes nothing.

FLASH15 moves the end and the loop start of a repeating voice when end point, length or loop setting change, always counted from the
start the voice was played from. Here a changed start point (Bn 66h/67h) moves the whole repeating part: the start is worked out as a
note start does it (share of the sound, at least 64 samples before its end, on a zero crossing; Start Random is not thrown again), and
end and loop start follow from it as in FLASH15. The start in force is kept per channel (NSTART) for the changes that come after it;
a note start forgets it. Notes that play once, Reverse, and a channel without a loop setting: a start point counts from the next note,
as before, and the voices are not even looked for.

A voice counts its position from a start word (5CCh + 4 * slot), and its end test compares without sign. A part that begins before
that word cannot be written as two numbers, so the voice gets 18 DSP words (MOVE, behind PICK) that do the change in one sample:
start word := the new one, position += old - new, loop start and end := the new ones, and a position at or behind the new end goes to
the loop start at once. The control CPU writes the three values, then one jump to MOVE into the voice's program (195h + c), as for
PICK; MOVE puts the normal instruction back. The seven copies of MOVE differ only in addresses, so the flash holds one (15 words,
each with what a slot adds to it) and the loader makes the seven. The start word only goes down, to the part's start, when the part begins before it.
A move that the voice has not taken yet when the next change comes is withdrawn first, and the start word is read after that, so the
voice is in one of two whole states when the new numbers are counted from it.
Every change of a repeating voice goes through MOVE, end point, length and loop as well. FLASH15 writes loop start and end as two
words, the loop start first. That order runs the voice forward when the new loop start lies at or behind the old end and the voice
reaches the old end between the two writes: it then adds (new loop start - old end) every sample until the end arrives (found by
a test in emulation: note 78 of the run without other parts; the other order has its own bad case, see
build_sam_loops_patch.py). One sample that takes all values has no such case.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "../../../tools")]
os.environ["COMPACT"] = "1"
import build_sam_loops_patch as O, p24asm
V, T, B, F = O.V, O.T, O.B, O.F; OUT = B.OUT.replace("FLASH4", "FLASH16"); change, rel = V.change, V.rel
NLEN, NEND, LOOP, LEN, PICK, PLEN = O.NLEN, O.NEND, O.LOOP, O.LEN, V.PICK, V.PLEN
NSTART, STARTF = NEND + 0x20, NEND + 0x40                 # the part's start after a start point has moved it, two words per channel, FFFFh = none; 1 while a start point is being worked in
MOVE, MLEN = PICK + 7 * PLEN, 18; assert MLEN * 2 == PLEN * 3 and MOVE + 7 * MLEN <= 0x800
DSP = """
    L R2,{base}             ; the start word
    SBA R2,{nb}             ; less the new one
    ADA R2,{pos}            ; plus the position: the same place, counted from the new start word
    L R3,{nb}
    S R3,{base}
    L R3,{nl}               ; loop start
    S R3,{loop}
    L R3,{ne}               ; end
    S R3,{end}
    JA R3,R2,in
    L R2,{nl}               ; at or behind the new end: from the loop start
in:
    S R2,{pos}
    L R2,{normal}           ; the normal instruction, kept in EXT
    S R2,{at195}
    JMP {test}
"""
def move():
    """The added DSP code: 18 words for each of the 7 voices, as 24-bit words for address MOVE. Words 15-17: new start word, loop start, end."""
    out = []
    for k in range(7):
        c, d = 0x43 * k, 0x4C * k; at = MOVE + MLEN * k; a = dict(base=0x5CC + 4 * k, nb=at + 15, nl=at + 16, ne=at + 17, pos=0x3BC + d, loop=0x3BF + d, end=0x3BE + d, normal=T.EXT + T.ELEN * k + 14, at195=0x195 + c, test=0x1A0 + c)
        w = p24asm.assemble(DSP.format(**{n: "%03Xh" % v for n, v in a.items()}), at)[0]; assert len(w) == 15; out += w + [0, 0, 0]
    return out
def template():
    """MOVE of slot 0, and for each of its 15 words what one slot adds. The loader makes the seven from these."""
    m = move(); w0 = m[:15]; step = [m[MLEN + i] - w0[i] for i in range(15)]
    assert all(0 <= x < 256 for x in step) and all(m[MLEN * k + i] == w0[i] + k * step[i] for k in range(7) for i in range(15)) and all((w & 255) + 6 * x < 0x10000 for w, x in zip(w0, step))
    return w0, step
HEAD = """
lloop:                      ; a repeating voice of this channel: R7 = the loop setting, R5 = low part of the word at 195h+c
    DECW R7
    STX R7,DP0+13           ; loop start in 1/256 of the part
    LX R3,DP0+8             ; where the voice keeps the start it counts from
    STX R3,DP0+11
    LX R0,DP0+10
    ADI R0,A9A0h
    CMP R5,R0
    JZ @lloop0
    LCALL @lmove
    ADI R0,A800h
    CMP R5,R0
    JZ @lloop00
lloop8:
    RET                     ; an armed end: a note that plays once
lloop00:
    LX R5,DP0+10            ; a move the voice has not taken yet is withdrawn: the voice is as before it or as after it
    ADI R5,01A0h
    LX R3,DP0+10
    ADI R3,0195h
    LCALL @jump
lloop0:                     ; (DP0+4/5, the start word as live1 read it, is the part's start only while no start point has moved the part: no move before that)
"""
START = """
    LI R3,{STARTFREL}
    LX R7,DP0+R3
    JRZ R7,@lkept
    LX R6,DP0+2             ; a new start point: the start of the part, worked out as at a note start (cut)
    LX R5,DP0+3
    LX R0,DP0+6
    LX R1,DP0+7
    LCALL @minus
    STX R6,DP0              ; the start of the sound
    STX R5,DP0+1
    LX R3,DP0+12
    ADI R3,{TRIMREL}
    LX R2,DP0+R3
    PUSH R2
    LCALL @part
    LX R6,DP0
    LX R5,DP0+1
    LCALL @plus
    STX R6,DP0+4
    STX R5,DP0+5
    LX R6,DP0+2             ; at least 64 samples must be left
    LX R5,DP0+3
    CLRW R0
    LI R1,40h
    LCALL @minus
    LX R0,DP0+4
    LX R1,DP0+5
    LCALL @after
    JC @lstart1
    STX R6,DP0+4
    STX R5,DP0+5
    LW R0,R6
    LW R1,R5
lstart1:
    POP R2
    JRZ R2,@lstart2
    LCALL @snap
    STX R6,DP0+4
    STX R5,DP0+5
lstart2:
    LX R3,DP0+12            ; kept for the changes that follow
    SHL R3,1
    ADI R3,{NSTARTREL}
    LX R6,DP0+4
    STX R6,DP0+R3
    INCW R3
    LX R5,DP0+5
    STX R5,DP0+R3
    SJMP @lpart
lkept:
    LX R3,DP0+12
    SHL R3,1
    ADI R3,{NSTARTREL}
    LX R6,DP0+R3
    CPI R6,FFFFh
    JZ @lpart               ; no start point since the note began: the part begins where the voice counts from
    STX R6,DP0+4
    INCW R3
    LX R5,DP0+R3
    STX R5,DP0+5
lpart:
"""
TAIL = """
    LX R3,DP0+11            ; the start the voice counts from (read now: a move withdrawn above can no longer change it)
    LCALL @rdw
    STX R6,DP0+2
    STX R5,DP0+3
    LW R0,R6
    LW R1,R5
    LX R6,DP0+4
    LX R5,DP0+5
    LCALL @after
    JC @lmv1                ; the part begins there or later: the voice goes on counting from there
    STX R6,DP0+2            ; before it: the voice will count from the part's start
    STX R5,DP0+3
lmv1:
    LCALL @lmove
    STX R0,DP0+13
    LW R3,R0
    ADI R3,0Fh
    LX R6,DP0+2
    LX R5,DP0+3
    LCALL @putw
    LX R6,DP0+6
    LX R5,DP0+7
    LX R0,DP0+2
    LX R1,DP0+3
    LCALL @minus
    LX R3,DP0+13
    ADI R3,10h
    LCALL @putw
    LX R6,DP0
    LX R5,DP0+1
    LX R0,DP0+2
    LX R1,DP0+3
    LCALL @minus
    LX R3,DP0+13
    ADI R3,11h
    LCALL @putw
    LX R5,DP0+13            ; and the voice takes them in its next sample
    LX R3,DP0+10
    ADI R3,0195h
    LJMP @jump
putw:                       ; write R6:R5 to word R3 of the voice's DSP
    LX R4,DP0+9
    LJMP @put2
lmove:                      ; R0 = this slot's MOVE, from its PICK: 18 words a slot there, 12 here
    LX R0,DP0+14
    ADI R0,{PICKNEG}
    LW R1,R0
    SHR R1,1
    ADD R0,R1
    ADI R0,{MOVE}
    RET
"""
def source():
    s = LOOPS_SOURCE(); fill = lambda t: t.replace("{STARTFREL}", "%04Xh" % rel(STARTF)).replace("{NSTARTREL}", "%04Xh" % rel(NSTART)).replace("{TRIMREL}", "%04Xh" % rel(T.TRIM)).replace("{PICKNEG}", "%04Xh" % (-PICK & 0xFFFF)).replace("{MOVE}", "%04Xh" % MOVE).replace("{STARTF}", "%04Xh" % STARTF)
    s = change(s, """lloop:                      ; a repeating voice of this channel: R7 = the loop setting, R5 = low part of the word at 195h+c
    DECW R7
    STX R7,DP0+13           ; loop start in 1/256 of the part
    LX R0,DP0+10
    ADI R0,A9A0h
    CMP R5,R0
    JNZ @lloop9             ; an armed end: a note that plays once
""", HEAD.lstrip("\n"))
    s = change(s, """    JZ @lloop9
    STX R6,DP0+6
    STX R5,DP0+7
    LX R3,DP0+12
    ADI R3,%04Xh
    LX R7,DP0+R3
    STX R7,DP0+15
    LX R3,DP0+12
    ADI R3,%04Xh
    LX R2,DP0+R3
""" % (rel(LEN), rel(T.TRIM + 16)), """    JZ @lloop9
    STX R6,DP0+6
    STX R5,DP0+7
""" + fill(START).lstrip("\n") + """    LX R3,DP0+12
    ADI R3,%04Xh
    LX R7,DP0+R3
    STX R7,DP0+15
    LX R3,DP0+12
    ADI R3,%04Xh
    LX R2,DP0+R3
""" % (rel(LEN), rel(T.TRIM + 16)))
    i, k = s.index("lloop:"), s.index("lpart:"); s = s[:i] + s[i:k].replace("@lloop9", "@lloop8") + s[k:]      # the way out is too far for a short jump from up there now
    s = change(s, """    LX R6,DP0+6             ; both counted from the start, as the voice does. The loop start first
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
""", fill(TAIL).lstrip("\n"))
    s = change(s, """    JZ @cset9               ; the value it has: nothing to do
    LW R7,R6
    STX R7,DP0+R2
    JRZ R1,@cset9           ; the end point: also for the voice that is sounding
    LCALL @live
cset9:
""", fill("""    JZ @cset9               ; the value it has: nothing to do
    LW R7,R6
    STX R7,DP0+R2
    JRNZ R1,@cset1          ; the end point: also for the voice that is sounding
    LX R2,DP0+R3+2          ; the start point: for a voice that repeats
    ANI R2,0Fh
    ADI R2,%04Xh
    LX R7,DP0+R2
    JRZ R7,@cset9
    LI R2,{STARTF}
    LI R7,01h
    STX R7,DP0+R2
    LCALL @live
    LI R2,{STARTF}
    CLRW R7
    STX R7,DP0+R2
    SJMP @cset9
cset1:
    LCALL @live
cset9:
""" % LOOP))
    s = change(s, """clean:
    LW R2,[7Eh]             ; channel * 8
    ANI R2,F8h
    SHR R2,3
    LW R3,R2
""", fill("""clean:
    LW R2,[7Eh]             ; channel * 8
    ANI R2,F8h
    SHR R2,3
    LW R3,R2
    SHL R2,1                ; no start point has moved this note's part
    ADI R2,{NSTARTREL}
    LI R7,FFFFh
    STX R7,DP0+R2
"""))
    s = change(s, """    LI R1,40h
    LI R6,FFFFh
load0:
    STX R6,DP0
    INCW DP0L
    DJNZ R1,@load0
""", """    LI R1,60h
    LI R6,FFFFh
load0:
    STX R6,DP0
    INCW DP0L
    DJNZ R1,@load0
    CLRW R6                 ; no start point is being worked in
    STX R6,DP0
""")
    return change(s, """    DJNZ R1,@load1
    POP DP0
""", """    DJNZ R1,@load1
    PUSH R7                 ; MOVE: seven times the 15 words that follow in the table, each with slot * its step (high byte of the second word)
    CLRW R0
lgen0:
    PUSH DP0
    LI R1,0Fh
lgen1:
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    LW R7,R5
    SHR R7,8
    UMUL R0
    ANI R5,FFh
    ADD R5,R7
    LW R7,R5
    SHR R7,8
    ADD R6,R7
    WRSAM
    INCW R3
    DJNZ R1,@lgen1
    POP DP0
    ADI R3,03h
    INCW R0
    CPI R0,07h
    JNZ @lgen0
    POP R7
    POP DP0
""")
LOOPS_SOURCE, EXT1 = O.source, V.ext
def ext(): return EXT1() + template()[0]
def build():
    """The image, labels, listing and code of the drum part, as build_sam_loops_patch.build()."""
    O.source, V.ext = source, ext
    try: img, lab, items, code = O.build()
    finally: O.source, V.ext = LOOPS_SOURCE, EXT1
    w0, step = template(); t = [x for w in w0 for x in (w >> 8, w & 255)]; at = [a for a in range(len(img) - len(t)) if list(img[a:a + len(t)]) == t]; assert len(at) == 1, at      # the steps go into the free high bytes
    for i, x in enumerate(step): img[at[0] + 2 * i + 1] |= x << 8
    return img, dict(lab, mtab=at[0] - 0x80), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out)
    print("lloop %04Xh, lmove %04Xh; drum part %04Xh-%04Xh; %d words of room left; sha256 %s" % (lab["lloop"], lab["lmove"], lab["dhook"], lab["dhook"] + len(code) - 1, F.LENS - lab["dhook"] - len(code), hashlib.sha256(out).hexdigest()))

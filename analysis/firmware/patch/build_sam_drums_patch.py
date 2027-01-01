#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH11 = FLASH10 (build_sam_fx_patch.py) + drum synth engines for the digital oscillators. Flashes nothing.
With DRUMS=12 or SAMFW=FLASH12 in the environment it builds FLASH12 instead: the same engines and the repair of the retune fault. All later
builds stand on that one. Without it the output is FLASH11, word for word.
An earlier FLASH12 also had the sounds 638 to 640. They are taken out; the numbers are not used.

Choosing one: sound numbers 633-637 on the panel (bank 4, program 78h-7Ch) are engines, not samples: Kick, FM Drum, Snare, Clap, Metal.
Osc 3 and osc 4 of all six voices can each have their own. The Main OS needs no change, everything comes in messages it sends already:
  Cn program, Bn 00h bank    which engine                       Bn 10h/11h v  pitch, also while the sound plays
  Bn 66h-69h, 6Eh/6Fh, 6Ch   Trim Start, Trim End, Loop Start, Length = the engine's knobs 1-4, read at the note start
  Bn 07h v                   level, also while it plays         9n key vel    start (vel 0: stop)        Bn 78h  stop
The engines run in the small DSP of the voice, before the bitcrush of FLASH6. With no engine sounding, that DSP runs the same words as
in FLASH10: one word (01Bh) is changed at a note start and put back at the stop.

The structure is that of many drum synths, among them the LXR (one drum voice, a snare, a cymbal voice): sine oscillators that modulate each
other, a pitch envelope, filtered noise, a click. All formulas, curves and settings here are our own; no code, table or sample is taken over.
This project has no connection with Sonic Potions or Erica Synths, the makers of the LXR and the LXR-02.
X0 is never used: in the interrupt it holds the way back. ADD saturates, ADA wraps round.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, math, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, "../../../tools")]
import build_sam_fx_patch as F, p24asm
MORE = os.environ.get("DRUMS") == "12" or os.environ.get("SAMFW") == "FLASH12"
COMPACT = os.environ.get("COMPACT") == "1"           # the DSP program is kept once: the half for osc 4 is made from the half for osc 3 while loading (see packed())
T, B, C, L, LP = F.T, F.B, F.C, F.L, F.LP; OUT = B.OUT.replace("FLASH4", ("FLASH12" if MORE else "FLASH11") + "C" * COMPACT)
ARMED, FLAG, FULL, LOPAGE, NEW = T.ARMED, T.FLAG, T.FULL, T.LOPAGE, T.NEW; LOOP = F.LOOP                      # for the tests of the parts taken over
FIRST, NAMES = 0x78, ("Kick", "FM Drum", "Snare", "Clap", "Metal")      # programs of bank 4
RATE, FULL = 44100, 0x800000
# ---- memory of the small DSP: 028h-04Fh is the bitcrush, all from 050h on is new
CODE, SUM, VARS, SIZE, TAB = 0x050, 0x1FF, 0x200, 0x40, 0x300
V = {n: k for k, n in enumerate(("GO LEVT LEV T1 FC1 FQ1 FB1 FL1 FC2 FQ2 FB2 FL2 PM FM PC FC IDX KI SW1 K1 SW2 K2 TONE KT NENV KN DRV HITS CNT SPC NTOP KN2 P2 F2 D2 E1 T2").split())}
ZERO, SEED = len(V), 0x3F                                                                          # words cleared at a note start; the seed of the noise is kept
C75, C25, SMOOTH = 0x1FC, 0x1FD, 0x1FE
SINE = """
    S R0,X4
    LW X5,X4
    SHR X4,8
    ANI X5,255
    SHL X5,7
    L R1,TAB[X4]
    L R2,TAB1[X4]
    SUB R2,R1
    L R0,X5
    MUL R0,R2
    ADD R0,R1
"""                                                                                                # R0 = phase, 2^24 = one turn -> R0 = its sine
WIDE = "    S R0,T1\n    ADA R0,T1\n    S R0,T1\n    ADA R0,T1\n"                                    # x 4 with wrap-round: up to 2 turns each way
NOISE = """
    LW X1,SEED
    SHL X1,7,X2
    XOR X1,X2
    SHR X1,9,X2
    XOR X1,X2
    SHL X1,8,X2
    XOR X1,X2
    STW X1,SEED
    SAR X1,1
    L R0,X1
"""                                                                                                # white noise, half of full level
fall = lambda v, k: "    L R0,%s\n    MUL R0,%s\n    S R0,%s\n" % (v, k, v)
LEVEL = """
    MUL R0,LEV
    ADD R0,SUM
    S R0,SUM
    L R0,LEVT
    SBA R0,LEV
    MUL R0,SMOOTH
    ADA R0,LEV
    S R0,LEV
"""
CLIP = """    MUL R0,DRV
    ADD R0,R0
    ADD R0,R0
    ADD R0,R0
    MUL R0,R0,R1
    S R0,T1
    MUL R1,T1
    MUL R0,C75
    MUL R1,C25
    SUB R0,R1
    ADD R0,R0
"""
TONE = """
tone@:                      ; modulator -> carrier with two pitch envelopes, noise through a filter, soft clipping
    L R0,PM
    ADA R0,FM
    S R0,PM
""" + SINE + "    MUL R0,IDX\n" + WIDE + """    S R0,T1
    L R0,E1                  ; envelope at full scale x depth: rounding cannot leave the pitch beside the note
    MUL R0,SW1
    S R0,T2
    L R0,PC
    ADA R0,FC
    ADA R0,T2
    ADA R0,SW2
    S R0,PC
    ADA R0,T1
""" + SINE + "    MUL R0,TONE\n    S R0,T1\n" + NOISE + """filt@:
    HP R0,FC1
    MUL R0,NENV
    ADD R0,T1
""" + CLIP + LEVEL + fall("IDX", "KI") + fall("E1", "K1") + fall("SW2", "K2") + fall("TONE", "KT") + fall("NENV", "KN") + """    LW X1,HITS               ; the noise again, for claps
    JXZ X1,off@
    LW X2,CNT
    DJNZ X2,wait@
    L R0,NTOP
    S R0,NENV
    DJNZ X1,more@
    L R0,KN2                 ; the last one fades more slowly
    S R0,KN
more@:
    STW X1,HITS
    LW X2,SPC
wait@:
    STW X2,CNT
    JMP off@
"""
METAL = """
metal@:                     ; two modulators -> carrier, noise, two high-pass filters, a fast and a slow envelope
    L R0,PM
    ADA R0,FM
    S R0,PM
""" + SINE + "    MUL R0,IDX\n    S R0,D1\n    L R0,P2\n    ADA R0,F2\n    S R0,P2\n" + SINE + "    MUL R0,D2\n    ADA R0,D1\n" + WIDE + """    S R0,T1
    L R0,PC
    ADA R0,FC
    S R0,PC
    ADA R0,T1
""" + SINE + "    MUL R0,DRV\n    S R0,T1\n" + NOISE + """    MUL R0,NENV
    ADD R0,T1
    HP R0,FC1
    HP R0,FC2
    L R1,TONE
    ADD R1,SW1
    MUL R0,R1
""" + LEVEL + fall("SW1", "K1") + fall("TONE", "KT") + "    JMP off@\n"
def words():
    """The program for both oscillators from CODE on -> (words, labels)."""
    t = "go:\n    RCAP R0,0\n    S R0,SUM\n"; fixed = dict(SUM=SUM, C75=C75, C25=C25, SMOOTH=SMOOTH, TAB=TAB, TAB1=TAB + 1)
    for k in "AB":
        part = "    LW X1,GO\n    RET X1\n" + TONE + METAL + "off@:\n"; at = VARS + SIZE * "AB".index(k); own = {**{n: at + v for n, v in V.items()}, "SEED": at + SEED}; own["D1"] = own["HITS"]
        for n in sorted(own, key=len, reverse=True): part = __import__("re").sub(r"(?<=[ ,])%s\b" % n, "%03Xh" % own[n], part)
        t += part.replace("@", k)
    return p24asm.assemble("".join("%s = %03Xh\n" % x for x in fixed.items()) + t + "    L R0,SUM\n    JMP 01Ch\n", CODE)
def quarter(): return [min(0x7FFF, round(0x7FFF * math.sin(math.pi / 2 * k / 64))) for k in range(65)]
def sine(): q = quarter(); h = q + q[63::-1]; return [v << 8 for v in h] + [(-v & 0xFFFF) << 8 for v in h[1:]]              # 257 words, as the control CPU writes them
# ---- the engines: (word of the DSP, kind, a, b, knob) with x = a + b * knob (0-255)
RAW, LIN, EXP, DEC = range(4); PITCH, LIVE = 0x800, 0x1000                            # EXP: 2^(x/768). DEC: 1 - 2^(x/768 - 23), a factor per sample. PITCH adds the note, LIVE follows it
oct_ = lambda v: round(768 * math.log2(v)); inc = lambda f: oct_(f / RATE * 0x1000000); cut = lambda f: oct_(2 * math.sin(math.pi * f / RATE) * FULL); sec = lambda t: oct_(FULL / (t * RATE))
per = lambda lo, hi: round((hi - lo) / 255); lin = lambda v: round(v * 0x7FFF); NOTE60 = inc(440 * 2 ** (-9 / 12))
def line(var, kind, lo, hi=None, knob=0, flag=0):
    f = {LIN: lin, EXP: lambda v: v, DEC: sec}[kind]; a = f(lo); b = per(a, f(hi)) if hi is not None else 0
    if kind != LIN and hi is not None: top = f(hi); b = int((top - a) / 255) if abs((top - a) / 255) >= 1 else b
    return V[var] | kind << 6 | knob << 8 | flag, a & 0xFFFF, b & 0xFFFF
raw = lambda var, v: (V[var], v >> 8 & 0xFFFF, v & 255); ST = 64
pitch = lambda var, semis, more=None, knob=0, live=LIVE: line(var, EXP, NOTE60 + round(ST * semis), None if more is None else NOTE60 + round(ST * more), knob, PITCH | live)
FILTER = {"HP": 0xF70001, "BP": 0xF50001, "LP": 0xF10001}; ONE = 0x7FFFFF
def engines():
    st = lambda r: 12 * math.log2(r)
    return (("tone", "LP", [pitch("FC", -24), pitch("SW1", -24 + st(2.8), -24 + st(15), 1), raw("E1", ONE), line("K1", DEC, .022, .22, 2), line("SW2", EXP, inc(60), inc(7000), 3), line("K2", DEC, .0016), raw("TONE", 0x700000), raw("KT", ONE),
                line("NENV", LIN, .02, .9, 3), line("KN", DEC, .004), line("FC1", EXP, cut(3500)), raw("FQ1", 0x600000), line("DRV", EXP, 768 * 20, 768 * 23 - 1, 4)]),
        ("tone", "HP", [pitch("FC", -12), line("IDX", LIN, .1, .98, 1), pitch("FM", -12 + st(1.41), -12 + st(11), 2), line("KI", DEC, .035, .9, 3), pitch("SW1", -12 + st(.15), -12 + st(5), 4), raw("E1", ONE), line("K1", DEC, .035), raw("TONE", 0x700000), raw("KT", ONE),
                line("NENV", LIN, .1), line("KN", DEC, .002), line("FC1", EXP, cut(5000)), raw("FQ1", 0x600000), raw("DRV", 0x100000)]),
        ("tone", "BP", [pitch("FC", -12), pitch("SW1", -12 + st(1.1)), raw("E1", ONE), line("K1", DEC, .012), line("IDX", LIN, .0, .4, 4), pitch("FM", -12 + st(1.6)), line("KI", DEC, .09), raw("TONE", 0x1A0000), line("KT", DEC, .08),
                line("NENV", LIN, .55, .98, 1), line("FC1", EXP, cut(2600), cut(7300), 2), raw("FQ1", 0x7C0000), line("KN", DEC, .1, .8, 3), raw("DRV", 0x500000)]),
        ("tone", "BP", [line("FC1", EXP, cut(1100), cut(4500), 1), raw("FQ1", 0x400000), line("SPC", LIN, .0085 * RATE / 0x7FFF, .034 * RATE / 0x7FFF, 2), line("CNT", LIN, .0085 * RATE / 0x7FFF, .034 * RATE / 0x7FFF, 2), line("KN2", DEC, .1, .9, 3), line("HITS", LIN, 3 / 0x7FFF),
                raw("NENV", 0x7C0000), raw("NTOP", 0x7C0000), line("KN", DEC, .0045), line("DRV", EXP, 768 * 21 + 500, 768 * 23 - 1, 4)]),
        ("metal", None, [pitch("FC", 43), pitch("FM", 43 + st(1.483), 43 + st(3.1), 2), pitch("F2", 43 + st(.6735), 43 + st(1.91), 2), line("IDX", LIN, .3, .98, 1), line("D2", LIN, .3, .9, 1), raw("DRV", 0x600000), line("NENV", LIN, .3),
                line("FC1", EXP, cut(6200), cut(500), 4), raw("FQ1", 0x700000), line("FC2", EXP, cut(6200), cut(500), 4), raw("FQ2", 0x700000), raw("SW1", 0x380000), line("K1", DEC, .012), raw("TONE", 0x440000), line("KT", DEC, .04, 1.6, 3)]))
MANT = [min(0x7FFF, round(0x4000 * 2 ** (k / 12))) for k in range(13)]
def power(x):
    """2^(x/768) as the control CPU works it out: a semitone from the table, a straight line in between."""
    x = max(0, min(23 * 768 - 1, x)); o, x = divmod(x, 768); k, f = x >> 6, x & 63; m = MANT[k] + ((f << 9) * (MANT[k + 1] - MANT[k]) + 0x4000 >> 15); return (m << 8) >> 22 - o
s16 = lambda v: v - 65536 if v & 0x8000 else v
def value(entry, knobs, note):
    """One word of a recipe -> what goes into the DSP. note: 1/64 semitones from note 60."""
    w, a, b = entry; kind, k = w >> 6 & 3, w >> 8 & 7
    if kind == RAW: return a << 8 | b
    x = s16(a + (b * knobs[k - 1] if k else 0) + (note if w & PITCH else 0) & 0xFFFF)
    return (x & 0xFFFF) << 8 if kind == LIN else power(x) if kind == EXP else ONE - power(x)
def setting(engine, knobs, note=0):
    """All words of a note start (engine 0-4, four knobs 0-255) -> {name: value}, routine, filter word."""
    kind, filt, rec = engines()[engine]; n = {k: i for i, k in V.items()}; return {n[e[0] & 63]: value(e, knobs, note) for e in rec}, kind, filt
# ---- the control CPU: RAM page 0900h, one word per channel 0-11
ENG, VOL, COARSE, FINE, KEY, KNOB = 0x1100, 0x1110, 0x1120, 0x1130, 0x1140, 0x1150; RAMEND = 0x1158
HOOK, BACK, EXIT, GOAT = 0x1F2E, 0x1F31, 0x1F7C, 0x01B; STOCKW, ONW = 0x200730, 0x30A800 | CODE       # word 01Bh: RCAP R0,0 or JMP to the engines
SRC = """
dhook:                      ; at 1F2Eh: every channel message. R7 = status and first byte, R0 = first and second byte, channel at R3+2
    PUSH R1
    LX R1,DP0+R3+2
    CPI R1,0Ch
    JC @dout                ; only channels 0-11 have a sample voice
    PUSH R0
    PUSH R2
    PUSH R4
    PUSH R5
    PUSH R3
    PUSH R7
    PUSH DP0
    PUSH DP1
    CLRW DP1H
    LW R5,R7
    ANI R5,FFh             ; first byte
    ANI R0,7Fh              ; second byte
    LW R2,R7
    SHR R2,12
    CPI R2,0Bh
    JZ @dctl
    CPI R2,0Ch
    JZ @dprog
    CPI R2,09h
    JZ @dnote
dpass:
    POP DP1
    POP DP0
    POP R7
    POP R3
    POP R5
    POP R4
    POP R2
    POP R0
dout:
    POP R1
    LW R6,R7                ; the two instructions that were here
    CPI R6,B00Ah
    LJMP {BACK}
dctl:
    CPI R5,07h
    JZ @dvol
    CPI R5,10h
    JZ @dcoarse
    CPI R5,11h
    JZ @dfine
    CPI R5,78h
    JNZ @dpass
    SCALL @dstop            ; all sound off
    SJMP @dpass
dvol:
    LI R2,{VOL}
    ADD R2,R1
    STX R0,DP0+R2
    SCALL @dhas
    JRZ R7,@dpass
    SCALL @dwhere
    SCALL @dlevel
    SJMP @dpass
dcoarse:
    LI R2,{COARSE}
    ADD R2,R1
    STX R0,DP0+R2
    SJMP @dpass
dfine:                      ; the Main OS sends it right after the coarse part
    LI R2,{FINE}
    ADD R2,R1
    STX R0,DP0+R2
    SCALL @dhas
    JRZ R7,@dpass
;OWNKNOBS
    SCALL @dwhere
    LI R0,{LIVE}            ; only the words that follow the pitch
    LCALL @drecipe
    SJMP @dpass
dprog:                      ; sound number: an engine or a sample?
    SCALL @dstop
    CLRW R7
    CLRW R4
    LIW DP0L,0A4Dh          ; bank of this channel, a table of bytes
    LX R4L,DP0+R1
    CLRW DP0L
    CPI R4,04h
    JNZ @dprog1
    CPI R5,{FIRST}
    JNC @dprog1
    CPI R5,{BEHIND}
    JC @dprog1
    LW R7,R5
    SBI R7,{FIRST1}
dprog1:
    LI R2,{ENG}
    ADD R2,R1
    STX R7,DP0+R2
    SJMP @dpass
dnote:
    SCALL @dhas
    JRZ R7,@dpass           ; a sample: as before
    JRNZ R0,@dnote1
    SCALL @dstop
    SJMP @dnote2
dnote1:
    LI R2,{KEY}
    ADD R2,R1
    STX R5,DP0+R2
    LCALL @dstart
dnote2:
    POP DP1
    POP DP0
    POP R7
    POP R3
    POP R5
    POP R4
    POP R2
    POP R0
    POP R1
    LJMP {EXIT}
dhas:                       ; R7 = engine of channel R1, 0 = none
    LI R2,{ENG}
    ADD R2,R1
    LX R7,DP0+R2
    RET
dwhere:                     ; R4 = DSP of channel R1, KNOB+5 = its words there
    LW R2,R1
    SHR R2,1
    ADI R2,0BF7h
    LX R4,DP0+R2
    LI R4H,08h
    LW R2,R1
    ANI R2,01h
    SHL R2,6
    ADI R2,{VARS}
    LI R3,{KNOB5}
    STX R2,DP0+R3
    RET
dstop:                      ; engine of channel R1 off; with the other one off too the DSP runs its old program. Keeps R0, R1, R5
    SCALL @dhas
    JRZ R7,@dstop9
    SCALL @dwhere
    PUSH R5
    LW R3,R2
    LI R6,{OFFA}
    LW R7,R1
    ANI R7,01h
    JRZ R7,@dstop1
    LI R6,{OFFB}
dstop1:
    CLRW R5
    WRSAM
    LI R3,{VARS}
    RDSAM
    CPI R6,{OFFA}
    JNZ @dstop8
    LI R3,{VARSB}
    RDSAM
    CPI R6,{OFFB}
    JNZ @dstop8
    LI R3,{GOAT}
    LI R6,{STOCKH}
    LI R5L,{STOCKL}
    WRSAM
dstop8:
    POP R5
dstop9:
    RET
dlevel:                     ; level v -> v * v / 32768: at most half of full level, as for a sample
    LI R2,{VOL}
    ADD R2,R1
    LX R7,DP0+R2
    LW R6,R7
    UMUL R6
    LW R6,R7
    CLRW R5
    LI R2,{KNOB5}
    LX R3,DP0+R2
    INCW R3
    WRSAM
    RET
dstart:                     ; R1 = channel, R7 = engine
    PUSH R7
    LCALL @dstop
    LCALL @dwhere
    LW R3,R2                ; all words of this oscillator to 0, but for GO and the seed
    LI R7,{ZERO1}
    CLRW R6
    CLRW R5
dstart1:
    INCW R3
    WRSAM
    DJNZ R7,@dstart1
;KNOBS
    LI R3,{KNOB}            ; the four knobs, all 0-255
    LI R2,{TRIM}
    SCALL @dknob
    LI R2,{TRIME}
    SCALL @dknob
    LI R2,{LOOP}
    SCALL @dknob
    LI R2,{LEN}
    SCALL @dknob
    DECW R3
    LX R6,DP0+R3
    SHL R6,1
    STX R6,DP0+R3
;KNOBSEND
    CLRW R0                 ; all words
    LCALL @drecipe
    LCALL @dlevel
    INCW R3
    WRSAM                   ; no fade-in
    POP R7
    LI R2,{TABLES}          ; the routine and the kind of filter
    ADD R2,R7
    ADD R2,R7
    ADD R2,R7
    CLRW DP1L
    LX R0,DP1+R2++
    PUSH R0
    LX R6,DP1+R2++
    LW R7,R1
    ANI R7,01h
    JRZ R6,@dstart3
    LW R5,R6
    ANI R5,FFh
    ANI R6,FF00h
    LI R3,{FILTA}
    JRZ R7,@dstart2
    LI R3,{FILTB}
    ADI R5,40h
dstart2:
    ADI R6,{VARSH}
    WRSAM
dstart3:
    LI R3,{GOAT}
    LI R6,{ONH}
    LI R5L,{ONL}
    WRSAM
    POP R6                  ; and go
    LI R3,{VARS}
    JRZ R7,@dstart4
    LI R3,{VARSB}
    ADI R6,{APART}
dstart4:
    CLRW R5
    WRSAM
    RET
dknob:
    ADD R2,R1
    LX R6,DP0+R2
    STX R6,DP0+R3
    INCW R3
    RET
drecipe:                    ; engine of channel R1: works out its words. R0 = 0: all of them, or LIVE: only those that follow the pitch
    PUSH R0
    LCALL @dhas
    LI R2,{TABLES}
    ADD R2,R7
    ADD R2,R7
    ADD R2,R7
    CLRW DP1L
    LX R3,DP1+R2+2          ; where its recipe starts
    LI R2,{KEY}             ; pitch in 1/64 semitones from note 60
    ADD R2,R1
    LX R6,DP0+R2
    LI R2,{COARSE}
    ADD R2,R1
    LX R7,DP0+R2
    ADD R6,R7
    SBI R6,7Ch              ; 60 + 64
    SHL R6,6
    LI R2,{FINE}
    ADD R2,R1
    LX R7,DP0+R2
    ADD R6,R7
    SBI R6,40h
    LI R2,{KNOB4}
    STX R6,DP0+R2
    LW R2,R3
    POP R0
drec1:
    LX R7,DP1+R2++
    LX R5,DP1+R2++
    LX R6,DP1+R2++
    CPI R7,FFFFh
    JZ @drec9
    JRZ R0,@drec2
    LW R3,R7
    ANI R3,{LIVE}
    JRZ R3,@drec1
drec2:
    PUSH R0
    PUSH R1
    PUSH R2
    PUSH R7
    LW R3,R7
    ANI R3,C0h
    JRNZ R3,@drec3
    LW R0,R6                ; a fixed value
    LW R6,R5
    LW R5,R0
    SJMP @drec7
drec3:
    LW R3,R7                ; R5 + R6 * knob
    SHR R3,8
    ANI R3,07h
    JRZ R3,@drec4
    LI R2,{KNOBM1}
    ADD R2,R3
    LX R7,DP0+R2
    UMUL R6
    ADD R5,R7
drec4:
    POP R7
    PUSH R7
    ANI R7,{PITCH}
    JRZ R7,@drec5
    LI R2,{KNOB4}
    LX R7,DP0+R2
    ADD R5,R7
drec5:
    POP R7
    PUSH R7
    ANI R7,80h
    JRNZ R7,@drec6
    LW R6,R5                ; a straight line
    CLRW R5
    SJMP @drec7
drec6:
    LCALL @dpower
    POP R7
    PUSH R7
    ANI R7,40h
    JRZ R7,@drec7
    LI R7,7FFFh             ; 1 - 2^x
    SUB R7,R6
    LW R6,R7
    LI R7,FFh
    SUB R7,R5
    LW R5,R7
drec7:
    POP R7
    ANI R7,3Fh
    LI R2,{KNOB5}
    LX R3,DP0+R2
    ADD R3,R7
    WRSAM
    POP R2
    POP R1
    POP R0
    SJMP @drec1
drec9:
    RET
dpower:                     ; R5 = x -> R6:R5 = 2^(x/768), 24 bits. Changes R0-R3 and R7
    LW R7,R5
    ANI R5,8000h
    JRZ R5,@dpow1
    CLRW R7
dpow1:
    LI R0,{XTOP}
    CMP R7,R0
    JNC @dpow2
    LW R7,R0
dpow2:
    LI R1,16h
    LI R0,0300h
dpow3:
    CMP R7,R0
    JNC @dpow4
    SUB R7,R0
    DECW R1
    SJMP @dpow3
dpow4:
    LW R0,R7
    ANI R0,3Fh
    SHL R0,9
    SHR R7,6
    LI R2,{MANT}
    ADD R2,R7
    LX R6,DP1+R2++
    LX R5,DP1+R2
    SUB R5,R6
    LW R7,R0
    MUL R5
    ADD R6,R7
    CLRW R5
    CPI R1,10h
    JNC @dpow5
    LW R5,R6
    CLRW R6
    SBI R1,10h
dpow5:
    JRZ R1,@dpow7
dpow6:
    LW R0,R6
    ANI R0,01h
    SHL R0,15
    SHR R6,1
    SHR R5,1
    ADD R5,R0
    DJNZ R1,@dpow6
dpow7:
    SHR R5,8
    RET
dload:                      ; at 2A5Ah, once for each small DSP before it starts: R4 = its number
    PUSH R0
    PUSH R1
    PUSH R2
    PUSH R3
    PUSH R5
    PUSH R6
    PUSH R7
    PUSH DP0
    LIW DP0H,0900h          ; own RAM
    CLRW DP0L
    LI R2,{ENG}
    LI R1,{RAMLEN}
    CLRW R6
dload0:
    STX R6,DP0+R2
    INCW R2
    DJNZ R1,@dload0
    CLRW DP0H
    LIW DP0L,{DSPCODE}
    LI R3,{CODE}
    LI R1,{DSPLEN}
    LI R4H,08h
dload1:
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    WRSAM
    INCW R3
    DJNZ R1,@dload1
    LI R3,{TAB}             ; one turn of a sine out of a quarter
    CLRW R0
dload2:
    LW R2,R0
    ANI R2,7Fh
    CPI R2,41h
    JNC @dload3
    LI R7,80h
    SUB R7,R2
    LW R2,R7
dload3:
    ADI R2,{QUARTER}
    CLRW DP0L
    LX R6,DP0+R2
    LW R7,R0
    ANI R7,80h
    JRZ R7,@dload4
    NEG R6
dload4:
    CLRW R5
    WRSAM
    INCW R3
    INCW R0
    CPI R0,0101h
    JNZ @dload2
    LIW DP0L,{CONST}        ; the other fixed words: address, value
    LI R1,{CONSTLEN}
dload5:
    LX R3,DP0
    INCW DP0L
    LX R6,DP0
    INCW DP0L
    CLRW R5
    WRSAM
    DJNZ R1,@dload5
    LI R4H,00h
    POP DP0
    POP R7
    POP R6
    POP R5
    POP R3
    POP R2
    POP R1
    POP R0
    LJMP {OLDLOAD}
"""
PLAIN = """    LI R1,{DSPLEN}
    LI R4H,08h
dload1:
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    WRSAM
    INCW R3
    DJNZ R1,@dload1
"""
PACKED = """    LI R4H,08h
    LI R1,{HEADLEN}
    LCALL @dplain
    LI R1,{APART}
dload1:                     ; a word of osc 3's half, and the same word for osc 4: it differs by one of four fixed amounts
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    LW R2,R5
    SHR R2,8                ; which amount: kept in the unused upper byte
    ANI R5,FFh
    WRSAM
    CLRW R7
    JRZ R2,@dload1b
    LI R7,{DELTA1}
    DECW R2
    JRZ R2,@dload1b
    LI R7,{DELTA2}
    DECW R2
    JRZ R2,@dload1b
    LI R7,{DELTA3}
dload1b:
    ADD R5,R7
    LW R7,R5
    SHR R7,8
    ADD R6,R7
    ANI R5,FFh
    ADI R3,{APART}
    WRSAM
    ADI R3,{BACK1}
    DJNZ R1,@dload1
    ADI R3,{APART}
    LI R1,{TAILLEN}
    LCALL @dplain
"""
DPLAIN = """dplain:                     ; R1 words as they are
    LX R6,DP0
    INCW DP0L
    LX R5,DP0
    INCW DP0L
    WRSAM
    INCW R3
    DJNZ R1,@dplain
    RET
"""
HEADLEN = TAILLEN = 2
def packed():
    """COMPACT: the DSP program as kept in the control CPU's memory -> (words, the three amounts).
    The program is 2 words, the half for osc 3, the same half for osc 4, 2 words. A word of the second half is the word of the first half
    plus 0 or one of three amounts (its variables lie SIZE further, its jumps go APART further). Kept: the first half, with the number of
    the amount in the upper byte of each low word, which was unused. Saves APART * 2 words less about 30 of loader."""
    dsp, lab = words(); n = lab["toneB"] - lab["toneA"]; assert len(dsp) == HEADLEN + 2 * n + TAILLEN
    a, b = dsp[HEADLEN:HEADLEN + n], dsp[HEADLEN + n:HEADLEN + 2 * n]; d = sorted({(y - x) & 0xFFFFFF for x, y in zip(a, b)} - {0}); assert len(d) <= 3 and all(0 < v < 0x8000 for v in d), d
    d = (d + [0, 0, 0])[:3]; kind = [([0] + d).index((y - x) & 0xFFFFFF) for x, y in zip(a, b)]
    out = [x for w in dsp[:HEADLEN] for x in (w >> 8, w & 255)] + [x for w, k in zip(a, kind) for x in (w >> 8, k << 8 | w & 255)] + [x for w in dsp[-TAILLEN:] for x in (w >> 8, w & 255)]
    return out, d
def source():
    """The control CPU's text. FLASH12: a retune reads the four knobs of its own channel first (they were those of the last note)."""
    if not MORE: return SRC
    assert SRC.count(PLAIN) == 1 and SRC.count("    LJMP {OLDLOAD}\n") == 1
    if COMPACT: return more_source(SRC.replace(PLAIN, PACKED).replace("    LJMP {OLDLOAD}\n", "    LJMP {OLDLOAD}\n" + DPLAIN))
    return more_source(SRC)
def more_source(SRC):
    a, b = SRC.index(";KNOBS\n"), SRC.index(";KNOBSEND\n"); body = SRC[a + 7:b]; s = SRC[:a] + "    LCALL @dknobs\n" + SRC[b + 10:]
    s = s.replace(";OWNKNOBS\n", "    LCALL @dknobs\n")
    return s.replace("dknob:\n", "dknobs:\n" + body + "    RET\ndknob:\n")
def tables(at):
    """Per engine 0-5: routine for osc 3 | filter word | recipe. at = address of the block -> (words, start of the recipes)."""
    dsp, lab = words(); head, body = [0, 0, 0], []
    for kind, filt, rec in engines():
        head += [lab[kind + "A"], (FILTER[filt] + V["FC1"] >> 8 & 0xFF00) | (FILTER[filt] + V["FC1"] + (VARS & 0xFF) & 0xFF) if filt else 0, at + 3 * (len(NAMES) + 1) + len(body)]; body += [x for e in rec for x in e] + [0xFFFF] * 3
    return head + body
def build():
    img, lab10, _, _ = F.build(); o = lambda a: a + 0x80; new = B.NEW
    while any(img[o(new):o(F.LENS)]): new += 1              # first free word after FLASH10
    dsp, lab = words(); assert VARS & 0xFF < 0x80 and CODE >= C.CRUSH + len(C.dsp()) and CODE + len(dsp) <= C75 and V["FC1"] % 4 == V["FC2"] % 4 == VARS % 4 == 0 and ZERO <= SEED; const = [C75, 0x6000, C25, 0x2000, SMOOTH, 0x0200] + [VARS, lab["offA"], VARS + SIZE, lab["offB"], VARS + SEED, 0xACE1, VARS + SIZE + SEED, 0x5A31]
    sym = dict(BACK=BACK, EXIT=EXIT, VOL=VOL, COARSE=COARSE, FINE=FINE, KEY=KEY, ENG=ENG, KNOB=KNOB, KNOBM1=KNOB - 1, KNOB4=KNOB + 4, KNOB5=KNOB + 5, LIVE=LIVE, PITCH=PITCH, FIRST=FIRST, FIRST1=FIRST - 1, BEHIND=FIRST + len(NAMES), VARS=VARS, VARSB=VARS + SIZE, VARSH=VARS >> 8,
        OFFA=lab["offA"], OFFB=lab["offB"], APART=lab["toneB"] - lab["toneA"], GOAT=GOAT, STOCKH=STOCKW >> 8, ONH=ONW >> 8, ZERO1=ZERO - 1, TRIM=T.TRIM, TRIME=T.TRIM + 16, LOOP=F.LOOP, LEN=F.LEN, FILTA=lab["filtA"], FILTB=lab["filtB"], XTOP=23 * 768 - 1, RAMLEN=RAMEND - ENG,
        CODE=CODE, DSPLEN=len(dsp), HEADLEN=HEADLEN, TAILLEN=TAILLEN, BACK1=-(lab["toneB"] - lab["toneA"] - 1) & 0xFFFF, **({"DELTA%d" % (k + 1): v for k, v in enumerate(packed()[1])} if COMPACT else {}), TAB=TAB, CONSTLEN=len(const) // 2, OLDLOAD=lab10["cload"], TABLES=0x1234, MANT=0x1234, DSPCODE=0x1234, QUARTER=0x1234, CONST=0x1234)
    src = source().replace("{STOCKL}", "%02Xh" % (STOCKW & 255)).replace("{ONL}", "%02Xh" % (ONW & 255)); stock = list(img); assert all(lab[k[:-1] + "B"] - lab[k] == sym["APART"] for k in lab if k[:-1] in ("metal", "reso", "str", "filt") and k[-1] == "A")
    n = len(T.assemble(stock, new, src, sym)[0]); at = new + n; data = []
    for name, part in (("TABLES", tables(at)), ("MANT", MANT), ("QUARTER", quarter()), ("CONST", const), ("DSPCODE", packed()[0] if COMPACT else [x for w in dsp for x in (w >> 8, w & 255)])): sym[name] = at + len(data); data += part
    code, plab, items = T.assemble(stock, new, src, sym); assert len(code) == n; code += data
    assert new + len(code) <= F.LENS and not any(img[o(new):o(new) + len(code)]), "target area not empty"
    for at, old, to in ((HOOK, [0x8607, 0xD649], [0xD0CE, plab["dhook"]]), (C.LOADER, [0xD0CF, lab10["cload"]], [0xD0CF, plab["dload"]])):
        assert img[o(at):o(at) + 2] == old, "unexpected code at %04Xh: %s" % (at, [hex(x) for x in img[o(at):o(at) + 2]]); img[o(at):o(at) + 2] = to
    img[o(new):o(new) + len(code)] = code; return img, dict(lab10, **{k: v for k, v in plab.items() if k not in lab10}), items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); new = lab["dhook"]
    print("%d words at %04Xh-%04Xh (%d of code), %d DSP words; %d words of room left; sha256 %s" % (len(code), new, new + len(code) - 1, sum(n for _, _, n in items), len(words()[0]), F.LENS - new - len(code), hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - new:a - new + n]), l))

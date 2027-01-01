#!/usr/bin/env python3
"""Main OS 1.5.0.2 "LOOP" = TRIM (build_trim_patch.py) + a Sample page for the digital oscillators. Flashes nothing.

Oscillator screen of osc 3 or 4, page 4:  Trim Start | Trim End | Loop Start | Length      (all of that oscillator)
Page 2, first knob:                       Start Random (for both), where TRIM had Trim Start; the last knob is empty again
  - Loop Start: Off, 1 = the whole part between the trim points is repeated, 2-255 = it plays once and repeats from there on.
  - Length: Off, 1-127 = 3 ms to 10 s of the recording, counted from the start.   Everything off = as with TRIM.
  - Setting rows and RAM bytes as in PAGE4: 98h/99h Length, 9Ah Start Random; 9Bh Loop Start of osc 3, 93h of osc 4 (PAGE4: Crush, Rate).
  - Saved sound: bytes 65h-69h (length 3, length 4, random, loop 3, loop 4), check byte 6Ah; written only if something is set.
  - Note start: what is not off goes to the SAM as controllers 6Ch (length), 6Dh (random), 6Eh/6Fh (loop start, low bit in the number).
Built by changing the source text of TRIM and PAGE4, so that saving, loading, copying and drawing stay in one place. Without Crush,
Rate (PAGE4) and the modulation destinations (MOD). PAGE4 and MOD would read the loop bytes as Crush and Rate: do not mix them.
Needs the FLASH9 SAM firmware (build_sam_loop_patch.py). Older SAM firmware ignores the controllers.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import contextlib, hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_page4_patch as P4
from build_page4_patch import *                            # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.LOOP.bin"); NAMES = ("Length", "Length", "Start Random", "Loop Start", "Loop Start"); TOPS = (127, 127, 127, 255, 255)
SENDS = ((0x98, 0x6C, 0, 0), (0x99, 0x6C, 1, 0), (0x9A, 0x6D, 0, 0), (0x9A, 0x6D, 1, 0), (0x9B, 0x6E, 0, 1), (0x93, 0x6E, 1, 1))      # setting, controller, oscillator, 1 = eight bits
KNOBS = {0x94: (0x94, 0x95, 0x9B, 0x98), 0x96: (0x96, 0x97, 0x93, 0x99)}; WITH_OFF = (0x98, 0x99, 0x9B, 0x93); ONOFF = 0x9D0050B8      # stock: value text "Off", "On"
def change(s, old, new): assert s.count(old) == 1, (s.count(old), old); return s.replace(old, new)
def trim_source():
    s = change(TP.SRC, "    ori   $t2, $zero, 0x94\n", "    ori   $t2, $zero, 0x9a\n"); s = change(s, "    ori   $t2, $zero, 0x96\n", "    ori   $t2, $zero, 0x9a\n")
    return change(s, "    sw    $t2, 0x15c($a0)\n    addiu $t2, $t2, 1\n    sw    $t2, 0x168($a0)\n", "    sw    $t2, 0x15c($a0)         # Start Random\n")
def source():
    a, b = P4.SRC.index("    ori   $t0, $zero, 0x9b\n    sw    $t0, 0x164($a0)\n"), P4.SRC.index("    jal   DRAW\n    sw    $t1, 0x160($a0)\n"); at = (0x15C, 0x160, 0x164, 0x168)
    put = lambda ids: "".join("    ori   $t0, $zero, %#x\n    sw    $t0, %#x($a0)\n" % z for z in zip(ids, at))
    s = P4.SRC[:a] + "    andi  $t2, $t2, 4              # as in stock: osc 3 before osc 4\n    beqz  $t2, pfour\n    nop\n" + put(KNOBS[0x94]) + "    b     pset\n    nop\npfour:\n" + put(KNOBS[0x96]) + "pset:\n    jal   DRAW\n    nop\n" + P4.SRC[b + len("    jal   DRAW\n    sw    $t1, 0x160($a0)\n"):]
    s = change(s, "    lw    $t0, 0x164($a0)\n    ori   $t1, $zero, 0x9b\n    bne   $t0, $t1, tmark\n", "    lw    $t0, 0x160($a0)          # Trim End of osc 3 or 4 in the second place\n    andi  $t0, $t0, 0xfd\n    ori   $t1, $zero, 0x95\n    bne   $t0, $t1, tmark\n")
    s = change(s, """    jal   BYTE
    lbu   $a0, 1($s0)
    lbu   $t1, 3($s0)
    beqz  $t1, s3put
    move  $a0, $s1
    sll   $a0, $s1, 3
s3put:
    jal   BYTE
    nop
""", """    lbu   $a0, 1($s0)
    lbu   $t1, 3($s0)
    beqz  $t1, s3put
    andi  $t2, $s1, 1
    addu  $a0, $a0, $t2            # eight bits: the lowest one goes with the controller number
    srl   $s1, $s1, 1
s3put:
    jal   BYTE
    nop
    jal   BYTE
    move  $a0, $s1
""")
    return s + """
# value text of a setting that can be off: s1 = setting, s2 = project, s3 = sound
offtext:
    move  $a0, $s2
    move  $a1, $s3
    jal   GET
    move  $a2, $s1
    andi  $v0, $v0, 0xff
    bnez  $v0, onumber
    nop
    j     ONOFF
    nop
onumber:
    j     PLAIN
    nop
""".replace("ONOFF", "%#x" % ONOFF).replace("PLAIN", "%#x" % TP.PLAIN)
@contextlib.contextmanager
def instead():
    keep = TP.SRC, P4.SRC, P4.NAMES, P4.TOPS, P4.SENDS; TP.SRC, P4.SRC, P4.NAMES, P4.TOPS, P4.SENDS = trim_source(), source(), NAMES, TOPS, SENDS
    try: yield
    finally: TP.SRC, P4.SRC, P4.NAMES, P4.TOPS, P4.SENDS = keep
def build():
    with instead(): raw, lab, n = P4.build()
    img = bytearray(raw); at = lambda a: a - BASE
    for i in (0x9B, 0x93): r = at(TP.ROWS + 20 * i); assert struct.unpack_from("<2I", img, r) == (7, 255); struct.pack_into("<I", img, r, 8)
    for i in WITH_OFF: t = at(TP.TEXTS + 4 * i); assert struct.unpack_from("<I", img, t)[0] == TP.PLAIN; struct.pack_into("<I", img, t, lab["offtext"])
    return bytes(img), lab, n
def changed():
    with instead(): return P4.changed()
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("code %#x-%#x, sha256 %s" % (CODE, CODE + n, hashlib.sha256(img).hexdigest()))

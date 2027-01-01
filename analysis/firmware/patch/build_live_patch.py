#!/usr/bin/env python3
"""Main OS 1.5.0.2 "LIVE" = FX (build_fx_patch.py) + Crush and Rate that move while a sound plays. Flashes nothing.

What moves them during a note (their modulation destinations are 70 Crush and 71 Rate):
  - the two knobs on page 5, and the source, amount and destination of a modulation path;
  - sliders and their pressure, pedals, pitch bend, mod wheel, breath, expression: each time a new value passes;
  - LFO 1 and 2 and the five envelopes, about 100 times a second. As in FX this needs osc 4 off: its level carries the value in the voice
    processor. One destination per sound has it, the one of the first path with an LFO (any new destination) or an envelope (Crush, Rate).
  - pad pressure, for each voice on its own, if a path of its sound leads from it to Crush or Rate;
  - Velocity, note, noise and random keep the value they had at the start of the note.
All other new destinations stay as in FX: worked out at the start of a note.
How: such a change only sets a mark, bit 7 of filler byte 7 of the voice's record. The voice routine runs every 0.1 or 0.2 ms and passes a
  voice with nothing to do at 0x9D039680; there the marked voice is worked out again and both values go to the SAM. The clock counter picks
  the voice, so at most one or two in a run, and one voice at most about every 3 ms. Bits 0-6 of the byte keep the random value of the note.
Same saved format as FX, same SAM firmware (FLASH10).
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import contextlib, hashlib, os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fx_patch as FX, layout
from build_fx_patch import *                               # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.LIVE.bin"); change = LP.change
IDLE, GO_ON, NEXT, EFFECT, NOTHING, RESTORE, MARK7 = 0x9D039680, 0x9D03968C, 0x9D03821C, 0x9D074678, 0x9D044674, 0x9D06AD94, MP.KEEP + 2       # the place in the voice routine; what a turned knob does, by setting
PRESSED, SEND1 = (0x9D022B54, 0x9D0231D8, 0x9D023BB4, 0x9D023D58), 0x9D04F54C      # stock sends a new pressure to one voice: a0 = C000h | value, a1 = voice
PRESS = """
press:                             # the new value is already in the voice's record
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $a0, 0x20($sp)
    sw    $a1, 0x1c($sp)
    sw    $s0, 0x18($sp)
    sw    $s1, 0x14($sp)
    andi  $a1, $a1, 0xffff
    sll   $s1, $a1, 3
    subu  $s1, $s1, $a1
    sll   $s1, $s1, 4
    lui   $t1, MARKHI
    addiu $t1, $t1, MARKLO
    addu  $s1, $s1, $t1            # its byte 7
    ori   $s0, $zero, 0x5c
ppath:
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 5($s1)              # sound
    jal   GET
    move  $a2, $s0
    andi  $v0, $v0, 0xff
    addiu $v0, $v0, -12            # pad pressure?
    bnez  $v0, pnext
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 5($s1)
    jal   GET
    addiu $a2, $s0, 2
    andi  $v0, $v0, 0xff
    sltiu $v0, $v0, CRUSH
    bnez  $v0, pnext
    nop
    jal   DI
    nop
    lbu   $t1, 0($s1)
    ori   $t1, $t1, 0x80
    sb    $t1, 0($s1)
    jal   RESTORE
    move  $a0, $v0
    b     pout
    nop
pnext:
    addiu $s0, $s0, 3
    sltiu $t0, $s0, 0x74
    bnez  $t0, ppath
    nop
pout:
    lw    $ra, 0x24($sp)
    lw    $a0, 0x20($sp)
    lw    $a1, 0x1c($sp)
    lw    $s0, 0x18($sp)
    lw    $s1, 0x14($sp)
    j     SEND1
    addiu $sp, $sp, 0x28
"""
fx_source = FX.mod_source
def live_source():
    s = fx_source()
    for name, reg in (("one", "$s1"), ("every", "$s0")):
        s = change(s, "    j     DI\n    sb    %s, 0($t4)\n" % reg, "    addiu $t5, $t1, -0xbe\n    andi  $t5, $t5, 0xfd\n    beqz  $t5, %sn                 # BEh, low part of pitch bend, is not used; C0h, pressure of one voice, has its own way (press)\n    lbu   $t5, 0($t4)\n    andi  $t6, %s, 0xff\n    beq   $t5, $t6, %so            # nothing new\n    nop\n    j     marks\n    sb    %s, 0($t4)\n" % (name, reg, name, reg))
        s = change(s, "%so:\n    j     DI\n    nop\n" % name, "{0}o:\n    addiu $t2, $t1, -0x5c          # something of a modulation path?\n    sltiu $t3, $t2, 24\n    beqz  $t3, {0}n\n    nop\n    j     marks\n    nop\n{0}n:\n    j     DI\n    nop\n".format(name))
    # the copy of a sound: which word had an LFO, which one an envelope
    a = s.index("    andi  $a0, $a1, 0xfe\n"); b = s.index("    ori   $v1, $zero, 0x492 "); s = s[:a] + """    ori   $v1, $zero, 0x249        # words with a source in the low byte
    srlv  $v1, $v1, $v0
    andi  $v1, $v1, 1
    bnez  $v1, bsrc
    andi  $a0, $a1, 0xff
    srl   $a0, $a1, 8
bsrc:
    addiu $v1, $a0, -6
    sltiu $v1, $v1, 2              # LFO 1, LFO 2: bit 1
    sll   $v1, $v1, 1
    addiu $a0, $a0, -1
    sltiu $a0, $a0, 5              # an envelope: bit 2
    sll   $a0, $a0, 2
    or    $a0, $a0, $v1
    andi  $v1, $t9, 0x79
    or    $a0, $a0, $v1
    sb    $a0, 7($s2)
""" + s[b:]
    s = change(s, "    andi  $v1, $t9, 4\n    ori   $ra, $zero, 0x800\n", "    andi  $v1, $t9, 2\n    ori   $ra, $zero, 0x800\n")
    s = change(s, "    beqz  $v1, bout\n    andi  $v1, $t9, 1\n    beqz  $v1, bout\n    addiu $a0, $a0, -57\n", "    bnez  $v1, bmoves\n    sltiu $v1, $a0, %d\n    bnez  $v1, bout                # an envelope moves only Crush and Rate\n    andi  $v1, $t9, 4\n    beqz  $v1, bout\nbmoves:\n    andi  $v1, $t9, 1\n    beqz  $v1, bout\n    addiu $a0, $a0, -57\n" % (LAST - 1))
    # note start and later in two parts
    a = s.index("send3:\n"); b = s.index("mnext:\n"); s = s[:a] + """send3:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   SEND2
    nop
chance:
    mfc0  $t0, $9                  # clock counter: one random value for this note
    lui   $t1, 0x9e37
    ori   $t1, $t1, 0x79b1
    mul   $t0, $t0, $t1
    srl   $t0, $t0, 25
    sb    $t0, 7($s2)
    jal   core
    move  $t9, $zero
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
# s2 = voice, s4 = its number, t9 = 0: note start; 8: only Crush and Rate, always sent; 9: the same, if an LFO or envelope moves one of them
core:
    addiu $sp, $sp, -0x70
    sw    $ra, 0x60($sp)
    sw    $t9, 0x64($sp)
    sw    $a1, 0x5c($sp)
    sw    $a2, 0x58($sp)
    sw    $a3, 0x54($sp)
    sw    $s0, 0x50($sp)
    sw    $s1, 0x4c($sp)
    sw    $s3, 0x48($sp)
    sw    $s5, 0x44($sp)
    sw    $s6, 0x40($sp)
    sw    $zero, 0x3c($sp)         # destination + 1 that has the LFO or envelope
    lbu   $t0, 7($s2)
    andi  $t0, $t0, 0x7f
    sw    $t0, 0x38($sp)
    addiu $t0, $sp, 0x10           # ten sums
    addiu $t1, $sp, 0x38
mzero:
    sw    $zero, 0($t0)
    addiu $t0, $t0, 4
    bne   $t0, $t1, mzero
    nop
    move  $s0, $zero
""" + s[b:]
    s = change(s, "    addiu $t0, $s5, -6\n    sltiu $t0, $t0, 2\n    beqz  $t0, mnolfo\n    lw    $t1, 0x3c($sp)\n", """    addiu $t0, $s5, -6
    sltiu $t0, $t0, 2
    bnez  $t0, mlfo
    addiu $t0, $s5, -1
    sltiu $t0, $t0, 5
    beqz  $t0, mnolfo
    sltiu $t0, $s1, %d             # envelopes: Crush and Rate only
    bnez  $t0, mskip
mlfo:
    lw    $t1, 0x3c($sp)
""" % (LAST - 1 - FIRST))
    s = change(s, "    bnez  $t0, mnext\n    lw    $t0, 0x3c($sp)\n    beqz  $t0, mready\n", """    bnez  $t0, mnext
    lw    $t1, 0x64($sp)
    addiu $t1, $t1, -9
    bnez  $t1, mgo
    lw    $t0, 0x3c($sp)
    sltiu $t0, $t0, %d
    bnez  $t0, mexit
mgo:
    lw    $t0, 0x3c($sp)
    beqz  $t0, mready
""" % (LAST - FIRST))
    s = change(s, "    bnez  $v0, mready\n    ori   $a0, $zero, 0xed00 ", "    bnez  $v0, mfour\n    ori   $a0, $zero, 0xed00 ")
    s = change(s, "mready:\n    move  $s0, $zero               # slot\n", """    b     mready
    nop
mfour:                             # osc 4 is on
    lw    $t0, 0x64($sp)
    addiu $t0, $t0, -9
    beqz  $t0, mexit
    nop
mready:
    lw    $s0, 0x64($sp)
    andi  $s0, $s0, 8              # first slot
""")
    s = change(s, "    lw    $s6, 0x10($t0)\n    beqz  $s6, mdone\n", "    lw    $s6, 0x10($t0)\n    lw    $t1, 0x64($sp)\n    or    $t1, $t1, $s6\n    beqz  $t1, mdone\n")
    s = change(s, "    beq   $s1, $v0, mdone          # no change\n", "    lw    $t0, 0x64($sp)\n    bnez  $t0, malways\n    nop\n    beq   $s1, $v0, mdone          # no change\nmalways:\n")
    s = change(s, "    bnez  $t0, mout\n    lw    $ra, 0x60($sp)\n", "    bnez  $t0, mout\nmexit:\n    lw    $ra, 0x60($sp)\n"); s = change(s, "    addiu $sp, $sp, 0x68\n", "    addiu $sp, $sp, 0x70\n")
    return s + """
# in the place of "interrupts off" when a source or path has changed: mark all voices. v0 = the state before, as from there
marks:
    move  $t8, $ra
    jal   DI
    nop
    lui   $t1, MARKHI
    addiu $t1, $t1, MARKLO
    ori   $t2, $zero, 6
kmark:
    lbu   $t3, 0($t1)
    ori   $t3, $t3, 0x80
    sb    $t3, 0($t1)
    addiu $t2, $t2, -1
    bnez  $t2, kmark
    addiu $t1, $t1, 0x70
    jr    $t8
    nop
# Crush or Rate was turned and voice s2 plays this sound. In the frame of the stock routine
turn:
    jal   DI
    sll   $t0, $s2, 3
    subu  $t0, $t0, $s2
    sll   $t0, $t0, 4
    lui   $t1, MARKHI
    addiu $t1, $t1, MARKLO
    addu  $t0, $t0, $t1
    lbu   $t1, 0($t0)
    ori   $t1, $t1, 0x80
    sb    $t1, 0($t0)
    jal   RESTORE
    move  $a0, $v0
    j     NOTHING
    nop
# voice routine, voice s4 (record s2) has no start or stop in this run if t0 = 0
idle:
    beqz  $t0, ifree
    lbu   $t1, 0x23($s2)
    j     GOON
    nop
ifree:
    beqz  $t1, iout                # it is silent
    nop
clock:
    mfc0  $t3, $9
    lbu   $t1, 7($s2)
    andi  $t2, $t1, 0x80
    beqz  $t2, iauto
    srl   $t2, $t3, 14
    andi  $t2, $t2, 7
    bne   $t2, $s4, iout
    andi  $t1, $t1, 0x7f
    sb    $t1, 7($s2)
    b     igo
    ori   $t9, $zero, 8
iauto:
    srl   $t2, $t3, 12
    andi  $t2, $t2, 0x3f
    sll   $t3, $s4, 3
    bne   $t2, $t3, iout
    ori   $t9, $zero, 9
igo:
    jal   core
    nop
iout:
    j     NEXTVOICE
    lw    $s3, 0x14($sp)
""".replace("MARKHI", hex(MP.hi(MARK7))).replace("MARKLO", str(MP.lo(MARK7))).replace("RESTORE", hex(RESTORE)).replace("NOTHING", hex(NOTHING)).replace("GOON", hex(GO_ON)).replace("NEXTVOICE", hex(NEXT))
@contextlib.contextmanager
def instead():
    keep = FX.mod_source; FX.mod_source = live_source
    try: yield
    finally: FX.mod_source = keep
def build():
    with instead(): raw, lab, n = FX.build()
    img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put = lambda a, v: struct.pack_into("<I", img, at(a), v)
    assert zlib.crc32(img[at(IDLE):at(IDLE) + 12]) == 0x943E9A4E, "idle"; put(IDLE + 4, W(IDLE)); put(IDLE, 2 << 26 | lab["idle"] >> 2 & 0x3FFFFFF)       # the load moves into the delay slot
    base = lab["used"]["page"] + 15 & ~15; t = PRESS.replace("MARKHI", hex(MP.hi(MARK7))).replace("MARKLO", str(MP.lo(MARK7))).replace("CRUSH", str(LAST - 1))
    code, lab2 = D.assemble(t.splitlines(), base, dict(GET=TP.GET, DI=MP.DI, RESTORE=RESTORE, SEND1=SEND1)); assert base + len(code) <= P4.END and all(x == 0xFF for x in img[at(base):at(base) + len(code)]), "area not free"; img[at(base):at(base) + len(code)] = code
    for a in PRESSED: assert W(a) == P4.jal(SEND1), hex(a); put(a, P4.jal(lab2["press"]))
    lab = dict(lab, press=lab2["press"], used=dict(lab["used"], page=base + len(code)))
    assert layout.mark(img, *((at(EFFECT + 4 * i), 4) for i in NEWIDS)) == "0767f7213bd5f75d", "one of these knobs does something already"
    for i in NEWIDS: put(EFFECT + 4 * i, lab["turn"])
    return bytes(img), lab, n
def changed(): out = FX.changed(); out.update({IDLE: "idle", IDLE + 4: "idle"}); out.update({EFFECT + 4 * i: "knob" for i in NEWIDS}); out.update({a: "pressure" for a in PRESSED}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("ends: %s; sha256 %s" % (", ".join("%s %#x" % z for z in lab["used"].items()), hashlib.sha256(img).hexdigest()))

#!/usr/bin/env python3
"""Main OS MACRO = TARGETS (build_targets_patch.py) + macro pads. Flashes nothing.

Hold Mod Paths and press the Pads key: the macro pads are on, and the Pads key blinks. The same again: off, and its light is as the screen wants it.
While they are on, pads 12 to 16 play no sound. Pressing one moves a modulation source, by as much as it is pressed; letting go takes it back to 0:
  pad 12 Mod Wheel, 13 Breath, 14 Expression, 15 Pedal 1, 16 Pedal 2
Every voice whose sound has a path from that source follows, each with its own target and amount. Nothing new is saved.
  - The other pads, the sequencer, notes over MIDI and the pads' other functions are as before.
  - A macro pad that is held while the macro pads are switched off goes on until it is let go; a pad held while they are switched on goes on playing.
  - The real wheel, pedals and MIDI controllers send to the same sources: the last message counts.
  - After switching on the unit they are off.

Where: the panel's events end in three jumps of the dispatcher 9D044128: pad hit 9D0441FC, let go 9D044224, pressure 9D044238. Pads that MIDI
plays do not come through there. The sources are sent as stock's MIDI controllers do, one word to all voices (9D04F610): BDh wheel, C1h breath,
C4h expression, C2h and C3h pedals. The key: TOUCH's code for "any other key" (press and let go). The light: panel commands 12h (blink) and 30h
(stop, and as it was meant to be meanwhile), which the panel keeps apart from on and off.
RAM: 6 bytes at A001DB98h, behind FILTER's: +0 mark 4D50h, +2 on, +4 the macro pads that are held, one bit each.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_targets_patch
from build_targets_patch import *                          # the constants, for the tests
import build_targets_patch as TARGETS_, build_touch_patch as TOUCH_, build_filter_patch as FILT_
OUT = TARGETS_.OUT.replace("TARGETS.bin", "TARGETS.MACRO.bin")
MCELLS, MMAGIC, FIRSTPAD, PADSKEY, PADSLIGHT = 0xA001DB98, 0x4D50, 11, 28, 0x1C; CODES = (0xBD, 0xC1, 0xC4, 0xC2, 0xC3)
HIT, LETGO, PRESSED, TOPANEL, TOALL = 0x9D0441FC, 0x9D044224, 0x9D044238, 0x9D0440DC, 0x9D04F610; WORDS_ = (b"Macros Off".ljust(16, b"\0"), b"Macros On\0\0\0")
PADS_ = """
phit:                              # a0 pad 0-15, a1 velocity
    lui   $t8, CHI
    lhu   $t1, CLO($t8)
    ori   $t2, $zero, MMAGIC
    bne   $t1, $t2, hstock
    addiu $t3, $a0, -FIRSTPAD
    sltiu $t3, $t3, MACROS
    beqz  $t3, hstock
    lbu   $t1, CON($t8)
    beqz  $t1, hstock
    ori   $t1, $zero, 1
    sllv  $t1, $t1, $a0
    lhu   $t2, CHELD($t8)
    or    $t2, $t2, $t1
    jr    $ra
    sh    $t2, CHELD($t8)
hstock:
    j     HITPAD
    nop
ppress:                            # a0 pad, a1 pressure
    b     ptest
    move  $t9, $zero
prel:                              # a0 pad
    ori   $t9, $zero, 1
ptest:
    lui   $t8, CHI
    lhu   $t1, CLO($t8)
    ori   $t2, $zero, MMAGIC
    bne   $t1, $t2, pstock_
    lhu   $t2, CHELD($t8)
    srlv  $t3, $t2, $a0
    andi  $t3, $t3, 1
    beqz  $t3, pstock_
    nop
    beqz  $t9, psend
    ori   $t1, $zero, 1
    sllv  $t1, $t1, $a0
    subu  $t2, $t2, $t1            # its bit is set
    sh    $t2, CHELD($t8)
    move  $a1, $zero
psend:
    lui   $t3, CODEHI
    addu  $t3, $t3, $a0
    lbu   $t3, CODELO($t3)
    andi  $a1, $a1, 0xff
    sll   $t3, $t3, 8
    j     TOALL
    or    $a0, $t3, $a1
pstock_:
    bnez  $t9, prstock
    nop
    j     PRESSPAD
    nop
prstock:
    j     RELPAD
    nop
"""
KEYS_ = """
mkey:                              # another key than Mod Paths: a0 key, t1 = 4 * key and t3 for the stock routine
    lw    $t0, KEY($gp)
    sll   $t0, $t0, 1              # as before: the mark of Mod Paths goes
    srl   $t0, $t0, 1
    andi  $t2, $t0, 1
    beqz  $t2, mstock
    sw    $t0, KEY($gp)
    ori   $t2, $zero, PADSKEY
    bne   $a0, $t2, mstock
    lui   $t8, CHI
    ori   $t2, $zero, MMAGIC
    lhu   $t0, CLO($t8)
    beq   $t0, $t2, mknown
    lbu   $s0_, CON($t8)
    sh    $t2, CLO($t8)
    sh    $zero, CHELD($t8)
    move  $s0_, $zero
mknown:
    sltiu $s0_, $s0_, 1
    sb    $s0_, CON($t8)
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    ori   $a0, $zero, 0x30
    beqz  $s0_, mlight
    ori   $a1, $zero, PADSLIGHT
    ori   $a0, $zero, 0x12
mlight:
    jal   TOPANEL
    sw    $s0_, 0x10($sp)
    j     mtext
    lw    $s0_, 0x10($sp)
mstock:
    j     PRESS8
    nop
mrel:                              # a key let go: the Pads key that was ours was never pressed for the rest
    ori   $t2, $zero, PADSKEY
    bne   $a0, $t2, mrstock
    lw    $t0, PKEY($gp)
    andi  $t0, $t0, 1
    beqz  $t0, mback
    nop
mrstock:
    j     RELEASE8
    nop
mback:
    jr    $ra
    nop
""".replace("$s0_", "$t9")
TEXT_ = """
mtext:                             # on a page of a sound the third field at the bottom says it, until Mod Paths is let go
    lw    $t0, STFN($gp)
    lui   $t4, PAGEHI
    addiu $t4, $t4, PAGELO
    subu  $t2, $t0, $t4
    sltiu $t2, $t2, PAGELEN
    beqz  $t2, mend
    lw    $ra, 0x14($sp)
    jal   CLEARFIELD
    ori   $a0, $zero, 6
    lui   $a2, WORDHI
    addiu $a2, $a2, WORDLO
    lw    $t9, 0x10($sp)
    j     mtext2
    sll   $t9, $t9, 4
"""
TEXT2_ = """
mtext2:
    addu  $a2, $a2, $t9
    sw    $zero, COLOUR($gp)       # black on white
    sh    $zero, COLOUR2($gp)
    ori   $a0, $zero, 6
    jal   FIELDTEXT
    ori   $a1, $zero, 1
    lw    $ra, 0x14($sp)
mend:
    jr    $ra
    addiu $sp, $sp, 0x18
"""
def build():
    raw, lab, n = TARGETS_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}; j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF; hi = lambda a: a + 0x8000 >> 16; lo = lambda a: (a & 0xFFFF ^ 0x8000) - 0x8000
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    T = TOUCH_; assert MCELLS >= FILT_.FCELLS + 24 and MCELLS + 6 <= 0xA001DC00; a, size = lab["targets_places"]["data"]; d = a + size + 3 & ~3; a2, size2 = lab["targets_places"]["code"]
    ROOMS = dict(pads=(0x9D06E0B8, 232), keys=(d, a + size + lab["targets_room"][2] - d), text=(0x9D07A7C8, 56), text2=(a2 + size2, lab["targets_room"][0]), words=(0x9D07A754, 44)); assert all(x == 0xFF for a, r in ROOMS.values() for x in img[at(a):at(a) + r]), "a gap is not free"
    names = dict(HITPAD=0x9D0307A4, RELPAD=0x9D030718, PRESSPAD=0x9D030864, TOALL=TOALL, TOPANEL=TOPANEL, PRESS8=T.PRESS + 8, RELEASE8=T.RELEASE + 8, CLEARFIELD=T.CLEARFIELD, FIELDTEXT=T.FIELDTEXT); own = {}; places = {}
    table = ROOMS["pads"][0]; words = ROOMS["words"][0]
    def fix(t):
        for k, v in (("CHELD", lo(MCELLS + 4)), ("CHI", hex(hi(MCELLS))), ("CLO", lo(MCELLS)), ("CON", lo(MCELLS + 2)), ("MMAGIC", hex(MMAGIC)), ("FIRSTPAD", FIRSTPAD), ("MACROS", len(CODES)), ("CODEHI", hex(hi(table - FIRSTPAD))), ("CODELO", lo(table - FIRSTPAD)), ("PADSKEY", PADSKEY), ("PADSLIGHT", hex(PADSLIGHT)),
                     ("PKEY", T.KEY + 4 * (PADSKEY - T.MODKEY)), ("KEY(", "%d(" % T.KEY), ("STFN", T.STATE), ("PAGEHI", hex(hi(T.PAGES0))), ("PAGELO", lo(T.PAGES0)), ("PAGELEN", T.PAGES1 - T.PAGES0), ("WORDHI", hex(hi(words))), ("WORDLO", lo(words)), ("COLOUR2", T.COLOUR2), ("COLOUR", T.COLOUR)): t = t.replace(k, str(v))
        return t.splitlines()
    def put_in(name, blob, skip=0): a, room = ROOMS[name]; assert skip + len(blob) <= room, (name, skip + len(blob), room); img[at(a) + skip:at(a) + skip + len(blob)] = blob; places[name] = (a, skip + len(blob))
    put_in("words", b"".join(WORDS_)); put_in("pads", bytes(CODES).ljust(8, b"\xFF")); known = dict(names)
    for name, src, skip in (("text2", TEXT2_, 0), ("text", TEXT_, 0), ("keys", KEYS_, 0), ("pads", PADS_, 8)):       # each knows the labels of those before it
        code, z = D.assemble(fix(src), ROOMS[name][0] + skip, dict(known)); put_in(name, code, skip); own.update({k: v for k, v in z.items() if k not in names}); known.update(own)
    t = lab["touch"]; get = lambda to: j(to)
    put_(HIT, j(0x9D0307A4), j(own["phit"])); put_(LETGO, j(0x9D030718), j(own["prel"])); put_(PRESSED, j(0x9D030864), j(own["ppress"])); assert all(W(a + 4) == 0x27BD0020 for a in (HIT, LETGO, PRESSED))
    put_(t["pother"], 0x00084040, j(own["mkey"])); put_(t["pother"] + 4, 0x00084042, 0); put_(t["rstock"], j(T.RELEASE + 8), j(own["mrel"])); assert W(t["rstock"] + 4) == 0
    return bytes(img), dict(lab, macro=own, macro_sites=sites, macro_places=places, macro_room={k: r - places[k][1] for k, (_, r) in ROOMS.items()}), n
def changed(): out = TARGETS_.changed(); out.update({a: "macro" for a in build()[1]["macro_sites"]}); return out
if __name__ == "__main__":
    assert not {"POSPLAIN", "SWINGOFF", "PAGEOFF"} & set(os.environ); img, lab, n = build(); open(OUT, "wb").write(img)
    print("; ".join("%s: %d bytes at %X" % (k, s, a) for k, (a, s) in lab["macro_places"].items()), "; left:", lab["macro_room"], "; words changed in place:", " ".join("%X" % s for s in lab["macro_sites"]), "; sha256", hashlib.sha256(img).hexdigest())

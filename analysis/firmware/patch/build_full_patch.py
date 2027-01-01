#!/usr/bin/env python3
"""Main OS FULL = RING (build_ring_patch.py) + the Length knob starts at the top. Flashes nothing.

Why: Length was "Off" for the whole sound and that Off stood below 1, so the first step of the knob cut a sound to 3 ms.
Samplers in general start with the whole sound and count down from there.

Now "Full" stands where the hand expects it, at the top: from there the first step down lands just below what is left of the sound, then shorter to 3 ms.
Turned up again, Length becomes Full as soon as it no longer cuts anything. **What is stored stays what it was** (0 = the whole sound, 1-127 = 3 ms to
10 s), so saved sounds, the messages to the sample chip and modulation are untouched. Pieces:
  lstep  a turn of the knob, in front of STEADY's `tlimit` (9D0459C8)      lval  the value for the knob's picture and the line under it (9D00C920): Full = 127
  ltext  the value text of 98h and 99h: "Full" instead of "Off"            ldot  the moving block: a 0 as sent = the longest, at the right end, not at the left
  ltop   where Full stands: one above the longest Length that is heard. The length of the sound comes from its picture (LENLINE's hidden number), shortened by
         Trim Start and Trim End, by the same rule that draws the line of Length: the first step down always shows a line.
         With Loop Start on, or without a picture, it stands above 127 (10 s): a loop goes on for longer than the sound.
Not for a drum engine: there the knob is one of the engine's own and its 0 is the lowest value, "Off", as before.
Room: two routines of DSI's that nothing leads into any more: 404 bytes at 9D004E40h (value texts of settings that LABEL writes itself) and 576 at
9D049D54h (a message to the voices whose caller TARGETS replaced). The build refuses if it finds a way into one of them. No RAM.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_ring_patch as RG, study_unused
from build_ring_patch import *                             # the constants, for the tests
from build_wave_patch import CACHE, MAGIC, STOCK, fix, hi, lo
import build_lenline_patch as LL, build_pos_patch as PS, build_trim_patch as TR
OUT = RG.OUT.replace("RING.bin", "RING.FULL.bin"); ROOMS_ = ((0x9D004E40, 404), (0x9D049D54, 576)); STEPSITE, VALSITE = 0x9D0459C8, 0x9D00C920; TEXTOUT = 0x9D004B20      # there: a1 = a text, it goes to the value's buffer
TOP_ = """
# where Full stands: a0 beat, a1 sound, a2 setting (98h osc 3, 99h osc 4) -> v0: 1-128
ltop:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s0, 0x20($sp)
    sw    $s1, 0x1c($sp)
    sw    $s2, 0x18($sp)
    sw    $s3, 0x14($sp)
    sw    $s5, 0x10($sp)
    move  $s0, $a0
    move  $s1, $a1
    andi  $s2, $a2, 1
    sll   $t0, $s2, 3
    ori   $a2, $zero, 0x9b
    jal   GET                      # Loop Start: 9Bh, 93h
    subu  $a2, $a2, $t0
    andi  $v0, $v0, 0xff
    bnez  $v0, lfar
    sll   $s2, $s2, 1
    sll   $t0, $s2, 1
    addu  $s5, $s2, $t0            # the sound number of osc 3 is at 0Eh/0Fh, that of osc 4 six further
    move  $a0, $s0
    move  $a1, $s1
    jal   GET
    addiu $a2, $s5, 0x0f
    sll   $s3, $v0, 7
    move  $a0, $s0
    move  $a1, $s1
    jal   GET
    addiu $a2, $s5, 0x0e
    addu  $s3, $s3, $v0
    lui   $t9, CHI                 # is the picture in the cells this sound's?
    lhu   $t0, CLO($t9)
    ori   $t1, $zero, MAGIC
    bne   $t0, $t1, lfar
    lhu   $t0, CKEY($t9)
    bne   $t0, $s3, lfar
    lbu   $t0, CHAVE($t9)
    beqz  $t0, lfar
    move  $a0, $s0
    move  $a1, $s1
    jal   GET
    addiu $a2, $s2, 0x94           # Trim Start
    andi  $s3, $v0, 0xff
    move  $a0, $s0
    move  $a1, $s1
    jal   GET
    addiu $a2, $s2, 0x95           # Trim End, as stored: cut off the end
    andi  $v0, $v0, 0xff
    ori   $t3, $zero, 255
    subu  $t3, $t3, $s3
    subu  $t3, $t3, $v0
    slt   $t0, $zero, $t3
    beqz  $t0, lfar
    sll   $t3, $t3, 12             # what the last column of a Length must stay below, twelve bits behind the point
    lui   $t8, CHI                 # the hidden number, read as LENLINE does
    addiu $t8, $t8, CPIC
    lui   $t6, 0x1111
    ori   $t6, $t6, 0x1111
    move  $t4, $zero
    ori   $t5, $zero, 32
lbits:
    lw    $t0, 0($t8)
    and   $t0, $t0, $t6
    srl   $t1, $t4, 31
    sll   $t4, $t4, 1
    or    $t4, $t4, $t1
    xor   $t4, $t4, $t0
    addiu $t5, $t5, -1
    bnez  $t5, lbits
    addiu $t8, $t8, 4
    srl   $t0, $t4, 16
    andi  $t1, $t4, 0xffff
    xor   $t1, $t1, $t0
    ori   $t2, $zero, CHECK
    bne   $t1, $t2, lfar           # a picture without it
    srl   $v0, $t0, 8              # this Length reaches the end of the sound
    andi  $t0, $t0, 0xff
    sll   $t0, $t0, 9
    lui   $t2, 0x10
    addu  $t0, $t0, $t2            # its columns
lshort:
    sltu  $t1, $t3, $t0
    beqz  $t1, lgot                # this one is heard
    srl   $t1, $t0, 4
    subu  $t0, $t0, $t1
    bnez  $v0, lshort
    addiu $v0, $v0, -1
    move  $v0, $zero
lgot:
    addiu $v0, $v0, 1
    sltiu $t0, $v0, 128
    bnez  $t0, lout
    nop
lfar:
    ori   $v0, $zero, 128
lout:
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    lw    $s1, 0x1c($sp)
    lw    $s2, 0x18($sp)
    lw    $s3, 0x14($sp)
    lw    $s5, 0x10($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
"""
FULL_ = """
# a turn: a0 value, a1 step, a2 highest value; s2 setting, s4 beat, s3 sound -> v0 the new value
lstep:
    addiu $t0, $s2, -0x98
    sltiu $t0, $t0, 2
    beqz  $t0, lnot
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a0, 0x18($sp)
    sw    $a1, 0x14($sp)
    move  $a0, $s4
    move  $a1, $s3
    jal   ENAME                    # an engine's name for this knob, or 0
    move  $a2, $s2
    bnez  $v0, leng
    move  $a0, $s4
    move  $a1, $s3
    jal   ltop
    move  $a2, $s2
    lw    $t0, 0x18($sp)
    addiu $t1, $t0, -1             # 0, Full, is above all
    sltu  $t1, $t1, $v0
    bnez  $t1, lfrom
    lw    $a1, 0x14($sp)
    move  $t0, $v0
lfrom:
    addu  $t0, $t0, $a1
    slt   $t2, $zero, $t0
    bnez  $t2, lpos
    slt   $t1, $t0, $v0
    ori   $t0, $zero, 1
    slt   $t1, $t0, $v0
lpos:
    bnez  $t1, lset
    move  $v0, $t0
    move  $v0, $zero
lset:
    lw    $ra, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
leng:
    lw    $ra, 0x1c($sp)
    lw    $a0, 0x18($sp)
    lw    $a1, 0x14($sp)
    ori   $a2, $zero, 127
lnot:
    j     TLIMIT
    addiu $sp, $sp, 0x20
# a value as shown or as sent, where 0 can mean the longest: a0 beat, a1 sound, a2 setting, a3 value -> v0
lmax:
    addiu $t0, $a2, -0x98
    sltiu $t0, $t0, 2
    beqz  $t0, lsame
    nop
    bnez  $a3, lsame
    nop
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   ENAME
    nop
    lw    $ra, 0x14($sp)
    bnez  $v0, lzero
    move  $v0, $zero
    ori   $v0, $zero, 127
lzero:
    jr    $ra
    addiu $sp, $sp, 0x18
lsame:
    jr    $ra
    move  $v0, $a3
# in the place of POS's `tval` in the knob's picture: s1 setting, s2 beat, s3 sound
lval:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   TVAL
    nop
    move  $a3, $v0
    move  $a0, $s2
    move  $a1, $s3
    lw    $ra, 0x14($sp)
    move  $a2, $s1
    j     lmax
    addiu $sp, $sp, 0x18
# in front of POS's `dval`: t4 = the value as sent, s0 setting
ldot:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    lw    $a0, STBEAT($gp)
    lbu   $a1, STSOUND($gp)
    move  $a2, $s0
    jal   lmax
    move  $a3, $t4
    lw    $ra, 0x14($sp)
    move  $t4, $v0
    j     DVAL
    addiu $sp, $sp, 0x18
# value text of Length: s1 setting, s2 beat, s3 sound
ltext:
    move  $a0, $s2
    move  $a1, $s3
    jal   GET
    move  $a2, $s1
    andi  $v0, $v0, 0xff
    bnez  $v0, lplain
    move  $a0, $s2
    move  $a1, $s3
    jal   ENAME
    move  $a2, $s1
    bnez  $v0, loff
    lui   $a1, WORDHI
    j     TEXTOUT
    addiu $a1, $a1, WORDLO
loff:
    j     ONOFF
    nop
lplain:
    j     PLAIN
    nop
"""
def build():
    raw, lab, n = RG.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; jump = lambda op, to: op << 26 | to >> 2 & 0x3FFFFFF
    stock = open(STOCK, "rb").read(); dead = dict(study_unused.scan(raw)[0]); pos = lab["pos"]; (ta, tsize), (a, size) = ROOMS_; word = a + size - 8; places = {}; z = {}; sites = {}
    sym = dict(CHI=hi(CACHE), CLO=lo(CACHE), CKEY=lo(CACHE + 2), CHAVE=lo(CACHE + 4), CPIC=lo(CACHE + 0x20), MAGIC="%#x" % MAGIC, CHECK="%#x" % LL.CHECK, WORDHI=hi(word), WORDLO=lo(word), STBEAT=str(PS.STATE_ + 0x13C), STSOUND=str(PS.STATE_ + 0x52))
    for nm, src, p, room in (("top", TOP_, ta, tsize), ("code", FULL_, a, size - 8)):
        full = dict(ROOMS_)[p]; assert dead.get(p) == full and img[at(p):at(p) + full] == stock[at(p):at(p) + full], "%X is in use, or not as read" % p
        calls = dict(z, GET=lab["touch"]["GET"], ENAME=lab["label_"]["ename"], TLIMIT=lab["steady"]["tlimit"], TVAL=pos["tval"], DVAL=pos["dval"], TEXTOUT=TEXTOUT, ONOFF=LP.ONOFF, PLAIN=TR.PLAIN)
        code, labels = D.assemble(fix(src, sym).splitlines(), p, calls); assert len(code) <= room, "%s: %d bytes, %d there" % (nm, len(code), room)
        img[at(p):at(p) + full] = code + b"\xFF" * (full - len(code)); z.update(labels); places[nm] = (p, len(code), room - len(code))
    img[at(word):at(word) + 8] = b"Full\0\0\0\0"
    off = os.environ.get("FULLOFF") == "1"                              # FULLOFF=1: the new code is there, but nothing leads to it, for the tests of the builds before
    def put_(p, old, new):
        assert W(p) == old, ("not as read", hex(p), hex(W(p)), hex(old)); sites[p] = new
        if not off: struct.pack_into("<I", img, at(p), new)
    if not os.environ.get("TRIMFREE"): put_(STEPSITE, jump(3, lab["steady"]["tlimit"]), jump(3, z["lstep"]))
    put_(VALSITE, jump(3, pos["tval"]), jump(3, z["lval"])); d = [p for p, v in lab["pos_sites"].items() if v == jump(3, pos["dval"])]; assert len(d) == 1; put_(d[0], jump(3, pos["dval"]), jump(3, z["ldot"]))
    for i in (0x98, 0x99): put_(TR.TEXTS + 4 * i, lab["offtext"], z["ltext"])
    assert W(TEXTOUT) >> 16 == 0x3C04 and W(TEXTOUT + 12) >> 26 == 3                # lui $a0; ...; jal: copies the text at a1
    own = ("ltop", "lstep", "lmax", "lval", "ldot", "ltext")
    return bytes(img), dict(lab, full={k: z[k] for k in own}, full_sites=sites, full_places=places), n
def changed(): out = RG.changed(); L = build()[1]; out.update({a: "full" for a in L["full_sites"]}); return out
if __name__ == "__main__":
    assert not {"POSPLAIN", "TRIMFREE", "FULLOFF"} & set(os.environ); img, lab, n = build(); open(OUT, "wb").write(img)
    print("%s; words changed in place: %s; sha256 %s" % (", ".join("%s %d bytes at %X, %d left" % (k, b, a, r) for k, (a, b, r) in lab["full_places"].items()), " ".join("%X" % s for s in sorted(lab["full_sites"])), hashlib.sha256(img).hexdigest()))

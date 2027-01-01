#!/usr/bin/env python3
"""Main OS POS = FIT (build_fit_patch.py) + Trim End as a place in the sound: clockwise = later. Flashes nothing.

Why: the setting counts what is cut off the end, so turning its knob clockwise moved the line on the waveform to the left.
Now 255 = the whole sound, and value, knob, line and moving block go the way of the hand.

What changes is only the way to the setting. **The stored value stays what it was** (cut from the end, 0 = nothing), so saved sounds, the
messages to the sample chip and everything that copies, swaps or saves settings are untouched. Mirrored (255 - value) are:
  tstep   a turn of the knob: the step counts the other way (the call of the stock routine value + step, 9D0459C8)
  tval    the value as text (9D004B0C) and for the knob's picture and the line under it (9D00C920)
  dval    the moving block of DOT: the value as sent
  msum    modulation: the sum for Trim End counts the other way, so a positive amount moves the end later. **A saved sound that
          modulates Trim End sounds different with this build:** the same amount moves the end the other way.
Not mirrored: an oscillator that plays a drum engine (633-637). There the knob is one of the engine's own (Time, Ratio, ...).
Room: AHEAD's quick answer to the old read command (`reply2`, `emit`, 380 bytes at 9D056530) goes; the old command answers with DSI's own
sender again (35 KB/s). The tools use FETCH's command 5Dh.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fit_patch as FT
from build_fit_patch import *                              # the constants, for the tests
WP = FT.WP; OUT = FT.OUT.replace("FIT.bin", "FIT.POS.bin"); ZONE = (0x9D056530, 380); STEPPED = 0x9D0449A0; OLDHDR = 0x9D060678; PEEK_ = 0x9D04458C
STATE_ = -0x7B68
SRC = """
# a0 beat, a1 sound, a2 setting, a3 value -> v0: 255 - value for Trim End of an oscillator that plays a sample, else the value
mirror:
    andi  $t0, $a2, 0xfd           # 95h, 97h
    ori   $t1, $zero, 0x95
    beq   $t0, $t1, mend1
    addiu $sp, $sp, -0x20
    addiu $sp, $sp, 0x20
    jr    $ra
    move  $v0, $a3
mend1:
    sw    $ra, 0x1c($sp)
    jal   ENAME                    # an engine's name for this knob, or 0
    sw    $a3, 0x18($sp)
    lw    $a3, 0x18($sp)
    lw    $ra, 0x1c($sp)
    bnez  $v0, msame
    addiu $sp, $sp, 0x20
    ori   $v0, $zero, 255
    andi  $a3, $a3, 0xff
    jr    $ra
    subu  $v0, $v0, $a3
msame:
    jr    $ra
    move  $v0, $a3
# in the place of GET where a value is shown: s1 setting, s2 beat, s3 sound (and a0-a2 the same)
tval:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   GET
    nop
    move  $a3, $v0
    move  $a0, $s2
    move  $a1, $s3
    lw    $ra, 0x14($sp)
    move  $a2, $s1
    j     mirror
    addiu $sp, $sp, 0x18
# in the place of value + step: a0 value, a1 step, a2 highest; s2 setting, s4 beat, s3 sound
tstep:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $a0, 0x20($sp)
    sw    $a1, 0x1c($sp)
    sw    $a2, 0x18($sp)
    move  $a0, $s4
    move  $a1, $s3
    move  $a2, $s2
    jal   mirror                   # 0 becomes 255: mirrored
    move  $a3, $zero
    lw    $a1, 0x1c($sp)
    beqz  $v0, tsame
    lw    $a0, 0x20($sp)
    subu  $a1, $zero, $a1
tsame:
    lw    $a2, 0x18($sp)
    lw    $ra, 0x24($sp)
    j     STEPPED
    addiu $sp, $sp, 0x28
# DOT has the value as sent in t4, s0 = the setting, s3 = its highest value: leaves value * 32 / highest in LO
dval:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    lw    $a0, STBEAT($gp)
    lbu   $a1, STSOUND($gp)
    move  $a2, $s0
    jal   mirror
    move  $a3, $t4
    sll   $t4, $v0, 5
    div   $zero, $t4, $s3
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
# LIVE takes the sum of the modulations for slot s0: t0 + 10h -> s6; voice s2. Slots 2 and 3 are Trim End of osc 3 and osc 4
msum:
    addiu $t2, $s0, -2
    sltiu $t2, $t2, 2
    beqz  $t2, mplain
    lw    $s6, 0x10($t0)
    beqz  $s6, mplain
    andi  $t2, $s0, 1
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    sll   $t3, $t2, 1              # the sound number of osc 3 is at 0Eh/0Fh, that of osc 4 six further
    sll   $t2, $t2, 2
    addu  $t2, $t2, $t3
    sw    $t2, 0x10($sp)
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    addiu $a2, $t2, 0x0f           # high part
    andi  $v0, $v0, 0xff
    addiu $v0, $v0, -4
    bnez  $v0, mflip
    lw    $t2, 0x10($sp)
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    addiu $a2, $t2, 0x0e           # low part, 0-127; 120 and more: an engine
    andi  $v0, $v0, 0xff
    sltiu $v0, $v0, 120
    beqz  $v0, mback
    nop
mflip:
    subu  $s6, $zero, $s6
mback:
    lw    $ra, 0x14($sp)
    addiu $sp, $sp, 0x18
mplain:
    jr    $ra
    lw    $t1, 0x64($sp)
"""
def build():
    raw, lab, n = FT.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF; j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF
    get, ename = lab["touch"]["GET"], lab["label_"]["ename"]; sites = {}
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    a, size = ZONE; stock = open(WP.STOCK, "rb").read(); assert lab["ahead"]["reply2"] == a and lab["ahead"]["emit"] < a + 344
    refs = [x for x in range(BASE, BASE + 0x7E180, 4) if not a <= x < a + size and W(x) >> 26 in (2, 3) and a <= (BASE & 0xF0000000 | (W(x) & 0x3FFFFFF) << 2) < a + size]
    assert len(refs) == 1 and W(refs[0]) == j(a) and W(refs[0] + 4) == 0x24050055, "something else uses the old read answer: %s" % [hex(x) for x in refs]
    put_(refs[0], j(a), jal(OLDHDR))                        # as before AHEAD: the header, then DSI's loop, still in its place
    sym = dict(GET=get, ENAME=ename, PEEK=PEEK_, STEPPED=STEPPED); text = SRC.replace("STBEAT", str(STATE_ + 0x13C)).replace("STSOUND", str(STATE_ + 0x52))
    code, z = D.assemble(text.splitlines(), a, sym); assert len(code) <= size, "%d bytes, %d there" % (len(code), size); img[at(a):at(a) + size] = code + stock[at(a) + len(code):at(a) + size]
    put_(0x9D0459C8, jal(STEPPED), jal(z["tstep"])); put_(0x9D004B0C, jal(get), jal(z["tval"])); put_(0x9D00C920, jal(get), jal(z["tval"]))
    d = lab["dot"]["wours"] + 0x20; assert W(d - 4) == 0x918C0030 and W(d + 4) >> 16 == 0x0193 and W(d + 8) == 0x00004012; put_(d, 0x000C6140, jal(z["dval"]))       # lbu $t4, 0x30($t4); sll $t4, $t4, 5; div; mflo $t0
    m = lab["mready"] + 0x10; assert W(m + 4) == 0x8FA90064 and W(m - 4) == 0x011D4021; put_(m, 0x8D160010, jal(z["msum"]))          # lw $s6, 0x10($t0); lw $t1, 0x64($sp)
    own = ("mirror", "tval", "tstep", "dval", "msum")
    if os.environ.get("POSPLAIN"):                          # for the tests of the builds before, which know Trim End as a cut: the same image with the mirroring off, two words. Never packed
        m1, m2 = z["mirror"] + 8, z["msum"] + 8; assert W(m1) >> 16 == 0x1109 and W(m2) >> 16 == 0x1140, (hex(W(m1)), hex(W(m2))); struct.pack_into("<I", img, at(m1), 0); struct.pack_into("<I", img, at(m2), 0x10000000 | W(m2) & 0xFFFF)
    return bytes(img), dict(lab, pos={k: z[k] for k in own}, pos_sites=sites, pos_places={"pos": (a, len(code))}, pos_room=size - len(code)), n
def changed(): out = FT.changed(); out.update({a: "pos" for a in build()[1]["pos_sites"]}); return out
if __name__ == "__main__":
    assert not os.environ.get("POSPLAIN"); img, lab, n = build(); open(OUT, "wb").write(img)
    print("%d bytes at %X, %d left there; words changed in place: %s; sha256 %s" % (lab["pos_places"]["pos"][1], ZONE[0], lab["pos_room"], " ".join("%X" % a for a in sorted(lab["pos_sites"])), hashlib.sha256(img).hexdigest()))

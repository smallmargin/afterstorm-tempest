#!/usr/bin/env python3
"""Main OS 1.5.0.2 "ENDS" = SWEEP (build_sweep_patch.py) + Trim End and Length reach the SAM while a note sounds. Flashes nothing.

With SAM firmware FLASH13 (build_sam_live_patch.py) the note then ends at the new place. With FLASH12 the values count from the next note,
as before, so this build does not need FLASH13.
LIVE works a marked voice out again when the voice routine has nothing else to do, and sends Crush and Rate. Here such a pass also sends
End point (Bn 68h/69h) and Length (Bn 6Ch) of both oscillators: slots 2 to 5, then 8 and 9. Loop (slots 6, 7) is not sent during a note:
the SAM goes by it at a note start, and a Loop that arrives in between would make it leave the sounding note alone.
What marks a voice:
  - the knobs Trim End and Length of osc 3 and 4 (settings 95h, 97h, 98h, 99h) now do, as Crush and Rate did;
  - sliders and their pressure, pedals, pitch bend, mod wheel, breath, expression, and a turned modulation path: as in LIVE;
  - pad pressure, if a path of the sound leads from it to End, Length, Crush or Rate (LIVE: Crush or Rate; a path to Loop marks too, and sends nothing new).
Not changed: a pass that an LFO or envelope asks for (about 100 a second) sends Crush and Rate only, so LFOs and envelopes move End and
Length at the start of a note, as before. Start points are not sent during a note. Every note start sends what SWEEP sends.
Length 0 (off): at a note start nothing is sent for it unless modulation pulls it down from the highest value. During a note a 0 is sent
in that case, because the SAM may hold a shorter length from a moment before; the value kept for the display is left as it was.
Five instructions changed, 72 bytes of code added, four entries of the table "what a turned knob does".
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sweep_patch as SW, layout
from build_sweep_patch import *                            # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.ENDS.bin"); KNOBS4 = (0x95, 0x97, 0x98, 0x99); MARKED, POLL, MASK, PRESSFROM = 2, 9, 10, FIRST + 3      # mode of a marked pass (LIVE: 8), of an LFO pass; mode & MASK = the first slot; pad pressure marks from Osc 3 End on
ROOM = (SW.ROOM[0][0] + 116, SW.ROOM[0][1])               # behind SWEEP's first piece
ADDED = """
# setting 0 where 0 means the highest value (Length), t3 = the highest, s6 = the sum, t4 already loaded as at mlimit
lenoff:
    lw    $t0, 0x64($sp)
    beqz  $t0, MLIMIT              # a note start: as before
    move  $v0, $t3
    addu  $s1, $v0, $s6
    slt   $t0, $s1, $v0
    bnez  $t0, MLIMIT              # pulled down: a length
    nop
    j     MALWAYS                  # no length: 0, past the place that keeps the value for the display
    move  $s1, $zero
# the next slot. During a note 6 and 7 (Loop) are left out: the SAM goes by them at the next note start, which sends them again
nexts:
    lw    $t1, 0x64($sp)
    addiu $s0, $s0, 1
    addiu $t0, $s0, -6
    sltiu $t0, $t0, 1
    sltu  $t1, $zero, $t1
    and   $t0, $t0, $t1
    sll   $t0, $t0, 1
    j     MDONE4
    addu  $s0, $s0, $t0
"""
def build():
    raw, lab, n = SW.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    def one(lo, hi, word): k = [a for a in range(lo, hi, 4) if W(a) == word]; assert len(k) == 1, (hex(lo), hex(word), k); return k[0]
    put_(one(lab["clock"], lab["igo"], 0x34190008), 0x34190008, 0x34190000 | MARKED)             # ori $t9, $zero, 8: the mode of a marked pass
    assert W(lab["iauto"] + 16) == 0x34190000 | POLL and W(lab["mready"]) == 0x8FB00064
    put_(lab["mready"] + 4, 0x32100008, 0x32100000 | MASK)                                   # andi $s0, $s0, 8: first slot = 2 for a marked pass, 8 for an LFO pass, 0 at a note start
    put_(one(lab["press"], lab["press"] + 0x100, 0x2C420000 | LAST - 1), 0x2C420000 | LAST - 1, 0x2C420000 | PRESSFROM)      # sltiu $v0, $v0, Crush: from Osc 3 End on
    room = ROOM
    if layout.BASEOS:                                       # the first run of blank words that fits, as SWEEP looks for its own
        k = 0x79648; room = None
        while k < 0x7F000 and not room:
            e = k
            while e < 0x7F000 and layout.free(e, img): e += 4
            if e - k >= 4 * 18: room = (BASE + k, BASE + e)
            k = e + 4
        assert room, "no room"
    lo, hi = room; code, z = D.assemble(ADDED.splitlines(), lo, dict(MALWAYS=lab["malways"], MLIMIT=lab["mlimit"], MDONE4=lab["mdone"] + 4)); assert lo + len(code) <= hi, "%d bytes, room for %d" % (len(code), hi - lo)
    assert all(x == 0xFF for x in img[at(lo):at(lo) + len(code)]), "not free"; img[at(lo):at(lo) + len(code)] = code
    a = lab["mlimit"] - 4; assert W(a - 4) == 0 and W(a - 8) >> 16 == 0x1580, "the branch before"       # bnez $t4, mdone; nop; move $v0, $t3 -> the jump takes the place of the move, mlimit's first load is its delay slot
    assert W(lab["mlimit"]) == 0x92AC0004, hex(W(lab["mlimit"])); put_(a, 0x01601021, 2 << 26 | z["lenoff"] >> 2 & 0x3FFFFFF)
    assert W(lab["mdone"] - 4) >> 26 == 0x2B and W(lab["mdone"] + 4) == 0x2E08000A, "the end of the loop"; put_(lab["mdone"], 0x26100001, 2 << 26 | z["nexts"] >> 2 & 0x3FFFFFF)      # addiu $s0, $s0, 1 -> the jump; the compare after it is its delay slot and is done again
    assert layout.mark(img, *((at(LV.EFFECT + 4 * i), 4) for i in KNOBS4)) == "86ad642d4fb45298", "one of these knobs does something already"
    for i in KNOBS4: struct.pack_into("<I", img, at(LV.EFFECT + 4 * i), lab["turn"]); sites[LV.EFFECT + 4 * i] = lab["turn"]
    return bytes(img), dict(lab, ends=z, ends_sites=sites, ends_place=(lo, len(code))), n
def changed(): out = SW.changed(); out.update({a: "ends" for a in build()[1]["ends_sites"]}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("%d bytes at %#x, %d words changed; sha256 %s" % (lab["ends_place"][1], lab["ends_place"][0], len(lab["ends_sites"]), hashlib.sha256(img).hexdigest()))

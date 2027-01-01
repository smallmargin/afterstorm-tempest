#!/usr/bin/env python3
"""Main OS 1.5.0.2 "SHARE" = ENDS (build_ends_patch.py) + one LFO or envelope for several of our destinations. Flashes nothing.

Before: per sound one of the new destinations (58-71) follows an LFO or envelope, the one of the first path that has such a source. With
osc 4 off, the copy of the sound in the voice processor has "Osc 4 Level" in that path, and the Main OS asks for the level sum
(= amount * LFO). Further paths with an LFO or envelope and another new destination did nothing.
Now: the further paths with the SAME source follow too. Their value is the level sum * their amount / the first path's amount, worked
out in the Main OS. So "LFO 1 -> Crush" and "LFO 1 -> Rate" both move, each with its own amount and direction.
  - A path to the same destination as the first one is in the sum already (the copy of the sound gives it Osc 4 Level as well). With the
    same source its amount goes into the divisor; with another LFO or envelope the sum is a mix, and nothing is derived from it (as before).
  - An envelope moves Crush and Rate only, as before. An LFO reaches the other destinations once per note, as before.
  - The first path must have an amount; with 0 the voice processor answers 0 and there is nothing to derive from.
  - Still one source per sound: a path with another LFO or envelope and another destination does nothing. Osc 4 must be off, as before.
The LFO pass of a sounding voice (every 6.6 ms) now also runs when only a further path leads to Crush or Rate.
A sound without such a further path costs nothing more than before (flag 2000h). Three hooks in LIVE's routine `core`, four pieces of code in free room (on the Tempester base none is longer than the 120 free bytes
behind an interrupt vector); frame words 0x68 (source, flags, divisor) and 0x6C (the sum).
Same saved format, same SAM firmware.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_ends_patch as EN, layout
from build_ends_patch import *                             # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.SHARE.bin"); LIVEDEST = LAST - 1 - FIRST      # index of Crush; Rate is the next one
ROOMS = dict(first=0x9D07C288, poll=0x9D07A730, share=0x9D07CF04)       # blank runs of ENDS on DSI's base: 120, 80 and 272 bytes; the fourth piece follows the third
SENTINEL = 0x9D07CF00                                      # stays blank: the tests use it as the return address of every call (in emulation)
FOLLOWED, MIXED, MOVES = 0x2000, 0x4000, 0x8000
FIRSTPATH = """
# a path with an LFO or envelope and one of our destinations: s5 = source, s6 = amount, s1 = destination (0-13), t1 = the word at 0x3c
first:
    bnez  $t1, later
    sltiu $t2, $s1, LIVEDEST       # 1 = worked out once per note
    addiu $t1, $s1, 1
    sw    $t1, 0x3c($sp)           # destination + 1 that has the LFO or envelope
    sll   $t0, $s6, 16
    b     moves
    or    $t0, $t0, $s5            # its amount and source
later:
    lw    $t0, 0x68($sp)
    andi  $t3, $t0, 0xff
    addiu $t1, $t1, -1
    bne   $t1, $s1, other
    nop
    bne   $t3, $s5, mixed          # the same destination: the voice processor adds it to the sum
    sll   $t3, $s6, 16
    b     keep
    addu  $t0, $t0, $t3            # same source: the divisor grows
mixed:
    b     keep
    ori   $t0, $t0, MIXED          # two sources in one sum: nothing can be derived from it
other:
    bne   $t3, $s5, out            # another source: nothing, as before
    nop
    ori   $t0, $t0, FOLLOWED       # a further path follows the first one: there is something to derive
moves:
    bnez  $t2, keep
    nop
    ori   $t0, $t0, MOVES          # this source reaches Crush or Rate: the LFO pass has work
keep:
    sw    $t0, 0x68($sp)
out:
    j     MSKIP
    nop
"""
POLLCHECK = """
# after the paths: t1 = mode - 9, t0 = the word at 0x3c. An LFO pass goes on only if its source reaches Crush or Rate
poll:
    bnez  $t1, MGO
    nop
    beqz  $t0, MEXIT
    lw    $t0, 0x68($sp)
    andi  $t0, $t0, MOVES
    beqz  $t0, MEXIT
    nop
    j     MGO
    nop
"""
SHARED = """
# the level sum is in: v0 = sum << 16, and the first path's destination has its part. Now the other paths with the same source
share:
    lw    $t0, 0x68($sp)
    andi  $t1, $t0, BOTHBITS
    addiu $t1, $t1, -FOLLOWED
    bnez  $t1, MREADY              # a mix of sources, or no further path: nothing to do, at no cost
    sra   $t1, $t0, 16
    beqz  $t1, MREADY              # no amount to divide by
    sra   $v0, $v0, 16
    sw    $v0, 0x6c($sp)
    move  $s0, $zero
snext:
    lhu   $a0, -0x7e12($gp)        # project
    lbu   $a1, 0xc($s2)            # sound
    jal   PEEK
    addiu $a2, $s0, 0x5c
    lw    $t0, 0x68($sp)
    xor   $v0, $v0, $t0
    andi  $v0, $v0, 0xff
    bnez  $v0, XSSKIP              # another source
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    addiu $a2, $s0, 0x5e
    andi  $v0, $v0, 0xff
    addiu $s1, $v0, -FIRSTDEST
    sltiu $t0, $s1, COUNT
    beqz  $t0, XSSKIP
    lw    $t1, 0x3c($sp)
    j     XMID
    addiu $t1, $t1, -1
"""
SHARED2 = """
# second half (a piece must fit behind an interrupt vector, 120 bytes): t1 = the first path's destination
mid:
    beq   $t1, $s1, sskip          # in the sum already
    lw    $t0, 0x68($sp)
    andi  $t0, $t0, 0xff
    addiu $t0, $t0, -6
    sltiu $t0, $t0, 2              # 1 = an LFO
    sltiu $t1, $s1, LIVEDEST       # 1 = not Crush or Rate
    slt   $t0, $t0, $t1
    bnez  $t0, sskip               # an envelope moves only Crush and Rate
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEK
    addiu $a2, $s0, 0x5d
    andi  $v0, $v0, 0xff
    addiu $v0, $v0, -127           # this path's amount
    lw    $t0, 0x6c($sp)
    mul   $t0, $t0, $v0
    lw    $t1, 0x68($sp)
    sra   $t1, $t1, 16
    div   $zero, $t0, $t1
    mflo  $t0
    jal   MADD
    sra   $t0, $t0, 8              # as the first path's part: the high byte
sskip:
    addiu $s0, $s0, 3
    sltiu $t0, $s0, 24
    bnez  $t0, XSNEXT
    nop
    j     MREADY
    nop
"""
PIECES = (("first", FIRSTPATH), ("poll", POLLCHECK), ("share", SHARED), ("mid", SHARED2)); CROSS = dict(XMID="mid", XSSKIP="sskip", XSNEXT="snext")
def build():
    raw, lab, n = EN.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}; places = {}
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    jump = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF
    sym = dict(MSKIP=lab["mskip"], MGO=lab["mgo"], MEXIT=lab["mexit"], MREADY=lab["mready"], MADD=lab["madd"], PEEK=PEEK); sym.update({k: lab["mgo"] for k in CROSS})
    text = {name: t.replace("LIVEDEST", str(LIVEDEST)).replace("BOTHBITS", hex(MIXED | FOLLOWED)).replace("FOLLOWED", hex(FOLLOWED)).replace("MIXED", hex(MIXED)).replace("MOVES", hex(MOVES)).replace("FIRSTDEST", str(FIRST)).replace("COUNT", str(len(NEWDEST))).splitlines() for name, t in PIECES}
    size = {name: len(D.assemble(text[name], lab["mgo"], dict(sym))[0]) for name in text}; taken = set()
    for name in text:                                       # DSI: the given places. Tempester: the first run of blank words that fits
        lo = ROOMS.get(name) or places["share"][0] + size["share"]
        if layout.BASEOS:
            k = 0x79648; lo = None
            while k < 0x7F000 and lo is None:
                e = k
                while e < 0x7F000 and layout.free(e, img) and e not in taken and BASE + e != SENTINEL: e += 4
                if e - k >= size[name]: lo = BASE + k
                k = e + 4
            assert lo, "no room for " + name
        assert all(x == 0xFF for x in img[at(lo):at(lo) + size[name]]) and at(lo) + size[name] <= (0x7F000 if layout.BASEOS else 0x7D000), "not free: " + name
        places[name] = (lo, size[name]); taken.update(range(at(lo), at(lo) + size[name], 4))
    assert all(not lo <= SENTINEL < lo + n_ for lo, n_ in places.values()) and W(SENTINEL) == 0xFFFFFFFF
    z = {}
    for name in text: z.update({k: v for k, v in D.assemble(text[name], places[name][0], dict(sym))[1].items() if k not in sym})
    sym.update({k: z[v] for k, v in CROSS.items()})
    for name in text: code, labels = D.assemble(text[name], places[name][0], dict(sym)); assert all(z[k] == v for k, v in labels.items() if k not in sym) and len(code) == size[name]; img[at(places[name][0]):at(places[name][0]) + len(code)] = code
    a = lab["mlfo"]; assert [W(a + 4 * i) for i in range(5)] == [0x8FA9003C, 0x15200000 | (lab["mskip"] - a - 8 >> 2), 0x26290001, 0x10000000 | (lab["mskip"] - a - 16 >> 2), 0xAFA9003C], "mlfo is not as read"        # (own code of an earlier step, not the original's)
    put_(a + 4, W(a + 4), jump(z["first"])); put_(a + 8, 0x26290001, 0)             # the load at mlfo stays: it is the delay slot of the branch in front. Then j first; nop. The two words behind are no longer run
    a = lab["mgo"] - 16; assert [W(a + 4 * i) for i in range(-2, 4)] == [0x8FA90064, 0x2529FFF7, 0x15200003, 0x8FA8003C, 0x2D080000 | LAST - FIRST, 0x15000000 | (lab["mexit"] - lab["mgo"] >> 2)], "the check of the LFO pass is not as read"        # (own code of an earlier step, not the original's)
    put_(a, 0x15200003, jump(z["poll"]))                    # bnez $t1, mgo -> j poll; the load of 0x3c behind it is the delay slot
    a = lab["mfour"] - 8; assert W(a) == 0x10000000 | (lab["mready"] - a - 4 >> 2) and W(a + 4) == 0 and W(a - 4) == 0x00024603 and W(a - 8) >> 26 == 3, "the end of the question is not as read"
    put_(a, W(a), jump(z["share"]))                         # b mready -> j share
    return bytes(img), dict(lab, share=z, share_sites=sites, share_places=places), n
_BUILT = build(); AREAS = (*EN.AREAS, *((lo, lo + n_) for lo, n_ in _BUILT[1]["share_places"].values()))      # for the image tests: where this build has code
def changed(): out = EN.changed(); out.update({a: "share" for a in build()[1]["share_sites"]}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); p = lab["share_places"]
    print("%s; %d words changed; sha256 %s" % (", ".join("%s %d bytes at %#x" % (k, p[k][1], p[k][0]) for k in p), len(lab["share_sites"]), hashlib.sha256(img).hexdigest()))

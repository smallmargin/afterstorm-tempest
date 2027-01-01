#!/usr/bin/env python3
"""Main OS SWING = HEAD (build_head_patch.py) + the bright part of a modulated knob's line by the real swing of an LFO. Flashes nothing.

Seen on the unit: with a Triangle LFO the moving block stays in the middle half of the bright part. From the voice
processor's program: a Triangle goes half of the amount to each side, Reverse Sawtooth, Sawtooth and Square
the full amount to one side (the side of the amount's sign), Random the full amount to both sides. TOUCH drew the full amount to both sides
for every shape. The shape is setting 30h (LFO 1, source 6) and 35h (LFO 2, source 7) of the sound the page shows.

One word changes in place: the first of the case "both ways" (`wboth`) in TOUCH's routine `label` leads to the new code, behind HEAD's.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_head_patch
from build_head_patch import *                             # the constants, for the tests
import build_head_patch as HEAD_
OUT = HEAD_.OUT.replace("HEAD.bin", "HEAD.SWING.bin"); SHAPES = {6: 0x30, 7: 0x35}
SWINGOFF = os.environ.get("SWINGOFF") == "1"               # for the tests of the builds before: the new code is there, but nothing leads to it
SRC = """
swing:                             # v0 = amount - 127 (not 0 or 0), s3 the two sums, 10h(sp) the source, t1 and t2 the sums so far
    lw    $t0, 0x10($sp)
    addiu $t0, $t0, -6
    sltiu $t3, $t0, 2
    beqz  $t3, sfull               # bend, Note, Noise, Random: both ways, as before
    sll   $a2, $t0, 2
    addu  $a2, $a2, $t0            # LFO 2: five settings on
    sw    $v0, 0x10($sp)           # (the source is not needed any more)
    jal   get
    addiu $a2, $a2, 0x30
    lw    $t1, 12($s3)
    lw    $t2, 16($s3)
    move  $t0, $v0
    beqz  $t0, stri
    lw    $v0, 0x10($sp)
    sltiu $t3, $t0, 4
    beqz  $t3, sfull               # Random
    nop
    bltz  $v0, sdown               # Reverse Sawtooth, Sawtooth, Square: to the side of the sign
    nop
    j     wkeep
    addu  $t2, $t2, $v0
sdown:
    j     wkeep
    addu  $t1, $t1, $v0
stri:
    bgez  $v0, shalf
    nop
    subu  $v0, $zero, $v0
shalf:
    addiu $v0, $v0, 1              # half of it, up
    srl   $v0, $v0, 1
sfull:
    bgez  $v0, sadd
    nop
    subu  $v0, $zero, $v0
sadd:
    j     wadd
    nop
"""
def build():
    raw, lab, n = HEAD_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]
    # `wboth` in the image: bgez v0,+3; nop; subu v0,0,v0; addu t2,t2,v0; subu t1,t1,v0; sw t1,12(s3); sw t2,16(s3)
    want = struct.pack("<7I", 0x04410002, 0, 0x00021023, 0x01425021, 0x01224823, 0xAE69000C, 0xAE6A0010); b = bytes(img); k = b.find(want); assert k > 0 and b.find(want, k + 1) < 0, "`wboth` is not as read"
    both = BASE + k; gets = {W(both + d) for d in range(-0x74, 0, 4) if W(both + d) >> 26 == 3}; assert W(both - 0x34) == 0xAFA20010 or any(W(both + d) == 0xAFA20010 for d in range(-0x74, 0, 4))
    calls = [both + d for d in range(-0x74, 0, 4) if W(both + d) >> 26 == 3 and W(both + d + 4) >> 16 == 0x24C6]; assert len(calls) == 2 and W(calls[0]) == W(calls[1]) and W(calls[0] + 4) == 0x24C6005C and W(calls[1] + 4) == 0x24C6005D, "the calls of `get` are not as read"
    get = BASE | (W(calls[0]) & 0x3FFFFFF) << 2; a, size = lab["head_places"]["head"]; a += size; room = lab["head_room"]; assert all(x == 0xFF for x in img[at(a):at(a) + room])
    code, z = D.assemble(SRC.splitlines(), a, dict(get=get, wkeep=both + 20, wadd=both + 12)); assert len(code) <= room
    img[at(a):at(a) + len(code)] = code; sites = {both: 2 << 26 | z["swing"] >> 2 & 0x3FFFFFF}
    if not SWINGOFF: struct.pack_into("<I", img, at(both), sites[both])
    return bytes(img), dict(lab, swing={k_: v for k_, v in z.items() if k_[0] == "s"}, swing_sites=sites, swing_get=get, swing_places={"swing": (a, len(code))}, swing_room=room - len(code)), n
def changed(): out = HEAD_.changed(); out.update({a: "swing" for a in build()[1]["swing_sites"]}); return out
if __name__ == "__main__":
    assert not os.environ.get("POSPLAIN") and not SWINGOFF; img, lab, n = build(); open(OUT, "wb").write(img); a, size = lab["swing_places"]["swing"]
    print("%d bytes at %X, %d left there; words changed in place: %s; sha256 %s" % (size, a, lab["swing_room"], " ".join("%X" % s for s in lab["swing_sites"]), hashlib.sha256(img).hexdigest()))

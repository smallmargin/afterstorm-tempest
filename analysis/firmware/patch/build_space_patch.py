#!/usr/bin/env python3
"""Main OS SPACE = MACRO (build_macro_patch.py) with the texts "User 1" to "User 176" made when they are needed. Nothing to see or hear. Flashes nothing.

USER keeps 176 pointers and 176 texts for the numbers 465 to 640: 2,417 bytes at 9D07AF40-9D07B8B1. Since NAMES one routine alone reads them, `sname`.
It now puts "User " and the number together in its own stack frame, with DSI's routine for numbers as text (9D001CDC). The names of the factory
sounds and everything after that (own names from the chip, NAMES; the cut to the width of the box, FIT) stay as they are.
Two words change in place; 96 bytes of new code at the start of the freed place. The rest holds FFh and is free for later builds: `SPACE`.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_macro_patch
from build_macro_patch import *                            # the constants, for the tests
import build_macro_patch as MACRO_, build_user_patch as USER_
OUT = MACRO_.OUT.replace("MACRO.bin", "MACRO.SPACE.bin"); FACT, NTABLE, SNAME, NUMTEXT = USER_.FACTORY, USER_.NAMES, 0x9D079EC0, 0x9D001CDC
SPACE = (NTABLE + 4 * FACT, 2417 + 3 & ~3)                  # the place, up to the next multiple of four: blank before the old names of targets at 9D07B8C0
SRC5 = """
uget:                              # in `sname`: a0 = the stored number -> s0 = its built-in name
    sltiu $t1, $a0, FACT
    bnez  $t1, ufact
    sll   $t1, $a0, 2
    sw    $a0, 0x54($sp)           # 0x40 to 0x57 of the frame is used by nothing
    lui   $t0, 0x7265              # "User"
    ori   $t0, $t0, 0x7355
    sw    $t0, 0x40($sp)
    ori   $t0, $zero, 0x20
    sb    $t0, 0x44($sp)
    jal   NUMTEXT
    addiu $a0, $a0, LESS
    addiu $t0, $sp, 0x45
uchar:
    lbu   $t1, 0($v0)
    addiu $v0, $v0, 1
    sb    $t1, 0($t0)
    bnez  $t1, uchar
    addiu $t0, $t0, 1
    addiu $s0, $sp, 0x40
    j     SBACK
    lw    $a0, 0x54($sp)
ufact:
    lui   $t0, TABLEHI
    addu  $t0, $t0, $t1
    j     SBACK
    lw    $s0, TABLELO($t0)
"""
def build():
    raw, lab, n = MACRO_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}; hi = lambda a: a + 0x8000 >> 16; lo = lambda a: (a & 0xFFFF ^ 0x8000) - 0x8000
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    a, room = SPACE; want = b"".join(b"User %d\0" % (k + 1) + b"\0" * (-len(b"User %d\0" % (k + 1)) % 4) for k in range(USER_.USERS)); text = NTABLE + 4 * USER_.COUNT; assert img[at(text):at(text) + len(want)] == want and text + len(want) <= a + room <= 0x9D07B8C0 and all(x == 0xFF for x in img[at(text) + len(want):at(a) + room])
    assert [W(a + 4 * k) for k in (0, 175)] == [text, text + len(want) - 12]; img[at(a):at(a) + room] = b"\xFF" * room
    s = SRC5.replace("TABLEHI", hex(hi(NTABLE))).replace("TABLELO", str(lo(NTABLE))).replace("LESS", str(1 - FACT)).replace("FACT", str(FACT)); known = dict(NUMTEXT=NUMTEXT, SBACK=SNAME + 0x20); code, z = D.assemble(s.splitlines(), a, dict(known)); img[at(a):at(a) + len(code)] = code
    assert [W(SNAME + 4 * k) for k in range(3, 8)] == [0x3C080000 | hi(NTABLE), 0x25080000 | NTABLE & 0xFFFF, 0x00044880, 0x01094021, 0x8D100000]; put_(SNAME + 0xC, W(SNAME + 0xC), 2 << 26 | z["uget"] >> 2 & 0x3FFFFFF); put_(SNAME + 0x10, W(SNAME + 0x10), 0)        # (own code of an earlier step, not the original's)
    return bytes(img), dict(lab, space={k: v for k, v in z.items() if k not in known}, space_sites=sites, space_places={"code": (a, len(code))}, space_room=room - len(code)), n
def changed(): out = MACRO_.changed(); out.update({a: "space" for a in build()[1]["space_sites"]}); return out
if __name__ == "__main__":
    assert not {"POSPLAIN", "SWINGOFF", "PAGEOFF"} & set(os.environ); img, lab, n = build(); open(OUT, "wb").write(img); a, size = lab["space_places"]["code"]
    print("%d bytes at %X, %d free behind them; words changed in place: %s; sha256 %s" % (size, a, lab["space_room"], " ".join("%X" % s for s in lab["space_sites"]), hashlib.sha256(img).hexdigest()))

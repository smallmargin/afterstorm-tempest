#!/usr/bin/env python3
"""Main OS ROOM = POS (build_pos_patch.py) with three of DSI's tables given free, 5,296 bytes. Nothing to see or hear. Flashes nothing.

Our builds keep longer copies of three stock tables; most places that use them were pointed at the copies then. The last ones follow here:
  settings    9D0736EC, 159 rows of 20 bytes. Twelve instructions read one row's highest value or step directly, and one stored pointer
              (9D072FBC) serves the loop that fills missing settings with their defaults. FX's copy (9D07D1E0) starts with the same rows
  targets     9D06E0B8, 58 names of modulation destinations. One place (9D004240: the name under a path's knob). The copy: FX's table
  sounds      9D074CB8, 14 first numbers of the groups and 464 names. Nothing leads into it since USER
The three places are blank (FFh) in the image: a read that was missed would give nonsense at once, and the test traps every read there.
Later builds put their code there: PLACES.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pos_patch as PS, build_fx_patch as FX, build_mod_patch as MP, build_user_patch as UP, study_room as SR
from build_pos_patch import *                              # the constants, for the tests
OUT = PS.OUT.replace("POS.bin", "POS.ROOM.bin")
PLACES = ((0x9D0736EC, 20 * 0x9F), (0x9D074CB8, 28 + 4 * 464), (0x9D06E0B8, 4 * MP.FIRST))                     # largest first
READS = {0x9D017E4C: 0x9D017E48, 0x9D01FFDC: 0x9D01FFD8, 0x9D045B48: 0x9D045B40, 0x9D045C20: 0x9D045C1C, 0x9D045C7C: 0x9D045C78, 0x9D045CE8: 0x9D045CE4, 0x9D045E24: 0x9D045E1C,
         0x9D045F94: 0x9D045F8C, 0x9D046708: 0x9D046700, 0x9D046A58: 0x9D046A50, 0x9D046C50: 0x9D046C48, 0x9D046F80: 0x9D046F78}              # the load: the lui in front of it
POINTER, NAMED = 0x9D072FBC, (0x9D004244, 0x9D004240)
NOTREAD = {0x9D077388}                                      # data whose bits look like a branch into the settings table (the font lies there)
def build():
    raw, lab, n = PS.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    def put(a, v): struct.pack_into("<I", img, at(a), v); sites[a] = v
    old, size = PLACES[0]; new = FX.ROWS2; assert old == FX.OLDROWS and img[at(old):at(old) + size] == img[at(new):at(new) + size], "the copy differs"
    def turn(load, high, was, to):
        assert W(high) >> 26 == 15 and W(load) >> 21 & 31 == W(high) >> 16 & 31 and ((W(high) & 0xFFFF) << 16) + ((W(load) & 0xFFFF ^ 0x8000) - 0x8000) == was, hex(load)
        put(high, W(high) & 0xFFFF0000 | to + 0x8000 >> 16 & 0xFFFF); put(load, W(load) & 0xFFFF0000 | to & 0xFFFF)
    for load, high in READS.items(): was = ((W(high) & 0xFFFF) << 16) + (W(load) & 0xFFFF); assert old <= was < old + size and (was - old) % 20 in (4, 8), hex(load); turn(load, high, was, was - old + new)
    assert W(POINTER) == old; put(POINTER, new)
    names = (W(MP.TEXT) & 0xFFFF) << 16; names += (W(MP.TEXT + 8) & 0xFFFF ^ 0x8000) - 0x8000; a, size = PLACES[2]; assert a == MP.TABLE and img[at(names):at(names) + size] == img[at(a):at(a) + size], "the names differ"
    turn(NAMED[0], NAMED[1], a, names)
    assert (UP.OLD_CATS, UP.OLD_NAMES) == (PLACES[1][0], PLACES[1][0] + 28)
    for a, size in PLACES:
        led = [r for r in SR.refs(bytes(img), [(a, size)])[a] if r[0] not in NOTREAD]; assert not led, "still in use: %X %s" % (a, led)
    for a, size in PLACES: img[at(a):at(a) + size] = b"\xFF" * size
    return bytes(img), dict(lab, room_sites=sites), n
def changed(): out = PS.changed(); out.update({a: "room" for a in build()[1]["room_sites"]}); return out
if __name__ == "__main__":
    assert not os.environ.get("POSPLAIN"); img, lab, n = build(); open(OUT, "wb").write(img)
    print("%d bytes free in %d pieces (%s); %d words changed in place; sha256 %s" % (sum(s for _, s in PLACES), len(PLACES), ", ".join("%d at %X" % (s, a) for a, s in PLACES), len(lab["room_sites"]), hashlib.sha256(img).hexdigest()))

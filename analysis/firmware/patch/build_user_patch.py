#!/usr/bin/env python3
"""Main OS 1.5.0.2 patch: the FAST build plus sample numbers 465-640, named "User 1" to "User 176". Flashes nothing.

Changes to the stock menu, all in data or in constants of existing instructions (no new code):
  - highest sample index 463 -> 639 for both sample oscillators (parameters 9Ch and 9Dh in the parameter table).
    639 = bank 4, slot 127. The table already allows bank 4 (parameters 0Fh and 15h), so saved values stay legal.
  - the name table (464 pointers) is copied to free space and extended; the two places that use it point there.
  - the category start table gets 19 more entries, so the category jump (SHIFT + knob) goes on through the user sounds:
    User 1, 11, 21 ... 171, and the last number. The first build (USER) had only the stop at User 1.
A number without a sound on the chip plays the factory sound of the same slot in a lower bank.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_fast_patch as FP
from layout import put
D = FP.D; OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.USER2.bin"); BASE = D.BASE
FACTORY, USERS = 464, 176; COUNT = FACTORY + USERS
NAMES, CATS, FREE_END = *put((0x9D07A800, 0x9D07A780), (0x9D07D260, 0x9D07D1E0)), FP.R.FREE_END; TEXT = put(None, 0x9D07BA30)
OLD_NAMES, OLD_CATS, NCAT = 0x9D074CD4, 0x9D074CB8, 14
STOPS = list(range(FACTORY, COUNT, 10)) + [COUNT - 1]; NEWCAT = NCAT + len(STOPS)
MAXIMA = (0x9D074320, 0x9D074334)
NAME_USES = ((0x9D004BC0, 0x9D004BC4), (0x9D004C44, 0x9D004C50))                       # lui, addiu
CAT_USES = ((0x9D018D34, (0x9D018D38,), 0x9D018D44, 0x9D018D3C), (0x9D0203E0, (0x9D0203E4,), 0x9D0203F0, 0x9D0203E8), (0x9D02048C, (0x9D020490,), 0x9D02049C, 0x9D020494),
            (0x9D01911C, (0x9D019120, 0x9D019124), 0x9D019128, None), (0x9D025EC8, (0x9D025ECC, 0x9D025ED0), 0x9D025ED4, None), (0x9D02606C, (0x9D026070, 0x9D026074), 0x9D026078, None))
def sites():
    """Addresses of every stock instruction or value this patch changes."""
    out = set(MAXIMA) | {a for u in NAME_USES for a in u}
    for up, los, n, last in CAT_USES: out |= {up, n, *los} | ({last} if last else set())
    return out
def build(base=None):
    img = bytearray(base or FP.build()[0]); at = lambda a: a - BASE; done = set()
    W = lambda a: struct.unpack_from("<I", img, at(a))[0]
    def low(a, old, new):
        """Replace the 16-bit constant of one instruction, once, after checking it."""
        assert struct.unpack_from("<H", img, at(a))[0] == old & 0xFFFF and a not in done, hex(a); done.add(a); struct.pack_into("<H", img, at(a), new & 0xFFFF)
    hi = lambda a: (a + 0x8000) >> 16
    for a in MAXIMA: assert W(a) == FACTORY - 1; struct.pack_into("<I", img, at(a), COUNT - 1)
    for up, lo in NAME_USES: assert W(up) >> 26 == 15 and W(lo) >> 26 == 9; low(up, hi(OLD_NAMES), hi(NAMES)); low(lo, OLD_NAMES, NAMES)
    for up, los, n, last in CAT_USES:
        assert W(up) >> 26 == 15; low(up, hi(OLD_CATS), hi(CATS)); [low(x, OLD_CATS, CATS) for x in los]; low(n, NCAT - 1, NEWCAT - 1)
        if last: low(last, 2 * (NCAT - 1), 2 * (NEWCAT - 1))
    cats = bytes(img[at(OLD_CATS):at(OLD_CATS) + 2 * NCAT]) + struct.pack("<%dH" % len(STOPS), *STOPS); assert CATS + len(cats) <= NAMES
    ptr, text = list(struct.unpack_from("<%dI" % FACTORY, img, at(OLD_NAMES))), b""
    for k in range(USERS): ptr.append((TEXT or NAMES + 4 * COUNT) + len(text)); s = b"User %d\0" % (k + 1); text += s + (b"" if TEXT else b"\0" * (-len(s) % 4))
    names = struct.pack("<%dI" % COUNT, *ptr); parts = ((CATS, cats), (NAMES, names), (TEXT, text)) if TEXT else ((CATS, cats), (NAMES, names + text)); names += b"" if TEXT else text
    for a, b in parts:
        assert (TEXT or a + len(b) <= FREE_END) and all(x == 0xFF for x in img[at(a):at(a) + len(b)]), "area not free"
        img[at(a):at(a) + len(b)] = b
    return bytes(img), NAMES + len(names)
if __name__ == "__main__":
    img, end = build(); open(OUT, "wb").write(img); print("tables %#x-%#x, sha256 %s" % (CATS, end, hashlib.sha256(img).hexdigest()))

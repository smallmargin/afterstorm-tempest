#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH10 = FLASH9 (build_sam_loop_patch.py) + bitcrush and lower sample rate (build_sam_crush_patch.py). Flashes nothing.

All controllers of both: 66h-69h start and end, 6Ah bits, 6Bh sample rate, 6Ch length, 6Dh random start, 6Eh/6Fh loop.
6Ah and 6Bh act at once, also on a note that is playing; the others act on the next note.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_sam_loop_patch as LP, build_sam_crush_patch as C
T, B, L = LP.T, LP.B, LP.L; OUT = B.OUT.replace("FLASH4", "FLASH10"); LEN, RND, SEED, LENS, LOOP, lengths = LP.LEN, LP.RND, LP.SEED, LP.LENS, LP.LOOP, LP.lengths
ARMED, FLAG, FULL, LOPAGE, NEW = T.ARMED, T.FLAG, T.FULL, T.LOPAGE, T.NEW                      # for the tests of the parts taken over
def build():
    """The image, labels, listing and code of the crush part."""
    keep = T.SRC; T.SRC = LP.source()
    try: img, lab, items, code = C.build()
    finally: T.SRC = keep
    o = lambda a: a + 0x80; t = lengths(); assert not any(img[o(LENS):o(LENS) + 128]) and LENS + 128 <= B.LIMIT, "no room for the table"; img[o(LENS):o(LENS) + 128] = t; return img, lab, items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); new = lab["cctrl"]
    print("crush code %04Xh-%04Xh, table at %04Xh; sha256 %s" % (new, new + len(code) - 1, LENS, hashlib.sha256(out).hexdigest()))

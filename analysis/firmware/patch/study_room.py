#!/usr/bin/env python3
"""Which of the zones that Tempester OS erases as dead code are also unused on DSI's Main OS 1.5.0.2 with our additions? Flashes nothing.

  study_room.py [IMAGE.bin]        (default: the newest Main build on the DSI base, build_ends_patch.py)
Tempester's recipe patch/dead_code_reclaim.json (read as data) names 38 zones, 9,876 bytes, that its authors proved unreachable from the
reset and every interrupt vector, and erased on real machines from 1.6.4.0 on. Two of their own patches made some of that code dead, so
on DSI's image those parts are still in use. This scan looks at every word outside the zones as if it were each of these:
  - a pointer (0x9D..., 0xBD..., 0x1D...);
  - a jump or call (j, jal);
  - a branch of any kind;
  - the second half of an address built by lui and a following addiu, ori, load or store with the same register (16 instructions on).
A zone is "free here" if no such word leads into it, and the two words in front of it end a routine (so nothing runs on into it).
Words inside other free zones do not count: dead code may call dead code. A zone found in use counts as ordinary code from then on. Data that happens to look like an instruction counts, which can
only make the answer more careful. Not seen: an address worked out by arithmetic at run time (Tempester names the same limit).
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); BASE = 0x9D000000
REPO = os.environ.get("TEMPESTER") or os.path.join(HERE, "../../../../tempester")      # their list, if it is there; else the zones this project uses
# The 34 zones below (address, length) are taken from Tempester's patch/dead_code_reclaim.json: Copyright (C) Tempester contributors, GPL-3.0-or-later, https://github.com/onedevinap/tempester
ZONES = (0x9D003AD4, 180), (0x9D03FE78, 68), (0x9D03FF00, 220), (0x9D04453C, 80), (0x9D04573C, 132), (0x9D0480E4, 236), (0x9D04AA30, 144), (0x9D04F074, 112), (0x9D050214, 176), (0x9D050DCC, 80), (0x9D05169C, 152), (0x9D053198, 64), (0x9D0532DC, 204), (0x9D054270, 408), (0x9D055508, 128), (0x9D056388, 76), (0x9D056530, 380), (0x9D056844, 476), (0x9D057E1C, 144), (0x9D058E08, 116), (0x9D058F14, 76), (0x9D059008, 92), (0x9D0592EC, 76), (0x9D05A780, 288), (0x9D05E100, 516), (0x9D062874, 168), (0x9D063B74, 104), (0x9D0689F4, 324), (0x9D068BBC, 532), (0x9D0699D8, 196), (0x9D069C38, 268), (0x9D069E68, 144), (0x9D06A5AC, 76), (0x9D06A778, 108)
def zones():
    f = os.path.join(REPO, "patch/dead_code_reclaim.json")
    return sorted((int(e["at"], 16), 4 * e.get("count", 1)) for e in json.load(open(f))["edits"]) if os.path.exists(f) else sorted(ZONES)
def addr(v, size):
    """The image offset a 32-bit value points to, or None."""
    for seg in (0x9D000000, 0xBD000000, 0x1D000000):
        if seg <= v < seg + size: return v - seg
    return None
SEEN = {}
def refs(img, zs):
    """As `find_refs`, each image and list of zones searched once in a process."""
    k = bytes(img), tuple(zs)
    if k not in SEEN: SEEN[k] = find_refs(img, zs)
    return {a: list(v) for a, v in SEEN[k].items()}
def find_refs(img, zs):
    """{zone start: [(where, kind, target)]} for every word outside the zones that leads into one."""
    n = len(img) // 4; w = struct.unpack("<%dI" % n, img[:4 * n]); size = len(img); inside = bytearray(n); out = {a: [] for a, _ in zs}
    for a, b in zs:
        for k in range((a - BASE) // 4, (a - BASE + b) // 4): inside[k] = 1
    def hit(src, kind, off):
        if off is None or not 0 <= off < size or not inside[off // 4]: return
        for a, b in zs:
            if a - BASE <= off < a - BASE + b: out[a].append((BASE + 4 * src, kind, BASE + off))
    s16 = lambda v: v - 0x10000 if v & 0x8000 else v
    for i, v in enumerate(w):
        if inside[i]: continue
        pc = BASE + 4 * i; op = v >> 26; hit(i, "pointer", addr(v, size))
        if op in (2, 3): hit(i, "j" if op == 2 else "jal", addr((pc + 4 & 0xF0000000) | (v & 0x3FFFFFF) << 2, size))
        if op in (4, 5, 6, 7, 20, 21, 22, 23) or op == 1 and (v >> 16 & 31) in (0, 1, 2, 3, 16, 17, 18, 19) or op == 17 and (v >> 21 & 31) == 8:
            hit(i, "branch", pc + 4 + (s16(v & 0xFFFF) << 2) - BASE)
        if op == 15:                                       # lui: an address may follow in two halves
            reg = v >> 16 & 31; hi = (v & 0xFFFF) << 16
            for k in range(i + 1, min(n, i + 17)):
                u = w[k]; o = u >> 26; rs = u >> 21 & 31; rt = u >> 16 & 31
                if o in (9, 13) and rs == reg or o in (32, 33, 34, 35, 36, 37, 38, 40, 41, 42, 43, 46) and rs == reg:
                    hit(k, "lui pair", addr(hi + s16(u & 0xFFFF) & 0xFFFFFFFF if o != 13 else hi | u & 0xFFFF, size))
                if o == 15 and rt == reg: break            # the register gets another upper half
    return out
def ends_before(img, a):
    """Does the code in front of address a end a routine: jr, j or an always-taken branch, then its delay slot?"""
    v = struct.unpack_from("<I", img, a - BASE - 8)[0]; op = v >> 26
    return op == 0 and v & 0x3F == 8 or op == 2 or op == 4 and (v >> 21 & 31) == (v >> 16 & 31) or v == 0xFFFFFFFF or struct.unpack_from("<I", img, a - BASE - 4)[0] == 0xFFFFFFFF
def in_use(img):
    """{zone start: what leads into it} for the zones that are in use. Zones in use count as ordinary code in the next round, until
    nothing changes: what they call is in use as well."""
    zs = zones(); used = {}
    while True:
        r = refs(img, zs); more = {a: r[a] or [(a - 8, "code that runs on", a)] for a, b in zs if r[a] or not ends_before(img, a)}
        if not more: return used
        used.update(more); zs = [z for z in zs if z[0] not in used]
def report(img):
    every = zones(); used = in_use(img); free = []; r = {a: [x for x in v if x[1] != "code that runs on"] for a, v in used.items()}
    for a, b in every:
        ok = a not in used; free += [(a, b)] if ok else []; r.setdefault(a, [])
        print("%08X %5d bytes  %s" % (a, b, "free here" if ok else "in use: " + ("; ".join("%s at %08X to %08X" % (k, s, t) for s, k, t in r[a][:3]) + (" and %d more" % (len(r[a]) - 3) if len(r[a]) > 3 else "") if r[a] else "the code in front runs on into it")))
    print("%d of %d zones, %d of %d bytes are free on this image; largest %d bytes" % (len(free), len(every), sum(b for _, b in free), sum(b for _, b in every), max([b for _, b in free] or [0])))
    return free
if __name__ == "__main__":
    if sys.argv[1:]: img = open(sys.argv[1], "rb").read()
    else: import build_ends_patch as EN; img = EN.build()[0]
    report(img)

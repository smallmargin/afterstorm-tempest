#!/usr/bin/env python3
"""Which code of a Main OS image does nothing lead into? Looks at the whole image, not only at a list. Flashes nothing.

  study_unused.py IMAGE.bin [least size, default 64] [roots ...]
The image is cut into blocks at every place a program can't run past (jr, j, an always-taken branch, each with its delay slot; erased words).
Alive are: the start, everything a pointer anywhere in the image points into (0x9D..., 0xBD..., 0x1D...; no instruction of this processor looks
like that), the vectors, and what alive blocks lead into by a jump, call, branch or an address made of lui and a second half (any later instruction with
that register within 400 words counts, even if the register got another value meanwhile). The rest is unused, as far as this can be seen.
More careful than needed on purpose. Not seen: an address worked out by arithmetic at run time, and tables read through a pointer to something before them.
So before a piece is used: does it look like code, and does no test run or read it?
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import struct, sys
BASE = 0x9D000000; s16 = lambda v: v - 0x10000 if v & 0x8000 else v
def scan(img, roots=()):
    n = len(img) // 4; size = 4 * n; w = struct.unpack("<%dI" % n, img[:size]); block = [0] * n; starts = [0]; cut = None
    for i, v in enumerate(w):                                       # block[i] = number of the block word i is in
        if cut == i or (v == 0xFFFFFFFF) != (w[i - 1] == 0xFFFFFFFF if i else False):
            if starts[-1] != i: starts.append(i)
        block[i] = len(starts) - 1; op = v >> 26
        if op == 0 and v & 0x3F == 8 or op == 2 or op == 4 and (v >> 21 & 31) == (v >> 16 & 31): cut = i + 2
    def off(v):
        for seg in (0x9D000000, 0xBD000000, 0x1D000000):
            if seg <= v < seg + size: return v - seg
    out = [[] for _ in starts]; todo = [0] + [block[(r - BASE) // 4] for r in roots]; why = {b: "root" for b in todo}
    for i, v in enumerate(w):
        o = off(v)
        if o is not None and block[o // 4] not in why: why[block[o // 4]] = "pointer at %08X" % (BASE + 4 * i); todo.append(block[o // 4])
    for v in range(0x7E200, min(size, 0x7F000), 0x80):              # interrupt vectors
        b = block[v // 4]
        if w[v // 4] != 0xFFFFFFFF and b not in why: why[b] = "vector"; todo.append(b)
    for i, v in enumerate(w):
        op = v >> 26; pc = BASE + 4 * i; b = block[i]; t = None
        if op in (2, 3): t = off((pc + 4 & 0xF0000000) | (v & 0x3FFFFFF) << 2)
        elif op in (4, 5, 6, 7, 20, 21, 22, 23) or op == 1 and (v >> 16 & 31) in (0, 1, 2, 3, 16, 17, 18, 19): t = 4 * i + 4 + (s16(v & 0xFFFF) << 2)
        if t is not None and 0 <= t < size: out[b].append((i, block[t // 4]))
        if op == 15 and (v & 0xFFFF) in range(0x9CFF, 0x9D09):
            reg = v >> 16 & 31; hi = (v & 0xFFFF) << 16
            for k in range(i + 1, min(n, i + 400)):
                u = w[k]; o = u >> 26
                if u >> 21 & 31 == reg and (o in (9, 13) or 32 <= o <= 46): t = off(hi + s16(u & 0xFFFF) & 0xFFFFFFFF if o != 13 else hi | u & 0xFFFF); t is not None and out[b].append((i, block[t // 4]))
    for b in range(len(starts) - 1):                                # a block that ends at erased words, or a cut that isn't one, may run on
        e = starts[b + 1]; v = w[e - 2] if e > 1 else 0; op = v >> 26
        if not (op == 0 and v & 0x3F == 8 or op == 2 or op == 4 and (v >> 21 & 31) == (v >> 16 & 31)): out[b].append((e, b + 1))
    while todo:
        b = todo.pop()
        for i, t in out[b]:
            if t not in why: why[t] = "from %08X" % (BASE + 4 * i); todo.append(t)
    dead = []                                                       # neighbours put together: (address, bytes)
    for b, s in enumerate(starts):
        e = starts[b + 1] if b + 1 < len(starts) else n
        if b in why or w[s] == 0xFFFFFFFF: continue
        if dead and dead[-1][0] + dead[-1][1] == BASE + 4 * s: dead[-1][1] += 4 * (e - s)
        else: dead.append([BASE + 4 * s, 4 * (e - s)])
    return [tuple(d) for d in dead], why, block
if __name__ == "__main__":
    img = open(sys.argv[1], "rb").read(); dead, why, block = scan(img); least = int((sys.argv[2:] or ["64"])[0])
    for a, b in dead:
        if b >= least: print("%08X %5d" % (a, b))
    print("%d pieces, %d bytes; from %d bytes on: %d pieces, %d bytes" % (len(dead), sum(b for _, b in dead), least, sum(b >= least for _, b in dead), sum(b for _, b in dead if b >= least)))

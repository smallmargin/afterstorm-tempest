"""A Tempest that exists only in memory, for the demo mode and the tests of the sample manager.

It answers the same messages as the real one with the NAMES or TRIM Main OS and the FLASH4 or FLASH5 SAM firmware: addresses in
4-bit steps, 512-word reads, the chip's identification and the 58h block write. Bits can only go from 1 to 0, as in the chip.
The real firmware code is tested in analysis/firmware/patch; this is only a stand-in with the same manners.
"""
import array, glob, json, math, os, struct, threading, time
import tempest_sam_dump as T, tempest_sam_flash as F
CFI = {0x10: 0x51, 0x11: 0x52, 0x12: 0x59, 0x13: 2, 0x1F: 6, 0x27: 0x1A, 0x2A: 5, 0x2C: 1, 0x2D: 0xFF, 0x2E: 1, 0x2F: 0, 0x30: 2}
IDENT = {0: 1, 1: 0x227E, 0xE: 0x2223, 0xF: 0x2201}
def unpack7(b): return b"".join(bytes(x | (g[0] >> k & 1) << 7 for k, x in enumerate(g[1:])) for g in (b[i:i + 8] for i in range(0, len(b), 8)))
def parts(d):
    """The parts kept by tempest_sounds.py or tempest_make_userbank.py in directory d -> [(address, words, is a list)]."""
    lay = json.load(open(os.path.join(d, "layout.json"))); out = []; rd = lambda p: array.array("H", open(p, "rb").read())
    if "audio" in lay: return [(lay[k]["address"], rd(os.path.join(d, k + ".bin"))) for k in ("audio", "list")], None, lay["list"]["address"] >> 16
    for f in sorted(glob.glob(os.path.join(glob.escape(d), "*_*.bin"))): out.append((int(os.path.basename(f)[:-4].split("_")[1], 16), rd(f)))
    return out, lay["previous"], lay["page"]
class DemoLink:
    sums = False                                               # True: the chip adds up its memory (FLASH17); the unit as it is today does not
    pictures = False                                           # True: the chip hands out pictures (FLASH20): its program holds the words the sound tool looks for
    def __init__(s, factory, kept=(), block=0.004, read=0.0004):
        """factory: the whole chip as an array of words; kept: directories of what was written since, oldest first."""
        s.base, s.new, s.a, s.block, s.wait, s.asked, s.fail = factory, {}, 0, block, read, 0, None; s.listen, s.sent, s.heard = None, [], None
        for d in kept:
            ps, prev, page = parts(d)
            for a, w in ps: s.new.update((a + i, x) for i, x in enumerate(w))
            if prev is not None: s.new[(prev << 16) + 2] = page
    def send(s, *b):
        s.sent.append(bytes(b))
        if s.heard and b[0] & 0xF0 == 0x90 and b[2]: s.heard(b[1])                          # the practice interface hears it
    def cell(s, a):
        if s.pictures and a < 0x4000:
            import tempest_sounds as S
            for at, w in (S.SERVES[:2], S.SERVES[2:]):
                if at <= a < at + len(w): return w[a - at]
        return s.new.get(a, s.base[a] if a < len(s.base) and a < F.LO else 0xFFFF)
    def ask(s, cmd, timeout=0, extra=b""):
        s.asked += 1
        if s.fail and s.asked >= s.fail: raise T.LinkError("no answer from the Tempest")
        ok = lambda st: T.HDR + bytes([0x54, st, 0xF7])
        if cmd & 0xF0 == 0x30: s.a = (s.a << 4 | cmd & 15) & 0xFFFFFFFF; return ok(0)
        if cmd == 0x53:
            time.sleep(s.wait); o, a = s.a >> 28, s.a & 0xFFFFFFF; w = [s.cell(a + i) for i in range(512)]
            if 1 <= o <= 7 and s.sums:                           # FLASH17: sums of the memory in the place of the memory
                n = 256 * (8 << o); w = F.model([s.cell(a + i) for i in range(n)], o); s.a = o << 28 | a + n; return T.HDR + bytes([0x55]) + F.pack7(struct.pack("<512H", *w) + bytes(5)) + b"\xF7"
            if o == F.CFI: w[:64] = [CFI.get(a + i & 0xFF, 0) for i in range(64)]
            if o == F.IDENT: w[:64] = [IDENT.get(i, 0) for i in range(64)]
            s.a = o << 28 | a + 512; return T.HDR + bytes([0x55]) + F.pack7(struct.pack("<512H", *w) + bytes(5)) + b"\xF7"
        if cmd == 0x58:
            time.sleep(s.block); b = unpack7(extra)[:133]; a = int.from_bytes(b[:3], "big") * 64; s0 = s1 = 0
            for x in b[:131]: s0 += x; s1 += s0
            st, word = 0, 0x5A00
            if bytes([s0 & 255, s1 & 255]) != b[131:133]: st, word = 4, 0x5A05
            elif not F.LO <= a < F.HI: st, word = 4, 0x5A01
            else:
                w = struct.unpack("<64H", b[3:131])
                for i, x in enumerate(w): s.new[a + i] = s.cell(a + i) & x
                if any(s.new[a + i] != x for i, x in enumerate(w)): st, word = 4, 0x5A03
            return T.HDR + bytes([0x59, st, word >> 12, word >> 8 & 15, word >> 4 & 15, word & 15, 0, 0xF7])
        raise T.LinkError("command %02X is not known" % cmd)
class Practice:
    """An audio interface that exists only in memory. Input 3 and 4 carry the practice Tempest: a drum for each pad played, and a beat after press()."""
    RATE = 48000
    def __init__(s): s.on = None; s.hits = []; s.drums = {}
    def list(s): return [dict(id="Practice interface", name="Practice interface", channels=8, usual=True), dict(id="Practice microphone", name="Practice microphone", channels=1, usual=False)]
    def drum(s, note):
        if note not in s.drums:
            f, seed, out = 440 * 2 ** ((note - 81) / 12), note, []
            for i in range(int(.45 * s.RATE)): t = i / s.RATE; seed = (seed * 1103515245 + 12345) % 2147483648; out.append(.3 * math.exp(-t / .07) * math.sin(2 * math.pi * f * t) + .06 * math.exp(-t / .008) * (seed / 1073741824 - 1))
            s.drums[note] = out
        return s.drums[note]
    def hit(s, note, at=None): s.drum(note); s.hits.append(((at or time.monotonic()) + .004, note))
    def open(s, name, channels, feed):
        s.close(); s.on = me = object(); live = [name == "Practice interface" and c in (3, 4) for c in channels]
        def run():
            t0, k, n, seed = time.monotonic(), 0, 1024, 1
            while s.on is me:
                began = t0 + k * n / s.RATE; time.sleep(max(0, began + n / s.RATE - time.monotonic())); x = []; k += 1
                for i in range(n): seed = (seed * 1103515245 + 12345) % 2147483648; x.append((seed / 1073741824 - 1) * 1e-4)
                quiet = array.array("f", x)
                for t, note in list(s.hits):
                    d, a = s.drum(note), round((t - began) * s.RATE)
                    for i in range(max(0, a), min(n, a + len(d))): x[i] += d[i - a]
                    if a + len(d) < 0: s.hits.remove((t, note))
                feed([array.array("f", x) if v else quiet for v in live], began)
        threading.Thread(target=run, daemon=True).start(); return s.RATE
    def close(s): s.on = None
    def press(s, steps, listen, bpm=125.0, wait=1.0):
        """As if Play was pressed on the practice Tempest: start, clock and a beat, and stop after the last step."""
        def run():
            t = time.monotonic() + wait; tick = 2.5 / bpm; time.sleep(wait); listen(b"\xFA")
            for k in range(steps): (k % 2 == 0) and s.hit(36 if k % 4 == 0 else 60, t + k * 6 * tick)
            for k in range(steps * 6 + 24): time.sleep(max(0, t + k * tick - time.monotonic())); listen(b"\xF8")
            listen(b"\xFC")
        threading.Thread(target=run, daemon=True).start()

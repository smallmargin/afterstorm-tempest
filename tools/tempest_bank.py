#!/usr/bin/env python3
"""Read the Tempest factory sample bank from a dump that starts at SAM word address 0x10000.
Usage: tempest_bank.py BANK.bin [--wav DIR] [--names MAIN_OS.bin]
Names: Main OS 1.5.0.2 has a table of 464 string pointers at 9D074CD4h, indexed by variation*128 + slot.
Record (0x2D words): address = [hi]:[lo & FFh]; start +14h/+13h, loop +10h/+11h high byte, end +17h/+16h.
Rate 44100: the "Sine 130.81 Hz" entry loops over 337 samples = 130.86 Hz."""
import argparse, array, csv, os, re, struct, wave
B = 0x10000
def load(p):
    w = array.array("H", open(p, "rb").read()); W = lambda a: w[a - B]
    if w[0:2].tobytes() != b"Bank": raise ValueError("not a bank dump")
    end = W(B + 4) | W(B + 5) << 16; out = []
    for n in range(128):
        p = B + w[0x129 + n]
        while W(p) != 0xFFFF:
            r = (end >> 16 << 16) + W(p + 1); f = lambda k: W(r + k)
            out.append(dict(variation=W(p), slot=n, record=r, start=f(0x14) << 8 | f(0x13) & 255, loop=f(0x10) << 8 | f(0x11) >> 8,
                            end=f(0x17) << 8 | f(0x16) & 255, tune=f(0xE), flags=f(5), f0d=f(0xD))); p += 2
    return w, end, sorted(out, key=lambda e: (e["variation"], e["slot"]))
def names(p):
    d = open(p, "rb").read(); o = 0x74CD4; at = lambda a: d[a - 0x9D000000:d.index(0, a - 0x9D000000)].decode("latin1")
    n = [at(a) for a in struct.unpack_from("<464I", d, o)]
    if not (n[0] == "Osc Off" and n[1] == "White Noise"): raise ValueError("not Main OS 1.5.0.2")
    return n
def widths(p):
    """The widths of the 95 letters 20h-7Eh in the large display font, from the official main system: the first byte of each entry of its font table."""
    d = open(p, "rb").read(); w = d[0x780FC:0x780FC + 4 * 95:4]
    if not (len(w) == 95 and all(1 <= v <= 12 for v in w) and names(p)): raise ValueError("not Main OS 1.5.0.2")
    return w
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("bank"); ap.add_argument("--wav"); ap.add_argument("--names"); ap.add_argument("--rate", type=int, default=44100); a = ap.parse_args()
    w, end, E = load(a.bank); first = min(e["record"] for e in E)
    bad = [e for e in E if not B < e["start"] <= e["loop"] <= e["end"] < first]
    regs = sorted({(e["start"], e["end"]) for e in E}); gaps = [b[0] - x[1] - 1 for x, b in zip(regs, regs[1:])]
    n = [e["end"] - e["start"] + 1 for e in E]
    print("records %d, distinct regions %d, out of order or outside the audio area %d" % (len(E), len(regs), len(bad)))
    print("audio from %#x to %#x, records begin %#x, bank ends %#x" % (regs[0][0], regs[-1][1], first, end))
    print("spacing between neighbours: overlaps %d, touching %d, largest gap %d words, total gap %d" % (sum(g < 0 for g in gaps), gaps.count(0), max(gaps), sum(g for g in gaps if g > 0)))
    print("length in samples: min %d median %d max %d" % (min(n), sorted(n)[len(n) // 2], max(n)))
    N = names(a.names) if a.names else None
    if a.wav:
        os.makedirs(a.wav, exist_ok=False)
        with open(os.path.join(a.wav, "index.csv"), "w", newline="") as f:
            c = csv.writer(f); c.writerow(["file", "name", "samples", *E[0]])
            for e in E:
                i = e["variation"] * 128 + e["slot"]; label = N[i] if N else ""; name = "%03d%s.wav" % (i, (" " + re.sub(r"[^\w .+#&'-]", "_", label)).rstrip() if N else ""); d = w[e["start"] - B:e["end"] - B + 1]
                with wave.open(os.path.join(a.wav, name), "wb") as o: o.setnchannels(1); o.setsampwidth(2); o.setframerate(a.rate); o.writeframes(d.tobytes())
                c.writerow([name, label, len(d), *(v if k in ("variation", "slot") else hex(v) for k, v in e.items())])
        print("wrote", len(E), "WAV files to", a.wav)
if __name__ == "__main__": main()

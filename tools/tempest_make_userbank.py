#!/usr/bin/env python3
"""Build a small second Tempest sample bank that overrides chosen factory sounds.

  tempest_make_userbank.py --bank BANK_DUMP.bin --out DIR INDEX=SOUND.wav [INDEX=SOUND.wav ...]

INDEX counts from 0 (as in tempest_bank.py). BANK_DUMP starts at word 0x10000.
WAVs must be 16-bit mono 44.1 kHz; anything else is refused, not converted.
Writes list.bin, audio.bin (little-endian words) and layout.json. Sends nothing to a device.
"""
import argparse, array, hashlib, json, os, struct, sys
LIST, AUDIO, TOP = 0xA00000, 0xA10000, 0xFFFFFF      # word addresses; start/loop/end fields hold 24 bits
BANK, RECS, RLEN = 0x10000, 0x9C55D2, 0x2D
def wav(p):
    d = open(p, "rb").read(); i, fmt, pcm = 12, None, None
    if d[:4] != b"RIFF" or d[8:12] != b"WAVE": sys.exit("%s: not a WAV file" % p)
    while i + 8 <= len(d):
        n = struct.unpack("<I", d[i + 4:i + 8])[0]
        if d[i:i + 4] == b"fmt " and n >= 16 and i + 24 <= len(d): fmt = struct.unpack("<HHIIHH", d[i + 8:i + 24])
        if d[i:i + 4] == b"data": pcm = d[i + 8:i + 8 + n]
        i += 8 + n + (n & 1)
    if not fmt or not pcm or (fmt[0], fmt[1], fmt[2], fmt[5]) != (1, 1, 44100, 16) or len(pcm) & 1:
        sys.exit("%s: need 16-bit mono 44.1 kHz PCM, found %s" % (p, fmt))
    a = array.array("H"); a.frombytes(pcm); return a
def fields(r): return r[0x14] << 8 | r[0x13] & 255, r[0x10] << 8 | r[0x11] >> 8, r[0x17] << 8 | r[0x16] & 255
def set_fields(r, st, lo, en):
    r[0x14], r[0x13] = st >> 8, r[0x13] & 0xFF00 | st & 255
    r[0x10], r[0x11] = lo >> 8, (lo & 255) << 8 | r[0x11] & 255
    r[0x17], r[0x16] = en >> 8, r[0x16] & 0xFF00 | en & 255
def build(bank, sounds):
    """bank: words of the factory bank; sounds: {index: array of words}. Returns list, audio, info."""
    L = [0xFFFF] * 0x800; A = array.array("H"); info = []
    L[0:2] = [0x6142, 0x6B6E]; L[0xE8], L[0xE9] = 0x00C4, LIST >> 16
    for s in range(128): L[0x129 + s] = 0x1AC          # FFFF: this bank has nothing for the slot
    lp, slots = 0x1B0, {}
    for i in sorted(sounds): slots.setdefault(i & 127, []).append(i)
    for s, idx in sorted(slots.items()):
        L[0x129 + s] = lp
        for i in idx:
            src = RECS + i * RLEN; r = list(bank[src - BANK:src - BANK + RLEN]); off = len(L)
            for k in (3, 4, 6, 7):                      # pointers into the record itself
                d = r[k] - (src & 0xFFFF)
                if not 0 <= d < RLEN: sys.exit("record %d: unexpected pointer" % i)
                r[k] = off + d
            old = fields(r)
            if old[2] - old[1] > 16: sys.exit("%d is a looped factory sound; only one-shots are handled" % i)
            pcm = sounds[i]; z = 0
            while z < len(pcm) and pcm[-1 - z] == 0: z += 1
            pcm = pcm + array.array("H", [0] * max(0, 32 - z))
            st = AUDIO + len(A); en = st + len(pcm) - 1; A += pcm; A += array.array("H", [0] * (-len(A) % 32))
            if en > TOP: sys.exit("not enough space")
            set_fields(r, st, en - 8, en); L += r
            L[lp:lp + 2] = [i >> 7, off]; lp += 2
            info.append(dict(index=i, start=st, loop=en - 8, end=en, samples=len(pcm), silence_added=max(0, 32 - z), record=LIST + off))
        lp += 2                                         # FFFF FFFF ends the slot
    if lp > 0x800 or len(L) > 0x10000: sys.exit("list too big")
    return array.array("H", L), A, info
def main():
    p = argparse.ArgumentParser(); p.add_argument("--bank", required=True); p.add_argument("--out", required=True); p.add_argument("sounds", nargs="+")
    a = p.parse_args(); bank = array.array("H", open(a.bank, "rb").read()); snd = {}
    if bank[0:2].tolist() != [0x6142, 0x6B6E]: sys.exit("bank dump does not start with the Bank header")
    for s in a.sounds:
        i, _, f = s.partition("=")
        if not 0 <= int(i) < 464 or int(i) in snd: sys.exit("bad or repeated index %s" % i)
        snd[int(i)] = wav(f)
    L, A, info = build(bank, snd); os.makedirs(a.out, exist_ok=True)
    for n, x in (("list.bin", L), ("audio.bin", A)): open(os.path.join(a.out, n), "wb").write(x.tobytes())
    sha = lambda x: hashlib.sha256(x.tobytes()).hexdigest()
    json.dump(dict(list=dict(address=LIST, words=len(L), sha256=sha(L)), audio=dict(address=AUDIO, words=len(A), sha256=sha(A)), sounds=info), open(os.path.join(a.out, "layout.json"), "w"), indent=1)
    for x in info: print("%d: %d samples at 0x%X-0x%X, record 0x%X, silence added %d" % (x["index"], x["samples"], x["start"], x["end"], x["record"], x["silence_added"]))
if __name__ == "__main__": main()

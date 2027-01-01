#!/usr/bin/env python3
"""Patcher of Afterstorm: makes the changed firmware files from your own copy of the official Tempest update.

  python3 patcher.py OFFICIAL_FILES --out NEW_FOLDER
OFFICIAL_FILES: the .syx files of the official update from Sequential / Dave Smith Instruments, or the folder or .zip they came in.
Needed: Main OS 1.5.0.2 and SAM 1.1. Any other version is refused. Nothing is sent to the Tempest, and the originals are not changed.

This program and changes.json hold no routine of Dave Smith Instruments: our own bytes, and notes such as "copy 12 bytes from there".
Within each changed stretch, every byte that belongs to 8 bytes or more in a row of the original (wherever in the original they stand)
is such a note, not a stored byte; this is checked within a changed stretch and across neighbouring ones, not for bytes gathered from
stretches that lie apart. A single instruction that our code had to move can stand among our bytes.
The new files are checked against a fingerprint before they are kept. Python 3.8 or newer, no other packages.
"""
import argparse, hashlib, json, os, sys, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); HEAD = b"\xF0\x01\x28"; PACKED, BLOCK = 1171, 1024
sha = lambda b: hashlib.sha256(b).hexdigest()
class PatchError(Exception): pass
def unpack(syx):
    """An update file -> (part number, the bytes in it). 7 bytes travel as 8, the first one holds their top bits."""
    if syx[:3] != HEAD or len(syx) < 1000 or syx[-1] != 0xF7: raise PatchError("not a Tempest update file")
    body, out = syx[4:-3], bytearray()
    for b in range(0, len(body), PACKED):
        block = body[b:b + PACKED]
        for i in range(0, len(block), 8): top = block[i]; out += bytes(c | (top >> k & 1) << 7 for k, c in enumerate(block[i + 1:i + 8]))
    return syx[3], bytes(out)
def pack(part, raw):
    out = bytearray(HEAD + bytes([part]))
    for b in range(0, len(raw), BLOCK):
        block = raw[b:b + BLOCK]
        for i in range(0, len(block), 7): g = block[i:i + 7]; out += bytes([sum((c >> 7) << k for k, c in enumerate(g))]) + bytes(c & 127 for c in g)
    s = sum(int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)) & 0x3FFF; return bytes(out + bytes([s & 127, s >> 7, 0xF7]))
def patch(syx, f):
    """f: one entry of changes.json -> the new update file. Every step is checked."""
    if sha(syx) != f["original_sha256"]: raise PatchError("%s: not the official %s" % (f["original"], f["version"]))
    part, raw = unpack(syx)
    if part != f["part"] or pack(part, raw) != syx: raise PatchError("%s: unexpected file format" % f["original"])
    new = bytearray(raw)
    for c in f["changes"]:
        at = c["at"]; b = bytes.fromhex(c["bytes"]) if "bytes" in c else raw[c["copy_from"]:c["copy_from"] + c["length"]]
        if at < 0 or not b or at + len(b) > len(raw): raise PatchError("changes.json is damaged")
        new[at:at + len(b)] = b
    out = pack(part, bytes(new))
    if sha(out) != f["result_sha256"]: raise PatchError("%s: the result has the wrong fingerprint; nothing written" % f["result"])
    return out
def found(paths):
    """All .syx files in the given files, folders and zips -> [(where, bytes)]"""
    out = []
    for p in paths:
        if os.path.isdir(p): out += found(sorted(os.path.join(d, n) for d, _, names in os.walk(p) for n in names if n.lower().endswith((".syx", ".zip"))))
        elif zipfile.is_zipfile(p):
            try:
                with zipfile.ZipFile(p) as z: out += [("%s in %s" % (i.filename, p), z.read(i)) for i in z.infolist() if i.filename.lower().endswith(".syx") and i.file_size < 4_000_000]
            except Exception: raise PatchError("%s is damaged; download it again" % p)       # (zipfile has many ways to say so)
        elif os.path.isfile(p): out.append((p, open(p, "rb").read(4_000_000)))
        else: raise PatchError("%s does not exist" % p)
    return out
def make(paths, out, changes):
    files = {sha(b): (w, b) for w, b in found(paths)}; done = []
    if os.path.exists(out): raise PatchError("%s exists already; choose a new folder" % out)
    for f in changes["files"]:
        if f["original_sha256"] not in files: raise PatchError("the official %s (%s) is not among these files" % (f["version"], f["original"]))
        w, b = files[f["original_sha256"]]; done.append((f, w, b, patch(b, f)))
    back = os.path.join(out, "going-back"); os.makedirs(back)                      # only now, with everything checked
    for n, (f, w, b, new) in enumerate(done, 1):
        for path, data in ((os.path.join(out, "%d_%s" % (n, f["result"])), new), (os.path.join(back, "%d_%s" % (len(done) + 1 - n, f["original"])), b)):      # going back: the other way round
            with open(path, "xb") as h: h.write(data)
            if open(path, "rb").read() != data: raise PatchError("%s was not written correctly" % path)
    with open(os.path.join(out, "READ-ME-FIRST.txt"), "w") as h: h.write(changes["read_me"])
    return done
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("official", nargs="+"); ap.add_argument("--out", required=True); a = ap.parse_args()
    try:
        c = json.load(open(os.path.join(HERE, "changes.json"))); done = make(a.official, a.out, c); print(c["title"])
        for n, (f, w, _, _) in enumerate(done, 1): print("  %d_%s   from %s" % (n, f["result"], w))
        print("Checked and written to %s. Read READ-ME-FIRST.txt there before you send anything." % a.out)
    except (PatchError, OSError, ValueError, KeyError, zipfile.BadZipFile) as e: sys.exit("STOPPED: %s" % e)
if __name__ == "__main__": main()

#!/usr/bin/env python3
"""Identify the Tempest's sample flash, and write a small second sound bank into blank memory.

Needs this project's firmware on the Tempest (analysis/firmware/README.md).
  --identify                              read the chip's ID and CFI table; changes nothing
  --check DIR                             compare the chip with DIR (list.bin, audio.bin, layout.json)
  --write DIR --backup FULL_DUMP.bin      write DIR, audio first and the list's first block last
  --speed                                 time the link with blocks the chip refuses as damaged, and with reads; writes nothing
  --sums                                  ask which sums the chip answers (FLASH17 on) and how long they take; reads only
--check and the check after --write use those sums where the chip has them, and read everything back where it has not.
  --disable                               clear the second bank's first word; the factory sounds are used again
The firmware has no erase command and refuses addresses outside word pages A0h-1FFh.
"""
import array, hashlib, json, os, struct, sys, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tempest_sam_dump as T
from tempest_sam_dump import LinkError, HDR
READ, CFI, IDENT, ARM, ECHO, PROG = 0, 8, 9, 0xA, 0xE, 0xB
LO, HI, SIZE = 0xA00000, 0x2000000, 0x2000000
W = lambda b: list(struct.unpack("<%dH" % (len(b) // 2), b))
class FlashError(Exception): pass
def nibble(link, n):
    r = link.ask(0x30 | n)
    if r != HDR + bytes([0x54, 0, 0xF7]): raise LinkError("step refused: %s" % r.hex(" "))
def op(link, o, a):
    """One operation, then 448 words read from a: -> (64-word block, 448 words)."""
    T.set_address(link, o << 28 | a); w = W(T.read_message(link)); return w[:64], w[64:]
def sync(link):
    """Close a load left open by an interrupted run, then check plain reads work."""
    for t in range(2):
        try:
            if T.read_at(link, 0x10000, 2)[:4] == b"Bank": return
        except LinkError: pass
        for _ in range(264): nibble(link, 0xF)
    raise FlashError('no "Bank" header at 0x10000; stopping')
def identify(link):
    sync(link); a, _ = op(link, CFI, 0x10000); b, _ = op(link, CFI, 0x10040); c = a + b; ident, _ = op(link, IDENT, 0x10000)
    prot = {s: op(link, IDENT, s)[0][2] for s in (0x10000, LO, 0xA10000)}; sync(link)
    d = dict(id=ident[:16], cfi=c, protect=prot, found=[x & 255 for x in c[0x10:0x13]] == [0x51, 0x52, 0x59])
    if d["found"]:
        g = lambda k: c[k] & 255
        d.update(cmdset=g(0x13) | g(0x14) << 8, bytes=1 << g(0x27), buffer=1 << g(0x2A), word_us=1 << g(0x1F), regions=[((g(k) | g(k + 1) << 8) + 1, (g(k + 2) | g(k + 3) << 8) * 256) for k in range(0x2D, 0x2D + 4 * min(4, g(0x2C)), 4)])
        x = g(0x15) | g(0x16) << 8; d["ext"] = c[x:x + 16] if x + 16 <= 128 else []
    return d
def show(d):
    print("ID words   ", " ".join("%04X" % x for x in d["id"])); print("protect    ", {hex(k): "%04X" % v for k, v in d["protect"].items()})
    print("CFI        ", " ".join("%04X" % x for x in d["cfi"][0x10:0x60]))
    if not d["found"]: print('no "QRY" answer: the chip did not react to the query'); return
    print("command set %04X, %d MB, write buffer %d bytes, word program about %d us" % (d["cmdset"], d["bytes"] >> 20, d["buffer"], d["word_us"]))
    print("sectors    ", ", ".join("%d x %d KB" % (n, s >> 10) for n, s in d["regions"])); print("extra table", " ".join("%04X" % x for x in d["ext"]))
def writable(d):
    """Reasons not to write, from the chip's own answers."""
    r = []
    if not d["found"]: return ["the chip did not identify itself"]
    if d["cmdset"] != 2: r.append("command set %04X, not 0002" % d["cmdset"])
    if d["bytes"] != 2 * SIZE: r.append("size %d, not 64 MB" % d["bytes"])
    if len(d["regions"]) != 1 or (LO * 2) % d["regions"][0][1] or 0x20000 % d["regions"][0][1]: r.append("unexpected sector layout")
    if any(v & 0xFF for k, v in d["protect"].items() if k != 0x10000): r.append("target sectors look protected")
    return r
def program(link, a, data):
    """Program one 64-word block and check it, in the chip's load buffer first and then in flash."""
    if not LO <= a < HI or a % 64 or len(data) != 64: raise FlashError("bad block %#x" % a)
    for t in range(3):
        try:
            op(link, ARM, a)
            for w in data:
                for k in (12, 8, 4, 0): nibble(link, w >> k & 15)
            if op(link, ECHO, a)[0] == data: break
        except LinkError: pass
        sync(link)
    else: raise FlashError("could not load the block for %#x; nothing written there" % a)
    try: st, back = op(link, PROG, a)
    except LinkError: st, back = [0x5A00], W(T.read_at(link, a))            # reply lost: the flash itself decides
    if st[0] != 0x5A00: raise FlashError("block %#x refused or failed: status %04X, %d words left" % (a, st[0], st[1]))
    if back[:64] != data: raise FlashError("block %#x does not read back right" % a)
def pack7(b):
    out = bytearray()
    for i in range(0, len(b), 7): g = b[i:i + 7]; out += bytes([sum((x >> 7) << k for k, x in enumerate(g))]) + bytes(x & 127 for x in g)
    return bytes(out)
def ask_block(link, a, data, damage=0):
    """One 56h block write (FAST Main OS) -> (st, SAM status word, words left)."""
    b = struct.pack(">I", a) + struct.pack("<64H", *data); r = link.ask(0x56, 1.5, pack7(b + bytes([(sum(b) + damage) & 255])))
    if r[3] != 0x57 or len(r) != 11: raise LinkError("unexpected reply %s" % r.hex(" "))
    return r[4], r[5] << 12 | r[6] << 8 | r[7] << 4 | r[8], r[9]
def has_fast(link):
    """A block with a wrong checksum: the FAST Main OS answers 2 and passes nothing to the SAM."""
    try: return ask_block(link, LO, [0xFFFF] * 64, 1)[0] == 2
    except LinkError: return False
def program_fast(link, a, data):
    if not LO <= a < HI or a % 64 or len(data) != 64: raise FlashError("bad block %#x" % a)
    for t in range(3):
        try: st, word, left = ask_block(link, a, data)
        except LinkError: st, word, left = 1, 0, 0
        if st == 0: return
        if st == 4: raise FlashError("block %#x refused or failed: status %04X, %d words left" % (a, word, left))
        sync(link)
        if W(T.read_at(link, a))[:64] == data: return              # written, only the answer was lost
    program(link, a, data)                                          # one nibble at a time
def quick_block(a, data, damage=0):
    """What a 58h message carries: block number, 64 words, two sums over both."""
    b = struct.pack(">I", a // 64)[1:] + struct.pack("<64H", *data); s0 = s1 = 0
    for x in b: s0 += x; s1 += s0
    return pack7(b + bytes([s0 & 255, (s1 + damage) & 255]))
def quick_answer(r):
    if r[3] != 0x59 or len(r) != 11: raise LinkError("unexpected reply %s" % r.hex(" "))
    return r[4], r[5] << 12 | r[6] << 8 | r[7] << 4 | r[8], r[9]
def ask_quick(link, a, data, damage=0):
    """One 58h block write (NAMES Main OS and FLASH4 SAM firmware) -> (st, SAM status word, words left)."""
    return quick_answer(link.ask(0x58, 1.5, quick_block(a, data, damage)))
def has_quick(link):
    """Sends a block with a wrong sum: the SAM must call it damaged. Nothing is written."""
    try: return ask_quick(link, LO, [0xFFFF] * 64, damage=1)[:2] == (4, 0x5A05)
    except LinkError: return False
def program_quick(link, a, data):
    if not LO <= a < HI or a % 64 or len(data) != 64: raise FlashError("bad block %#x" % a)
    for t in range(3):
        try: st, word, left = ask_quick(link, a, data)
        except LinkError: st, word, left = 1, 0, 0
        if st == 0: return
        if st == 4 and word not in RETRY: raise FlashError("block %#x refused or failed: status %04X, %d words left" % (a, word, left))
        sync(link)
        if W(T.read_at(link, a))[:64] == data: return              # written, only the answer was lost
    program_fast(link, a, data)
STREAM_SEEN = {}               # the answers to the frame messages of the last program_stream: status -> how many ("none": no answer came)
STREAM_K, STREAM_N = 1, 32     # frames to a session in the chip (1 is the quickest at the pace measured, and keeps interrupts off for the shortest time); frames to a message (4 KB of sound)
def raw_frame(a, data):
    """The 134 bytes that the chip takes for one block in a session (FLASH19): two check bytes that close both sums to zero,
    block number (two words), 64 words; every word low byte first."""
    bn = a // 64; b = struct.pack("<66H", bn >> 16, bn & 0xFFFF, *data); n = len(b); s = sum(b); p = sum((n - i) * x for i, x in enumerate(b))
    c0 = ((n + 1) * s - p) & 255; return bytes([c0, -(s + c0) & 255]) + b
def stream_message(blocks, k=STREAM_K):
    """What a 5Bh message carries behind the command byte: k, the number of frames, and each frame packed 7 in 8 with two bytes of padding."""
    n = len(blocks); return bytes([k, n >> 7, n & 127, 0, 0]) + b"".join(pack7(raw_frame(a, d)) + b"\0\0" for a, d in blocks)
def ask_stream(link, blocks, k=STREAM_K):
    """One 5Bh message (STREAM Main OS and FLASH19 SAM firmware) -> (st, frames stored, counted from the first).
    st 0 all stored; 1 the chip did not answer (older build); 2 to 5 the chip's refusal for the first frame not stored (address, a 0 bit to 1,
    memory, damaged); 6 the message did not arrive whole; 7 the Main OS refused the message; 8 a USB buffer was not free."""
    r = link.ask(0x5B, 2.0 + 0.02 * len(blocks), stream_message(blocks, k))
    if r[3] != 0x5A or len(r) != 8: raise LinkError("unexpected reply %s" % r.hex(" "))
    return r[4], r[5] << 7 | r[6]
def has_stream(link):
    """One frame with a wrong check byte, for a block of ours: STREAM with FLASH19 answers 5 (damaged) with nothing stored. Nothing is written.
    A Main OS without the command does not answer; with an older chip build the answer is 1."""
    try: body = bytearray(stream_message([(LO, [0xFFFF] * 64)], 1)); body[6] ^= 1; r = link.ask(0x5B, 1.5, bytes(body)); return len(r) == 8 and r[3] == 0x5A and (r[4], r[5], r[6]) == (5, 0, 0)
    except LinkError: return False
def calm(link):
    """After a message that did not arrive whole: short messages that the Tempest ignores, so that its parser is at rest again."""
    for _ in range(3):
        try: link.ask(0x4F, 0.05)
        except LinkError: pass
def program_stream(link, blocks, each=lambda n: None, k=STREAM_K, per=STREAM_N):
    """Many blocks as frames, `per` to a message. The answer says how many frames from the first are stored; what is behind them goes again.
    A refusal by the chip for a block (address, a 0 bit to 1, memory) ends the write. Three messages in a row without a frame stored: the
    blocks that are left go the proven way, one short message each."""
    for a, data in blocks:
        if not LO <= a < HI or a % 64 or len(data) != 64: raise FlashError("bad block %#x" % a)
    done = stall = 0; STREAM_SEEN.clear()
    while done < len(blocks):
        part = blocks[done:done + per]
        try: st, n = ask_stream(link, part, k)
        except LinkError: st, n = "none", 0
        STREAM_SEEN[st] = STREAM_SEEN.get(st, 0) + 1; st = 6 if st == "none" else st
        n = min(n, len(part)); done += n; each(done)
        if st == 0 and n == len(part): stall = 0; continue
        if st in (2, 3, 4): raise FlashError("block %#x refused or failed: status %d" % (part[n][0], st))
        if st in (6, 8): calm(link)
        stall = 0 if n else stall + 1
        if stall >= 3: break
    if done < len(blocks):
        sync(link)
        for i, (a, data) in enumerate(blocks[done:], done + 1):
            if W(T.read_at(link, a))[:64] != data: program_quick(link, a, data)
            each(i)
AHEAD, GROUP = 8, 256
RETRY = 0x5A05, 0x5A08        # damaged on the way; or (FLASH18, which answers before it stores) a block before this one was not stored, and this one neither
def program_ahead(link, blocks, each=lambda n: None):
    """Many quick blocks without waiting for each answer. The Tempest takes the next USB packet only when it has used up the last one, so
    blocks sent ahead wait in the computer. Up to AHEAD are on their way; after every GROUP all answers must be there. If one is missing or
    bad, it is not certain whose it was: the whole group is read back and what is wrong is written again, one block at a time.
    The same when the chip says that a block was not stored (5A08): once more for those blocks; the check at the end of write() has the last word."""
    for a, data in blocks:
        if not LO <= a < HI or a % 64 or len(data) != 64: raise FlashError("bad block %#x" % a)
    for g in range(0, len(blocks), GROUP):
        part = blocks[g:g + GROUP]; sent = done = st = word = 0; link.clear()
        try:
            while done < len(part) and not st:
                while sent < len(part) and sent - done < AHEAD: link.post(0x58, quick_block(*part[sent])); sent += 1
                st, word, left = quick_answer(link.reply(1.5)); done += not st; each(g + done)
        except LinkError: st = 1
        if not st: continue
        try:
            while True: link.reply(0.5)                              # what is still on its way
        except LinkError: pass
        if st == 4 and word not in RETRY: raise FlashError("a block near %#x was refused or failed: status %04X" % (part[done][0], word))
        sync(link)
        for k, (a, data) in enumerate(part, 1):
            if W(T.read_at(link, a))[:64] != data: program_quick(link, a, data)
            each(g + k)
def speed(link, n=256, clock=time.time):
    """Times n blocks one by one and n sent ahead, all with a wrong sum: the chip must call each one damaged, so nothing is written.
    -> (KB/s one by one, KB/s ahead). A real transfer adds the time for storing: by the datasheet about 3.8 ms a block up to the chip
    build FLASH17 (word by word), about 1 ms from FLASH18 on (the memory's write buffer), where it also overlaps with the next block's way in."""
    if not has_quick(link): raise FlashError("this firmware has no quick blocks (58h)")
    bad = quick_block(LO, [0xFFFF] * 64, 1); out = []
    for ahead in (1, AHEAD):
        link.clear(); sent = done = 0; t0 = clock()
        while done < n:
            while sent < n and sent - done < ahead: link.post(0x58, bad); sent += 1
            if quick_answer(link.reply(1.5))[:2] != (4, 0x5A05): raise FlashError("unexpected answer, stopped")
            done += 1
        out.append(n * 128 / 1000 / max(clock() - t0, 1e-6))
    sync(link); return tuple(out)
def read_speed(link, n=32, at=0x10000, clock=time.time):
    """Times n read commands (512 words each) of factory sound -> KB/s. Reads only."""
    t0 = clock(); T.dump(link, at, 512 * n, lambda b: None); return n * 1.024 / max(clock() - t0, 1e-6)
def putter(link):
    """The quickest way to write a block that this unit offers -> (function, description)."""
    if has_quick(link): r = program_quick, "one short message per block"
    elif has_fast(link): r = program_fast, "one message per block"
    else: r = program, "one message per 4 bits (relay Main OS)"
    sync(link); return r
def read(link, a, n):
    out, lead = [], a % 512; T.dump(link, a - lead, (lead + n + 511) // 512 * 512, lambda b: out.extend(W(b))); return out[lead:lead + n]
def load(d):
    lay = json.load(open(os.path.join(d, "layout.json"))); parts = []
    for k in ("audio", "list"):
        b = open(os.path.join(d, k + ".bin"), "rb").read()
        if hashlib.sha256(b).hexdigest() != lay[k]["sha256"]: raise FlashError("%s.bin does not match layout.json" % k)
        w = W(b); w += [0xFFFF] * (-len(w) % 64); parts.append((lay[k]["address"], w))
        if not LO <= lay[k]["address"] or lay[k]["address"] + len(w) > HI: raise FlashError("%s is outside the allowed area" % k)
    return parts
def check_plain(link, parts): return [(a + i, x, y) for a, w in parts for i, (x, y) in enumerate(zip(w, read(link, a, len(w)))) if x != y]
def model(words, k):
    """The sums operation k (1-7) of the chip gives for these words: a flat list of pairs (A, B), one pair per 8 << k words."""
    n = 8 << k; out = []
    for i in range(0, len(words) - n + 1, n):
        a = b = 0
        for w in words[i:i + n]: a = (a + w) & 0xFFFF; b = (b + a) & 0xFFFF
        out += [a, b]
    return out
def sums(link, a, k):
    """256 pairs of sums from the chip (FLASH17 on), each over 8 << k words, from a on. a: a multiple of 32 * (8 << k)."""
    if not 1 <= k <= 7 or a % (32 * (8 << k)): raise ValueError("sums: operation %d at %#x" % (k, a))
    T.set_address(link, k << 28 | a); return W(T.read_message(link))
def joined(pairs, n):
    """Pairs over n words each -> pairs over 2n words: A = A1 + A2, B = B1 + B2 + n * A1."""
    return [x for i in range(0, len(pairs) - 3, 4) for x in ((pairs[i] + pairs[i + 2]) & 0xFFFF, (pairs[i + 1] + pairs[i + 3] + n * pairs[i]) & 0xFFFF)]
settle = lambda: time.sleep(1.5)                           # (a test replaces it)
SLOWEST = 0.5                                              # seconds one answer of sums may take: the Tempest waits for the chip that long, pads and screen with it
def sum_sizes(link, at=0x10000, clock=time.time, most=7, slowest=None):
    """Which sums the unit answers, tried on the factory list (read only): -> (largest operation that works or 0, [(k, seconds)]).
    Operation 1 is compared with a plain read, each larger one with the one before it. A unit without the operation sends other words.
    A larger operation whose answer takes longer than slowest (None: SLOWEST, 0: any time) is timed but not used."""
    slowest = SLOWEST if slowest is None else slowest
    try:
        plain = W(T.read_at(link, at)) + W(T.read_at(link, at + 512)); prev = sums(link, at, 1)
        if prev[:128] != model(plain, 1): return 0, []
    except LinkError: return 0, []
    best, times = 1, []
    for k in range(2, most + 1):
        t0 = clock()
        try: now = sums(link, at, k)
        except LinkError: settle(); break                 # too much for one answer: the chip may still be sending
        if now[:256] != joined(prev, 8 << k - 1): break
        times.append((k, clock() - t0)); prev = now
        if slowest and times[-1][1] > slowest: break
        best = k
    sync(link); return best, times
def check(link, parts, k=None):
    """Words that are not as wanted: [(address, wanted, found)]. With sums from the chip where it has them (k: the largest
    operation to use, None = find out), read in full where they differ or where a piece is too small or not aligned."""
    if k is None:
        k = getattr(link, "sum_size", None)
        if k is None:
            k = sum_sizes(link)[0]
            try: link.sum_size = k                         # asked once per connection
            except AttributeError: pass
    if not k: return check_plain(link, parts)
    bad = []
    for a, w in parts:
        x, end = a, a + len(w)
        while x < end:
            use = next((j for j in range(k, 0, -1) if x % (32 * (8 << j)) == 0 and x + 32 * (8 << j) <= end), 0)
            if not use:                                    # not aligned, or less than one block of sums left: read it
                n = min(end, (x | 511) + 1) - x; bad += check_plain(link, [(x, w[x - a:x - a + n])]); x += n; continue
            blk = 32 * (8 << use); m = min(8, (end - x) // blk)
            if m == 8 and use < k and x % (2 * blk): m = 7  # an odd number of blocks leaves x on the boundary of the next larger size
            n = m * blk; want = model(w[x - a:x - a + n], use)
            try: ok = sums(link, x, use)[:len(want)] == want
            except LinkError: ok = False
            if not ok: sync(link); bad += check_plain(link, [(x, w[x - a:x - a + n])])
            x += n
    if any(True for _ in parts): sync(link)                # leave the pointer as a plain one
    return bad
def write(link, parts, say=print, have=None):
    """have: {address of a part: its present words}, when the caller has just read them."""
    d = identify(link); show(d); why = writable(d)
    if why: raise FlashError("not writing: " + "; ".join(why))
    blocks = [(a + i, w[i:i + 64]) for a, w in parts for i in range(0, len(w), 64)]; head = parts[-1][0]
    blocks = [b for b in blocks if b[0] != head] + [b for b in blocks if b[0] == head]     # list header last
    have = have or {a: read(link, a, len(w)) for a, w in parts}; todo = []
    for a, data in blocks:
        base = next(p for p, w in parts if p <= a < p + len(w)); now = have[base][a - base:a - base + 64]
        if now == data: continue
        if any(x & y != y for x, y in zip(now, data)): raise FlashError("%#x is not blank; nothing written" % a)
        todo.append((a, data))
    put, how = putter(link)
    say("%d blocks to write, %d already right, %s" % (len(todo), len(blocks) - len(todo), how)); t0 = time.time()
    if put is program_quick and hasattr(link, "post"):               # all but the first block of the list, which comes last
        ahead = [b for b in todo if b[0] != head]; tick = lambda n: n % 200 == 0 and say("%d of %d blocks, %.0f s" % (n, len(todo), time.time() - t0))
        if ahead and has_stream(link): say("frames: %d blocks to a session, %d to a message" % (STREAM_K, STREAM_N)); sync(link); program_stream(link, ahead, tick); say("frame messages by answer: %s" % ", ".join("%s: %d" % (("stored" if st == 0 else "no answer" if st == "none" else "status %d" % st), n) for st, n in sorted(STREAM_SEEN.items(), key=str)))
        else: program_ahead(link, ahead, tick)
    else: ahead = []
    for n, (a, data) in enumerate(todo[len(ahead):], 1 + len(ahead)):
        if a == head:
            bad = [x for x in check(link, parts) if not head <= x[0] < head + 64]
            if bad: raise FlashError("%d words wrong before the last step, first %#x; second bank left off" % (len(bad), bad[0][0]))
        put(link, a, data)
        if n % 20 == 0 or n == len(todo): say("%d of %d blocks, %.0f s" % (n, len(todo), time.time() - t0))
    whole = any(a == head for a, _ in todo)                        # everything was read back just before the last block
    bad = check(link, [(head, parts[-1][1])] if whole else parts)
    if bad: raise FlashError("%d words wrong, first %#x" % (len(bad), bad[0][0]))
def disable(link):
    sync(link); now = read(link, LO, 64)
    if now[0] == 0: return
    if now[:2] != [0x6142, 0x6B6E]: raise FlashError("no second bank found at %#x" % LO)
    program(link, LO, [0] + now[1:])
def backup_problem(path):
    """Why `path` is not a verified copy of the whole chip, or None."""
    if not path or not os.path.isfile(path) or os.path.getsize(path) != 2 * SIZE: return "a full 64 MB dump of the chip is needed as a backup"
    s = hashlib.sha256(open(path, "rb").read()).hexdigest(); sums = os.path.join(os.path.dirname(path), "SHA256SUMS.txt")
    if not os.path.isfile(sums) or s + "  " + os.path.basename(path) not in open(sums).read(): return "the backup does not match its SHA256SUMS.txt"
def check_backup(ap, path):
    why = backup_problem(path)
    if why: ap.error("--write: " + why)
def main():
    ap = argparse.ArgumentParser(); g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--identify", action="store_true"); g.add_argument("--check"); g.add_argument("--write"); g.add_argument("--disable", action="store_true"); g.add_argument("--speed", action="store_true"); g.add_argument("--sums", action="store_true"); ap.add_argument("--backup"); a = ap.parse_args()
    if a.write: check_backup(ap, a.backup)
    link = T.MidiLink("Tempest", "Tempest")
    try:
        if a.identify: show(identify(link))
        if a.speed: print("blocks one by one %.1f KB/s, sent ahead %.1f KB/s (without the time for storing); reading %.1f KB/s; nothing written" % (*speed(link), read_speed(link)))
        if a.sums:
            best, times = sum_sizes(link)
            print("the chip does not add up its memory (FLASH17 or later is needed); checks read everything back" if not best else "sums over up to %d words in one answer (operation %d of 7); %s; nothing written" % (256 * (8 << best), best, ", ".join("op %d %.0f ms" % (k, 1000 * t) for k, t in times)))
        if a.disable: disable(link); print("second bank is off")
        if a.check: bad = check(link, load(a.check)); print("identical" if not bad else "%d words differ, first %#x" % (len(bad), bad[0][0]))
        if a.write: write(link, load(a.write)); print("written and read back correctly")
    except (FlashError, LinkError) as e: sys.exit("STOPPED: %s" % e)
if __name__ == "__main__": main()

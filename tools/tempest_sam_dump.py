#!/usr/bin/env python3
"""Read memory on the Tempest's SAM3716 bus over USB MIDI. Needs this project's firmware on the Tempest, or one of its
earlier steps with the read command (analysis/firmware/README.md). Read-only: it sends only the read requests.

  --link-test                 check the relay Main OS answers; one read attempt, no retries
  --probe                     read 1 KB at word 0x10000 and look for the "Bank" header
  --start W --words N --out F dump N words from word address W (both multiples of 512)
Addresses are 16-bit word addresses. Needs mido + python-rtmidi, except as a library.
"""
import argparse, hashlib, itertools, os, queue, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tempest_sample_dump import unpack7
HDR, MSG = bytes([0xF0, 0x01, 0x28]), 512                 # words per reply
class LinkError(Exception): pass
REPLIES = (0x52, 0x54, 0x55, 0x57, 0x59, 0x5A)     # the command bytes of the answers our Main OS builds send: everything else that arrives is not for us.
                                                  # 5Ah is STREAM's answer; the first try on the unit failed only because it was missing here.
                                                  # 52h is FETCH's answer
FETCH, FETCHED, BLOCK, PACKED = 0x5D, 0x52, 64, 147  # the quick read (Main OS FETCH, build_fetch_patch.py): request, answer, words in a block, bytes of a block in the answer
FETCH_N, FETCH_AHEAD = 64, 2                       # blocks to a request (1 to 127); requests on their way before the first answer is in
settle = lambda: time.sleep(0.3)                   # after an answer that did not come whole: what was asked ahead is answered meanwhile (a test replaces it)
class MidiLink:
    def __init__(s, inp, outp):
        import mido
        s.mido, s.q = mido, queue.Queue()
        s.listen = None                                    # gets everything that is not SysEx: notes, clock, start, stop
        s.i = mido.open_input(inp, callback=lambda m: s.q.put(bytes([0xF0, *m.data, 0xF7])) if m.type == "sysex" else s.listen and s.listen(bytes(m.bytes())))
        s.o = mido.open_output(outp)
    def send(s, *b): s.o.send(s.mido.Message.from_bytes(b))
    def ask(s, cmd, timeout=2.0, extra=b""):
        s.clear(); s.post(cmd, extra)
        try: return s.reply(timeout)
        except LinkError: raise LinkError("no reply to %02X" % cmd)
    def clear(s):
        while not s.q.empty(): s.q.get_nowait()
    def post(s, cmd, extra=b""): s.o.send(s.mido.Message("sysex", data=[0x01, 0x28, cmd, *extra]))      # answers are fetched with reply()
    def reply(s, timeout=2.0):
        end = time.time() + timeout
        while (left := end - time.time()) > 0:
            try: r = s.q.get(timeout=left)
            except queue.Empty: break
            if r[:3] == HDR and r[3] in REPLIES: return r
        raise LinkError("no reply")
def has_fetch(link):
    """Does the Main OS read the quick way? Asked once per connection with a request for no blocks, which FETCH refuses with status 7;
    a Main OS without the command says nothing. Reads nothing."""
    k = getattr(link, "fetch", None)
    if k is None:
        try: r = link.ask(FETCH, 0.3, bytes(5)); k = len(r) == 11 and r[3] == FETCHED and r[4] == 7
        except LinkError: k = False
        try: link.fetch = k
        except AttributeError: pass
    return k
def fetch_request(a, n):
    """The bytes behind the command byte: n blocks of 64 words from word address a (a multiple of 64, all in one page of 64k words)."""
    if a % BLOCK or not 0 < n < 128 or (a & 0xFFFF) + BLOCK * n > 0x10000 or not 0 <= a < 1 << 32: raise ValueError("quick read of %d blocks at %#x" % (n, a))
    b = a // BLOCK; return bytes([b >> 21, b >> 14 & 127, b >> 7 & 127, b & 127, n])
_TOP = [int.from_bytes(bytes(0x80 if h >> q & 1 else 0 for q in range(7)), "big") for h in range(128)]      # the top bits of seven bytes, from the byte in front of them
def fetch_answer(r, a, n):
    """The bytes of n blocks from the answer to the request for word address a. LinkError when it is not whole, not right, or not the answer to that request."""
    if len(r) < 11 or r[:3] != HDR or r[3] != FETCHED or r[-1] != 0xF7: raise LinkError("unexpected reply %s" % r[:8].hex(" "))
    if r[4]: raise LinkError("quick read refused with status %d" % r[4])
    if r[5] != n or len(r) != 11 + PACKED * n: raise LinkError("quick read: %d bytes came for %d blocks" % (len(r), n))
    if max(r[1:-1]) > 127: raise LinkError("quick read: a status byte inside the answer")
    out = bytearray()
    for i in range(6, 6 + PACKED * n, PACKED):
        for k in range(i, i + 144, 8): out += (int.from_bytes(r[k + 1:k + 8], "big") | _TOP[r[k]]).to_bytes(7, "big")
        k = i + 144; out += bytes((r[k + 1] | (r[k] & 1) << 7, r[k + 2] | (r[k] & 2) << 6))
    seed = a // BLOCK; s1 = seed + sum(out); s2 = sum(itertools.accumulate(out, initial=seed)) - seed
    if bytes(r[-5:-1]) != bytes([s1 & 127, s1 >> 7 & 127, s2 & 127, s2 >> 7 & 127]): raise LinkError("quick read: the sums do not match")
    return bytes(out)
def fetch_many(link, reqs, tries=5):
    """[(word address, blocks)] -> [bytes]. Requests go FETCH_AHEAD ahead of the answers. One that fails is asked again, and those behind it with it."""
    out, sent, fails = [], 0, 0; link.clear()
    while len(out) < len(reqs):
        while sent < len(reqs) and sent - len(out) < FETCH_AHEAD: link.post(FETCH, fetch_request(*reqs[sent])); sent += 1
        try: out.append(fetch_answer(link.reply(2.0), *reqs[len(out)])); fails = 0
        except LinkError:
            fails += 1
            if fails >= tries: raise
            settle(); link.clear(); sent = len(out)
    return out
def set_address(link, a):
    for k in range(28, -4, -4):
        r = link.ask(0x30 | a >> k & 15)
        if r != HDR + bytes([0x54, 0, 0xF7]): raise LinkError("address step refused: %s" % r.hex(" "))
def read_message(link):
    r = link.ask(0x53)
    if r[3] == 0x54: raise LinkError("the SAM did not answer (is the READ SAM firmware installed?)")
    if len(r) != 5 + 8 * 147:                              # 1024 bytes, last 7-in-8 group zero-padded
        raise LinkError("short reply, %d bytes" % len(r))
    return unpack7(r[4:-1], 1024)
def read_at(link, a, tries=5):
    for t in range(tries):
        try: set_address(link, a); return read_message(link)
        except LinkError:
            if t == tries - 1: raise
            time.sleep(0.05)
def dump(link, start, words, write, progress=lambda done: None):
    """Read in order. At each page end the last message is read again at its explicit address, so a
    lost or repeated request inside the page is noticed; the page is then read again."""
    if start % MSG or words % MSG: raise ValueError("start and length must be multiples of 512 words")
    a, end, redone = start, start + words, 0
    while has_fetch(link) and a < end:                     # the quick way, a page at a time: every request carries its address, and the answer's sums hold it
        stop = min(end, (a | 0xFFFF) + 1)
        try: page = fetch_many(link, [(w, min(FETCH_N, (stop - w) // BLOCK)) for w in range(a, stop, BLOCK * FETCH_N)])
        except LinkError: link.fetch = False; settle(); link.clear(); break      # the rest the proven way
        write(b"".join(page)); a = stop; progress(a - start)
    while a < end:
        stop = min(end, (a | 0xFFFF) + 1)
        for t in range(5):
            page, fresh = [], True
            for w in range(a, stop, MSG):
                try:
                    if fresh: set_address(link, w); fresh = False
                    page.append(read_message(link))
                except LinkError: page.append(read_at(link, w)); fresh = True
            if page[-1] == read_at(link, stop - MSG): break
            redone += 1
        else: raise LinkError("page at %#x never read back consistently" % a)
        write(b"".join(page)); a = stop; progress(a - start)
    return redone
def link_test(link):
    """-> (relay answers, SAM firmware can read). With the stock SAM firmware expect (True, False)."""
    try: set_address(link, 0x10000)
    except LinkError as e: print("relay:", e); return False, False
    r = link.ask(0x53, 5.0); return True, r[3] == 0x55
def main():
    ap = argparse.ArgumentParser(); n = lambda s: int(s, 0)
    ap.add_argument("--in", dest="inp", default="Tempest"); ap.add_argument("--port-out", default="Tempest")
    ap.add_argument("--probe", action="store_true"); ap.add_argument("--link-test", action="store_true"); ap.add_argument("--start", type=n); ap.add_argument("--words", type=n); ap.add_argument("--out")
    a = ap.parse_args(); link = MidiLink(a.inp, a.port_out)
    if a.link_test:
        relay, reader = link_test(link); print("relay Main OS answers:", "YES" if relay else "no"); print("SAM read firmware installed:", "YES" if reader else "no"); return
    if a.probe:
        d = read_at(link, 0x10000); print(d[:64].hex(" ")); print("same on a second read:", d == read_at(link, 0x10000))
        print('"Bank" header at 0x10000:', "YES" if d[:4] == b"Bank" else "no"); return
    if None in (a.start, a.words, a.out): ap.error("give --probe, or --start, --words and --out")
    if os.path.exists(a.out): ap.error("%s exists; choose a new name" % a.out)
    h, t0 = hashlib.sha256(), time.time()
    with open(a.out, "xb") as f:
        redone = dump(link, a.start, a.words, lambda b: (f.write(b), h.update(b)), lambda d: print("%#x of %#x words, %.0f s" % (d, a.words, time.time() - t0), flush=True))
    print("sha256", h.hexdigest(), "pages re-read:", redone)
if __name__ == "__main__": main()

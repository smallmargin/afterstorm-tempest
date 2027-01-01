#!/usr/bin/env python3
"""Tempest Sample Manager: the sounds of the Tempest in one window. Built on tools/tempest_sounds.py.

  manager.py [--demo] [--data DIR] [--port N] [--no-browser]        without --port always the same address, so the browser remembers settings
--demo works on a Tempest that exists only in memory and starts with what the real one holds.
The window is a web page served on this computer only (127.0.0.1, with a key that changes at every start). Nothing goes online.

A new owner gets the window of the first start (first.py) until the three things it needs are there: the names from DSI's official
update, the patched firmware on the Tempest, and a full copy of its sample memory.

Rules: only one thing talks to the Tempest at a time. No sound is written without a verified copy of the whole sample memory
on this computer, and only what the page shows under "To send". Everything written is kept in DATA/sent, everything read in DATA/read,
everything recorded in DATA/takes.
"""
import argparse, array, collections, glob, hashlib, http.server, io, itertools, json, os, queue, re, secrets, signal, struct, sys, tempfile, threading, time, traceback, urllib.error, urllib.parse, urllib.request, webbrowser, zipfile, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); sys.path[:0] = [HERE, os.path.dirname(HERE)]
import first, recorder as R, tempest_audio as A, tempest_bank, tempest_make_userbank as U, tempest_sam_flash as F, tempest_sounds as S
MINE = os.path.join(HERE, "project.json")                # only in the makers' working copy: where its own copies of a sample memory and of the main system lie. For everyone else: DATA/safety, made by first.py
mine = json.load(open(MINE)) if os.path.isfile(MINE) else {}; FULL, NAMES, OLD = (os.path.join(ROOT, mine[k]) if k in mine else os.path.join(HERE, ".none") for k in ("full", "names", "old"))
SECONDS = dict(frames=0.0021, blocks=0.0053, slow=0.061)   # per 64-word block, measured on the unit: frames (STREAM with FLASH19: 6,654 blocks with the end check in 14 s),
                                                           # block messages (24 KB/s), and address by address with the oldest pair
LONGEST, SHOWN = 60 * 60 * A.RATE, S.NLEN * 2 - 2
Problem = first.Problem
FAULTS = (*first.Jobs.faults, R.RecordError, F.FlashError, F.LinkError, S.ListError, A.AudioError)
def wav(pcm):
    b = array.array("H", pcm).tobytes(); return b"RIFF" + struct.pack("<I", 36 + len(b)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, A.RATE, 2 * A.RATE, 2, 16) + b"data" + struct.pack("<I", len(b)) + b
def peaks(pcm, n=900):
    s = array.array("h", array.array("H", pcm).tobytes()); step = max(1, len(s) / n); out = []
    for k in range(min(n, len(s))): p = s[int(k * step):max(int(k * step) + 1, int((k + 1) * step))]; out += [min(p), max(p)]
    return out
def number(i): return "%d" % (i + 1)
class Store:
    """Everything known about the audio on the chip without asking it: kept copies of what was written or read."""
    def __init__(s, *dirs): s.dirs, s.parts = dirs, None
    def load(s):
        s.parts = {}
        for d in s.dirs:
            for f in glob.glob(os.path.join(glob.escape(d), "**", "*_*.bin"), recursive=True):
                m = re.fullmatch(r"\d+_([0-9A-Fa-f]{7})\.bin", os.path.basename(f))
                if m: s.parts[int(m[1], 16), os.path.getsize(f) // 2] = f
            for f in glob.glob(os.path.join(glob.escape(d), "**", "audio.bin"), recursive=True):
                try: at = json.load(open(os.path.join(os.path.dirname(f), "layout.json")))["audio"]["address"]
                except (OSError, ValueError, KeyError): continue
                s.parts[at, os.path.getsize(f) // 2] = f
    def get(s, a, n):
        """The newest kept copy that holds all of a..a+n-1. None if a newer copy holds only a part of it: then the place was written again
        and what is there now is not known here. (An older copy can be of a batch that was given up, or of a block erased since.)"""
        if s.parts is None: s.load()
        age = lambda f: os.path.getmtime(f) if os.path.exists(f) else 0
        near = sorted(((age(f), at, words, f) for (at, words), f in s.parts.items() if at < a + n and a < at + words), reverse=True)
        if near and near[0][1] <= a and a + n <= near[0][1] + near[0][2]:
            _, at, words, f = near[0]
            with open(f, "rb") as h: h.seek(2 * (a - at)); return array.array("H", h.read(2 * n))
    def near(s, a, n):
        """Is there a kept copy of any part of a..a+n-1?"""
        if s.parts is None: s.load()
        return any(at < a + n and a < at + words for at, words in s.parts)
    def put(s, d, a, w):
        os.makedirs(d, exist_ok=True); f = os.path.join(d, "0_%07X.bin" % a)
        with open(f + ".tmp", "wb") as h: h.write(array.array("H", w).tobytes())
        os.replace(f + ".tmp", f); s.parts is None or s.parts.__setitem__((a, len(w)), f)
class Item:
    """One change that waits to be sent. kind: file, copy (of a sound on the Tempest), ref (from a backup), rename, remove, waves (repair of the factory waveforms), engines (names for the drum engines),
    pictures (the small pictures of all sounds for the waveform on the Tempest's Sample page)."""
    def __init__(s, kind, slot, name="", **k): s.id, s.kind, s.slot, s.name, s.start, s.end, s.pcm, s.source, s.ref, s.did, s.file = secrets.token_hex(4), kind, slot, name, 0.0, None, None, None, None, [], ""; s.cycle = s.level = s.exact = False; s.top = s.made = s.edges = s.loop = None; s.__dict__.update(k)
ABOUT = json.load(open(os.path.join(first.TOOLS, "patcher", "changes.json")))["title"]      # name and version of the whole
PIECES = 64                                                # most sounds one chop may give
class Manager(first.Jobs):
    faults, page = FAULTS, "page.html"
    def __init__(s, data, demo=False, connect=None, files=None):
        s.data, s.demo, s.items = data, demo, collections.OrderedDict(); s.copy_, s.named = files or owned(data)       # the full copy of the sample memory, and DSI's main system (for the names)
        os.makedirs(data, exist_ok=True); s.full = array.array("H", open(s.copy_, "rb").read()); s.bank = s.full[0x10000:F.LO]; s.called = tempest_bank.names(s.named); S.WIDTHS = tempest_bank.widths(s.named)
        s.store = Store(os.path.join(data, "sent"), os.path.join(data, "read"), os.path.join(data, "demo") if demo else OLD, OLD); s.make = connect or (s.demo_link if demo else s.midi_link)
        s.then = None; s.takes, s.slot, s.practice = 0, None, None; s.ear = R.Ear(); s.rec = R.Recorder(s.ear, s.input, s.play, s.taken); s.link = s.buzz = None; s.seen, s.keep = {}, False; s.entries, s.names, s.lists, s.used, s.quick = {}, {}, [], F.LO, None; s.pics, s.shows, s.untimed = {}, False, set(); s.pace = "blocks"; F.show = lambda d: None; super().__init__()
    # --- the Tempest -------------------------------------------------------------------------------------------------
    def midi_link(s):
        try: return F.T.MidiLink("Tempest", "Tempest")
        except ImportError: raise Problem("The MIDI library is missing. Install it with: pip install mido python-rtmidi")
        except (OSError, SystemExit, StopIteration, IndexError): raise Problem("No Tempest found. Is it switched on and connected by USB?")
    def demo_link(s):
        import demo
        page = lambda d: json.load(open(os.path.join(d, "layout.json"))).get("page") or 0
        kept = sorted((os.path.dirname(f) for f in glob.glob(os.path.join(OLD, mine.get("batches", ".none"), "*", "layout.json"))), key=page); first = os.path.join(OLD, mine.get("first", ".none")); return demo.DemoLink(s.full, ([first] if os.path.isdir(first) else []) + kept)
    def input(s):
        if not s.demo: return R.Source()
        import demo
        s.practice = demo.Practice(); return s.practice
    def rd(s, a, n):
        """Words from the chip. What was read once over this connection is kept (up to 64K words a read, 4M in all) until a block
        is written into one of its pages; every write goes through watch() below, so the kept words are what the chip holds."""
        w = s.seen.get((a, n))
        if w is None:
            w = array.array("H", F.read(s.link, a, n))
            if s.keep and n <= 0x10000 and sum(map(len, s.seen.values())) + n <= 0x400000: s.seen[a, n] = w
        return w.tolist()
    def watch(s, link):
        """Kept reads stay true: forget a page when a block for it goes to the Tempest, and everything at a message this does not know."""
        s.seen, s.keep = {}, True
        def note(cmd, extra):
            if cmd & 0xF0 == 0x30 or cmd in (0x53, F.T.FETCH): return          # these only read
            e = bytes(extra); b = b"".join(bytes(x | (g[0] >> k & 1) << 7 for k, x in enumerate(g[1:])) for g in (e[i:i + 8] for i in range(0, min(len(e), 8), 8)))       # the first group holds the address
            page = int.from_bytes(b[:3], "big") * 64 >> 16 if cmd == 0x58 and len(b) >= 3 else int.from_bytes(b[:4], "big") >> 16 if cmd == 0x56 and len(b) >= 4 else None
            if page is None: s.seen.clear()
            else:
                for k in [k for k in s.seen if k[0] >> 16 <= page <= k[0] + k[1] - 1 >> 16]: del s.seen[k]
        for name in ("ask", "post"):
            f = getattr(link, name, None)
            if f: setattr(link, name, (lambda f, name: lambda cmd, *a, **k: (note(cmd, k.get("extra", a[-1] if a and isinstance(a[-1], (bytes, bytearray)) else b"")), f(cmd, *a, **k))[1])(f, name))
    def refresh(s):
        lists = S.chain(s.rd); live = [p for p, ok, _ in lists if ok]; e = S.entries(s.rd, live[-1])[0] if live else {}; n = S.names(s.rd, live[-1])[0] if live else {}; used = S.used_end(s.rd, lists)
        pc = S.pictures(s.rd, live[-1]) if live else {}; shows = S.serves(s.rd); old = S.untimed(s.rd, e, pc) if shows else set()
        with s.lock: s.lists, s.entries, s.names, s.used, s.pics, s.shows, s.untimed = lists, e, n, used, pc, shows, old; s.version += 1
    def need_link(s):
        if not s.link: raise Problem("The Tempest is not connected.")
    def connect(s):
        s.disconnect(); s.say("Looking for the Tempest"); link = s.make()
        try:
            F.sync(link); s.ear.__init__(); link.listen = s.ear; s.link = link; s.watch(link); s.quick = F.has_quick(link); s.keep = bool(s.quick); s.pace = "frames" if s.quick and F.has_stream(link) else "blocks" if s.quick else "slow"       # (blocks written nibble by nibble, with the oldest main system, are not seen by watch(): nothing is kept then)
            s.say("Reading the list of sounds"); s.refresh(); F.sync(link)
        except BaseException: s.link = None; s.close(link); raise
        with s.lock: s.version += 1
    def disconnect(s):
        link, s.link = s.link, None; s.close(link); s.seen = {}
        with s.lock: s.entries, s.names, s.lists, s.used, s.pics, s.shows, s.untimed = {}, {}, [], F.LO, {}, False, set(); s.version += 1
    @staticmethod
    def close(link):
        for p in ("inp", "outp", "i", "o"):
            try: getattr(link, p).close()
            except Exception: pass
    # --- one job at a time: Jobs in first.py -------------------------------------------------------------------------
    def say(s, text, done=0, total=0):
        m = re.match(r"(\d+) of (\d+) blocks", text)
        if m: done, total, text = int(m[1]), int(m[2]), "Writing to the Tempest"
        elif " blocks to write, " in text: text = "Writing to the Tempest"
        with s.lock:
            if s.job: s.job.update(text=text, done=done, total=total)
    # --- what is on the chip -----------------------------------------------------------------------------------------
    def where(s, i):
        if not isinstance(i, int) or not 0 <= i < S.COUNT: raise Problem("Numbers go from 1 to %d." % S.COUNT)
        r = s.entries.get(i) or (S.factory(s.bank, i) if i < S.FACTORY else None)
        return (r, *S.place(r)) if r else None
    def label(s, i):
        """The name as the Tempest shows it."""
        return s.names.get(i) or (s.called[i] if i < S.FACTORY else "User %d" % (i - S.FACTORY + 1))
    def broken(s):
        """Factory waveforms that buzz and are neither repaired, replaced nor waiting for something else."""
        if s.buzz is None: s.buzz = {i: S.closed(s.bank, i) for i in S.WAVES}
        busy = {x.slot for x in s.items.values()}; return [i for i, x in s.buzz.items() if x and i not in s.entries and i not in busy]
    def mended(s, i):
        x = s.buzz and s.buzz.get(i); r = s.entries.get(i)
        if not x or not r: return False
        st, lo, en = S.place(r); return st >= F.LO and en - st + 1 == len(x.pcm) and lo - st == x.loop and not s.names.get(i)
    def state(s):
        with s.lock:
            slots = []; buzz = len(s.broken())
            for i in range(S.COUNT):
                w = s.where(i); own = i in s.entries
                if w: r, st, lo, en = w; one = S.once(r); slots.append(dict(slot=i, name=s.label(i), factory=s.called[i] if i < S.FACTORY else None, own=own, seconds=round(((lo if one else en + 1) - st) / A.RATE, 3), looped=not one, bytes=2 * (en - st + 1), borrowed=own and st < F.LO, mended=own and s.mended(i), empty=st >= en - 1))
                else: slots.append(dict(slot=i, name="", own=False, seconds=0, empty=True))
                if i in S.ENGINES: slots[-1].update(engine=S.ENGINES[i], name=slots[-1]["name"] if w else s.names.get(i) or S.ENGINES[i])
                elif i in S.KEPT and not own: slots[-1].update(kept=True)
            last = None                                          # sounds that lie wholly inside another own one's audio take no room of their own
            for st, _, i, en in sorted((st, -en, i, en) for i in s.entries for _, st, _, en in [s.where(i)] if st >= F.LO):
                if last and en <= last[0]: slots[i]["shares"] = last[1]
                else: last = en, i
            return dict(version=s.version, about=ABOUT, demo=s.demo, connected=bool(s.link), quick=s.quick, slots=slots, items=[s.show(x) for x in s.items.values()], used=s.used - F.LO, size=F.HI - F.LO, changes=sum(ok for _, ok, _ in s.lists), job=s.job, cost=s.cost(), rate=A.RATE, factory=S.FACTORY, buzz=buzz, nopic=S.lacking(s.entries, s.pics, s.untimed) if s.shows and s.link else 0, oldpic=S.lacking(s.entries, s.pics, s.untimed) - S.lacking(s.entries, s.pics) if s.shows and s.link else 0, unnamed=sum(s.names.get(i) != n for i, n in S.ENGINES.items() if i not in s.entries))
    def then_too(s, r):
        """Was this sound of the owner's on the Tempest already, the same in every setting and place, when the full copy was made?"""
        if s.then is None:
            rd = lambda a, n: s.full[a:a + n].tolist() if a + n <= len(s.full) else [0xFFFF] * n
            try: live = [p for p, ok, _ in S.chain(rd) if ok]; s.then = {tuple(S.moved(x, 0)) for x in S.entries(rd, live[-1])[0].values()} if live else set()
            except (S.ListError, IndexError): s.then = set()
        try: return tuple(S.moved(r, 0)) in s.then
        except S.ListError: return False
    def audio(s, i, ask=False):
        """The samples of sound i, from this computer if they are known here; ask = read them from the Tempest otherwise."""
        w = s.where(i)
        if not w: raise Problem("There is no sound at %s." % number(i))
        r, st, lo, en = w; n = en - st + 1
        if st < F.LO: return s.full[st:st + n]
        known = s.store.get(st, n)
        if known is None and s.then_too(r) and not s.store.near(st, n): known = s.full[st:st + n]
        if known is not None and s.link and ask:           # is it still the same? the first and the last few samples decide
            if list(known[:64]) != s.rd(st, 64) or list(known[-64:]) != s.rd(en - 63, 64): known = None
        if known is None and ask:
            s.need_link(); got = array.array("H"); at = st
            while at <= en: k = min(16384, en + 1 - at); got.extend(s.rd(at, k)); at += k; s.say("Reading %s from the Tempest" % number(i), at - st, n)
            s.store.put(os.path.join(s.data, "read"), st, got); known = got
        return known
    def heard(s, i, pcm=None):
        """As the ear should get it: without the silent loop, or a looped sound repeated for a while."""
        r, st, lo, en = s.where(i); pcm = s.audio(i) if pcm is None else pcm
        if pcm is None: return None
        if S.once(r): return pcm[:lo - st]
        body, loop = pcm[:lo - st], pcm[lo - st:en - st]; return body + loop * max(1, int(1.5 * A.RATE) // max(1, len(loop)))
    def listen(s, x, whole=False):
        """What a waiting change will sound like; whole = before cutting."""
        if x.kind in ("rename", "remove", "waves", "engines", "pictures"): return None
        if whole: return s.heard(x.source) if x.kind == "copy" else x.pcm
        pcm = s.cut(x)[0]
        if pcm is None or not (x.cycle or x.loop is not None or isinstance(x.ref, S.Loop)): return pcm
        pcm, at = list(pcm), x.ref.loop if x.ref else s.sustained(x)[0].loop if x.loop is not None else 0; loop = pcm[at:-1]; return array.array("H", pcm[:at] + loop * max(3 if len(loop) < 5 * A.RATE else 2, int(1.5 * A.RATE) // len(loop)))
    # --- changes that wait ------------------------------------------------------------------------------------------
    def cut(s, x):
        if x.kind == "file":
            if x.cycle: return S.cycle(s.bank, x.pcm).pcm, []
            if x.loop is not None: y, did = s.sustained(x); return y.pcm, did
            if not x.level: return A.part(x.pcm, x.start, x.end, exact=x.exact)
            if not x.made or x.made[0] != (x.start, x.end): pcm, did = A.part(x.pcm, x.start, x.end); pcm, more = A.louder(pcm, x.top); x.made = (x.start, x.end), pcm, did + more
            return x.made[1:]
        if x.kind == "ref": return x.pcm, []
        src = s.heard(x.source)
        if src is None: return None, []
        r = s.where(x.source)[0]
        if not S.once(r):
            if x.start or x.end is not None: raise A.AudioError("%s is a looped sound; it can be used whole, but not cut" % number(x.source))
            return src, []
        return A.part(src, x.start, x.end, shared=x.end is None)
    def sustained(s, x):
        """A waiting file that repeats from x.loop on -> (Loop, list of what was changed)."""
        k = x.start, x.end, x.loop, x.level, x.exact
        if not x.made or x.made[0] != k:
            y, did = S.sustained(s.bank, x.pcm, x.start, x.end, x.loop, x.exact)
            if x.level: pcm, more = A.louder(array.array("H", y.pcm)); y, did = y._replace(pcm=list(pcm)), did + more
            x.made = k, y, did
        return x.made[1:]
    def show(s, x):
        try: pcm, did = s.cut(x) if x.kind in ("file", "copy", "ref") else (None, []); bad = None
        except A.AudioError as e: pcm, did, bad = None, [], str(e)
        if x.kind in ("file", "copy", "ref"): bad = bad or s.not_there(x.slot)
        whole = len(x.pcm) if x.pcm is not None else 0
        if x.kind == "copy": w = s.where(x.source); whole = (w[2] if S.once(w[0]) else w[3] + 1) - w[1] if w else 0
        return dict(id=x.id, kind=x.kind, slot=x.slot, name=x.name, start=x.start, end=x.end, seconds=round(len(pcm) / A.RATE, 3) if pcm is not None else 0, whole=round(whole / A.RATE, 3), did=x.did + did, bad=bad, source=x.source, file=x.file, cycle=x.cycle, level=x.level, exact=x.exact, loop=x.loop, bytes=0 if pcm is None else 2 * s.words_for(x, len(pcm)), short=x.kind == "file" and 8 <= whole <= 8192, long=bool(x.name) and x.slot is not None and S.shown(x.slot, x.name) != x.name, fits=S.shown(x.slot, x.name) if x.name and x.slot is not None else "")
    def words_for(s, x, n=None):
        """Words a waiting sound needs on the chip; none if it plays audio that is there already. n: its length, if known."""
        if x.kind == "ref": return 0 if isinstance(x.ref, S.Ref) else len(x.pcm)
        if x.kind != "file" and (x.kind != "copy" or x.end is None) or s.bad(x): return 0
        if n is None: n = len(x.pcm if x.kind == "file" and x.end is None and not x.start else s.cut(x)[0] or ())
        return -(-(n + 32) // 64) * 64
    def cost(s):
        words = sum(map(s.words_for, s.items.values()))
        if any(x.kind == "waves" for x in s.items.values()): words += len(s.broken()) * 160
        if any(x.kind == "pictures" for x in s.items.values()): words += S.lacking(s.entries, s.pics, s.untimed) * S.PICW
        if not s.items: return dict(bytes=0, seconds=0, room=True)
        page = 0x10000; end = -(-s.used // page) * page + 0x2000 + words; blocks = (words + 0x1000) // 64; return dict(bytes=2 * (end - s.used), seconds=round(blocks * SECONDS[s.pace]), room=end < F.HI)
    def bad(s, x):
        try: s.cut(x); return False
        except A.AudioError: return True
    def touch(s, x=None):
        with s.lock:
            if x: s.items[x.id] = x
            s.version += 1
        return x and s.show(x)
    def by_slot(s, i, but=None): return next((x for x in s.items.values() if x.slot == i and x.id != but), None)
    def free(s):
        taken = set(s.entries) | {x.slot for x in s.items.values()} | set(S.ENGINES) | set(S.KEPT); i = next((i for i in range(S.FACTORY, S.COUNT) if i not in taken), None)
        if i is None: raise Problem("All %d extra numbers are taken. Choose a number to replace." % (S.COUNT - S.FACTORY - len(S.ENGINES) - len(S.KEPT)))
        return i
    def not_there(s, i):
        """Why no sample can go on this number, or None."""
        if i in s.entries: return None
        if i in S.ENGINES: return "%s is the drum engine %s. Numbers %d to %d play the engines of the sample chip, no sample can go there." % (number(i), S.ENGINES[i], min(S.ENGINES) + 1, max(S.ENGINES) + 1)
        if i in S.KEPT: return "Numbers %d to %d take no sample in this version." % (min(S.KEPT) + 1, max(S.KEPT) + 1)
    def check_slot(s, i, but=None):
        if not isinstance(i, int) or not 0 <= i < S.COUNT: raise Problem("Numbers go from 1 to %d." % S.COUNT)
        if s.not_there(i): raise Problem(s.not_there(i))
        x = s.by_slot(i, but)
        if x and x.kind not in ("rename", "remove"): raise Problem("%s already waits to be sent: %s" % (number(i), x.name))
        if x: del s.items[x.id]
        return i
    def clean(s, name):
        name = re.sub(r" +", " ", S.letters(name)).strip()[:SHOWN]
        if not name: raise Problem("The name needs at least one ordinary letter or digit.")
        return name
    def add_file(s, title, body, slot=None):
        title = os.path.basename(title.replace("\\", "/")); base, ext = os.path.splitext(title); base = "" if base == title and title.startswith(".") else base
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "sound" + (ext if re.fullmatch(r"\.[A-Za-z0-9]{1,5}", ext) else ""))
            with open(p, "wb") as f: f.write(body)
            try: pcm, did = A.load(p)
            except A.AudioError: raise Problem("%s can't be read as a sound." % title)
        if len(pcm) > LONGEST or 2 * len(pcm) > F.SIZE: raise Problem("%s is too long." % title)
        if len(pcm) < A.SHORTEST: raise Problem("%s is empty." % title)
        with s.lock: x = Item("file", s.check_slot(slot) if slot is not None else s.free(), "", pcm=pcm, did=did, file=title); x.name = re.sub(r"[_ ]+", " ", S.letters(base)).strip()[:SHOWN] or "Sound %d" % (x.slot + 1); return s.touch(x)
    # --- recording the Tempest -----------------------------------------------------------------------------------------
    def play(s, note=36, channel=1, velocity=127, hold=.5):
        """Plays a pad over MIDI and lets go after `hold` seconds."""
        s.need_link(); link = s.link
        if s.practice: link.heard = s.practice.hit
        if not (0 <= note <= 127 and 1 <= channel <= 16 and 1 <= velocity <= 127 and 0 < hold <= 60): raise Problem("This pad can't be played.")
        if s.job and s.job["running"]: raise Problem("Please wait until this is finished: %s" % s.job["title"])
        def off():
            try: link.send(0x80 | channel - 1, note, 0)
            except Exception: pass                                                          # unplugged meanwhile
        try: link.send(0x90 | channel - 1, note, velocity)
        except (OSError, RuntimeError, ValueError): raise Problem("The Tempest does not take the note. Check the cable, then connect again.")
        t = threading.Timer(hold, off); t.daemon = True; t.start()
    def record(s, mode, slot=None, pad=None, **k):
        if slot is not None: s.check_slot(slot)
        if mode == "beat": s.need_link()
        s.slot = slot; s.rec.start(mode, pad, **k)
        if s.demo and mode == "beat": s.practice.press(k.get("steps", 16), s.ear)
    def taken(s, body, start, end, up):
        """A finished recording -> one waiting sound at full level; what was heard around it is still there, to move start and end to."""
        d = os.path.join(s.data, "takes"); os.makedirs(d, exist_ok=True); s.takes += 1; name = "Take %d" % s.takes
        with open(os.path.join(d, "%s %s.wav" % (time.strftime("%Y-%m-%d %H%M%S"), name.lower())), "wb") as f: f.write(body)
        with s.lock:
            slot, s.slot = s.slot, None; id = s.add_file(name + ".wav", body, slot if slot is not None and not s.by_slot(slot) else None)["id"]; x = s.items[id]
            x.start, x.end, x.level, x.made = start, end, True, None; x.did = ["recorded from the Tempest"] + (["raised by %.0f dB" % up] if up >= 1 else [])
            try: s.cut(x)
            except A.AudioError as e: s.drop(id); raise Problem(str(e))
            s.touch(x); return dict(id=id, slot=x.slot, name=x.name)
    def copy(s, source, slot=None):
        with s.lock:
            w = s.where(source)
            if not w: raise Problem("There is no sound at %s." % number(source))
            return s.touch(Item("copy", s.check_slot(slot) if slot is not None else s.free(), s.label(source), source=source))
    def edit(s, id, **k):
        with s.lock:
            x = s.items.get(id)
            if not x: raise Problem("This change is no longer there.")
            if "slot" in k and k["slot"] != x.slot:
                if x.kind in ("rename", "remove"): raise Problem("The number of a sound that is already on the Tempest can't be changed here.")
                x.slot = s.check_slot(k["slot"], id)
            if "cycle" in k and x.kind == "file":
                if k["cycle"] and not 8 <= len(x.pcm) <= 8192: raise Problem("One cycle of a wave has 8 to 8192 samples; this sound has %d." % len(x.pcm))
                x.cycle = bool(k["cycle"]); x.start, x.end, x.loop = 0.0, None, None
            if "level" in k and x.kind == "file": x.level, x.made = bool(k["level"]), None; x.exact = x.exact and not x.level
            if "exact" in k and x.kind == "file" and not x.cycle: x.exact, x.made = bool(k["exact"]), None; x.level = x.level and not x.exact; x.start = x.start if x.exact or not x.start else A.zero(x.pcm, round(x.start * A.RATE)) / A.RATE
            if "loop" in k and x.kind == "file" and not x.cycle:
                old, x.loop = x.loop, None if k["loop"] is None else max(x.start, float(k["loop"]))
                try: s.cut(x)
                except A.AudioError as e: x.loop = old; raise Problem(str(e)[0].upper() + str(e)[1:] + ".")
            if "name" in k: x.name = s.clean(k["name"])
            if ("start" in k or "end" in k) and x.kind in ("file", "copy"):
                a, b = k.get("start", x.start), k.get("end", x.end); a = max(0.0, float(a or 0)); b = None if b is None else float(b); old = x.start, x.end, x.loop; x.start, x.end = a, b
                if "start" in k and a and not x.cycle and not x.exact:             # the marker goes where the sound will really start: a quiet point close by
                    src = x.pcm if x.kind == "file" else s.heard(x.source)
                    if src is not None: x.start = a = A.zero(src, round(a * A.RATE)) / A.RATE
                if x.loop is not None: x.loop = max(a, x.loop) if x.loop < (len(x.pcm) / A.RATE if b is None else b) else a          # cut away: repeat all of it
                try: s.cut(x)
                except A.AudioError as e: x.start, x.end, x.loop = old; raise Problem(str(e)[0].upper() + str(e)[1:] + ".")
            return s.touch(x)
    def hits(s, id, sens):
        """Where a waiting file would be cut -> seconds from the start of the file; the last one is the end."""
        x = s.items.get(id)
        if not x or x.kind != "file" or x.cycle: raise Problem("Only a sound from a file can be chopped.")
        a, b = round(x.start * A.RATE), len(x.pcm) if x.end is None else min(len(x.pcm), round(x.end * A.RATE)); p = x.pcm[a:b]
        if not x.edges or x.edges[0] != (a, b): x.edges = (a, b), A.edges(p)
        return [(a + k) / A.RATE for k in A.hits(p, max(0.0, min(1.0, float(sens))), e=x.edges[1])][:PIECES + 1] + [b / A.RATE]
    def chop(s, id, sens):
        """One waiting file -> one waiting sound per hit, on numbers in a row."""
        t = s.hits(id, sens); cuts = [(a, b) for a, b in zip(t, t[1:]) if b - a >= A.SHORTEST / A.RATE]
        with s.lock:
            x = s.items.get(id); n = len(cuts)
            if not x: raise Problem("This change is no longer there.")
            if n < 2: raise Problem("Only one hit found. Ask for more pieces.")
            if n > PIECES: raise Problem("More than %d pieces. Ask for fewer." % PIECES)
            taken = set(s.entries) | {y.slot for y in s.items.values() if y is not x} | set(S.ENGINES) | set(S.KEPT); at = next((i for i in range(x.slot if x.slot >= S.FACTORY else S.FACTORY, S.COUNT - n + 1) if not taken & set(range(i, i + n))), None)
            if at is None: at = next((i for i in range(S.FACTORY, S.COUNT - n + 1) if not taken & set(range(i, i + n))), None)
            if at is None: raise Problem("There are no %d free numbers in a row." % n)
            top = max(abs(A.s16(v)) for v in A.part(x.pcm, x.start, x.end, exact=x.exact)[0]); order = list(s.items.values()); s.items.clear()
            for y in order:
                if y is not x: s.items[y.id] = y; continue
                for k, (a, b) in enumerate(cuts):
                    q = Item("file", at + k, s.clean("%s %d" % (x.name[:SHOWN - 3], k + 1)), pcm=x.pcm, did=list(x.did), file=x.file, level=x.level, exact=x.exact, top=top); q.start, q.end = round(a, 6), None if b >= len(x.pcm) / A.RATE else round(b, 6); s.items[q.id] = q
            s.version += 1
        return dict(pieces=n, first=at)
    def repair(s):
        with s.lock:
            if not s.broken(): raise Problem("There is nothing left to repair.")
            if any(x.kind == "waves" for x in s.items.values()): raise Problem("The repair already waits to be sent.")
            return s.touch(Item("waves", None, "Repaired waveforms"))
    def engines(s):
        """Put the names of the drum engines on the Tempest's display: names without a sound, in the list on the chip."""
        with s.lock:
            if any(x.kind == "engines" for x in s.items.values()): raise Problem("The names already wait to be sent.")
            if all(s.names.get(i) == n for i, n in S.ENGINES.items() if i not in s.entries): raise Problem("The Tempest already shows the names of the engines.")
            return s.touch(Item("engines", None, "Names of the drum engines"))
    def pictures(s):
        """Store a small picture of every sound that has none, or an old one that does not say how long the sound is, so that the Tempest can draw the waveform and the Length line on its Sample page."""
        with s.lock:
            if not s.shows: raise Problem("The sample chip's firmware on this Tempest does not hand out pictures yet (it needs FLASH20 or later).")
            if any(x.kind == "pictures" for x in s.items.values()): raise Problem("The pictures already wait to be sent.")
            if not S.lacking(s.entries, s.pics, s.untimed): raise Problem("Every sound has its picture already.")
            return s.touch(Item("pictures", None, "Waveform pictures"))
    def drop(s, id):
        with s.lock:
            for k in list(s.items) if id == "all" else [id]: s.items.pop(k, None)
            s.touch()
    def mark(s, kind, slot, name=""):
        with s.lock:
            if slot not in s.entries: raise Problem("%s is not one of your sounds." % number(slot))
            x = s.by_slot(slot)
            if x and x.kind not in ("rename", "remove"): raise Problem("%s already waits to be replaced." % number(slot))
            if x: del s.items[x.id]
            if kind == "rename":
                name = s.clean(name)
                if name == s.names.get(slot): s.touch(); return None
            return s.touch(Item(kind, slot, name or s.label(slot)))
    # --- jobs: send, undo, back up, restore --------------------------------------------------------------------------
    def safe_to_write(s):
        s.need_link(); s.say("Checking the safety copy of the chip"); why = F.backup_problem(s.copy_)
        if why: raise Problem("Nothing sent: %s." % why)
        for (a, n), w in [(k, w) for k, w in s.seen.items() if k[1] == 512 and not k[0] & 0xFFFF]:      # the first block of every list: has another program
            if array.array("H", F.read(s.link, a, n)) != w: s.seen.clear(); break                      # written since? Then nothing kept is trusted.
    def send(s, ids=None):
        """ids: the changes the window showed when it asked; nothing is sent if others wait by now."""
        with s.lock: items = list(s.items.values())
        if not items: raise Problem("There is nothing to send.")
        if ids is not None and {x.id for x in items} != set(ids): raise Problem("What waits under “To send” has changed since you were asked, so nothing was sent. Look at it, then press Send again.")
        s.safe_to_write(); s.refresh()
        for x in items:
            if x.kind in ("file", "copy", "ref") and s.not_there(x.slot): raise Problem("Nothing sent: " + s.not_there(x.slot))
        sounds, called, gone, pics = {}, {}, [], None
        for x in items:
            if x.kind == "remove": gone.append(x.slot); continue
            if x.kind == "pictures": pics = True; continue
            if x.kind == "waves": sounds.update({i: s.buzz[i] for i in s.broken()}); continue
            if x.kind == "engines": called.update({i: n for i, n in S.ENGINES.items() if i not in s.entries}); continue
            called[x.slot] = x.name or None
            if x.kind == "file": sounds[x.slot] = S.cycle(s.bank, x.pcm) if x.cycle else s.sustained(x)[0] if x.loop is not None else s.cut(x)[0]
            elif x.kind == "ref": sounds[x.slot] = x.ref or x.pcm
            elif x.kind == "copy":
                try: sounds[x.slot] = S.ref(s.rd, s.bank, s.entries, x.source, x.start, x.end)[0]
                except A.AudioError as e: raise Problem("%s: %s" % (number(x.slot), e))
        if pics: s.say("Making the pictures"); pics = S.missing(s.rd, s.bank, audio=lambda i: s.audio(i, True))
        s.say("Working out where everything goes"); p = S.plan(s.rd, sounds, s.bank, called=called, drop=gone, quick=s.quick, pics=pics)
        if p:
            prev, page, parts, info, have = p; d = os.path.join(s.data, "demo" if s.demo else "sent", time.strftime("%Y-%m-%d %H%M%S ") + "page %X" % page); n = 1; same = d
            while os.path.exists(d): n += 1; d = "%s (%d)" % (same, n)           # a second try within the same second
            S.keep(d, prev, page, parts, info); first.stored()
            S.apply(s.link, s.rd, prev, page, parts, s.say, have)
        with s.lock: [s.items.pop(x.id, None) for x in items]
        s.store.load(); s.say("Reading the new list"); s.refresh(); return dict(kind="sent", count=len(items), changed=bool(p))
    def undo(s): s.safe_to_write(); s.say("Switching back"); S.undo(s.link, s.rd); s.refresh(); return dict(kind="undone")
    def fetch(s, slot): s.need_link(); s.audio(slot, True); return dict(kind="fetched", slot=slot)
    def backups(s):
        out = []
        for f in sorted(glob.glob(os.path.join(glob.escape(s.data), "backups", "*.zip")), key=os.path.getmtime, reverse=True): out.append(dict(name=os.path.basename(f), bytes=os.path.getsize(f)))
        return out
    def backup(s):
        s.need_link(); s.refresh()
        if not s.entries: raise Problem("There are no sounds of your own to back up.")
        d = os.path.join(s.data, "backups"); os.makedirs(d, exist_ok=True); name = "Tempest sounds %s%s.zip" % ("DEMO " if s.demo else "", time.strftime("%Y-%m-%d %H%M%S")); sounds = []
        with zipfile.ZipFile(os.path.join(d, name + ".part"), "w", zipfile.ZIP_DEFLATED) as z:
            for i, r in sorted(s.entries.items()):
                pcm = s.audio(i, True); st, lo, en = S.place(r); called = s.names.get(i, ""); f = "%d%s.wav" % (i + 1, " " + re.sub(r"[^\w .+#&'-]", "_", called) if called else ""); b = wav(pcm); z.writestr(f, b)
                sounds.append(dict(number=i + 1, name=called, file=f, sha256=hashlib.sha256(b).hexdigest(), loop=lo - st, record=list(r), factory=st if st < F.LO else None))
            z.writestr("backup.json", json.dumps(dict(format=1, made=time.strftime("%Y-%m-%d %H:%M:%S"), sounds=sounds), indent=1))
        os.replace(os.path.join(d, name + ".part"), os.path.join(d, name)); return dict(kind="backup", name=name, count=len(sounds))
    @staticmethod
    def read_backup(f):
        """-> [(index, name, samples, Ref or None)], everything checked."""
        try:
            with zipfile.ZipFile(f) as z:
                if sum(i.file_size for i in z.infolist()) > 4 * F.SIZE: raise Problem("This backup is larger than the chip.")
                lay = json.loads(z.read("backup.json")); out = []
                if lay["format"] != 1: raise Problem("This backup was made by a newer version.")
                for x in lay["sounds"]:
                    b = z.read(x["file"]); i = x["number"] - 1; r = [int(v) & 0xFFFF for v in x["record"]]
                    if hashlib.sha256(b).hexdigest() != x["sha256"] or not 0 <= i < S.COUNT or len(r) != U.RLEN: raise Problem("The backup is damaged (sound %s)." % x["number"])
                    with tempfile.NamedTemporaryFile(suffix=".wav") as t: t.write(b); t.flush(); pcm = A.right(t.name)
                    st, lo, en = S.place(r)
                    if pcm is None or len(pcm) != en - st + 1 or (st < F.LO) != (x["factory"] is not None): raise Problem("The backup is damaged (sound %s)." % x["number"])
                    out.append((i, str(x["name"])[:SHOWN], pcm, S.Ref(tuple(r), st) if st < F.LO else None if S.once(r) else S.Loop(tuple(r), list(pcm), lo - st)))
                return out
        except (zipfile.BadZipFile, zlib.error, struct.error, LookupError, ValueError, TypeError, AttributeError, OSError, EOFError, RuntimeError): raise Problem("This is not a backup of the sample manager, or it is damaged.")
    def compare(s, f):
        """Puts everything that is missing or different under "To send"."""
        s.need_link(); s.refresh(); same, new = 0, []; sounds = s.read_backup(f)
        for k, (i, name, pcm, ref) in enumerate(sounds):
            s.say("Comparing with the Tempest", k, len(sounds)); r = s.entries.get(i); now = r and S.place(r)
            if r and now[2] - now[0] + 1 == len(pcm) and list(s.audio(i, True)) == list(pcm):
                if s.names.get(i, "") == S.cut(name) or not name: same += 1
                else: new.append(Item("rename", i, name))
            else: new.append(Item("ref", i, name, pcm=pcm, ref=ref, file=os.path.basename(getattr(f, "name", str(f)))))
        with s.lock:
            for x in new:
                y = s.by_slot(x.slot)
                if y: del s.items[y.id]
                s.items[x.id] = x
            s.version += 1
        return dict(kind="compared", same=same, different=len(new), extra=sorted(i + 1 for i in set(s.entries) - {x[0] for x in sounds}))
# --- the window ------------------------------------------------------------------------------------------------------
class Page(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"; m = key = None
    def log_message(s, *a): pass
    def send(s, body, kind="application/json", code=200, name=None):
        body = body if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode(); s.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")): s.send_header(k, v)
        if name: s.send_header("Content-Disposition", 'attachment; filename="%s"' % re.sub(r'[^\w .-]', "_", name))
        s.end_headers(); s.wfile.write(body)
    def ours(s, q):
        """Only this page may ask: right address (no DNS tricks), right key."""
        host = s.headers.get("Host", ""); key = s.headers.get("X-Key") or q.get("key", [""])[0]; port = s.server.server_address[1]
        return host in ("127.0.0.1:%d" % port, "localhost:%d" % port) and secrets.compare_digest(key.encode(), s.key.encode()) and s.headers.get("Origin") in (None, "http://" + host)
    def handle_one(s, body=None):
        u = urllib.parse.urlsplit(s.path); q = urllib.parse.parse_qs(u.query, keep_blank_values=True); m, one = s.m, lambda k: q[k][0]; setup = isinstance(m, first.Setup)
        if not s.ours(q): s.close_connection = True; return s.send(b"Open the sample manager again to get a new window.", "text/plain", 403)
        try:
            if body is None:
                if u.path == "/": return s.send(open(os.path.join(HERE, m.page), encoding="utf-8").read().replace("{{KEY}}", s.key).encode(), "text/html; charset=utf-8")
                if setup: return s.beginning(u.path, q)
                if u.path == "/api/state":
                    if q.get("have") == [str(m.version)]: return s.send(dict(version=m.version, job=m.job))
                    return s.send(m.state())
                if u.path in ("/api/peaks", "/api/wav"):
                    whole = "whole" in q
                    if "item" in q: x = m.items.get(one("item")); pcm = x and m.listen(x, whole)
                    else: pcm = m.heard(int(one("slot")))
                    if u.path == "/api/wav": return s.send(wav(pcm), "audio/wav") if pcm is not None else s.send(dict(error="unknown"), code=404)
                    return s.send(dict(peaks=peaks(pcm), seconds=len(pcm) / A.RATE) if pcm is not None else dict(peaks=None))
                if u.path == "/api/rec": return s.send(m.rec.report(int(q.get("have", ["0"])[0])))
                if u.path == "/api/inputs": return s.send(m.rec.inputs())
                if u.path == "/api/hits": return s.send(dict(hits=m.hits(one("item"), one("sens"))))
                if u.path == "/api/backups": return s.send(m.backups())
                if u.path == "/api/backup":
                    if one("name") not in [b["name"] for b in m.backups()]: raise Problem("This backup does not exist.")
                    return s.send(open(os.path.join(m.data, "backups", one("name")), "rb").read(), "application/zip", name=one("name"))
                return s.send(dict(error="not found"), code=404)
            if setup: return s.beginning(u.path, q, body)
            if u.path == "/api/file": return s.send(m.add_file(one("name"), body, int(one("slot")) if "slot" in q else None))
            if u.path == "/api/restore" and "name" not in q: return s.send(m.start("Comparing the backup", m.compare, io.BytesIO(body)))
            j = json.loads(body or b"{}"); jobs = {"/api/connect": ("Connecting", m.connect), "/api/send": ("Sending", m.send, j.get("ids") if isinstance(j, dict) else None), "/api/undo": ("Undoing the last change", m.undo), "/api/backup": ("Backing up", m.backup)}
            if u.path in jobs: return s.send(m.start(*jobs[u.path]))
            if u.path == "/api/firmware":                          # the window of the first start once more; this one waits behind it with everything under "To send"
                if m.demo: raise Problem("The practice Tempest has no firmware to change.")
                if m.job and m.job["running"]: raise Problem("Please wait until this is finished: %s" % m.job["title"])
                m.rec.close(); m.disconnect(); type(s).m = first.Setup(m.data, files=(m.copy_, m.named), back=m, **getattr(m, "tools", {})); return s.send({})
            if u.path == "/api/quit":
                if m.job and m.job["running"]: raise Problem("Please wait until this is finished: %s" % m.job["title"])
                threading.Thread(target=s.server.shutdown, daemon=True).start(); return s.send({})          # main() tidies up when the server has stopped
            if u.path == "/api/disconnect":
                if m.job and m.job["running"]: raise Problem("Please wait until this is finished: %s" % m.job["title"])
                m.disconnect(); return s.send({})
            if u.path == "/api/restore":
                if one("name") not in [b["name"] for b in m.backups()]: raise Problem("This backup does not exist.")
                return s.send(m.start("Comparing the backup", m.compare, os.path.join(m.data, "backups", one("name"))))
            if u.path == "/api/listen": m.rec.open(str(j["input"]), [int(c) for c in j["channels"]]) if j.get("input") else m.rec.close(); return s.send({})
            if u.path == "/api/record":
                pad = j.get("pad") and dict(note=int(j["pad"]["note"]), channel=int(j["pad"].get("channel", 1)), velocity=int(j["pad"].get("velocity", 127)), hold=float(j["pad"].get("hold", .5)))
                m.record(str(j["mode"]), None if j.get("slot") is None else int(j["slot"]), pad, steps=int(j.get("steps", 16)), most=float(j.get("most", 10))); return s.send({})
            if u.path == "/api/stop": m.rec.stop(); return s.send({})
            if u.path == "/api/fetch": return s.send(m.start("Reading a sound", m.fetch, int(j["slot"])))
            if u.path == "/api/copy": return s.send(m.copy(int(j["source"]), j.get("slot")))
            if u.path == "/api/edit": return s.send(m.edit(j.pop("id"), **{k: j[k] for k in ("slot", "name", "start", "end", "cycle", "level", "exact", "loop") if k in j}))
            if u.path == "/api/chop": return s.send(m.chop(j["id"], j.get("sens", .7)))
            if u.path == "/api/waves": return s.send(m.repair())
            if u.path == "/api/engines": return s.send(m.engines())
            if u.path == "/api/pictures": return s.send(m.pictures())
            if u.path == "/api/drop": m.drop(j["id"]); return s.send({})
            if u.path in ("/api/rename", "/api/remove"): return s.send(m.mark(u.path[5:], int(j["slot"]), j.get("name", "")) or {})
            return s.send(dict(error="not found"), code=404)
        except FAULTS as e: return s.send(dict(error=str(e)), code=400)
        except (KeyError, ValueError, TypeError, IndexError): return s.send(dict(error="This request makes no sense."), code=400)
        except (ConnectionError, TimeoutError): raise                        # the window is gone
        except Exception as e: traceback.print_exc(); return s.send(dict(error="Something unexpected went wrong in the program (%s: %s). Nothing was sent to the Tempest." % (type(e).__name__, e)), code=500)
    def beginning(s, path, q, body=None):
        """The window of the first start. Its last button opens the normal one at the same address."""
        m = s.m
        if path == "/api/quit" and body is not None:
            if m.job and m.job["running"]: raise Problem("Please wait until this is finished: %s" % m.job["title"])
            threading.Thread(target=s.server.shutdown, daemon=True).start(); return s.send({})
        if path == "/api/open" and body is not None:
            if m.job and m.job["running"] or not m.state()["ready"]: raise Problem("Not everything is ready yet.")
            new = m.back or Manager(m.data, False, getattr(m, "later", None), first.kept(m.data)); new.tools = dict(make=m.make, send=m.send); type(s).m = new; new.start("Connecting", new.connect); return s.send({})
        r = m.answer(path, q, body); return s.send(dict(error="not found"), code=404) if r is None else s.send(r, "application/zip" if isinstance(r, bytes) else "application/json")
    def do_GET(s): s.handle_one()
    def do_POST(s):
        n = s.headers.get("Content-Length", "")
        if not n.isdigit() or int(n) > 400_000_000: s.close_connection = True; return s.send(dict(error="This file is too large."), code=413)
        s.handle_one(s.rfile.read(int(n)))
def told(url):
    """The address as it is printed: without its key when the output is kept in a file (the application's log), so that a log passed on opens nothing."""
    return url.split("?")[0] + " (the key is not written here)" if os.environ.get("TEMPEST_LOG") else url
def home():
    """Where the manager keeps its things: in the project as before, for a new owner outside the program's folder, so that a newer version can replace that."""
    d = os.path.join(OLD, "manager"); return d if os.path.isdir(d) or os.path.isfile(FULL) else os.path.join(os.path.expanduser("~"), "Music", "Tempest Samples")
def owned(data):
    """The full copy of the sample memory and DSI's main system: the project's own, or what the first start made in DATA/safety."""
    return next((f for f in ((FULL, NAMES), first.kept(data)) if first.complete(f)), first.kept(data))
def serve(m, port=0):
    key = secrets.token_urlsafe(24); srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), type("P", (Page,), dict(m=m, key=key))); srv.daemon_threads = True
    return srv, "http://127.0.0.1:%d/?key=%s" % (srv.server_address[1], key)
def usual(m, demo):
    """The same port every time, so that the browser remembers what was allowed and set; another one if it is taken."""
    try: return serve(m, 47111 if demo else 47110)
    except OSError: return serve(m)
def alive(mark):
    """The address of the manager that wrote this mark file, if it still runs and answers; None otherwise."""
    try:
        j = json.load(open(mark)); os.kill(int(j["pid"]), 0); u = urllib.parse.urlsplit(j["url"]); key = urllib.parse.parse_qs(u.query)["key"][0]
        if u.hostname != "127.0.0.1": return None
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/state?have=-1" % u.port, headers={"X-Key": key}), timeout=3) as r: return j["url"] if r.status == 200 else None
    except (OSError, ValueError, KeyError, TypeError, IndexError): return None
def other(port):
    """Is the usual port held by a sample manager (one that left no mark here: an older one, or one with other data)?"""
    try: urllib.request.urlopen("http://127.0.0.1:%d/api/state" % port, timeout=3); return False
    except urllib.error.HTTPError as e: return e.code == 403 and b"Open the sample manager again" in e.read(200)
    except (OSError, ValueError): return False
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("--demo", action="store_true"); ap.add_argument("--port", type=int); ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--data", default=home()); a = ap.parse_args(); new = not first.complete(owned(a.data))
    if new and a.demo: sys.exit("The practice Tempest is filled with the sounds of yours. Start the sample manager without --demo first; it leads you through making the safety copy.")
    mark = os.path.join(a.data, "running-demo.json" if a.demo else "running.json"); there = alive(mark) if a.port is None else None
    if there:                                                  # one manager for one Tempest: show the window of the one that runs
        print("Tempest Sample Manager%s is running already: %s" % (" (demo)" if a.demo else "", told(there)), flush=True)
        if not a.no_browser: webbrowser.open(there)
        return
    if a.port is None and other(47111 if a.demo else 47110):   # two managers on one Tempest would get in each other's way
        sys.exit("A sample manager that was started earlier is still running, and its window cannot be opened from here. Stop that one first (Quit in its window, or ctrl-C in its Terminal window), then start again.")
    os.makedirs(a.data, exist_ok=True); m = first.Setup(a.data) if new else Manager(a.data, a.demo); srv, url = usual(m, a.demo) if a.port is None else serve(m, a.port)
    if a.port is None:
        fd = os.open(mark, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)                                   # the address holds the key: for this user only
        with os.fdopen(fd, "w") as f: json.dump(dict(pid=os.getpid(), url=url), f)
    None if new else m.start("Connecting", m.connect); print("Tempest Sample Manager%s: %s\nStop with Quit in the window, or ctrl-C here." % (" (demo)" if a.demo else "", told(url)), flush=True)
    if not a.no_browser: webbrowser.open(url)
    def term(*_): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, term)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally:
        m = srv.RequestHandlerClass.m                              # (the first start hands over to the normal window)
        if isinstance(m, Manager):
            try: m.rec.close()
            except Exception: pass
            m.disconnect()
        srv.server_close()
        try:
            if a.port is None and json.load(open(mark)).get("pid") == os.getpid(): os.remove(mark)
        except (OSError, ValueError): pass
        print("stopped", flush=True)
if __name__ == "__main__": main()

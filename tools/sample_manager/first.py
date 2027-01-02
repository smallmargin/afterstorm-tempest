"""The first start of the sample manager: what a new owner does once, step by step in the window (first.html).

1  DSI's official update (Main OS 1.5.0.2 and SAM 1.1). The names of the factory sounds come out of it, and the patched pair is made
   from it here (tools/patcher), with the official files kept for going back.
2  The patched pair goes to the Tempest, one file at a time, each started by the owner. Then the Tempest is asked whether both arrived:
   the program of the sample chip is read back and compared word for word.
3  A full copy of the sample memory comes from the Tempest to this computer. It goes on where it stopped, and it is checked: against the
   fingerprint of the known factory sounds, or by reading everything a second time. Without this copy the manager never writes to the sample memory.
All of it lies in DATA/safety. Later starts find it there and open the normal window; "Firmware..." there opens this one again, for a
newer version of the patch or for the way back to the official files. Nothing is sent before the owner presses a button.
"""
import array, contextlib, hashlib, io, itertools, json, os, queue, re, secrets, shutil, stat, subprocess, sys, tempfile, threading, time, traceback, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path[:0] = [TOOLS, os.path.join(TOOLS, "patcher")]
import patcher as P, tempest_sam_dump as T, tempest_sam_flash as F
PAGE, TOP = 0x10000, 0x2000000                             # words: one page; where the whole sample memory can be read from its first word on
FACTORY = "27ede9249e7c76b83a0443f30af2adad375573c3c5f165c8477cceaa9cb89601"    # words 10000h to A00000h: the factory sounds of a Tempest with SAM 1.1
PROGRAM = 0x400, 0x3F80                                    # the part of the sample chip's program that can be compared with the file
SLOWEST = 10_000                                           # bytes per second assumed when working out how long an update takes to go out
sha = lambda b: hashlib.sha256(b).hexdigest()
class Problem(Exception): """Something to tell the user."""
class NotSent(Problem): """Said before a byte of a firmware file went out: the Tempest is as it was."""
def background(work): threading.Thread(target=work, daemon=True).start()        # (the web page has no threads and calls turn() itself)
stored = lambda: None                                      # called when files must be safe before the Tempest is written; the web page waits here for the browser's storage
class Jobs:
    """One job at a time, on a thread of its own; the page asks how far it is."""
    faults = (Problem, P.PatchError, F.FlashError, F.LinkError, OSError)
    def __init__(s): s.lock, s.jobs, s.version, s.job, s.result, s.link = threading.RLock(), queue.Queue(), 1, None, None, None; background(s.work)
    def work(s):
        while True: s.turn(*s.jobs.get())
    def turn(s, what, args):
        error = None
        try: s.result = what(*args)
        except s.faults as e: error = str(e) or type(e).__name__
        except Exception as e: traceback.print_exc(); error = "Unexpected problem: %s: %s" % (type(e).__name__, e)
        if error and s.link and "answer" in error.lower(): error += " Check the cable, then connect again."
        with s.lock: s.job = dict(s.job, running=False, error=error, result=None if error else s.result); s.version += 1
    def start(s, title, what, *args):
        with s.lock:
            if s.job and s.job["running"]: raise Problem("Please wait until this is finished: %s" % s.job["title"])
            s.job = dict(id=secrets.token_hex(4), title=title, text="", done=0, total=0, running=True, error=None, began=time.time()); s.jobs.put((what, args)); return s.job
    def say(s, text, done=0, total=0):
        with s.lock:
            if s.job: s.job.update(text=text, done=done, total=total)
def kept(data): d = os.path.join(data, "safety"); return os.path.join(d, "sample_memory.bin"), os.path.join(d, "Tempest_Main_1.5.0.2.bin")
def complete(files): return all(os.path.isfile(f) for f in files)
@contextlib.contextmanager
def awake():
    """No sleep on a Mac while this runs. (A Mac that falls asleep seconds into an update does not get it across.)"""
    p = None
    if sys.platform == "darwin":
        try: p = subprocess.Popen(["/usr/bin/caffeinate", "-i", "-s", "-w", str(os.getpid())]); time.sleep(.3)
        except OSError: p = None
        if p is None or p.poll() is not None: raise NotSent("This Mac cannot be kept awake, so nothing was started.")
    try: yield
    finally:
        if p: p.terminate(); p.wait()
def midi_link():
    try: return T.MidiLink("Tempest", "Tempest")
    except ImportError: raise Problem("The MIDI library is missing. Install it with: pip install mido python-rtmidi")
    except (OSError, SystemExit, StopIteration, IndexError): raise Problem("No Tempest found. Is it switched on and connected by USB?")
def midi_send(data, tick):
    """One update file -> True if the Tempest is gone at the end. The send call only queues the data, so the port stays open well past the longest transfer."""
    try: import mido
    except ImportError: raise NotSent("The MIDI library is missing. Install it with: pip install mido python-rtmidi")
    if "Tempest" not in mido.get_output_names(): raise NotSent("No Tempest found. Is it switched on and connected by USB?")
    try: out = mido.open_output("Tempest")
    except Exception as e: raise NotSent("The connection to the Tempest cannot be opened (%s), so nothing was sent." % e)
    with out:
        out.send(mido.Message("sysex", data=list(data[1:-1]))); t, hold = time.time(), len(data) / SLOWEST + 5
        while time.time() - t < hold: tick(time.time() - t, hold); time.sleep(.25)
        return "Tempest" not in mido.get_output_names()
def close(link):
    for p in ("inp", "outp", "i", "o"):
        try: getattr(link, p).close()
        except Exception: pass
class Setup(Jobs):
    page, web = "first.html", False                         # web: the version that runs in a browser, where files must be saved by hand
    def __init__(s, data, make=midi_link, send=midi_send, size=F.SIZE, factory=FACTORY, changes=None, files=None, back=None):
        super().__init__(); s.data, s.make, s.send, s.size, s.factory = data, make, send, size, factory; s.dir = os.path.join(data, "safety"); os.makedirs(s.dir, exist_ok=True); s.full, s.names = files or kept(data); s.back = back                       # files: the owner's copy and names, where they lie; back: the normal window this one was opened from
        s.changes = changes or json.load(open(os.path.join(TOOLS, "patcher", "changes.json"))); s.unit, s.quit = None, False; s.part = os.path.join(s.dir, "sample_memory.part"); s.memo = os.path.join(s.dir, "steps.json")
        s.sent = s.record()
        s.id = "firmware %s" % sha("".join(f["original_sha256"] + f["result_sha256"] for f in s.changes["files"]).encode())[:8]; s.held, s.trouble = None, None; s.out = s.folder(); was = os.path.basename(s.sent["patch"])
        if was != os.path.basename(s.out) and not s.ours(was): s.sent = dict(patch=s.out)      # the record is about another firmware, or cannot be tied to this one: nothing counts as sent
        s.sent["patch"] = s.out; s.renew()
    def record(s):
        """What is remembered as sent (see firmware). Anything that this program would not have written itself counts as no record: then nothing counts as sent."""
        try: r = json.load(open(s.memo, encoding="utf-8"))
        except (OSError, ValueError, RecursionError): r = None
        def when(v):                                           # a step is remembered by its time, as firmware writes it
            if not isinstance(v, str) or not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-5][0-9]", v): return False
            try: time.strptime(v, "%Y-%m-%d %H:%M:%S"); return True              # (this alone would take seconds 60 and 61)
            except ValueError: return False
        good = isinstance(r, dict) and set(r) <= {"patch", *"1234"} and isinstance(r.get("patch"), str) and r["patch"] and all(when(v) for k, v in r.items() if k != "patch") and not (set(r) & set("12") and set(r) & set("34"))      # (never both directions at once)
        return r if good else dict(patch="")
    def ours(s, name):
        """Is this the name of a folder that build makes for this very firmware?"""
        return re.fullmatch(re.escape(s.id) + r"( \(([2-9]|[1-9][0-9]+)\))?", name) is not None
    # The folders "firmware ..." are only ever read. One that holds the right files is used as it is, with whatever else lies in it; otherwise a new one
    # is made beside it. Nothing that lies there already is written to, renamed or deleted, whoever put it there.
    def four(s, d):
        """-> the paths of files 1 to 4 (see path) in folder d, found by number and fingerprint whatever the rest of their names is; None for one that is missing."""
        back = os.path.join(d, "going-back"); new, old = ([f[k] for f in s.changes["files"]] for k in ("result_sha256", "original_sha256"))
        def one(where, n, want):
            try:
                if os.path.islink(d) or os.path.islink(where): return None      # (a link may lead anywhere)
                for e in sorted(os.scandir(where), key=lambda e: e.name):
                    if e.name.startswith("%d_" % n) and e.is_file(follow_symlinks=False) and e.stat().st_size < 4_000_000 and sha(open(e.path, "rb").read()) == want: return e.path
            except OSError: pass
        return [one(d, 1, new[0]), one(d, 2, new[1]), one(back, 1, old[1]), one(back, 2, old[0])]
    def folders(s):
        try: names = [n for n in os.listdir(s.dir) if n.startswith("firmware ")]
        except OSError: names = []
        was = os.path.basename(s.sent["patch"]); return [os.path.join(s.dir, n) for n in sorted(names, key=lambda n: (n != was, n != s.id, n))]
    def folder(s):
        """Where the files of this firmware lie, or would lie. Another text or file name in the list of changes does not matter (version 0.9 named the
        folder after the whole list): any folder that holds these very files is used on, first the one of the record."""
        for d in s.folders():
            if all(h := s.four(d)): s.held = h; return d
        return os.path.join(s.dir, s.id)
    def originals(s):
        """-> paths of the official files that are here and unchanged: beside the folders, or in one of them for going back. None for one that is not."""
        def good(x):
            f = os.path.join(s.dir, x["original"])
            try: return f if os.path.isfile(f) and not os.path.islink(f) and os.path.getsize(f) < 4_000_000 and sha(open(f, "rb").read()) == x["original_sha256"] else None
            except OSError: return None
        here = [good(x) for x in s.changes["files"]]
        if not all(here):
            for got in map(s.four, s.folders()): here = [here[0] or got[3], here[1] or got[2]]
        return here
    def renew(s):
        """On opening: files of this firmware that were made once and are not whole any more are made anew, if the official ones are still here."""
        if s.made() or not (s.held or s.ours(os.path.basename(s.sent["patch"])) and ("1" in s.sent or "2" in s.sent or os.path.lexists(os.path.join(s.dir, s.id)))): return
        try: s.prepare()
        except Problem as e: s.trouble = str(e)
    def prepare(s):
        """The names of the factory sounds and the files of this firmware, from the official files that are here. -> False if one of those is missing."""
        both = s.originals()
        if not all(both): return False
        try:
            if not os.path.isfile(s.names): write(s.names, P.unpack(open(both[1], "rb").read())[1])
            if not s.made(): s.build(both)
        except (OSError, P.PatchError) as e: raise Problem("The new files could not be made (%s). Everything that was there is as it was." % e)
        s.trouble = None; return True
    def build(s, both):
        """Made and checked under a name of its own, and only then given a name that nothing here has yet."""
        t = tempfile.mkdtemp(prefix="making ", dir=s.dir); new = os.path.join(t, "files")
        try:
            P.make(both, new, s.changes)
            if not all(s.four(new)): raise P.PatchError("they were not written correctly")
            out = next(d for d in (os.path.join(s.dir, s.id + (" (%d)" % k if k > 1 else "")) for k in itertools.count(1)) if not os.path.lexists(d)); os.rename(new, out)
        finally: shutil.rmtree(t, ignore_errors=True)           # (only what this call has just made)
        s.out, s.held = out, s.four(out); s.sent["patch"] = out
    def path(s, n):
        """1 and 2: our files; 3 and 4: the official ones for going back, the main system first."""
        return s.held[n - 1]
    def made(s):
        """Are the names and all four files there, unchanged?"""
        h = s.four(s.out); s.held = h if all(h) else s.held; return all(h) and os.path.isfile(s.names)
    def state(s):
        with s.lock:
            made = s.made(); have = [f["version"] for f in s.changes["files"] if made or os.path.isfile(os.path.join(s.dir, f["original"]))]; done = os.path.getsize(s.part) // (2 * PAGE) if os.path.isfile(s.part) else 0
            return dict(setup=True, version=s.version, job=s.job, title=s.changes["title"], have=have, made=made, trouble=s.trouble, sent=[n for n in (1, 2, 3, 4) if str(n) in s.sent], unit=s.unit, copied=done, pages=s.size // PAGE, copy=os.path.isfile(s.full), ready=complete((s.full, s.names)), folder=s.out, again=s.back is not None, web=s.web)
    def touch(s):
        with s.lock: s.version += 1
    # --- 1 -----------------------------------------------------------------------------------------------------------
    def official(s, name, body):
        """A file the owner chose: the zip of the update, one of its .syx files, or a safety copy saved earlier with safety()."""
        if body[:2] == b"PK" and s.saved(body): return {}
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "x.zip" if body[:2] == b"PK" else "x.syx"); open(f, "wb").write(body)
            try: got = [b for _, b in P.found([f])]
            except P.PatchError: raise Problem("%s is damaged. Download it again." % name)
        new = 0
        for x in s.changes["files"]:
            for b in got:
                if sha(b) == x["original_sha256"]: write(os.path.join(s.dir, x["original"]), b); new += 1; break
        if not new: raise Problem("%s is not the official update with %s." % (name, " and ".join(x["version"] for x in s.changes["files"])))
        s.prepare(); s.touch(); return {}
    COPY = "sample_memory.bin", "SHA256SUMS.txt"
    def safety(s):
        """The safety copy, the names and the official files in one zip."""
        if not os.path.isfile(s.full): raise Problem("There is no safety copy yet.")
        out, d = io.BytesIO(), os.path.dirname(s.full)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for n, f in (*((n, os.path.join(d, n)) for n in s.COPY), *((x["original"], f) for x, f in zip(s.changes["files"], s.originals()))): f and os.path.isfile(f) and z.write(f, n)
        return out.getvalue()
    def files(s):
        """Both patched files, the way back and the instructions in one zip, for sending with another program. Nothing else that lies in the folder."""
        if not s.made(): raise Problem("The files are not ready yet.")
        out = io.BytesIO(); one, two = s.changes["files"]; names = "1_" + one["result"], "2_" + two["result"], "going-back/1_" + two["original"], "going-back/2_" + one["original"]
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z: [z.write(f, n) for f, n in zip(s.held, names)]; z.writestr("READ-ME-FIRST.txt", s.changes["read_me"])
        return out.getvalue()
    def saved(s, body):
        """Takes back what safety() gave. False: this zip is something else."""
        try:
            with zipfile.ZipFile(io.BytesIO(body)) as z:
                if not set(s.COPY) <= set(z.namelist()): return False
                if z.getinfo(s.COPY[0]).file_size != 2 * s.size or z.getinfo(s.COPY[1]).file_size > 10_000: raise Problem("This safety copy is not whole.")
                b, sums = z.read(s.COPY[0]), z.read(s.COPY[1]); official = [(x, z.read(x["original"])) for x in s.changes["files"] if x["original"] in z.namelist() and z.getinfo(x["original"]).file_size < 4_000_000]
        except Problem: raise
        except Exception: raise Problem("This file is damaged. Download it again, or take another copy of it.")      # (zipfile has many ways to say so)
        if b[2 * PAGE:2 * PAGE + 4] != b"Bank" or (sha(b) + "  " + s.COPY[0]).encode() not in sums: raise Problem("This safety copy is damaged: it does not match its fingerprint.")
        if s.job and s.job["running"]: raise Problem("Please wait until this is finished: %s" % s.job["title"])
        if not os.path.isfile(s.full): write(os.path.join(os.path.dirname(s.full), s.COPY[1]), sums); write(s.full, b)          # one that is here already stays
        for x, o in official:
            if sha(o) == x["original_sha256"]: s.official(x["original"], o)
        s.touch(); return True
    # --- 2 -----------------------------------------------------------------------------------------------------------
    def firmware(s, n):
        """Send file n (1 the sample chip, 2 the main system; going back: 3 the main system, 4 the sample chip). The owner has pressed the button for it.
        What is remembered as sent may only err to the careful side, in the window and in the folder. So before a byte goes out, everything but the other
        file of the same direction is taken from the record (the part that is about to be written, and what was sent the other way), and that is saved:
        not saved, not sent. The file itself comes into the record only with a definite result."""
        if n not in (1, 2, 3, 4) or not s.made(): raise Problem("The files are not ready yet.")
        if n == 2 and "1" not in s.sent and not (s.unit or {}).get("chip"): raise Problem("The sample chip comes first: file 1, then a restart of the Tempest.")
        if n == 4 and "3" not in s.sent: raise Problem("Going back starts with the main system, then a restart of the Tempest.")
        data = open(s.path(n), "rb").read(); s.unit = None; t = "Sending. Leave the Tempest and the cable alone"
        with s.lock:
            before = dict(s.sent); left = {k: v for k, v in before.items() if k not in "1234" or k == "2143"[n - 1]}
            try: write(s.memo, json.dumps(left).encode()); stored()     # (in a browser: until its store has taken it)
            except OSError as e: s.keep(); raise NotSent("The sample manager cannot save to its folder (%s), so nothing was sent." % e)
            s.sent = left
        try:
            with awake(): s.say(t, 0, 100); lost = bool(s.send(data, lambda now, whole: s.say(t, min(99, int(100 * now / whole)), 100)))
        except NotSent:                                        # nothing went out: remembered as before
            with s.lock: s.sent = before; s.keep()
            raise
        except Exception as e: return dict(kind="sent", file=n, lost=True, unsure=str(e) or type(e).__name__)      # an error on the way: what went out is not known, so nothing counts
        if lost and n in (1, 4): return dict(kind="sent", file=n, lost=True)                    # (the main system may well drop the connection while it writes itself)
        with s.lock: s.sent[str(n)] = time.strftime("%Y-%m-%d %H:%M:%S"); saved = s.keep()
        return dict(kind="sent", file=n, lost=lost, **({} if saved else dict(unsaved=True)))
    def keep(s):
        """Saves what is remembered as sent -> False if that failed. Then the folder holds less than the window knows, which errs to the careful side."""
        try: write(s.memo, json.dumps(s.sent).encode()); stored(); return True
        except OSError: return False
    def look(s):
        """Asks the Tempest what is on it. DSI's own system does not know the question and ignores it. Reads only."""
        s.say("Asking the Tempest"); s.unit = None; link = s.make(); u = dict(answers=False, chip=False, main=False)
        try:
            try: link.ask(0x30, .7); u["answers"] = True
            except F.LinkError:
                link.clear() if hasattr(link, "clear") else None
                try: link.ask(0x30, .7); u["answers"] = True
                except F.LinkError: pass
            if u["answers"]:
                try: F.sync(link); s.say("Comparing the program of the sample chip"); a, b = PROGRAM; u["chip"] = s.made() and F.read(link, a, b - a) == s.program()[a:b]
                except F.FlashError: pass                      # a chip that cannot be read yet: DSI's own program
                u["main"] = T.has_fetch(link) and (F.has_stream(link) or not u["chip"])
        finally: close(link)
        with s.lock: s.unit = u
        return dict(kind="looked", **u)
    def program(s): r = P.unpack(open(s.path(1), "rb").read())[1]; return array.array("H", r)[0x80:].tolist()             # as it lies in the chip's memory, from word 0 on
    # --- 3 -----------------------------------------------------------------------------------------------------------
    def read(s, link, p):
        b = bytearray(); T.dump(link, TOP + p * PAGE, PAGE, b.extend)
        if len(b) != 2 * PAGE: raise F.LinkError("a page came with %d bytes" % len(b))
        return bytes(b)
    def partial(s):
        """The file for the unfinished copy, opened to go on with it. One that is a link, or has a second name somewhere, is refused before anything in it changes."""
        bad = Problem("The file %s is a link or no ordinary file, so nothing was copied and nothing in it was changed. Move it away, then press the button again." % s.part)
        if os.path.lexists(s.part) and not stat.S_ISREG(os.lstat(s.part).st_mode): raise bad
        try: fd = os.open(s.part, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0), 0o666)
        except OSError:
            if os.path.islink(s.part): raise bad
            raise
        try: now = os.fstat(fd); fine = stat.S_ISREG(now.st_mode) and now.st_nlink == 1 and os.path.samestat(now, os.lstat(s.part))      # (looked at once more, now that it is open)
        except OSError: fine = False
        if not fine: os.close(fd); raise bad
        return os.fdopen(fd, "r+b")
    def copy(s):
        """The whole sample memory, page by page. What is there already is kept; the last page is read again."""
        n = s.size // PAGE; s.quit = False
        if shutil.disk_usage(s.dir).free < 2 * s.size + 50_000_000: raise Problem("There is too little free space for the copy (%d MB)." % (2 * s.size >> 20))
        s.say("Looking for the Tempest"); link = s.make()
        try:
            with awake():
                try: F.sync(link)
                except F.LinkError: raise Problem("The Tempest does not answer. Are both files installed, and was it restarted?")
                with s.partial() as f:
                    if f.seek(0, 2) > 2 * s.size: raise Problem("The file %s is larger than a Tempest's sample memory, so it is not an unfinished copy of this program. Nothing in it was changed. Move it away, then press the button again." % s.part)
                    done = max(0, f.seek(0, 2) // (2 * PAGE) - 1); f.truncate(2 * PAGE * done)
                    for p in range(done, n):
                        s.stopped(); s.say("Copying the sample memory", p, n); f.seek(2 * PAGE * p); f.write(s.read(link, p)); f.flush()
                        if p % 16 == 15: os.fsync(f.fileno())
                    os.fsync(f.fileno()); s.check(link, f, n); digest, size = hashlib.sha256(), 0; f.seek(0)
                    for b in iter(lambda: f.read(1 << 20), b""): digest.update(b); size += len(b)
                    if size != 2 * s.size: raise Problem("The copy has not the size of a Tempest's sample memory, so it was not kept. Press the button again.")
                write(os.path.join(s.dir, "SHA256SUMS.txt"), ("%s  %s\n" % (digest.hexdigest(), os.path.basename(s.full))).encode()); os.replace(s.part, s.full); stored()          # (only now the computer may sleep and the tab be closed)
        except F.LinkError as e: raise Problem("The connection was lost (%s). Press the button again: the copy goes on where it stopped." % e)
        finally: close(link)
        s.touch(); return dict(kind="copied")
    def stopped(s):
        if s.quit: raise Problem("Stopped. The copy goes on from here when you press the button again.")
    def check(s, link, f, n):
        """The factory sounds must have the known fingerprint. Everything else that is not blank is read a second time, and if that differs a third."""
        s.say("Checking the copy"); f.seek(2 * PAGE)
        if f.read(4) != b"Bank": f.truncate(0); raise Problem("The copy does not begin like a Tempest's sample memory, so it was not kept. Check the cable; the button starts it again from the beginning.")
        f.seek(2 * PAGE); area = hashlib.sha256()
        for p in range(1, min(n, F.LO // PAGE)): area.update(f.read(2 * PAGE))
        known = area.hexdigest() == s.factory; blank = b"\xFF" * (2 * PAGE); left = []
        for p in range(n): f.seek(2 * PAGE * p); f.read(2 * PAGE) != blank and not (known and 0 < p < F.LO // PAGE) and left.append(p)
        for k, p in enumerate(left):
            s.stopped(); s.say("Reading it a second time to be sure", k, len(left)); f.seek(2 * PAGE * p); one, two = f.read(2 * PAGE), s.read(link, p)
            if one != two:
                three = s.read(link, p)
                if three not in (one, two): raise Problem("One place of the memory reads differently every time (page %X). Check the cable and try again." % p)
                f.seek(2 * PAGE * p); f.write(three)
        f.flush(); os.fsync(f.fileno())
    # --- the page ----------------------------------------------------------------------------------------------------
    def answer(s, path, query, body):
        """-> what the page gets for one request, or None for an unknown one. body is None for a GET."""
        if body is None: return s.state() if path == "/api/state" and query.get("have") != [str(s.version)] else dict(setup=True, version=s.version, job=s.job) if path == "/api/state" else None
        if path == "/api/safety.zip": return s.safety()
        if path == "/api/files.zip": return s.files()
        if path == "/api/official": return s.official(query["name"][0][:120], body)
        j = json.loads(body or b"{}")
        if path == "/api/firmware": n = int(j["file"]); return s.start("Sample chip" if n in (1, 4) else "Main system", s.firmware, n)
        if path == "/api/look": return s.start("Checking the Tempest", s.look)
        if path == "/api/copy": return s.start("Safety copy", s.copy)
        if path == "/api/stop": s.quit = True; return {}
def fresh(path, mode=0o666):
    """A new file to write to. What lies there from an interrupted write is taken away first: of a link only the link itself, never what it leads to."""
    with contextlib.suppress(FileNotFoundError): os.unlink(path)
    return os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), mode), "w+b")
def write(path, b):
    with fresh(path + ".tmp") as f: f.write(b); f.flush(); os.fsync(f.fileno())
    os.replace(path + ".tmp", path)

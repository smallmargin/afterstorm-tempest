"""The sample manager inside a web page: the same Python as in the application, run by Pyodide in a worker (worker.js).

The browser gives what is missing there, through the module `bridge`: MIDI (Web MIDI lives on the page, shell.js), a store for files
(store.js) and a converter for sound files. There are no threads: a job runs in the one loop below, and whenever it waits, for an answer
of the Tempest or for time to pass, the requests of the window are answered in between.
"""
import array, collections, json, os, shutil, struct, sys, time, traceback, zlib
sys.path[:0] = ["/app/tools/sample_manager", "/app/tools", "/app/tools/patcher"]
import bridge, first
first.background = lambda work: None; first.Setup.web = True
import manager as M, tempest_audio as A, tempest_sam_dump as T
DATA = "/data"; answers = {}; count = [0]; due = set(); WAIT = 30                # due: the requests that are waited for, an answer to any other is dropped; WAIT: seconds for each answer of the page once a file may be on its way (a page that stays silent is asked once more at the end, for the release of "keep awake": about a minute in all)
def look(ms, midi):
    """Waits until a MIDI message is there (if midi), a request was answered, or the time is over."""
    k = bridge.wait(ms, midi)
    if k & 2: serve(bytes(bridge.request().to_py()))
    return k
def pause(s):
    end = time.monotonic() + s
    while (left := end - time.monotonic()) > 0: look(left * 1000, False)
time.sleep = pause
def ask(what, body=b"", timeout=None, **k):
    """Something only the page can do -> (its answer, bytes)."""
    count[0] += 1; n = count[0]; due.add(n)
    try:
        bridge.call(n, what, json.dumps(k), body); end = timeout and time.monotonic() + timeout
        while n not in answers:
            if end and time.monotonic() > end: raise OSError("The browser did not answer (%s)." % what)
            look(1000, False)
        head, body = answers[n]
    finally: due.discard(n); answers.pop(n, None)
    if head.get("error"): raise first.Problem(head["error"])
    return head, body
# --- MIDI ------------------------------------------------------------------------------------------------------------
class Link(T.MidiLink):
    def __init__(s, inp, outp):
        s.listen = None; s.i = s
        if not ask("open", name=inp)[0].get("found"): raise OSError("no such port")
        s.clear()
    def close(s): bridge.close()
    def send(s, *b): bridge.midi(bytes(b))
    def post(s, cmd, extra=b""): bridge.midi(bytes([0xF0, 1, 0x28, cmd]) + bytes(extra) + b"\xF7")
    def clear(s): bridge.clear()
    def reply(s, timeout=2.0):
        end = time.monotonic() + timeout
        while True:
            while (r := bridge.message()) is not None:
                r = r.to_bytes()
                if r[:3] == T.HDR and len(r) > 4 and r[3] in T.REPLIES and r[-1] == 0xF7: return r
            if (left := end - time.monotonic()) <= 0: raise T.LinkError("no reply")
            look(left * 1000, True)
T.MidiLink = Link
def send(data, tick):
    """One update file, in one message as the application sends it -> True if the connection ended meanwhile. The browser only takes it over; it is out after the time below at the latest."""
    try: found = ask("open", name="Tempest")[0].get("found")
    except Exception as e: raise first.NotSent("%s Nothing was sent." % e)
    if not found: raise first.NotSent("No Tempest found. Is it switched on and connected by USB?")
    try:
        try: ask("send", data, WAIT)                         # (no answer in time: an error like any other on the way, what went out is not known, and nothing is sent again)
        except first.Problem as e: raise first.NotSent(str(e))      # the browser did not take the file
        t, hold = time.monotonic(), len(data) / first.SLOWEST + 5
        while time.monotonic() - t < hold:
            tick(time.monotonic() - t, hold); pause(.25)
            if ask("there", timeout=WAIT)[0]["gone"]: return True
    finally: bridge.close()
class awake:
    def __enter__(s):
        try: ask("awake", on=True)
        except first.Problem as e: raise first.NotSent(str(e))      # refused before anything was sent
    def __exit__(s, *a):
        try: ask("awake", timeout=WAIT, on=False)
        except Exception: pass                                      # must not change what is said about the file
first.awake = awake
# --- files: everything under /data also goes to the browser's store, piece by piece where it changed ---------------
PIECE = 1 << 17; known = {}; last = {}              # known: what the store was given of a file; last: the number of its last order
def changed():
    """Hands every changed file to the store, oldest first -> number of the last order."""
    now = {}
    for d, _, names in os.walk(DATA):
        for n in names: f = os.path.join(d, n); st = os.stat(f); now[f] = (st.st_mtime_ns, st.st_size)
    for f in [f for f in known if f not in now]: del known[f]; bridge.store(f[len(DATA) + 1:], -1, "[]", b""); last[f] = bridge.orders()
    for f, st in sorted(now.items(), key=lambda x: x[1]):
        old = known.get(f)
        if old and old[0] == st: continue
        sums, at, out = [], [], bytearray(); before = old[1] if old else []
        with open(f, "rb") as h:
            for i, b in enumerate(iter(lambda: h.read(PIECE), b"")):
                sums.append(zlib.crc32(b))
                if i >= len(before) or before[i] != sums[i]: at.append([i * PIECE, len(b)]); out += b
        known[f] = st, sums; bridge.store(f[len(DATA) + 1:], st[1], json.dumps(at), bytes(out)); last[f] = bridge.orders()
def wait(n):
    end = time.monotonic() + 60
    while bridge.kept() < n:
        if time.monotonic() > end: raise OSError("The browser takes very long to store the files. Please try again.")
        look(200, False)
def mend():
    """After a failure every file with an order from the failed one on counts as not stored: it goes again, whole, or is removed again."""
    if not bridge.failed(): return
    wait(bridge.orders()); n = bridge.failed(); bridge.again()
    for f in [f for f, k in last.items() if k >= n]:
        if os.path.isfile(f): known.pop(f, None)
        else: known[f] = None, []
def replace(a, b, real=os.replace):
    """A new name is one step in the store too: a tab closed meanwhile leaves the file under the old name or the new one, never half of it."""
    a, b = os.path.abspath(a), os.path.abspath(b); ours = [f.startswith(DATA + os.sep) for f in (a, b)] == [True, True] and os.path.isfile(a)
    if ours: changed()
    real(a, b)
    if ours: st = os.stat(b); known[b] = (st.st_mtime_ns, st.st_size), known.pop(a)[1]; bridge.move(a[len(DATA) + 1:], b[len(DATA) + 1:]); last[a] = last[b] = bridge.orders()
def stored(*_):
    """Comes back when the browser has all files as they are now."""
    mend(); changed(); wait(bridge.orders())
    if bridge.failed(): raise OSError("The browser cannot store the files. Is there enough free space?")
first.stored = os.fsync = stored; os.replace = replace
shutil.disk_usage = lambda p: collections.namedtuple("U", "total used free")(bridge.space(), 0, bridge.space())
# --- sound files -----------------------------------------------------------------------------------------------------
def aiff(b):
    """AIFF, which browsers do not read, as WAV; anything else as it is."""
    if b[:4] != b"FORM" or b[8:12] not in (b"AIFF", b"AIFC"): return b
    i, fmt, sound = 12, None, None
    while i + 8 <= len(b):
        k, n = b[i:i + 4], int.from_bytes(b[i + 4:i + 8], "big"); c = b[i + 8:i + 8 + n]; i += 8 + n + (n & 1)
        if k == b"COMM": ch, _, bits = struct.unpack(">hIh", c[:8]); e, m = struct.unpack(">HQ", c[8:18]); fmt = ch, (bits + 7) // 8, round(m * 2.0 ** (e - 16446)), c[18:22] if b[8:12] == b"AIFC" else b"NONE"
        if k == b"SSND": sound = c[8 + int.from_bytes(c[:4], "big"):]
    if not fmt or sound is None or not 1 <= fmt[1] <= 4 or not fmt[0] or fmt[3] not in (b"NONE", b"twos", b"sowt", b"fl32", b"FL32"): raise A.AudioError("this kind of AIFF file cannot be read")
    ch, w, rate, kind = fmt; sound = sound[:len(sound) // (ch * w) * ch * w]; out = bytearray(sound)
    if kind != b"sowt":
        for k in range(w): out[k::w] = sound[w - 1 - k::w]                          # high byte first -> low byte first
    if w == 1: out = bytearray(x ^ 128 for x in out)                                # 8 bit: WAV counts from 0
    return b"RIFF" + struct.pack("<I", 36 + len(out)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 3 if kind.lower() == b"fl32" else 1, ch, rate, rate * ch * w, ch * w, 8 * w) + b"data" + struct.pack("<I", len(out)) + bytes(out)
def convert(path):
    try: return array.array("H", ask("decode", aiff(open(path, "rb").read()), 120)[1])
    except (first.Problem, struct.error, OverflowError) as e: raise A.AudioError("%s: cannot be read as a sound (%s)" % (path, e))
A.convert = convert
# --- the window's requests -------------------------------------------------------------------------------------------
class Ask(M.Page):
    """One request of the window, answered by the same code as in the application."""
    def __init__(s, n, path): s.n, s.path, s.key = n, path, "page"
    def ours(s, q): return True                            # comes from this very page, there is no server
    def send(s, body, kind="application/json", code=200, name=None): bridge.reply(s.n, code, kind, bytes(body) if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode())
def serve(b):
    n = int.from_bytes(b[:4], "little"); head, body = json.loads(b[4:4 + n]), b[4 + n:]
    if "answer" in head:
        if head["answer"] in due: answers[head["answer"]] = head, body
        return
    a = Ask(head["n"], head["path"])
    try:
        if head["path"].startswith("/api/quit"): return a.send(dict(error="Close the tab to stop."), code=400)
        a.handle_one(body if head["post"] else None)
    except Exception as e: traceback.print_exc(); a.send(dict(error="Unexpected problem: %s: %s" % (type(e).__name__, e)), code=500)
def main():
    os.makedirs(DATA, exist_ok=True)
    for d, _, names in os.walk(DATA):                      # (without sums: a file that changes later goes out whole once)
        for n in names: f = os.path.join(d, n); st = os.stat(f); known[f] = (st.st_mtime_ns, st.st_size), []
    files = first.kept(DATA); tools = dict(send=send)
    if first.complete(files): Ask.m = M.Manager(DATA, files=files); Ask.m.tools = tools
    else: Ask.m = first.Setup(DATA, **tools)
    bridge.ready()
    while True:
        k = look(1000, False); m = Ask.m
        while m.jobs.qsize(): m.turn(*m.jobs.get())
        if k & 2:
            try: changed()
            except OSError: traceback.print_exc()

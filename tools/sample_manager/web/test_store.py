"""How web.py hands files to the browser's store, and what the sending of a firmware file does when the browser fails or says nothing, with a stand-in for the browser
(a test in a real browser, not public, tries store.js itself).

  python3 test_store.py
"""
import hashlib, json, os, shutil, sys, tempfile, types, time
HERE = os.path.dirname(os.path.abspath(__file__)); SM = os.path.dirname(HERE); sys.path[:0] = [HERE, SM, os.path.dirname(SM), os.path.join(os.path.dirname(SM), "patcher")]
OK = True
def say(what, ok, more=""):
    global OK; OK = OK and bool(ok); print("PASS" if ok else "FAIL", what, "" if ok else more)
class Store:
    """Does what store.js does, order by order; `bad` = how many of the next orders fail, after `skip` that go well; `slow` = an order is only done while the program waits, one per look, as in a browser.
    Stands in for the page too: `page` = what it answers to a request (nothing there = it never answers); `clock` = a clock that only runs while the program waits."""
    def __init__(s): s.files, s.log, s.n, s.bad, s.first, s.room, s.skip, s.slow, s.queue, s.done, s.page, s.asked, s.clock = {}, [], 0, 0, 0, 1 << 40, 0, False, [], 0, {}, [], None
    def do(s, what, path, act):
        s.n += 1; s.log.append((what, path)); s.queue.append((s.n, act))
        if not s.slow: s.turn(len(s.queue))
    def turn(s, k=1):
        for n, act in s.queue[:k]:
            s.done = n
            if s.skip: s.skip -= 1; act()
            elif s.bad: s.bad -= 1; s.first = s.first or n
            else: act()
        del s.queue[:k]
    def wait(s, ms, midi):
        s.turn()
        if s.clock: s.clock[0] += ms / 1000
        return 0
    def call(s, n, what, args, body):
        s.asked.append(what); head = s.page[what](json.loads(args)) if what in s.page else None
        if head is not None: h = json.dumps(dict(head, answer=n)).encode(); sys.modules["web"].serve(len(h).to_bytes(4, "little") + h)
    def store(s, path, size, parts, body):
        def write():
            b = bytearray(s.files.get(path, b"")[:size].ljust(size, b"\0")); i = 0
            for at, n in json.loads(parts): b[at:at + n] = body[i:i + n]; i += n
            s.files[path] = bytes(b)
        s.do("write" if size >= 0 else "delete", path, write if size >= 0 else lambda: s.files.pop(path, None))
    def move(s, a, b): s.do("move", a, lambda: s.files.__setitem__(b, s.files.pop(a)))
    def bridge(s):
        b = types.ModuleType("bridge"); b.store, b.move = s.store, s.move; b.orders = lambda: s.n; b.kept = lambda: s.done; b.failed = lambda: s.first; b.wait, b.call = s.wait, s.call; b.close = lambda: None; b.space = lambda: s.room
        def again(): s.first = 0
        b.again = again; return b
def migration(s, web, first):
    """The firmware files have to be made anew while the store is full, or the tab is closed on the way: what the store had stays there. With two made-up update files."""
    P = first.P; sha = lambda b: hashlib.sha256(b).hexdigest(); files = []; org = {}
    for name, part, version in (("chip.syx", 0x74, "chip"), ("main.syx", 0x75, "main")):
        raw = bytes(k * 7 + part & 255 for k in range(3000)); new = bytearray(raw); new[50] ^= 1; org[name] = P.pack(part, raw); files.append(dict(original=name, result="new-" + name, version=version, part=part, original_sha256=sha(org[name]), result_sha256=sha(P.pack(part, bytes(new))), changes=[dict(at=50, bytes="%02x" % new[50])]))
    c = dict(title="test", version="0", read_me="read me", files=files); old = {}
    def tab():
        """A tab opened anew: the files are those of the store."""
        web.DATA = tempfile.mkdtemp(); web.known.clear(); web.last.clear(); s.queue.clear(); s.skip = s.bad = s.first = 0; s.done = s.n
        for n, b in s.files.items(): f = os.path.join(web.DATA, n); os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "wb").write(b)
        web.changed(); s.queue.clear(); s.slow = False; s.done = s.n; s.log.clear()
    def start(): os.makedirs(os.path.join(web.DATA, "safety"), exist_ok=True); m = first.Setup(web.DATA, changes=c); return m
    def saved():
        try: web.stored(); return True
        except OSError: return False
    s.files.clear(); tab(); m = start(); [m.official(n, b) for n, b in org.items()]; m.sent["1"] = time.strftime("%Y-%m-%d %H:%M:%S"); m.keep(); say("firmware files made in the page: in the store", m.made() and saved() and sum(n.endswith(("chip.syx", "main.syx")) for n in s.files) == 6, sorted(s.files))
    bad = next(n for n in s.files if n.endswith("2_new-main.syx")); s.files[bad] = b"damaged"; s.files[os.path.join(os.path.dirname(bad), "mine.txt")] = b"mine"; old.update(s.files)
    kept = lambda: all(s.files.get(n) == b for n, b in old.items() if not n.endswith("steps.json")) and not any(w == "delete" for w, _ in s.log); again = lambda: (tab(), start())[1]
    tab(); s.bad = 10 ** 6; m = start(); full = saved(); say("one of them is damaged, and the store is full while they are made anew: the page has them, the store says that it can't, and everything the store had is still there", m.made() and not full and kept(), (m.made(), full, sorted(s.files)))
    m = again(); say("  the next start makes and stores them, beside the old ones; the step stays remembered", m.made() and saved() and kept() and m.state()["sent"] == [1] and sorted(s.files) != sorted(old), sorted(s.files)); more = [n for n in s.files if n not in old]
    for k in range(len(more) + 1):
        s.files.clear(); s.files.update(old); tab(); s.slow = True; m = start(); web.changed(); s.turn(k); part = dict(s.files); ok = kept(); m = again(); fine = m.made() and saved() and kept() and m.state()["sent"] == [1]
        if not (ok and fine): break
    say("  the tab closed after each step of storing them (%d places): the old ones are there every time, and the next start has all files" % (len(more) + 1), ok and fine, (k, sorted(part), sorted(s.files)))
    shutil.rmtree(web.DATA)
def main():
    s = Store(); sys.modules["bridge"] = s.bridge(); import web, first
    web.DATA = tempfile.mkdtemp(); at = lambda n: os.path.join(web.DATA, n); there = lambda: {os.path.relpath(os.path.join(d, n), web.DATA): open(os.path.join(d, n), "rb").read() for d, _, ns in os.walk(web.DATA) for n in ns}
    def put(n, b): os.makedirs(os.path.dirname(at(n)), exist_ok=True); open(at(n), "wb").write(b)
    def tried():
        try: web.stored(); return True
        except OSError: return False
    try:
        put("a", b"1" * 1000); put("big", bytes(range(256)) * 2000); say("files are stored", tried() and s.files == there()); put("big", bytes(range(256)) * 1000 + b"x" * 256000); s.log.clear(); say("only the changed pieces of a file go", tried() and s.files == there() and len(s.log) == 1)
        put("a", b"2" * 1000); s.bad = 1; say("a store that fails: said", not tried() and s.files["a"][:1] == b"1"); say("  the next try stores the file after all, and saving works again", tried() and s.files == there(), sorted(s.files)); put("b", b"3"); say("  another file too", tried() and s.files == there())
        put("a", b"4" * 1000); s.bad = 1; web.changed(); put("c", b"5"); say("a failure nobody waited for: made good at the next save", tried() and s.files == there(), sorted(s.files))
        os.remove(at("b")); s.bad = 1; first_ = tried(); say("removing a file fails: removed at the next save", not first_ and tried() and s.files == there(), sorted(s.files))
        big = bytes(range(251)) * 20000; put("safety/sample_memory.part", big); web.stored(); s.log.clear(); os.replace(at("safety/sample_memory.part"), at("safety/sample_memory.bin")); web.changed()
        say("the finished safety copy gets its name in one step: never gone, never half there", s.log == [("move", "safety/sample_memory.part")] and s.files == there(), s.log); s.log.clear(); say("  and nothing of it goes a second time", tried() and not s.log, s.log)
        put("safety/x.part", big[::-1]); web.stored(); s.bad = 1; os.replace(at("safety/x.part"), at("safety/x.bin")); s.log.clear(); say("this step fails: made good at the next save, the file whole under its new name", tried() and s.files == there() and ("write", "safety/x.bin") in s.log, s.log)
        first.write(at("safety/sums.txt"), b"abc"); web.stored(); first.write(at("safety/sums.txt"), b"def"); say("small files that take the place of an older one", tried() and s.files == there(), sorted(s.files))
        put("d", b"6"); s.bad = 10 ** 6; say("the store stays full: said every time, without end", not tried() and not tried()); s.bad = 0; say("  room again: everything is stored", tried() and s.files == there(), sorted(s.files))
        # the record of the firmware files that were sent (first.py), on this store: nothing goes to the Tempest before the store has the record without that file
        seen = []; memo = lambda: sorted(k for k in json.loads(s.files.get(os.path.join("safety", "steps.json"), b'{"nothing": 0}')) if k != "patch"); mine = lambda: sorted(k for k in a.sent if k != "patch")
        def out(data, tick): seen.append(memo()); return False
        def press(n):
            try: return a.firmware(n)
            except first.Problem as e: return dict(refused=str(e), notsent=isinstance(e, first.NotSent))
        s.page = dict(awake=lambda k: {}); a = first.Setup(web.DATA, send=out); a.made, a.path, a.say = (lambda: True), (lambda n: os.devnull), (lambda *x: None)
        s.slow = True; press(1); press(2); say("the record of the firmware files that were sent: in the store, also when the store only works while the program waits", mine() == memo() == ["1", "2"] and seen == [[], ["1"]], (mine(), memo(), seen))
        seen.clear(); press(1); say("  before a file goes out, the store has the record without it", seen == [["2"]] and mine() == memo() == ["1", "2"], (seen, mine(), memo()))
        seen.clear(); s.skip, s.bad = 1, 1; r = press(1); s.skip = s.bad = 0; say("  the last step of that saving fails: nothing goes out, said so, and everything counts as before, in the store too", not seen and r.get("notsent") and mine() == memo() == ["1", "2"], (seen, r, mine(), memo()))
        press(1); say("    the next try goes out", seen == [["2"]] and mine() == memo() == ["1", "2"], (seen, mine(), memo()))
        seen.clear(); s.skip, s.bad = 1, 10 ** 6; r = press(1); s.skip = s.bad = 0; say("  it keeps failing: nothing goes out, said so, and the store never remembers more than the window", not seen and r.get("notsent") and mine() == ["1", "2"] and set(memo()) <= set(mine()) and tried() and set(memo()) <= set(mine()), (seen, r, mine(), memo()))
        tried(); seen.clear(); s.skip, s.bad = 3, 10 ** 6; r = press(2); s.skip = s.bad = 0; say("  the store fails after the file went out: said as not saved, and the store remembers less than the window", seen == [["1"]] and r.get("unsaved") and mine() == ["1", "2"] and memo() == ["1"], (seen, r, mine(), memo()))
        say("  the next save brings the store up to date", tried() and memo() == ["1", "2"], memo())
        s.page["awake"] = lambda k: dict(error="The browser cannot keep this computer awake, so nothing was started.") if k["on"] else {}; seen.clear(); r = press(1)
        say("the browser cannot keep the computer awake: nothing goes out, said as it is, and everything counts as before, in the store too", not seen and r.get("notsent") and "awake" in r["refused"] and mine() == memo() == ["1", "2"], (seen, r, mine(), memo()))
        s.page = dict(awake=lambda k: {}, open=lambda k: dict(found=True)); s.clock = [0.0]; real = web.time; web.time = types.SimpleNamespace(monotonic=lambda: s.clock[0]); a.send = web.send
        try:
            s.asked.clear(); r = press(1); gone = range(1, web.count[0] + 2); [web.serve(len(h).to_bytes(4, "little") + h) for h in (json.dumps(dict(answer=k)).encode() for k in gone)]
            say("the page says nothing once it was handed a file: after a while told as a send whose end is not known; no file of that part counts, nothing is handed over twice, late answers, and answers to nothing, are dropped", r.get("unsure") and "did not answer" in r["unsure"] and r.get("lost") and mine() == memo() == ["2"] and s.asked.count("send") == 1 and not web.due and not web.answers and 30 <= s.clock[0] < 120, (r, mine(), memo(), s.asked, web.due, web.answers, s.clock))
            s.page["send"] = lambda k: {}; s.asked.clear(); t = s.clock[0]; r = press(1); say("  the same when it stops answering while the file is on its way", r.get("unsure") and "did not answer" in r["unsure"] and mine() == memo() == ["2"] and s.asked.count("send") == 1 and 30 <= s.clock[0] - t < 120, (r, mine(), memo(), s.asked))
        finally: web.time = real; s.clock = None
    finally: shutil.rmtree(web.DATA)
    migration(s, web, first)
    print("ALL PASS" if OK else "FAILED"); return not OK
if __name__ == "__main__": sys.exit(main())

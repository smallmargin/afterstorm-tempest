#!/usr/bin/env python3
"""Records the Tempest for the sample manager: sound from an input of the audio interface, starts and tempo from MIDI.

  Ear        what the Tempest reports over MIDI: pads, start and stop, tempo
  Recorder   listens to the chosen input all the time, so that a take can begin a little before it was started
             modes: pad (the app plays a pad), beat (from Play on the Tempest, a number of steps), sound (whatever comes)
  Source     the audio interface, through sounddevice (PortAudio); Practice = made-up sound for the demo
Audio and MIDI are timed with the same clock. After a take the sound is mixed to mono and its start and end are looked for;
nothing is cut away, a quarter of a second around it stays.
"""
import array, collections, math, struct, threading, time
import tempest_audio as A
AROUND, KEEP, QUIET_FOR, PATIENCE, LONGEST = .25, 3.0, .6, 3.0, 120          # seconds: kept around a take, kept while waiting, end of a sound, no sound after a pad, longest take
class RecordError(Exception): pass
class Ear:
    def __init__(s): s.lock, s.n, s.pads, s.moves, s.ticks, s.running = threading.RLock(), 0, collections.deque(maxlen=32), collections.deque(maxlen=32), collections.deque(maxlen=24 * 32 + 1), False      # pads apart from start and stop: a beat with many hits must not push its own start out
    def __call__(s, b, now=None):
        now = time.monotonic() if now is None else now; k = b[0]
        with s.lock:
            if k == 0xF8:
                if s.ticks and now - s.ticks[-1] > .25: s.ticks.clear()                      # slower than 10 BPM: it had stopped
                s.ticks.append(now); return
            kind = {0xFA: "start", 0xFB: "start", 0xFC: "stop"}.get(k) or ("pad" if k & 0xF0 == 0x90 and len(b) == 3 and b[2] else None)
            if not kind: return
            if kind != "pad": s.running = kind == "start"
            s.n += 1; (s.pads if kind == "pad" else s.moves).append((s.n, kind, now, (k & 15) + 1, *b[1:3]))
    def tick(s):
        """Seconds per clock tick (24 per quarter note), or None. Over all ticks at the present tempo: the longer, the more exact.
        Single ticks may come late (busy computer), so the middle one of many measurements counts; a whole BPM within the uncertainty is taken as meant."""
        t = list(s.ticks); best = None; n = 24
        if len(t) < 13: return None
        while True:
            w = t[-n:]; m = len(w) // 2; q = sorted((b - a) / m for a, b in zip(w, w[m:])); q = q[len(q) // 2]; r = [v - k * q for k, v in enumerate(w)]; c = sorted(r)[len(r) // 2]; off = sorted(abs(v - c) for v in r)[len(r) // 2]
            if best and off > max(1.5 * best[1], .0007): break                               # further back the tempo was another one
            best = q, off, w[-1] - w[0]
            if n >= len(t): break
            n *= 2
        whole = 2.5 / max(1, round(2.5 / best[0])); return whole if abs(best[0] / whole - 1) * best[2] < max(.0015, 3 * best[1]) else best[0]
    def now_tick(s, now):                                                                    # (asked by the audio's thread and the window's, filled by the MIDI thread)
        with s.lock: return s.tick() if s.ticks and now - s.ticks[-1] < .5 else None
    def last(s, kind, after=0):
        with s.lock: return next((e for e in reversed(s.pads if kind == "pad" else s.moves) if e[1] == kind and e[0] > after), None)
    def report(s, have=0, now=None):
        now = time.monotonic() if now is None else now
        with s.lock: t = s.now_tick(now); e = s.last("pad", have); return dict(heard=s.n, running=s.running, bpm=t and round(2.5 / t, 1), pad=dict(channel=e[3], note=e[4], velocity=e[5]) if e else None)
def db(v): return -120.0 if v <= 1e-6 else 20 * math.log10(v)
def peak(x): return max(max(x), -min(x)) if len(x) else 0.0
def bounds(x, rate, noise, start=None, length=None):
    """Mono samples -> (first, last + 1) of the sound itself. start: where a beat begins by the clock; length: exact length in samples."""
    top, step = peak(x), max(1, rate // 1000); ms = [peak(x[k:k + step]) for k in range(0, len(x), step)]; loud = max(3 * noise, top * 10 ** (-50 / 20)); tail = max(1.5 * noise, top * 10 ** (-60 / 20))
    def first(a, b, over):
        k = next((k for k in range(max(0, a // step), min(len(ms), b // step + 1)) if ms[k] > over), None)
        if k is None: return None
        p = next(i for i in range(k * step, min(len(x), (k + 1) * step)) if abs(x[i]) > over); return next((i for i in range(p, max(0, p - 5 * step), -1) if x[i - 1] < 0 <= x[i] or x[i - 1] > 0 >= x[i]), max(0, p - step))
    if start is None:
        a = first(0, len(x), loud); a = 0 if a is None else a
    else:                                                                                    # the hit on the first step, a little late or early against the clock
        near = [k for k in range(max(8, start // step - 15), min(len(ms), start // step + 60)) if ms[k] > loud and ms[k] > 3 * max(ms[max(0, k - 12):k - 2])]; a = first(near[0] * step - step, near[0] * step + 2 * step, max(ms[max(0, near[0] - 12):near[0] - 2]) * 2) if near else start; a = start if a is None else a
    if length: return a, min(len(x), a + length)
    k = next((k for k in range(len(ms) - 1, -1, -1) if ms[k] > tail), len(ms) - 1); return a, min(len(x), max(a + A.SHORTEST, (k + 1) * step + 5 * step))
def wav(x, rate): b = array.array("f", x).tobytes(); return b"RIFF" + struct.pack("<I", 48 + len(b)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 3, 1, rate, 4 * rate, 4, 32) + b"fact" + struct.pack("<II", 4, len(x)) + b"data" + struct.pack("<I", len(b)) + b
class Source:
    """The computer's audio inputs. PortAudio reads the list only when it starts, so it is restarted to find an interface that was just switched on."""
    def __init__(s):
        try: import sounddevice
        except (ImportError, OSError): raise RecordError("The recording library is missing. Install it with: pip install sounddevice")
        s.sd, s.stream = sounddevice, None
    def list(s):
        if not s.stream: s.sd._terminate(); s.sd._initialize()
        d = s.sd.default.device[0]; return [dict(id=x["name"], name=x["name"], channels=x["max_input_channels"], usual=i == d) for i, x in enumerate(s.sd.query_devices()) if x["max_input_channels"]]
    def open(s, name, channels, feed):
        i, x = next(((i, x) for i, x in enumerate(s.sd.query_devices()) if x["name"] == name and x["max_input_channels"]), (None, None))
        if x is None: raise RecordError("%s is not there. Is it switched on?" % name)
        rate, n = int(x["default_samplerate"]), max(channels)
        def got(data, frames, t, status):
            f = array.array("f", bytes(data)); feed([f[c - 1::n] for c in channels], time.monotonic() - max(0.0, min(.5, t.currentTime - t.inputBufferAdcTime)))
        try: s.stream = s.sd.RawInputStream(device=i, channels=n, samplerate=rate, blocksize=1024, dtype="float32", callback=got); s.stream.start()
        except s.sd.PortAudioError as e: s.close(); raise RecordError("%s can't be opened: %s" % (name, e))
        return rate
    def close(s):
        x, s.stream = s.stream, None
        if x: x.close()
class Recorder:
    def __init__(s, ear, source, play, keep):
        """play(**pad): plays a pad; keep(wav, start, end, dB): takes the finished recording, returns what the window shows of it."""
        s.ear, s.make, s.play, s.keep, s.lock, s.src = ear, source, play, keep, threading.RLock(), None; s.reset()
    def reset(s): s.blocks, s.total, s.rate, s.where, s.state, s.text, s.job, s.take, s.asked, s.clip, s.zeros = collections.deque(), 0, 0, (0, 0.0), "off", "", None, None, time.monotonic(), 0.0, 0
    def source(s):
        if not s.src: s.src = s.make()
        return s.src
    def inputs(s): return s.source().list()
    def open(s, name, channels):
        if not channels or len(channels) > 2 or min(channels) < 1: raise RecordError("Choose one input or a pair.")
        s.close(); s.reset(); s.rate = s.source().open(name, channels, s.feed); s.state = "ready"; s.turn = turn = object(); threading.Thread(target=s.watch, args=(turn,), daemon=True).start()
    def close(s):
        with s.lock: s.state = "off"; s.job = None
        if s.src: s.src.close()
    def watch(s, turn):
        while s.state != "off" and s.turn is turn:                                                             # nobody looks any more (window closed): let go of the input
            if time.monotonic() - s.asked > 90: s.close()                                    # a window in the background asks only once a minute
            elif s.total and time.monotonic() - s.where[1] > 3: s.close(); s.text = "No sound data any more. Is the audio interface still on? Choose it again."
            time.sleep(.5)
    # --- the audio thread --------------------------------------------------------------------------------------------
    def feed(s, x, began):
        """One block, one array per channel; began = time of its first sample."""
        with s.lock:
            if s.state == "off": return
            n = len(x[0]); p = max(map(peak, x)); s.where = s.total, began; s.blocks.append((s.total, x, p)); s.total += n; s.zeros = 0 if p else s.zeros + n
            if p >= .999: s.clip = began
            if s.state in ("waiting", "recording"): s.step(p, began, n)
            low = s.total - KEEP * s.rate if s.state != "recording" else s.job["from"] - 2 * AROUND * s.rate
            while s.state != "working" and s.blocks and s.blocks[0][0] + len(s.blocks[0][1][0]) < low: s.blocks.popleft()
    def at(s, t): return s.where[0] + round((t - s.where[1]) * s.rate)
    def step(s, p, began, n):
        j = s.job; first = s.total - n
        if s.state == "waiting":
            if j["mode"] == "beat":
                e = s.ear.last("start", j["heard"])
                if e and s.at(e[2]) < s.total: j["started"] = e[0]; j["from"] = max(s.blocks[0][0], s.at(e[2])); s.state = "recording"
            elif p > j["over"] and first >= j["armed"]: j["from"] = first; j["quiet"] = 0; s.state = "recording"
            elif j["mode"] == "pad" and s.total - j["armed"] > PATIENCE * s.rate: s.state, s.text = "nothing", "No sound came in. Is the Tempest connected to this input, and is this the note of the pad?"
        if s.state != "recording": return
        done = s.total - j["from"]
        if j["mode"] == "beat":
            t = s.ear.now_tick(began + n / s.rate) or j.get("tick")
            if t: j["tick"] = t; j["length"] = round(j["steps"] * 6 * t * s.rate)
            if s.ear.last("stop", j["started"]): s.state, s.text = "nothing", "The beat stopped before the take was complete."; return
            if t is None and done > 2 * s.rate: s.state, s.text = "nothing", "The Tempest sends no clock. Set System > MIDI Clock to Master, and its cable to USB."; return
            if t and j["length"] > LONGEST * s.rate: s.state, s.text = "nothing", "That is longer than %d s." % LONGEST; return
            if t and done >= j["length"] + AROUND * s.rate: s.finish()
        else:
            j["quiet"] = 0 if p > max(1.5 * j["noise"], j["top"] * 10 ** (-60 / 20)) else j["quiet"] + n; j["top"] = max(j["top"], p)
            if j["quiet"] > QUIET_FOR * s.rate or done >= j["most"] * s.rate: s.finish()
    # --- from the window ----------------------------------------------------------------------------------------------
    def noise(s):
        """What the input does while nothing plays: the calmer part of the last second."""
        p = sorted(b[2] for b in list(s.blocks)[-max(1, int(s.rate / 1024)):]); return p[len(p) // 4] if p else 0.0
    def start(s, mode, pad=None, steps=16, most=10.0):
        with s.lock:
            if s.state in ("off", "working"): raise RecordError("The input is not open." if s.state == "off" else "One moment, the last take is being worked on.")
            if s.total < .3 * s.rate: raise RecordError("One moment, the input is just being opened.")
            if mode not in ("pad", "beat", "sound") or not 1 <= steps <= 256 or not .05 <= most <= LONGEST: raise RecordError("This take makes no sense.")
            q = s.noise(); s.job = dict(mode=mode, heard=s.ear.n, armed=s.total, noise=q, over=max(4 * q, 10 ** (-50 / 20)), top=0.0, steps=steps, most=most, **{"from": s.total}); s.state, s.text, s.take, s.clip = "waiting", "", None, 0.0
        if mode == "pad":
            try: s.play(**(pad or {}))
            except Exception: s.state = "ready"; raise
    def stop(s):
        """Ends a take of open length early; otherwise calls it off."""
        with s.lock:
            if s.state == "recording" and s.job["mode"] != "beat": s.finish()
            elif s.state in ("waiting", "recording"): s.state = "ready"
    def finish(s): s.state = "working"; threading.Thread(target=s.work, args=(s.job, list(s.blocks), s.total), daemon=True).start()
    def work(s, j, blocks, total):
        try:
            a = max(blocks[0][0], j["from"] - round(AROUND * s.rate)); ch = [array.array("f") for _ in blocks[0][1]]
            for _, x, _ in blocks:
                for c, v in zip(ch, x): c.extend(v)
            ch = [c[a - blocks[0][0]:] for c in ch]; tops = [peak(c) for c in ch]
            if len(ch) == 2 and min(tops) > .02 * max(tops): x = array.array("f", [(p + q) / 2 for p, q in zip(*ch)])                 # one side silent: only the other
            else: x = ch[tops.index(max(tops))]
            top = peak(x)
            if top < max(2 * j["noise"], 1e-4): raise RecordError("Nothing was heard, only silence.")
            b, e = bounds(x, s.rate, j["noise"], *((j["from"] - a, j["length"]) if j["mode"] == "beat" else ())); e2 = min(len(x), e + round(AROUND * s.rate)); g = .95 / top
            got = s.keep(wav([v * g for v in x[:e2]], s.rate), b / s.rate, e / s.rate, 20 * math.log10(g))
            with s.lock: s.take, s.state, s.text = got, "done", "Too loud: the input was overdriven. Turn it down and record again." if s.clip or max(tops) >= .999 else ""
        except Exception as e:
            with s.lock: s.state, s.text = "nothing", str(e) or type(e).__name__
    def report(s, have=0):
        with s.lock:
            now = s.asked = time.monotonic(); last = [b[2] for b in list(s.blocks)[-6:]]; j = s.job or {}; r = dict(state=s.state, text=s.text, level=round(db(max(last, default=0)), 1), clip=bool(s.clip and now - s.clip < 2), silent=bool(s.rate and s.zeros > 2 * s.rate), take=s.take, **s.ear.report(have))
            if s.state == "recording": r.update(done=round((s.total - j["from"]) / s.rate, 2), of=round(j["length"] / s.rate, 2) if j.get("length") else j["most"] if j["mode"] != "beat" else None)
            return r

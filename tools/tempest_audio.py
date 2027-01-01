#!/usr/bin/env python3
"""Prepare sounds for the Tempest: any file macOS can read -> 16-bit mono 44.1 kHz, cut to a start and end.

A file that already has the right format is used sample for sample. Others go through macOS's afconvert (stereo is averaged).
  spec("FILE.wav@0.5-2") -> ("FILE.wav", 0.5, 2.0)      times in seconds, either may be left out
  load(path)             -> (samples, list of what was changed)
  part(pcm, start, end)  -> (samples, list of what was changed)
  loop_spec("FILE.wav@0.5-2@1.2") -> ("FILE.wav@0.5-2", 1.2)   the time from which the sound repeats, or None
  sustain(pcm, start, end, at)    -> (samples, first sample of the loop, list of what was changed)
  hits(pcm, sens)        -> [sample numbers where a hit starts], sens 0 (few) to 1 (many)
  louder(pcm)            -> (samples, list of what was changed): peak at full level, as nearly all factory sounds have it
A start inside the sound moves to a quiet point close by: rather earlier than later, so that a hit keeps its beginning, 4.5 ms at most.
If it is still loud there, the sound fades in over 1 ms. An end inside the sound, or a file that stops abruptly, gets a 5 ms fade-out.
A sustained sound plays to its end once and then repeats from `at` to the end. So that the joint can't be heard, `at` moves
(15 ms at most) to where the wave before it looks most like the wave before the end, and the last 50 ms blend from one into the
other. A loop from the very start stays as it is: nothing comes before it, and a drum loop must keep its length.
"""
import array, math, os, re, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tempest_make_userbank as U
RATE, NEAR, QUIET, SHORTEST = 44100, 220, 64, 32          # 220 samples = 5 ms; QUIET: a first or last level this small needs no fade
EARLIER, LATER, IN = 200, 44, 44         # a start moves by 4.5 ms earlier or 1 ms later at most (less than one step of the arrow keys in the sample manager, 5 ms); fade-in of 1 ms
LOOP, JOINT = 64, (661, 2205)          # shortest loop; joint of a loop: moved by 15 ms at most, blended over 50 ms
class AudioError(Exception): pass
s16 = lambda v: v - 65536 if v & 0x8000 else v
def spec(text):
    m = re.fullmatch(r"(.+?)@(\d*\.?\d*)-(\d*\.?\d*)", text, re.S)
    if not m or not (re.search(r"\d", m[2]) or re.search(r"\d", m[3])): return text, 0.0, None
    st, en = (float(x) if re.search(r"\d", x) else None for x in m.groups()[1:])
    if en is not None and en <= (st or 0): raise AudioError("%s: the end must come after the start" % text)
    return m[1], st or 0.0, en
def right(path):
    """The samples of a file that needs no conversion, or None."""
    try: return U.wav(path)
    except SystemExit: return None
def afconvert(path):
    """The samples of any other sound file, by the converter that comes with macOS."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "out.wav"); why = ""
        for extra in (["--mix", "-r", "127"], ["-r", "127"], ["--mix"], []):        # afconvert refuses options that a file does not need
            r = subprocess.run(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@44100", "-c", "1", *extra, os.path.abspath(path), out], capture_output=True, text=True)
            pcm = right(out) if r.returncode == 0 and os.path.isfile(out) else None
            if pcm is not None: return pcm
            why = why or (r.stderr.strip().splitlines() or ["unknown"])[0]
        raise AudioError("%s: cannot be read as a sound (%s)" % (path, why))
convert = afconvert                                        # (the web page puts the browser's converter here)
def load(path):
    if not os.path.isfile(path): raise AudioError("%s: no such file" % path)
    pcm = right(path); return (pcm, []) if pcm is not None else (convert(path), ["converted to 16-bit mono 44.1 kHz"])
def zero(pcm, at):
    """The quiet point where a start at `at` belongs: `at` itself if the wave is next to zero or passes zero there, else such a place close by, rather
    earlier than later. None there (a deep bass): `at` stays, and the sound fades in. Asked again, it gives the same place."""
    # quiet, or the one of the two samples around a pass through zero that is nearer to it, whether that is the first or the second
    rest = lambda k: abs(s16(pcm[k])) <= QUIET or any(0 <= n < len(pcm) and (s16(pcm[n]) < 0) != (s16(pcm[k]) < 0) and abs(s16(pcm[k])) <= abs(s16(pcm[n])) for n in (k - 1, k + 1))
    if not 0 < at < len(pcm) or rest(at): return at
    return min((k for k in range(max(1, at - EARLIER), min(len(pcm), at + LATER + 1)) if rest(k)), key=lambda k: abs(s16(pcm[k])) + (60 * (at - k) if k < at else 180 * (k - at)), default=at)
def fadein(x, did):
    """x: samples of a sound that was cut at its start; still loud there: 1 ms of fade."""
    if abs(s16(x[0])) > QUIET:
        n = min(IN, len(x)); did.append("faded in over the first ms")
        for k in range(n): x[k] = int(s16(x[k]) * k / n) & 0xFFFF
def part(pcm, start=0.0, end=None, shared=False, exact=False):
    """shared: the audio stays as it is on the chip, only the start moves: nothing can be faded in. exact: cut where asked and not one sample changed."""
    a, b = round(start * RATE), len(pcm) if end is None else min(len(pcm), round(end * RATE)); did = []
    if a >= len(pcm): raise AudioError("the start (%.3f s) is after the end of the sound (%.3f s)" % (start, len(pcm) / RATE))
    if a: a = a if exact else zero(pcm, a); did.append("starts at %.3f s" % (a / RATE))
    cut = b < len(pcm); out = array.array("H", pcm[a:b])
    if cut: did.append("ends at %.3f s" % (b / RATE))
    if len(out) < SHORTEST: raise AudioError("only %d samples left" % len(out))
    if exact: did.append("not changed" + (", may click" if max(abs(s16(out[0])), abs(s16(out[-1]))) > 8 * QUIET else "")); return out, did
    if a and shared and abs(s16(out[0])) > 8 * QUIET: did.append("may click at the start")
    if a and not shared: fadein(out, did)
    if abs(s16(out[-1])) > QUIET:
        n = min(NEAR, len(out)); did.append("faded out over the last 5 ms")
        for k in range(n): out[len(out) - n + k] = int(s16(out[len(out) - n + k]) * (n - 1 - k) / n) & 0xFFFF
    return out, did
def loop_spec(text):
    m = re.fullmatch(r"(.+?@\d*\.?\d*-\d*\.?\d*)@(\d*\.?\d*)", text, re.S)
    return (re.sub(r"@-$", "", m[1]), float(m[2])) if m and re.search(r"\d", m[2]) else (text, None)
def sustain(pcm, start, end, at, exact=False):
    a, b = round(start * RATE), len(pcm) if end is None else min(len(pcm), round(end * RATE)); did = []
    if a >= b: raise AudioError("the start (%.3f s) is after the end of the sound (%.3f s)" % (start, b / RATE))
    if a: a = a if exact else zero(pcm, a); did.append("starts at %.3f s" % (a / RATE))
    if b < len(pcm): did.append("ends at %.3f s" % (b / RATE))
    w = array.array("H", pcm[a:b]); n = len(w); k = max(0, round(at * RATE) - a)
    if a and n and k > IN + JOINT[0] and not exact: fadein(w, did)          # (repeated from the start or nearly: the fade would come back in every round)
    x = [s16(v) for v in w]
    if k >= n: raise AudioError("the point to repeat from (%.3f s) is after the end of the sound (%.3f s)" % (at, b / RATE))
    if n - k < LOOP: raise AudioError("the repeated part must be at least %.0f ms long" % (1000 * LOOP / RATE))
    if exact: did.append("not changed" + (", may click" if max(abs(x[0]), abs(x[k] - x[-1])) > 8 * QUIET else ""))
    elif k:
        far = min(JOINT[0], (n - k) // 4); w = min(JOINT[1], k, (n - k) // 2); step = max(1, w // 400); end_ = x[n - w::step]; e2 = sum(v * v for v in end_); best = None
        for d in sorted(range(-min(far, k - w), min(far, n - k - LOOP) + 1), key=abs):
            y = x[k + d - w:k + d:step]; q = sum(map(int.__mul__, y, end_)) / (math.sqrt(e2 * sum(v * v for v in y)) or 1) - .02 * abs(d) / JOINT[0]        # nearly as good and nearer wins
            if best is None or q > best[0] + 1e-9: best = q, d
        k += best[1]; r = max(0.0, best[0])
        if any(abs(x[n - w + j] - x[k - w + j]) > 2 for j in range(w)):
            for j in range(w): t = (j + 1) / (w + 1); g = 1 / math.sqrt(t * t + (1 - t) ** 2 + 2 * r * t * (1 - t)); x[n - w + j] = max(-32768, min(32767, round(g * ((1 - t) * x[n - w + j] + t * x[k - w + j]))))
            did.append("joint blended over %.0f ms" % (1000 * w / RATE))
    did.append("repeats from %.3f s" % ((a + k) / RATE)); return array.array("H", [v & 0xFFFF for v in x + [x[k]]]), k, did
def edges(pcm, hop=64):
    """Two levels per hop: of the upper frequencies, and of the whole sound (peak). The slow part of hits(); can be kept."""
    e, p, last = [], [], 0
    for k in range(len(pcm) // hop):
        t = 0; x = [v - 65536 if v & 0x8000 else v for v in pcm[k * hop:(k + 1) * hop]]
        for v in x: t += abs(v - last); last = v
        e.append(t / hop); p.append(max(max(x), -min(x)))
    return e, p
def hits(pcm, sens=.7, least=.05, hop=64, e=None):
    """Where hits start: the upper frequencies, or else the whole level, jump up against the 30 ms before. At least `least` seconds apart."""
    e, p = e or edges(pcm, hop); n = len(e)
    if n < 8 or not max(e): return [0]
    jump = 1.35 + 3.2 * (1 - sens) ** 1.5; quiet = 10 ** (-(30 + 20 * sens) / 20); back, gap = 20, max(1, round(least * RATE / hop)); out = []
    for x, ahead, mean in ((e, 3, True), (p, 8, False)):                                    # a kick may have no upper frequencies: then its level tells
        floor = max(x) * quiet; rise = []
        for k in range(n):
            a, b = max(x[k:k + ahead]), x[max(0, k - back):k]; b = (sum(b) / len(b) if mean else max(b)) if b else 0; rise.append((a + floor) / (b + floor) if a > 2 * floor else 0)
        for k in sorted((k for k in range(n) if rise[k] >= jump), key=lambda k: -rise[k]):  # the clearest ones first
            j = next((q for q in range(k, min(n, k + ahead + 2)) if x[q] >= max(x[k:k + ahead + 1]) * .3), k)
            if all(abs(j - q) >= gap for q in out): out.append(j)
    spots = [zero(pcm, max(0, j * hop - 16)) if j else 0 for j in out]; first = next((k for k in range(n) if p[k] > 2 * max(p) * quiet), 0) * hop       # the sound itself starts here, hit or not
    if not spots or min(spots) - first > least * RATE: spots.append(zero(pcm, max(0, first - 16)) if first else 0)
    return sorted(set(spots))
def louder(pcm, top=None):
    """top: the peak to go by, if this is a piece of something larger."""
    top = top or max((abs(s16(v)) for v in pcm), default=0); g = 32767 / top if top else 1
    if g < 1.012: return pcm, []
    return array.array("H", [max(-32768, min(32767, round(s16(v) * g))) & 0xFFFF for v in pcm]), ["%.1f dB louder" % (20 * math.log10(g))]

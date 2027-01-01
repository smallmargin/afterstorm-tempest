#!/usr/bin/env python3
"""Add, change and undo sounds on the Tempest. Needs the RELAY, FAST, USER or NAMES Main OS and the FLASH3 or FLASH4 SAM firmware.

  tempest_sounds.py show
  tempest_sounds.py add [NUMBER=]SOUND [[NUMBER=]SOUND ...] --bank BANK_DUMP.bin --keep DIR [--write --backup FULL_DUMP.bin]
  tempest_sounds.py rename NUMBER="New name" [...] --bank BANK_DUMP.bin --keep DIR [--write --backup FULL_DUMP.bin]
  tempest_sounds.py remove NUMBER [...] --bank BANK_DUMP.bin --keep DIR [--write --backup FULL_DUMP.bin]
  tempest_sounds.py waves [NUMBER ...] --bank BANK_DUMP.bin --keep DIR [--write --backup FULL_DUMP.bin]
  tempest_sounds.py pictures --bank BANK_DUMP.bin --keep DIR [--write --backup FULL_DUMP.bin]
  tempest_sounds.py undo --write
NUMBER is the number on the panel. 1-464 replaces a factory sound; 465-640 are the extra numbers "User 1" to "User 176",
which only the USER Main OS can choose. Without a number a sound gets the first free extra one.
SOUND is an audio file, or the number of a sound that is already on the Tempest. Either may be followed by @START-END in
seconds: 480=loop.wav@2-3.5 or 481=467@4.25- . Rules for cutting: tempest_audio.py. A sound that runs to the end of a
recording shares its audio, so a later start of the same recording takes no extra space.
A second @ makes a file sound for as long as the note: pad.wav@0-3.5@1.2 plays to 3.5 s, then repeats 1.2 to 3.5 s without end;
drums.wav@-@0 repeats the whole file. The joint is made smooth, see tempest_audio.py.
Waves repairs the short factory waveforms that buzz (all of them, or the given numbers): corrected copies under the same
numbers and names; the factory data stays as it is. With add, --cycle takes each file as one cycle of a wave that sounds as
long as the note, instead of a sound that plays once.
Without --write nothing is changed. Add sounds in batches: every change starts a new 128 KB page.

Every change is a new list in blank flash, holding all replaced sounds, old and new. The new list is written and read
back first; one link word in the list before it then switches it on. Undo clears the first word of the newest list.
Nothing is erased, so each change uses up space for good. Remove leaves a sound out of the new list: a factory number
plays its factory sound again, an extra number is free again. The audio stays in the flash, unused.

The file name of each sound is stored too; the NAMES Main OS shows its first 18 characters for numbers 465-640: list word 3 = offset of the name table,
word 4 = number of entries; an entry is 16 words: sound index, then 30 ASCII characters, zero padded, sorted by index.
The SAM firmware does not read any of this.

Pictures (for the waveform on the Sample page, Main OS WAVE): `pictures` stores a small picture of every sound that has none, the
factory ones from the bank dump. Each also carries its sound's duration, for the Length line of the Main OS LENLINE, hidden in levels
that are drawn alike (duration, hide, timed); pictures made by an early version of this tool have none and are made again by `pictures`. A picture is 64 words: 256 levels of 0-15, four bits each, the first in the low bits of the first
byte; a level is the loudest sample in that 256th of the sound, on a square-root scale, the loudest of the sound = 15. Pictures lie
anywhere in the flash, written once. The list names them in its name table: an entry with index 2000h + sound holds the picture's
offset and page; index 23FFh holds the start of the run of the 464 factory pictures. SAM firmware FLASH20 answers the name query for
such an index with the picture; the tool writes pictures only when the chip does that (FLASH19 and earlier would lose the names
of a list with more than 640 entries).
"""
import argparse, array, collections, hashlib, json, math, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tempest_sam_flash as F, tempest_make_userbank as U, tempest_audio as A
FIRST, PAGES, HEAD, NONE = 0xA0, 0x200, (0x6142, 0x6B6E), 0xFFFF
LENGTH1, STEP, MARK = 132.3, (10000 / 3) ** (1 / 126), 0x5AA5       # the Length setting: samples at 1, and how much longer each step is; the mark of a picture that knows its duration
FACTORY, COUNT, MODEL, NLEN = 464, 640, 27, 16          # extra sounds use the settings of factory sound 27, a plain one-shot
PICS, PICW, BASE, MOSTE = 0x2000, 64, 1023, 1408        # picture entries: index PICS + sound; words in a picture; the entry of the factory run; most entries in a name table (FLASH20; before: 640)
SERVES = (0x2E10, [0xD549, MOSTE + 1], 0x2E20, [0xD0CE, 0x2CF9])      # what FLASH20 has in its name query (build_sam_pict_patch.py): the limit, and the jump to the picture part
ENGINES = {632: "Kick", 633: "FM Drum", 634: "Snare", 635: "Clap", 636: "Metal"}      # counted from 0: the drum engines of our sample chip firmware. The sample manager keeps samples away from them; here only: a name without a sound is allowed on these numbers
KEPT = (637, 638, 639)                                  # numbers of the chip's engine range that have no engine: they take no sample and are silent. The sample manager puts nothing there; a name left there goes with the next change
class ListError(Exception): pass
def place(r): st, lo, en = U.fields(r); hi = (r[0x0F] >> 6 & 7) << 24; return hi | st, hi | lo, hi | en
def set_place(r, st, lo, en):
    if st >> 24 != en >> 24: raise ListError("a sound may not cross a 32 MB boundary")
    U.set_fields(r, st & 0xFFFFFF, lo & 0xFFFFFF, en & 0xFFFFFF); r[0x0F] = r[0x0F] & ~0x1C0 | st >> 24 << 6
Ref = collections.namedtuple("Ref", "record start")          # a sound that uses the settings and audio of another, from address `start`
Loop = collections.namedtuple("Loop", "record pcm loop")     # a sound that repeats from sample `loop` on; the last sample is the first of the loop once more
CYCLE, WAVE, WAVES = 128, 388, range(368, 464)              # own single cycles get this length and the settings of factory wave 389 (Piano1)
POINTERS = {3: 5, 4: 33, 6: 27, 7: 31}                       # record words that point into the record itself, the same in all 464
def moved(r, off):
    """The same record for offset `off` of a list page."""
    r = list(r); base = r[3] - POINTERS[3]
    if any(r[k] - d != base for k, d in POINTERS.items()): raise ListError("a record has unexpected pointers")
    for k, d in POINTERS.items(): r[k] = off + d
    return r
def factory(bank, i): at = U.RECS - U.BANK + i * U.RLEN; return list(bank[at:at + U.RLEN])
def closed(bank, i):
    """The looped factory sound i with the right sample after its loop, or None if it is right already.
    A voice blends each sample into the next; after the last one of the loop that must be the first one again."""
    r = factory(bank, i); st, lo, en = place(r); pcm = list(bank[st - U.BANK:en + 1 - U.BANK])
    if once(r) or pcm[-1] == pcm[lo - st]: return None
    pcm[-1] = pcm[lo - st]; return Loop(tuple(r), pcm, lo - st)
def cycle(bank, pcm):
    """One cycle of any length -> the same cycle in 128 samples, without the overtones that do not fit."""
    n = len(pcm); x = [A.s16(v) for v in pcm]
    if not 8 <= n <= 8192: raise A.AudioError("%d samples; one cycle has 8 to 8192" % n)
    if n != CYCLE:
        w = [(math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n)) for k in range(n)]; y = [sum(x) / n] * CYCLE
        for h in range(1, min(CYCLE // 2, (n + 1) // 2)):
            a, b = (sum(v * w[h * k % n][j] for k, v in enumerate(x)) * 2 / n for j in (0, 1))
            for k in range(CYCLE): t = 2 * math.pi * h * k / CYCLE; y[k] += a * math.cos(t) + b * math.sin(t)
        top = max(map(abs, y)); x = [round(v * min(1, 32767 / top)) if top else 0 for v in y]
    x = [v & 0xFFFF for v in x]; return Loop(tuple(factory(bank, WAVE)), x + x[:1], 0)
def sustained(bank, pcm, start, end, at, exact=False):
    """A sound of your own that repeats from `at` (seconds in the file) on -> (Loop, list of what was changed)."""
    x, k, did = A.sustain(pcm, start, end, at, exact); return Loop(tuple(factory(bank, MODEL)), list(x), k), did
def once(r): st, lo, en = place(r); return en - lo <= 16     # plays once: only a short, normally silent loop at the end
def ref(rd, bank, old, j, start, end):
    """Sound number j + 1 from `start` to `end` seconds -> (Ref or samples, list of what was changed)."""
    if j not in old and j >= FACTORY: raise ListError("no sound at %d to take from" % (j + 1))
    r = old.get(j) or factory(bank, j); st, lo, en = place(r); a, did = round(start * A.RATE), []
    if not once(r):
        if a or end is not None: raise ListError("%d is a looped sound; it can be used whole, but not cut" % (j + 1))
        return Ref(tuple(r), st), did
    if end is not None and st + round(end * A.RATE) < lo: return A.part(rd(st, lo - st), start, end)
    if a:
        if st + a >= lo - A.SHORTEST: raise ListError("%d is only %.3f s long" % (j + 1, (lo - st) / A.RATE))
        lead = min(a, A.EARLIER + 1); near = rd(st + a - lead, min(lead + A.LATER + 1, lo - (st + a - lead))); to = A.zero(near, lead); a += to - lead; did.append("starts at %.3f s" % (a / A.RATE))
        if abs(A.s16(near[to])) > 8 * A.QUIET: did.append("may click at the start")
    return Ref(tuple(r), st + a), did
def chain(rd):
    """rd(address, words). -> [(page, live, link)], following the same rules as the firmware's guard."""
    out, p = [], FIRST
    while True:
        w = rd(p << 16, 512)
        if p == FIRST and w[1] != HEAD[1]:                   # a clean-up was interrupted: the second anchor
            v = rd(p + 1 << 16, 512)
            if v[1] == HEAD[1]: p, w = p + 1, v
        if w[1] != HEAD[1]:
            if not out and w[:3] != [NONE] * 3: raise ListError("page %X holds something that is not a sound list" % p)
            return out
        out.append((p, w[0] == HEAD[0], w[2]))
        if not p < w[2] < PAGES: return out
        p = w[2]
def entries(rd, page):
    """{index: 45-word record} of one list, plus the number of words it uses."""
    w = rd(page << 16, 0x800); got, end = {}, 0x800
    for s in range(128):
        k = w[0x129 + s]
        while k + 1 < 0x800 and w[k] != NONE: got[w[k] << 7 | s] = w[k + 1]; k += 2
    if got: end = max(got.values()) + U.RLEN; w = rd(page << 16, end)
    return {i: w[o:o + U.RLEN] for i, o in got.items()}, end
def table(rd, page):
    """The name table of one list as words, and its end (0 without one). It holds names and, from index PICS on, pictures."""
    w = rd(page << 16, 512); at, n = w[3], w[4]
    if at == NONE: return [], 0
    if not (0x800 <= at and 0 < n <= MOSTE and at + n * NLEN <= 0x10000): raise ListError("list at page %X: damaged name table" % page)
    return rd((page << 16) + at, n * NLEN), at + n * NLEN
def names(rd, page):
    """{index: name} of one list, plus the end of its name table (0 without one)."""
    w, end = table(rd, page)
    return {w[k]: array.array("H", w[k + 1:k + NLEN]).tobytes().split(b"\0")[0].decode("ascii", "replace") for k in range(0, len(w), NLEN) if w[k] < PICS}, end
def pictures(rd, page):
    """{index: word address of its picture} of one list; under BASE the start of the run of factory pictures."""
    w, _ = table(rd, page); return {w[k] - PICS: w[k + 2] << 16 | w[k + 1] for k in range(0, len(w), NLEN) if PICS <= w[k] <= PICS + BASE}
def serves(rd):
    """Does the sample chip's firmware answer picture questions? Read from its own program in the flash."""
    return list(rd(SERVES[0], 2)) == SERVES[1] and list(rd(SERVES[2], 2)) == SERVES[3]
def span(r):
    """(first sample, one past the last) of what the chip takes as "the sound" for start and end points: up to the loop start, or with a
    loop of 64 samples or more up to the loop's end."""
    st, lo, en = place(r); return (st, en + 1) if en - lo + 1 >= 64 else (st, lo)
def picture(words):
    """The picture of a sound (16-bit samples as unsigned words): 64 words, see the head of this file."""
    pcm = array.array("h", array.array("H", words).tobytes()); n = len(pcm)
    if not n: return [0] * PICW
    peaks = []
    for c in range(256):
        a = c * n // 256; seg = pcm[a:max(a + 1, (c + 1) * n // 256)]; peaks.append(max(max(seg), -min(seg)))
    top = max(peaks); lev = [min(15, int(15 * math.sqrt(p / top) + .5)) if top else 0 for p in peaks]
    lev[0] = max(lev[0], 1)                                 # a picture never starts with a zero byte: zeros are the chip's answer for "none" (level 1 is drawn like 0)
    return list(array.array("H", bytes(a | b << 4 for a, b in zip(*[iter(hide(lev, duration(n)))] * 2))))
def height(level): return level * 5 >> 3                    # dots above and below the middle row, as the Main OS draws it
def duration(n):
    """A sound's length as the pictures carry it: high byte E, the shortest Length setting (1 = 3 ms, 127 = 10 s, on as far as needed) that
    is not shorter than the sound; low byte how much longer it is, in 2048ths of the sound."""
    e = next(e for e in range(1, 256) if LENGTH1 * STEP ** (e - 1) >= n); return e << 8 | min(255, round(2048 * (LENGTH1 * STEP ** (e - 1) / n - 1)))
def bit(column): return (4 * (column % 8) + 31 - column // 8) % 32      # which of the 32 bits this column counts for
def hide(lev, v):
    """The same picture to the eye, with a number in it: ten heights are drawn from sixteen levels, so six pairs look alike (0 and 1, 2 and 3,
    5 and 6, 8 and 9, 10 and 11, 13 and 14). A bit is 1 when an odd number of its eight columns has an odd level."""
    lev = list(lev); v = v << 16 | v ^ MARK
    for b in range(32):
        mine = [c for c in range(256) if bit(c) == b and c]    # never the first column: the first byte must not get 0
        if (sum(lev[c] & 1 for c in range(256) if bit(c) == b) ^ v >> b) & 1:
            twin = [(c, m) for c in mine for m in (lev[c] - 1, lev[c] + 1) if 0 <= m <= 15 and height(m) == height(lev[c])]
            c, m = twin[0] if twin else max(((c, lev[c] - 1) for c in mine), key=lambda x: x[1]); lev[c] = m      # none that looks alike: one dot less in the tallest of the eight
    return lev
def timed(words):
    """What duration() gave when the picture was made; None in a picture made by an early version of this tool, which has no such number."""
    v = 0
    for k in range(0, PICW, 2): v = (v << 1 | v >> 31) & 0xFFFFFFFF ^ (words[k] | words[k + 1] << 16) & 0x11111111
    return v >> 16 if v >> 16 == v & 0xFFFF ^ MARK else None
def levels(words): return [w >> s & 15 for w in words for s in (0, 4, 8, 12)]
SPELLED = str.maketrans({"ß": "ss", "ẞ": "SS", "ø": "o", "Ø": "O", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "ð": "d", "Ð": "D", "þ": "th", "Þ": "Th", "ı": "i", "“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "×": "x"})
def letters(s):
    """A name in the letters the Tempest can show: é becomes e, ß becomes ss. What has no such form (emoji, other scripts) goes out."""
    return re.sub(r"[^ -~]", "", unicodedata.normalize("NFKD", re.sub(r"\s", " ", str(s)).translate(SPELLED)))
def cut(s): return s.encode("ascii", "replace")[:2 * (NLEN - 1)].decode()
def name_words(i, s):
    b = s.encode("ascii", "replace")[:2 * (NLEN - 1)]; return [i] + list(array.array("H", b + bytes(2 * (NLEN - 1) - len(b))))
def build(page, old, sounds, bank, called={}, start=None, pics=None):
    """List for `page` with the records in `old` and new ones for `sounds`; audio follows the list unless given.
    pics: None = a list without pictures. Else {index: address of a picture that is in the flash, or its 64 words}; under BASE the
    address of the run of factory pictures, under "run" its words (464 pictures). A new sound with audio gets its picture here."""
    want = sorted(set(old) | set(sounds)); called_as = called; called = [i for i in sorted(set(want) | set(ENGINES)) if called.get(i)]; shown = []
    if pics is not None:
        pics = dict(pics); run = pics.pop("run", None); base = pics.pop(BASE, None); made = [i for i in want if i in sounds and not isinstance(sounds[i], Ref) and i not in pics]
        shown = sorted({i for i in pics if i in want or i >= FACTORY} | set(made) | ({i for i in range(FACTORY) if i not in want} if run or base is not None else set()))
        if len(called) + len(shown) + 1 > MOSTE: raise ListError("too many names and pictures for one list")
    size = 0x800 + len(want) * U.RLEN + (len(called) + len(shown) + (pics is not None)) * NLEN; at = start or (page << 16) + (size + 63) // 64 * 64; parts, info = [], []
    L = [NONE] * 0x800; L[0:2] = HEAD; L[0xE8], L[0xE9] = 0x00C4, page; lp = 0x1B0
    for s in range(128): L[0x129 + s] = 0x1AC
    order = sorted(want, key=lambda i: (i & 127, i)); pcm = {i: array.array("H", tail(sounds[i])) for i in order if i in sounds and not isinstance(sounds[i], (Ref, Loop))}; where, kept = {}, []; pcm.update({i: array.array("H", sounds[i].pcm) for i in order if isinstance(sounds.get(i), Loop)})
    for i in sorted(pcm, key=lambda i: -len(pcm[i])):            # a sound that is the end of a longer one shares its audio
        b = pcm[i].tobytes(); j = next((j for j, big in kept if big.endswith(b)), None)
        if j is None: kept.append((i, b))
        else: where[i] = j
    for i in [i for i in order if i in pcm and i not in where]:
        n = (len(pcm[i]) + 31) // 32 * 32
        if at >> 24 != at + n - 1 >> 24: at = (at >> 24) + 1 << 24        # keep each sound within one 32 MB half
        body = list(pcm[i]) + [0] * (n - len(pcm[i])); where[i] = at + len(pcm[i]) - 1
        if parts and parts[-1][0] + len(parts[-1][1]) == at: parts[-1][1].extend(body)
        else: parts.append((at, body))
        at += n
    last = None
    for i in order:
        off = len(L); s = i & 127
        if s != last: lp += 2 if last is not None else 0; L[0x129 + s] = lp; last = s
        if isinstance(sounds.get(i), Loop): x = sounds[i]; r = list(x.record); en = where[i] if where[i] >= COUNT else where[where[i]]; st = en + 1 - len(x.pcm); set_place(r, st, st + x.loop, en)
        elif i in pcm:
            r = factory(bank, i if i < FACTORY else MODEL)
            if not once(r): r = factory(bank, MODEL)                  # a one-shot in place of a looped factory sound: the settings of an extra sound
            en = where[i] if where[i] >= COUNT else where[where[i]]; set_place(r, en + 1 - len(pcm[i]), en - 8, en)
        elif i in sounds: r = list(sounds[i].record); set_place(r, sounds[i].start, *place(r)[1:])
        else: r = old[i]
        r = moved(r, off); st, lo, en = place(r); info.append(dict(index=i, start=st, loop=lo, end=en, record=(page << 16) + off, new=i in sounds)); L += r; L[lp:lp + 2] = [i >> 7, off]; lp += 2
    lp += 2
    if lp > 0x800: raise ListError("too many sounds in one list")
    if pics is not None:
        placed = {x["index"]: (x["start"], x["loop"], x["end"]) for x in info}; fresh = []; at = (at + 63) // 64 * 64
        if run and len(run) != FACTORY * PICW: raise ListError("the run of factory pictures has the wrong length")
        if run: base = at; fresh += run; at += len(run)
        for i in made: st, lo, en = placed[i]; pics[i] = list(picture(pcm[i][:(en + 1 if en - lo + 1 >= 64 else lo) - st]))
        for i in shown:
            if i not in pics: pics[i] = base + PICW * i                   # a factory sound: its place in the run
            elif not isinstance(pics[i], int) and len(pics[i]) != PICW: raise ListError("a picture has the wrong length")
            elif not isinstance(pics[i], int): fresh += pics[i]; pics[i] = at; at += PICW
        if fresh: parts.append((at - len(fresh), fresh))
        where_ = [(PICS + i, pics[i]) for i in shown] + ([(PICS + BASE, base)] if base is not None else [])
    else: where_ = []
    if called or where_:
        L[3:5] = len(L), len(called) + len(where_); [L.extend(name_words(i, called_as[i])) for i in called]
        for i, a in where_: L.extend([i, a & 0xFFFF, a >> 16] + [NONE] * (NLEN - 3))
    parts = [(a, w + [NONE] * (-len(w) % 64)) for a, w in parts] + [(page << 16, L + [NONE] * (-len(L) % 64))]
    if any(not F.LO <= a or a + len(w) > F.HI for a, w in parts): raise ListError("not enough space left")
    return parts, info
def used_end(rd, lists):
    end = FIRST << 16
    for p, _, _ in lists:
        e, n = entries(rd, p); n = max(n, names(rd, p)[1]); end = max([end, (p << 16) + n] + [place(r)[2] + 1 for r in e.values()] + [a + PICW * (FACTORY if i == BASE else 1) for i, a in pictures(rd, p).items()])
    return end
def tail(pcm):
    """A sound as it is stored: at least 32 zero samples at the end, for the silent loop."""
    pcm = list(pcm); z = 0
    while z < len(pcm) and pcm[-1 - z] == 0: z += 1
    return pcm + [0] * max(0, 32 - z)
def plan(rd, sounds, bank, say=lambda *a: None, called={}, drop=(), quick=False, pics=None):
    """-> (previous list's page or None, new page, parts, info, present words of each part), or None if there is nothing to change.
    quick: the chip itself refuses a block that isn't blank (58h), so of the audio only the start is looked at. What an interrupted
    transfer leaves behind begins there. pics: pictures to add, as for build(). Pictures are kept and made only if the chip serves them."""
    lists = chain(rd); live = [p for p, ok, _ in lists if ok]; old = entries(rd, live[-1])[0] if live else {}; was = names(rd, live[-1])[0] if live else {}; gone = set(drop) - set(sounds)
    had = pictures(rd, live[-1]) if live else {}; show = serves(rd)
    if gone - set(old): raise ListError("no own sound at %s to remove" % ", ".join(str(i + 1) for i in sorted(gone - set(old))))
    old = {i: r for i, r in old.items() if i not in gone}; called = {**{i: n for i, n in was.items() if i not in gone}, **{i: None for i in sounds}, **called}; page = FIRST
    for i in [i for i in sounds if i in old]:
        st, lo, en = place(old[i])
        if isinstance(sounds[i], Ref): r = list(sounds[i].record); set_place(r, sounds[i].start, *place(r)[1:]); same = moved(r, 0) == moved(old[i], 0)
        elif isinstance(sounds[i], Loop): x = sounds[i]; q = list(x.record); set_place(q, st, lo, en); same = en - st + 1 == len(x.pcm) and lo - st == x.loop and moved(q, 0) == moved(old[i], 0) and list(rd(st, len(x.pcm))) == list(x.pcm)
        else: pcm = tail(sounds[i]); same = en - st + 1 == len(pcm) and lo == en - 8 and list(rd(st, len(pcm))) == pcm
        if same: say("sound %d is already on the chip" % (i + 1)); sounds = {k: v for k, v in sounds.items() if k != i}; called[i] = called[i] or was.get(i)
    lost = [i + 1 for i, n in called.items() if n and i not in old and i not in sounds and i not in ENGINES and i not in KEPT]
    if lost: raise ListError("no own sound at %s to name" % ", ".join(map(str, lost)))
    if not sounds and not gone and {i: cut(n) for i, n in called.items() if n} == was and not (pics and show): return None
    if show:
        run = "run" in (pics or {})                              # a new run of factory pictures: the numbers that pointed into the old one follow
        pics = {**{i: a for i, a in had.items() if i == BASE or (i not in gone and i not in sounds and not (run and i < FACTORY and i not in old))}, **(pics or {})}
        for i, x in sounds.items():                              # a part of a sound that is on the chip: its picture from the audio there
            if isinstance(x, Ref) and i not in pics: r = list(x.record); set_place(r, x.start, *place(r)[1:]); a, b = span(r); pics[i] = picture(rd(a, b - a))
    else: pics = None
    if lists: page = max(used_end(rd, lists) + 0xFFFF >> 16, lists[-1][0] + 1)
    while page < PAGES:
        parts, info = build(page, old, sounds, bank, called, pics=pics)
        have = {a: rd(a, len(w)) if not quick or k == len(parts) - 1 or len(w) <= 512 else list(rd(a, 512)) + [0xFFFF] * (len(w) - 512) for k, (a, w) in enumerate(parts)}
        if all(not any(x & y != y for x, y in zip(have[a], w)) for a, w in parts): return lists[-1][0] if lists else None, page, parts, info, have
        if not lists: raise ListError("page %X is not blank" % page)
        say("page %X is partly used, trying the next" % page); page += 1
    raise ListError("not enough space left")
Sound = collections.namedtuple("Sound", "name pcm source start end did")       # source: index of a sound on the Tempest, or None
def sound(text, bank, single=False):
    """One SOUND from the command line; files are read and cut here, sounds on the Tempest later. single: a file is one cycle of a wave."""
    text, at = A.loop_spec(text); f, st, en = A.spec(text)
    if f.isdigit() and not os.path.exists(f):
        if not 1 <= int(f) <= COUNT: raise A.AudioError("bad number %s" % f)
        if at is not None: raise A.AudioError("%s: only a file can get a point to repeat from" % f)
        return Sound(None, None, int(f) - 1, st, en, [])
    pcm, did = A.load(f)
    if single:
        if st or en is not None or at is not None: raise A.AudioError("%s: a single cycle can't be cut" % f)
        return Sound(letters(os.path.splitext(os.path.basename(f))[0]).replace("_", " "), cycle(bank, pcm), None, 0.0, None, did + ["one cycle of %d samples" % len(pcm)])
    pcm, more = A.part(pcm, st, en) if at is None else sustained(bank, pcm, st, en, at); return Sound(letters(os.path.splitext(os.path.basename(f))[0]).replace("_", " "), pcm, None, st, en, did + more)
def place_sounds(rd, new, bank, say=lambda *a: None, called={}, drop=(), quick=False):
    """{index: Sound} -> the same as plan(). called: new names for sounds that stay; drop: numbers to leave out."""
    live = [p for p, ok, _ in chain(rd) if ok]; old = entries(rd, live[-1])[0] if live else {}; had = names(rd, live[-1])[0] if live else {}; sounds, called = {}, dict(called)
    for i, x in new.items():
        pcm, did, name = x.pcm, x.did, x.name
        if x.source is not None:
            name = x.name or had.get(x.source) or "Sound %d" % (x.source + 1)
            try: pcm, did = ref(rd, bank, old, x.source, x.start, x.end)
            except A.AudioError as e: raise ListError("%d: %s" % (i + 1, e))
        sounds[i], called[i] = pcm, name; say("%d%s: %s%s" % (i + 1, " (User %d)" % (i - FACTORY + 1) if i >= FACTORY else "", name, "".join(", " + d for d in did)))
    return plan(rd, sounds, bank, say, called, drop, quick)
def waves(rd, bank, which=WAVES):
    """{index: corrected copy} for the short factory waves in `which` that need one and are not replaced by another sound."""
    live = [p for p, ok, _ in chain(rd) if ok]; old = entries(rd, live[-1])[0] if live else {}; out = {i: closed(bank, i) for i in which}
    return {i: x for i, x in out.items() if x and (i not in old or repaired(rd, bank, old, i))}
def repaired(rd, bank, old, i):
    """Is number i one of our corrected copies?"""
    x = i in WAVES and i in old and closed(bank, i)
    if not x: return False
    st, lo, en = place(old[i]); return st >= F.LO and en - st + 1 == len(x.pcm) and lo - st == x.loop and list(rd(st, len(x.pcm))) == x.pcm
def missing(rd, bank, say=lambda *a: None, audio=None):
    """Pictures for plan(): of every own sound that has none, and the run of the factory ones if it is not there. The same for pictures
    that do not know their sound's duration yet (untimed).
    audio(index) -> the sound's samples from its first one on, if the caller has them; else they are read from the chip."""
    live = [p for p, ok, _ in chain(rd) if ok]; old = entries(rd, live[-1])[0] if live else {}; had = pictures(rd, live[-1]) if live else {}; out = {}; had = {i: a for i, a in had.items() if i not in untimed(rd, old, had)}
    if BASE not in had:
        run = []
        for i in range(FACTORY): a, b = span(factory(bank, i)); run += picture(bank[a - U.BANK:b - U.BANK])
        out["run"] = run; say("pictures of the %d factory sounds" % FACTORY)
    for i, r in sorted(old.items()):
        if i not in had and i not in ENGINES: a, b = span(r); out[i] = picture(audio(i)[:b - a] if audio else rd(a, b - a)); say("picture of sound %d (%.2f s)" % (i + 1, (b - a) / A.RATE))
    return out
WIDTHS = None                     # the widths of the letters of the Tempest's large display font: read from your own copy of the official main system (tempest_bank.widths), not kept here
BOXW, LETTERS = 93, 18
def dots(text):
    """Width of a text in the Tempest's large display font, in dots, for the characters 20h-7Eh; the Tempest adds up letter by letter."""
    if WIDTHS is None: raise RuntimeError("the widths of the letters have not been read from the official main system yet")
    return sum(WIDTHS[ord(c) - 0x20] if " " <= c <= "~" else 6 for c in text)
def shown(index, name):
    """The part of an own name that the oscillator page has room for: at most 18 letters, and number and name together at most 93 dots
    (the box is 96 wide). The Main OS FIT cuts there; the builds before it show 18 letters and let them run over the box."""
    out = name[:LETTERS]
    while out and dots("%d. %s" % (index + 1, out)) > BOXW: out = out[:-1]
    return out
def untimed(rd, entries_, pics):
    """The own sounds, and BASE for the factory run, whose picture is there but from before the durations."""
    return {i for i in [BASE, *entries_] if i in pics and timed(rd(pics[i], PICW)) is None}
def lacking(entries_, pics, old=()):
    """How many sounds have no picture: the factory ones that are not replaced when the run is not there, and own sounds without one. old: what
    untimed() gave; those count too."""
    pics = {i: a for i, a in pics.items() if i not in old}
    return (0 if BASE in pics else FACTORY - sum(1 for i in entries_ if i < FACTORY)) + sum(1 for i in entries_ if i not in pics and i not in ENGINES)
def first_block(rd, page, **words):
    b = rd(page << 16, 512)[:64]
    for k, v in words.items(): b[int(k[1:])] = v
    return b
def put(link, a, data):
    F.putter(link)[0](link, a, data)
def apply(link, rd, prev, page, parts, say=print, have=None):
    F.write(link, parts, say, have)                                    # the list's own first block comes last, then all is read back
    if prev is not None:
        b = first_block(rd, prev, w2=page)
        if b[1] != HEAD[1]: raise ListError("list at page %X has changed" % prev)
        put(link, prev << 16, b)
    lists = chain(rd)
    if not lists or lists[-1][:2] != (page, True): raise ListError("the new list is not switched on")
def undo(link, rd):
    live = [p for p, ok, _ in chain(rd) if ok]
    if not live: raise ListError("no replaced sounds to undo")
    put(link, live[-1] << 16, first_block(rd, live[-1], w0=0)); return live[-1]
def cached(read):
    """read(address, words) -> the same, but every 512 words are fetched once. For looking and planning only (the lists are looked at many
    times: 28 s before a write on the unit). Nothing may be written between two calls; the steps that write get the plain reader."""
    seen = {}
    def rd(x, n):
        lo, hi = x - x % 512, x + n; miss = [a for a in range(lo, hi, 512) if a not in seen]
        while miss:
            a, k = miss[0], 1
            while k < len(miss) and miss[k] == a + 512 * k: k += 1
            w = read(a, 512 * k); miss = miss[k:]
            for j in range(k): seen[a + 512 * j] = w[512 * j:512 * j + 512]
        return [v for a in range(lo, hi, 512) for v in seen[a]][x - lo:x - lo + n]
    return rd
def keep(d, prev, page, parts, info):
    """A copy of everything that is about to be written: one file per part, with its address in the name, and layout.json."""
    os.makedirs(d); sha = lambda w: hashlib.sha256(array.array("H", w).tobytes()).hexdigest()
    for k, (at, w) in enumerate(parts):
        with open(os.path.join(d, "%d_%07X.bin" % (k, at)), "wb") as f: f.write(array.array("H", w).tobytes())
    with open(os.path.join(d, "layout.json"), "w") as f: json.dump(dict(previous=prev, page=page, sounds=info, parts=[dict(address=at, words=len(w), sha256=sha(w)) for at, w in parts]), f, indent=1)
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("cmd", choices=["show", "add", "rename", "remove", "waves", "pictures", "undo"]); ap.add_argument("sounds", nargs="*")
    ap.add_argument("--bank"); ap.add_argument("--keep"); ap.add_argument("--write", action="store_true"); ap.add_argument("--cycle", action="store_true"); ap.add_argument("--backup"); a = ap.parse_args(); new = {}
    for s in a.sounds:
        if a.cmd in ("remove", "waves"): s += "="
        n, eq, f = s.partition("="); eq = eq and n.isdigit(); f = f if eq else s; i = int(n) - 1 if eq else None
        if i is not None and (not 0 <= i < COUNT or i in new): ap.error("bad or repeated number %s" % n)
        new[i if eq else "free%d" % len(new)] = f
    if a.cmd in ("add", "rename", "remove", "waves", "pictures"):
        if a.cmd == "pictures" and new: ap.error("pictures takes no numbers")
        if a.cmd in ("remove", "waves") and any(isinstance(k, str) or f for k, f in new.items()): ap.error("%s needs numbers only" % a.cmd)
        if a.cmd == "waves" and set(new) - set(WAVES): ap.error("the short waveforms are %d to %d" % (WAVES[0] + 1, WAVES[-1] + 1))
        if a.cmd == "waves" and not new: new = dict.fromkeys(WAVES)
        if not ((new or a.cmd == "pictures") and a.bank and a.keep): ap.error("%s needs numbers, --bank and --keep" % a.cmd)
        if a.cmd == "rename" and any(isinstance(k, str) or not f for k, f in new.items()): ap.error("rename needs NUMBER=NAME")
        bank = array.array("H", open(a.bank, "rb").read())
        if tuple(bank[:2]) != HEAD: ap.error("the bank dump does not start with the Bank header")
        if a.cmd == "add":                                                   # read all files before talking to the Tempest
            try: new = {k: sound(f, bank, a.cycle) for k, f in new.items()}
            except A.AudioError as e: ap.error(str(e))
        if a.write: F.check_backup(ap, a.backup)
        if os.path.exists(a.keep): ap.error("%s exists; choose a new name" % a.keep)
    link = F.T.MidiLink("Tempest", "Tempest"); fresh = lambda x, n: F.read(link, x, n); rd = cached(fresh)
    try:
        F.sync(link); lists = chain(rd); live = [p for p, ok, _ in lists if ok]
        for p, ok, _ in lists: print("list at page %X: %s, %d sounds" % (p, "in use" if live and p == live[-1] else "older" if ok else "undone", len(entries(rd, p)[0])))
        if live:
            c = names(rd, live[-1])[0]; pc = pictures(rd, live[-1])
            for i, x in sorted(entries(rd, live[-1])[0].items()): st, lo, en = place(x); print("  %3d %7.3f s  %s" % (i + 1, ((lo if once(x) else en + 1) - st) / A.RATE, c.get(i, "")))
            if pc: print("pictures: %d own sounds%s" % (len([i for i in pc if i != BASE and i in entries(rd, live[-1])[0]]), ", and the factory sounds" if BASE in pc else ""))
            elif serves(rd): print("no pictures yet (the chip's firmware can show them: `pictures`)")
        print("space used up to %#x of 0x2000000, %.1f MB left" % (used_end(rd, lists), (0x2000000 - used_end(rd, lists)) * 2 / 1e6))
        if a.cmd == "undo" and a.write: print("undone: list at page %X" % undo(link, fresh))
        if a.cmd == "pictures" and not serves(rd): raise ListError("the sample chip's firmware does not hand out pictures (it needs FLASH20 or later)")
        if a.cmd in ("add", "rename", "remove", "waves", "pictures"):
            taken = set(entries(rd, live[-1])[0]) if live else set(); free = iter([i for i in range(FACTORY, COUNT) if i not in taken and i not in new and i not in ENGINES and i not in KEPT]); files = {}
            for k, f in new.items():
                k = next(free, None) if isinstance(k, str) else k
                if k is None: raise ListError("no extra number left")
                files[k] = f
            p = place_sounds(rd, files, bank, print, quick=F.has_quick(link) and F.sync(link) is None) if a.cmd == "add" else plan(rd, waves(rd, bank, files), bank, print) if a.cmd == "waves" else plan(rd, {}, bank, print, {}, list(files)) if a.cmd == "remove" else plan(rd, {}, bank, print, pics=missing(rd, bank, print)) if a.cmd == "pictures" else plan(rd, {}, bank, print, files)
            if p is None: print("nothing to do"); return
            prev, page, parts, info, have = p; keep(a.keep, prev, page, parts, info)
            print("new list at page %X, %d words to write" % (page, sum(len(w) for _, w in parts)))
            if a.write: apply(link, fresh, prev, page, parts, have=have); print("written, read back and switched on")
            else: print("nothing written (no --write)")
    except (F.FlashError, F.LinkError, ListError) as e: sys.exit("STOPPED: %s" % e)
if __name__ == "__main__": main()

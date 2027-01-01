#!/usr/bin/env python3
"""Main OS TARGETS = POLY (build_poly_patch.py) + four more modulation destinations. Flashes nothing.

  74 Pre/Post Filter   the crossfade of osc 3 and 4 between "through the filters" and "past them"; every source, also during the note, LFOs and
                       envelopes with osc 4 off, as Crush has it. A full amount = the whole range.
  75 Osc 3 Sample      which sound the oscillator plays; worked out once, when the note starts. An amount of 1 at full source = one sound further
  76 Osc 4 Sample      in the list, so 127 = 127 sounds. A sample stays among 1-631, a drum engine among 632-636, Off stays Off. LFOs and
  77 Osc 3+4 Sample    envelopes do nothing here: they are not running yet. Random has its own value here, apart from the one of the note's other paths.
Assigning with Mod Paths held works for the Sample and the Pre/Post knob; source and amount stand under both, the line and the moving block under Pre/Post
(Sample is a framed name without a dial, DOT and TOUCH draw nothing there).

A repeat of the Tempest's delay starts the voice again without a new record, with its own velocity. So the number is always counted from the sound's
setting, never from the number the voice played before.
The knob Pre/Post went to the sounding voices at once in stock, as a message of its own; now it marks the voice as Crush does, and the value goes out
together with its modulation a few milliseconds later. Stock sends it through a curve of 128 steps (9D074C38h: 64 -> 30, 100 -> 78); so does this.

Saved: the format "filter" of FILTER has room for these numbers (28 destinations, 20 used). FILTER itself loads such a path as Off, older ones too.
Where: behind POLY's and FILTER's code; DSI's old table of names 9D07B8C0h; the text of our old names 9D07BA40h, which FILTER keeps a copy of.
RAM: the fourth byte of FILTER's cell of a voice = Pre/Post as sent last.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_poly_patch, layout
from build_poly_patch import *                             # the constants, for the tests
import build_poly_patch as POLY_, build_live_patch as LIVE_, build_wave_patch as WV_, build_dot_patch as DOT_
VOICES = DOT_.VOICES
OUT = POLY_.OUT.replace("POLY.bin", "POLY.TARGETS.bin"); NEWDESTS = ("Pre/Post Filter", "Osc 3 Sample", "Osc 4 Sample", "Osc 3+4 Sample"); FIRSTNEW, PICKFIRST, LASTNEW = 74, 75, 77
DATA, DATAEND, WORDS, WORDSEND, SLOTS = 0x9D07B8C0, 0x9D07B9F0, 0x9D07BA40, 0x9D07BAB0, 0x9D07B9F0; SLOTPLACE = SLOTS + 8 * 26; HOOK, CURVE = 0x9D038278, 0x9D074C38
TSRC = """
# the first step of a note's start, before anything is sent: s2 = voice, s4 = its number, s7 = twice that; the rest is free
psamp:
    addiu $sp, $sp, -0x18
    lbu   $t0, 0xc($s2)
    sltiu $t0, $t0, 0x21
    beqz  $t0, psno                # no sound: DSI's next lines leave
    move  $s0, $zero
pslook:
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEKS
    addiu $a2, $s0, 0x5e
    andi  $v0, $v0, 0xff
    sltiu $t0, $v0, PICKFIRST
    beqz  $t0, psyes
    addiu $s0, $s0, 3
    sltiu $t0, $s0, 24
    bnez  $t0, pslook
    nop
    b     psno
    nop
psyes:
    jal   CORE
    ori   $t9, $zero, 0x10
psno:
    addiu $sp, $sp, 0x18
    j     HOOKBACK
    lui   $t2, 0x9d07
# in the head of `core`: the new sums; for the run above a random number of its own
pzero:
    sw    $zero, 0x70($sp)
    sw    $zero, 0x78($sp)
    sw    $zero, 0x7c($sp)
    sw    $zero, 0x80($sp)
    ori   $t1, $zero, 0x10
    bne   $t9, $t1, pzgo
    nop
pchance:
    mfc0  $t0, $9
    lui   $t1, 0x9e37
    ori   $t1, $t1, 0x79b1
    mul   $t0, $t0, $t1
    srl   $t0, $t0, 25
    sw    $t0, 0x38($sp)
pzgo:
    addiu $t1, $sp, 0x38
    j     MZERO
    addiu $t0, $sp, 0x10
# an LFO or envelope: not for the choice of a sample
pfirst:
    sltiu $t2, $s1, PICKSLOT
    beqz  $t2, pfskip
    nop
    j     FIRST_
    nop
pfskip:
    j     MSKIP
    nop
# the same choice where a sound is copied to the voice processors: a0 = destination
pmove:
    beqz  $v1, pmout
    addiu $a0, $a0, -57
    sltiu $v1, $a0, PICKMOVE
    beqz  $v1, pmout
    nop
    j     BMOVES2
    nop
pmout:
    j     BOUT
    nop
# HEAD: s0 = the voice the line follows, t0 = bit 0: osc 4. The line belongs to the picture only if the voice plays that sound
pshown:
    andi  $t0, $t0, 1
    sll   $t1, $s0, 7
    sll   $t2, $s0, 4
    subu  $t1, $t1, $t2            # 70h a voice, 4 an oscillator
    sll   $t2, $t0, 2
    addu  $t1, $t1, $t2
    lui   $t2, VOICEHI
    addu  $t1, $t1, $t2
    lhu   $t2, VOICELO($t1)
    lhu   $t3, VOICEL2($t1)
    sll   $t3, $t3, 7
    addu  $t2, $t2, $t3
    lui   $t3, SHOWNHI
    lhu   $t3, SHOWNLO($t3)
    bne   $t2, $t3, pshno
    sll   $t1, $s0, 1
    j     HMORE
    nop
pshno:
    j     HNONE
    nop
# behind the paths: t1 = kind - 9, t0 = as `poll` wants it
pkind:
    addiu $t2, $t1, -7
    beqz  $t2, psam
    move  $s0, $zero
    j     POLL
    nop
psam:
    sll   $t0, $s0, 1
    addu  $t0, $t0, $s0
    sll   $s1, $t0, 1              # 0Eh/0Fh or 14h/15h: the sound's number
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEKS
    addiu $a2, $s1, 0xe
    andi  $s3, $v0, 0xff
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEKS
    addiu $a2, $s1, 0xf
    andi  $v0, $v0, 0xff
    sll   $v0, $v0, 7
    addu  $s3, $s3, $v0
    beqz  $s3, psnext              # Off
    addiu $t0, $s3, -632
    ori   $s5, $zero, 1            # from
    ori   $t3, $zero, 630          # how many more
    bltz  $t0, pslim
    sltiu $t1, $t0, 5
    ori   $s5, $zero, 632
    ori   $t3, $zero, 4
    bnez  $t1, pslim
    nop
    move  $s5, $s3
    move  $t3, $zero
pslim:
    sll   $t0, $s0, 2
    addu  $t1, $t0, $sp
    lw    $t1, 0x7c($t1)
    subu  $s6, $s3, $s5
    jal   FLIMIT
    addu  $s6, $s6, $t1
    addu  $v0, $v0, $s5
    sll   $t0, $s0, 2
    addu  $t0, $t0, $s2
    andi  $t1, $v0, 0x7f
    sh    $t1, 0x2a($t0)
    srl   $t1, $v0, 7
    sh    $t1, 0x2c($t0)
psnext:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 2
    bnez  $t0, psam
    nop
    j     MEXIT
    nop
# behind the filter: Pre/Post. s5 = the voice's cell, s4 its number (and the channel of controller 12h)
pend:
    lhu   $a0, -0x7e12($gp)
    lbu   $a1, 0xc($s2)
    jal   PEEKS
    ori   $a2, $zero, 0x20
    andi  $s6, $v0, 0xff
    lw    $t4, 0x78($sp)
    ori   $t3, $zero, 127
    jal   FLIMIT
    addu  $s6, $s6, $t4
    lw    $t0, 0x64($sp)
    bnez  $t0, pold
    lbu   $t1, 3($s5)
    lbu   $t1, 0x3c($s2)           # a note's start: stock has sent this one
pold:
    beq   $v0, $t1, pdone
    sb    $v0, 3($s5)
    lui   $a2, CURVEHI             # stock's curve for this controller
    addu  $a2, $a2, $v0
    lbu   $a2, CURVELO($a2)
    subu  $s0, $zero, $s4          # fctl's channel is 2 * voice + s0
    jal   FCTL
    ori   $a1, $zero, 0x12
pdone:
    j     MEXIT
    nop
# DOT: the value of Pre/Post in the voice s4
pdot:
    ori   $t1, $zero, 0x20
    bne   $s0, $t1, pdold
    lui   $t1, CELLHI
    addiu $t1, $t1, CELLLO
    sll   $t2, $s4, 2
    addu  $t1, $t1, $t2
    j     FDOT2
    addiu $t1, $t1, 2
pdold:
    j     DSTOCK
    nop
"""
def build():
    raw, lab, n = POLY_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF; jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    def bytes_(a, new):                                     # bytes in place, word by word
        for q in range(a & ~3, a + len(new), 4):
            w = bytearray(img[at(q):at(q) + 4]); old = bytes(w)
            for i in range(4):
                if a <= q + i < a + len(new): w[i] = new[q + i - a]
            if bytes(w) != old: put_(q, struct.unpack("<I", old)[0], struct.unpack("<I", bytes(w))[0])
    def pair(high, load, was, to):
        r, op = W(load) >> 21 & 31, W(load) >> 26; v = W(load) & 0xFFFF; assert W(high) >> 26 == 15 and W(high) >> 16 & 31 == r and op in (9, 13), hex(high)
        assert ((W(high) & 0xFFFF) << 16) + (v if op == 13 else (v ^ 0x8000) - 0x8000) == was, hex(high)
        new = W(high) & 0xFFFF0000 | (to >> 16 if op == 13 else to + 0x8000 >> 16)
        if new != W(high): put_(high, W(high), new)
        put_(load, W(load), W(load) & 0xFFFF0000 | to & 0xFFFF)
    L, dot, share, z0 = lab, lab["dot"], lab["share"], lab["filter"]; table, count = lab["filter_table"], LASTDEST + 1; assert count == FIRSTNEW
    s = lambda a: bytes(img[at(a):img.index(b"\0", at(a))]) + b"\0"
    # DSI's old table and our old names give their room: ALL (knob's destination -> the one for all oscillators), the slots of the destinations, new names
    assert all(x == 0xFF for x in img[at(DATA):at(SLOTS) - 16]); assert not any(DATA <= W(a) < WORDSEND for a in range(BASE, BASE + 0x7F000, 4)), "a pointer into the old names"
    allnew = DATA; blob = bytearray(img[at(lab["filter_all"]):at(lab["filter_all"]) + count]) + bytes(LASTNEW + 1 - count); blob[75] = blob[76] = LASTNEW; blob = blob.ljust(len(blob) + 3 & ~3, b"\0")
    mapnew = DATA + len(blob); blob += img[at(SLOTS) - 16:at(SLOTS)] + bytes((26, 27, 28, 27 | 128)); img[at(DATA):at(SLOTS)] = bytes(blob).ljust(SLOTS - DATA, b"\xff"); free = DATA + len(blob)
    text = b""; ptr = []
    for t in (s(W(table + 4 * FIRST)), s(W(table + 4 * FIRST + 4)), *(x.encode() + b"\0" for x in NEWDESTS)): ptr.append(WORDS + len(text)); text += t.ljust(len(t) + 3 & ~3, b"\0")
    assert len(text) <= WORDSEND - WORDS; img[at(WORDS):at(WORDSEND)] = text.ljust(WORDSEND - WORDS, b"\xff")
    assert W(table + 4 * FIRST) == table + 4 * count and W(table + 4 * FIRST + 8) >= table + 4 * (LASTNEW + 1)      # the names of 58 and 59 stood right behind the table: it grows over them
    for i, p in zip((FIRST, FIRST + 1, *range(count, LASTNEW + 1)), ptr): put_(table + 4 * i, W(table + 4 * i), p)
    pair(0x9D07E490, 0x9D07E494, lab["filter_all"], allnew); pair(0x9D07ED5C, 0x9D07ED60, lab["filter_all"], allnew); pair(L["madd"], L["madd"] + 4, SLOTS - 16, mapnew)
    for k, row in ((26, 0x20), (27, 0x0E), (28, 0x14)): a = SLOTS + 8 * k; img[at(a):at(a) + 8] = bytes((row, 0, 0, 0, 0, 0, 1, 1)); assert row != 0x20 or a == SLOTPLACE
    # the code, in two pieces
    consts = dict(PICKFIRST=PICKFIRST, PICKSLOT=PICKFIRST - FIRST, PICKMOVE=PICKFIRST - 57); t = TSRC
    for k, v in sorted(consts.items(), key=lambda q: -len(q[0])): t = t.replace(k, str(v))
    v_ = VOICES + 0x2A; w_ = WV_.CACHE + 2; assert v_ + 2 & 0x7FFF; t = t.replace("VOICEHI", hex(v_ + 0x8000 >> 16)).replace("VOICELO", str((v_ & 0xFFFF ^ 0x8000) - 0x8000)).replace("VOICEL2", str((v_ + 2 & 0xFFFF ^ 0x8000) - 0x8000)).replace("SHOWNHI", hex(w_ + 0x8000 >> 16)).replace("SHOWNLO", str((w_ & 0xFFFF ^ 0x8000) - 0x8000))
    t = t.replace("CURVEHI", hex(CURVE + 0x8000 >> 16)).replace("CURVELO", str((CURVE & 0xFFFF ^ 0x8000) - 0x8000)).replace("CELLHI", hex(FCELLS + 0x8000 >> 16)).replace("CELLLO", str((FCELLS & 0xFFFF ^ 0x8000) - 0x8000)); cut = t.index("# behind the paths: t1 = kind - 9"); parts = (t[cut:], t[:cut])
    a, size = lab["poly_places"]["poly"]; c = lab["filter_places"]["code"]; places = (a + size, sum(c)); rooms = (lab["poly_room"], lab["filter_room"])
    for p, room in zip(places, rooms): assert all(x == 0xFF for x in img[at(p):at(p) + room])
    names = dict(PEEKS=PEEK_, CORE=L["core"], HOOKBACK=HOOK + 8, MZERO=L["mzero"], FIRST_=0x9D07C288, MSKIP=L["mskip"], BMOVES2=L["bmoves"] + 12, BOUT=L["bout"], POLL=0x9D07A730, FLIMIT=z0["flimit"], MEXIT=L["mexit"], FCTL=z0["fctl"],
                 FDOT2=z0["fdown"] + 32, DSTOCK=dot["stock"], HMORE=L["head"]["hnextv"] + 0x28, HNONE=L["head"]["hnone"])
    assert W(names["FIRST_"]) >> 26 == 5 and W(names["POLL"]) >> 26 == 5 and W(names["FDOT2"]) == 0x912A0001, [hex(W(names[k])) for k in ("FIRST_", "POLL", "FDOT2")]       # bnez, bnez, lbu t2, 1(t1)
    z = {}; used = []
    for src, place, room in zip(parts, places, rooms):
        code, q = D.assemble(src.splitlines(), place, dict(names)); assert len(code) <= room, "%d bytes, %d there" % (len(code), room); img[at(place):at(place) + len(code)] = code; used.append((place, len(code))); z.update({k: v for k, v in q.items() if k not in names})
    # the ways in
    assert layout.mark(img, (at(HOOK), 12)) == "3df18836cf04c8d7", "the way in is not as read"; put_(HOOK, 0x3C0A9D07, j(z["psamp"]))      # behind the jump: s7 = 2 * voice
    c = L["core"]; put_(c, 0x27BDFF80, 0x27BDFF70); put_(L["madd"] - 4, 0x27BD0080, 0x27BD0090); put_(z0["fzero"], 0xAFA00070, j(z["pzero"])); assert W(z0["fzero"] + 4) == 0xAFA00074
    a = L["mlfo"] + 4; put_(a, j(names["FIRST_"]), j(z["pfirst"])); assert W(a + 4) == 0
    a = L["bmoves"] + 4; assert W(a) >> 16 == 0x1060 and W(a + 4) == 0x2484FFC7; put_(a, W(a), j(z["pmove"])); put_(a + 4, W(a + 4), 0)
    a = L["mskip"] + 0x14; put_(a, j(names["POLL"]), j(z["pkind"])); assert W(a + 4) == 0x8FA8003C and W(a - 4) == 0x2529FFF7
    a = z0["fdone"]; put_(a, j(L["mexit"]), j(z["pend"])); assert W(a + 4) == 0
    a = z0["fdown"] - 8; put_(a, j(dot["stock"]), j(z["pdot"])); assert W(a + 4) == 0
    a = L["head"]["hnextv"] + 0x1C; assert W(a - 8) >> 16 == 0x0600 and W(a + 4) == 0x00084042 and W(a + 8) == 0x00104840 and W(a + 12) == 0x01094025, [hex(W(a + 4 * k)) for k in range(-2, 4)]; put_(a, 0x31080002, j(z["pshown"]))
    a = L["mnext"] + 0x18; put_(a, 0x2E280000 | count - FIRST, 0x2E280000 | LASTNEW + 1 - FIRST)
    k = [a for a in range(share["snext"], share["snext"] + 0x50, 4) if W(a) == 0x2E280000 | count - FIRST]; assert len(k) == 1; put_(k[0], W(k[0]), 0x2E280000 | LASTNEW + 1 - FIRST)
    k = [a for a in range(z0["fpaths"], z0["fplow"], 4) if W(a) == 0x2DCF000A]; assert len(k) == 1; put_(k[0], W(k[0]), 0x2DCF0000 | LASTNEW + 1 - 64)                      # loading: destination - 64
    for r in PATHS: put_(FX_ROWS + 20 * r + 4, LASTDEST, LASTNEW)
    put_(LIVE_.EFFECT + 4 * 0x20, 0x9D0447B8, L["turn"])
    for row, d in ((0x9C, 75), (0x9D, 76), (0x20, 74)):        # 9Ch, 9Dh: the Sample/Noise knobs of osc 3 and 4 on their page, a number of two bytes
         a = lab["tables"]["MAP"] + row; assert img[at(a)] == 0; bytes_(a, bytes([d]))
    areas = dict(code=used[0], code2=used[1], data=(DATA, len(blob)), words=(WORDS, len(text)), slots=(SLOTPLACE, 24))
    return bytes(img), dict(lab, targets=z, targets_sites=sites, targets_places=areas, targets_map=mapnew, targets_all=allnew, targets_room=(rooms[0] - used[0][1], rooms[1] - used[1][1], SLOTS - free, WORDSEND - WORDS - len(text))), n
def changed(): out = POLY_.changed(); out.update({a: "targets" for a in build()[1]["targets_sites"]}); return out
if __name__ == "__main__":
    assert not {"POSPLAIN", "SWINGOFF", "PAGEOFF"} & set(os.environ); img, lab, n = build(); open(OUT, "wb").write(img)
    print("; ".join("%s: %d bytes at %X" % (k, v[1], v[0]) for k, v in lab["targets_places"].items()), "; left:", lab["targets_room"], "; %d words changed in place; sha256 %s" % (len(lab["targets_sites"]), hashlib.sha256(img).hexdigest()))

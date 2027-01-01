#!/usr/bin/env python3
"""Main OS PEAK = SPACE (build_space_patch.py) + seven more modulation destinations, worked out once, when a note starts. Flashes nothing.

  78-82 Pitch, Filter, Amp, Aux 1, Aux 2 Env Peak   how long the envelope stays at its top (settings 74h-78h)
  83    All Env Peak                                the same for all five
  84    Osc 1/2 Glide                               Glide of osc 1 and 2 (settings 03h, 09h); osc 3 and 4 have none: DSI's pages don't show it, the sample chip can't
A full amount at full source = the whole range; the sum is added to the setting and stays within 0-127. LFOs and envelopes do nothing here: they are
not running yet. A repeat of the Tempest's delay starts the voice again and works the values out again.

How: at a note's start stock sends the whole sound to the voice, F000h and 63 words with two settings each (9D0382C0). They all pass our `block`. There the
settings above get their sum added; the sound itself, the display and the saved file stay as they are. To the voice it is a note of a sound with other settings.
Assigning with Mod Paths held works for the Peak and Glide knobs. Peak has no dial on DSI's page, only the text "Peak: 40" in the box at the top: with Mod Paths
held it shows source and amount there, otherwise a star behind the value when something modulates it. Glide (page 2 of osc 1 and 2) has a dial, so it gets the
line and DOT's moving block, which shows the value the sources give now; the sounding note keeps its own.

Saved in FILTER's format (28 destinations, 27 used now). TARGETS and FILTER load such a path as Off, older ones too.
Where: the place SPACE made free. RAM: 7 bytes at A001DBA0h (six sums + 127, and whether there is any), written at every start before they are read.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_space_patch
from build_space_patch import *                            # the constants, for the tests
import build_space_patch as SPACE_, build_targets_patch as TG_, build_touch_patch as TO_
OUT = SPACE_.OUT.replace("SPACE.bin", "SPACE.PEAK.bin"); PEAKNAMES = ("Pitch Env Peak", "Filter Env Peak", "Amp Env Peak", "Aux 1 Env Peak", "Aux 2 Env Peak", "All Env Peak", "Osc 1/2 Glide")
FIRSTPEAK, LASTPEAK, PCELLS = 78, 84, 0xA001DBA0; PEAKROWS = (0x74, 0x75, 0x76, 0x77, 0x78); GLIDEROWS = (0x03, 0x09); GLIDE = 84; BOXES, HEADER = 0x9D012E90, 0x9D00582C
KSRC = """
# a note's start: nothing to add yet
kclear:
    lui   $t0, CELLHI
    sb    $zero, CELLFLAG($t0)
    j     PSAMP
    nop
# in the head of `core`: seven sums more, behind the others
kzero:
    sw    $zero, 0x84($sp)
    sw    $zero, 0x88($sp)
    sw    $zero, 0x8c($sp)
    sw    $zero, 0x90($sp)
    sw    $zero, 0x94($sp)
    sw    $zero, 0x98($sp)
    sw    $zero, 0x9c($sp)
    j     PZERO4
    sw    $zero, 0x70($sp)
# `madd`: t0 = what a path adds, s1 = destination - 58
kadd:
    sltiu $t1, $s1, 20
    beqz  $t1, kown
    addiu $t1, $s1, 13             # the word at 84h for the first one
    lui   $t1, MAPUP
    j     MADD8
    ori   $t1, $t1, MAPLOW
kown:
    sll   $t1, $t1, 2
    addu  $t1, $t1, $sp
    lw    $t2, 0($t1)
    addu  $t2, $t2, $t0
    jr    $ra
    sw    $t2, 0($t1)
# behind the choice of the samples: the six sums, each + 127
kkeep:
    move  $s0, $zero
    move  $s1, $zero
kloop:
    sll   $t0, $s0, 2
    addu  $t0, $t0, $sp
    ori   $t2, $zero, 5
    bne   $s0, $t2, kenv
    lw    $s6, 0x84($t0)
    b     klimit
    lw    $s6, 0x9c($sp)           # Glide
kenv:
    lw    $t1, 0x98($sp)           # what goes to all envelopes
    addu  $s6, $s6, $t1
klimit:
    addiu $s6, $s6, 127
    jal   FLIMIT
    ori   $t3, $zero, 254
    lui   $t0, CELLHI
    addu  $t1, $t0, $s0
    sb    $v0, CELLLO($t1)
    addiu $t1, $v0, -127
    or    $s1, $s1, $t1
    addiu $s0, $s0, 1
    sltiu $t1, $s0, 6
    bnez  $t1, kloop
    sltu  $t1, $zero, $s1
    j     MEXIT
    sb    $t1, CELLFLAG($t0)
# every word of the sound on its way to the voice: a1 = two settings, a2 = the number of the pair. v0, v1, a0, t9, ra are free
kblock:
    lui   $v0, CELLHI
    lbu   $v1, CELLFLAG($v0)
    beqz  $v1, kbout
    lui   $v0, PAIRHI
    addu  $v0, $v0, $a2
    lbu   $t9, PAIRLO($v0)
    beqz  $t9, kbout
    andi  $a0, $a1, 0xff
    jal   kone
    andi  $v0, $t9, 0xf
    andi  $a1, $a1, 0xff00
    or    $a1, $a1, $a0
    srl   $a0, $a1, 8
    jal   kone
    srl   $v0, $t9, 4
    sll   $a0, $a0, 8
    andi  $a1, $a1, 0xff
    or    $a1, $a1, $a0
kbout:
    sltiu $ra, $a2, 0x3f           # what stood there
    beqz  $ra, kend
    nop
    j     AGAIN
    nop
kend:
    j     BEND
    nop
# a0 = a setting, v0 = 1 + the number of its sum or 0
kone:
    beqz  $v0, kret
    lui   $v1, CELLHI
    addu  $v1, $v1, $v0
    lbu   $v1, CELLBEFORE($v1)
    addu  $a0, $a0, $v1
    addiu $a0, $a0, -127
    bltz  $a0, klow
    slti  $v1, $a0, 128
    bnez  $v1, kret
    nop
    jr    $ra
    ori   $a0, $zero, 127
klow:
    move  $a0, $zero
kret:
    jr    $ra
    nop
# DOT, the source Note: v0 = the note, s0 = the destination. DSI's targets take it from 0 up, ours from note 60 both ways
knote:
    sltiu $t0, $s0, 58
    bnez  $t0, knold
    nop
    addiu $v0, $v0, -60
    sll   $v0, $v0, 1
knold:
    j     VEND
    nop
# the envelopes' page, the four boxes at the top: a3 = the text of the fourth, "Peak: 40"; s3 = the page's state
kbox:
    addiu $sp, $sp, -0x40
    sw    $ra, 0x3c($sp)
    sw    $a0, 0x38($sp)
    sw    $a1, 0x34($sp)
    sw    $a2, 0x30($sp)
    sw    $a3, 0x2c($sp)
    lw    $a0, 0x13c($s3)
    lbu   $a1, 0x52($s3)
    lw    $a2, 0x168($s3)
    jal   LABEL
    addiu $a3, $sp, 0x10
    beqz  $v0, kboxgo              # nothing modulates it, and Mod Paths is not held
    lw    $a3, 0x2c($sp)
    lw    $t0, KEYAT($gp)
    andi  $t0, $t0, 1
    beqz  $t0, kstar
    move  $t0, $a3
    b     kboxgo
    move  $a3, $v0                 # held: source and amount
kstar:
    lbu   $t1, 0($t0)
    bnez  $t1, kstar
    addiu $t0, $t0, 1
    ori   $t1, $zero, 42
    sb    $t1, -1($t0)
    sb    $zero, 0($t0)
kboxgo:
    lw    $a0, 0x38($sp)
    lw    $a1, 0x34($sp)
    jal   HEADER
    lw    $a2, 0x30($sp)
    lw    $ra, 0x3c($sp)
    jr    $ra
    addiu $sp, $sp, 0x40
"""
def build():
    raw, lab, n = SPACE_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}; hi = lambda a: a + 0x8000 >> 16; lo = lambda a: (a & 0xFFFF ^ 0x8000) - 0x8000
    j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF; L, z0, tg = lab, lab["filter"], lab["targets"]
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    def byte_(a, new): q = a & ~3; w = bytearray(img[at(q):at(q) + 4]); old = struct.unpack("<I", w)[0]; assert w[a - q] == 0, hex(a); w[a - q] = new; put_(q, old, struct.unpack("<I", w)[0])
    def pair(high, load, was, to):
        r, op = W(load) >> 21 & 31, W(load) >> 26; v = W(load) & 0xFFFF; assert W(high) >> 26 == 15 and W(high) >> 16 & 31 == r and op in (9, 13) and ((W(high) & 0xFFFF) << 16) + (v if op == 13 else lo(v)) == was, hex(high)
        new = W(high) & 0xFFFF0000 | (to >> 16 if op == 13 else hi(to))
        if new != W(high): put_(high, W(high), new)
        put_(load, W(load), W(load) & 0xFFFF0000 | to & 0xFFFF)
    place = SPACE[0] + L["space_places"]["code"][1]; end = SPACE[0] + SPACE[1]; assert all(x == 0xFF for x in img[at(place):at(end)]); free = place; areas = {}
    def lay(name, data):
        nonlocal free
        data = data.ljust(len(data) + 3 & ~3, b"\0"); assert free + len(data) <= end; img[at(free):at(free) + len(data)] = data; areas[name] = free, len(data); free += len(data); return areas[name][0]
    # tables: which pair carries which sum; the knob's destination -> the one for all; texts
    pairs = bytearray(64)
    for k, rows in enumerate((*((r,) for r in PEAKROWS), GLIDEROWS)):
        for r in rows: assert r >= 2 and W(FX_ROWS + 20 * r + 4) == 127, hex(r); pairs[r >> 1] |= k + 1 << 4 * (r & 1)
    pairs = lay("pairs", bytes(pairs)); was = L["targets_all"]; allnew = lay("all", bytes(img[at(was):at(was) + FIRSTPEAK]) + bytes((83,) * 5 + (0, 0))); table = L["filter_table"]; s = lambda a: bytes(img[at(a):img.index(b"\0", at(a))]) + b"\0"
    assert W(table + 4 * 60) == 0x9D0738E0 >= table + 4 * FIRSTPEAK and W(table + 4 * 61) == 0x9D0738F0 and W(table + 4 * 62) >= table + 4 * (LASTPEAK + 1)      # the names of 60 and 61 stand right behind the table: it grows over them
    names = [lay("name%d" % i, t) for i, t in ((60, s(W(table + 4 * 60))), (61, s(W(table + 4 * 61))), *((FIRSTPEAK + k, t.encode() + b"\0") for k, t in enumerate(PEAKNAMES)))]
    for i, p in zip((60, 61, *range(FIRSTPEAK, LASTPEAK + 1)), names): put_(table + 4 * i, W(table + 4 * i), p)
    pair(0x9D07E490, 0x9D07E494, was, allnew); pair(0x9D07ED5C, 0x9D07ED60, was, allnew)
    # the code
    m = L["madd"]; assert W(m) >> 16 == 0x3C09 and W(m + 4) >> 16 == 0x3529; t = KSRC
    for k, v in dict(CELLHI=hex(hi(PCELLS)), CELLFLAG=str(lo(PCELLS) + 6), CELLBEFORE=str(lo(PCELLS) - 1), CELLLO=str(lo(PCELLS)), PAIRHI=hex(hi(pairs)), PAIRLO=str(lo(pairs)), MAPUP=hex(W(m) & 0xFFFF), MAPLOW=hex(W(m + 4) & 0xFFFF), KEYAT=str(TO_.KEY)).items(): t = t.replace(k, v)
    known = dict(PSAMP=tg["psamp"], PZERO4=tg["pzero"] + 4, MADD8=m + 8, FLIMIT=z0["flimit"], MEXIT=L["mexit"], BEND=L["bend"], AGAIN=0x9D038398, LABEL=L["touch"]["label"], HEADER=HEADER, VEND=L["dot"]["vend"]); code, z = D.assemble(t.splitlines(), free, dict(known)); lay("code", code); z = {k: v for k, v in z.items() if k not in known}
    # the ways in
    put_(TG_.HOOK, j(tg["psamp"]), j(z["kclear"])); assert W(TG_.HOOK + 4) == 0x0014B840
    a = tg["pzero"]; put_(a, 0xAFA00070, j(z["kzero"])); b = z0["fzero"]; assert W(b) == j(a) and W(b + 4) == 0xAFA00074      # behind the jump stands `sw 0, 78h`: harmless twice
    assert W(a + 4) == 0xAFA00078; c = L["core"]; put_(c, 0x27BDFF70, 0x27BDFF60); put_(m - 4, 0x27BD0090, 0x27BD00A0)
    put_(m, W(m), j(z["kadd"])); put_(m + 4, W(m + 4), 0)
    a = tg["psnext"] + 0x10; put_(a, j(L["mexit"]), j(z["kkeep"])); assert W(a + 4) == 0
    a = L["bout"]; put_(a, 0x2CDF003F, j(z["kblock"])); assert W(a + 4) == 0x13E0_0000 | (L["bend"] - a - 8) // 4 and W(a + 8) == W(a + 16) == 0 and W(a + 12) == j(known["AGAIN"]); put_(a + 4, W(a + 4), 0)
    put_(BOXES, 3 << 26 | HEADER >> 2 & 0x3FFFFFF, 3 << 26 | z["kbox"] >> 2 & 0x3FFFFFF)
    a = L["dot"]["sourceval"] + 0x14; assert W(a - 4) == 0x2488FFF7 and W(a) >> 16 == 0x1100 and W(a + 4) == 0x92A20001 and abs(z["knote"] - a) < 0x20000      # source 9: `beqz t0, vend` with `lbu v0, 1(s5)` behind it
    put_(a, W(a), 0x11000000 | (z["knote"] - a - 4 >> 2) & 0xFFFF)
    # the highest destination
    last = LASTPEAK + 1; a = L["mnext"] + 0x18; put_(a, 0x2E280000 | FIRSTPEAK - FIRST, 0x2E280000 | last - FIRST); sh = L["share"]
    k = [a for a in range(sh["snext"], sh["snext"] + 0x50, 4) if W(a) == 0x2E280000 | FIRSTPEAK - FIRST]; assert len(k) == 1; put_(k[0], W(k[0]), 0x2E280000 | last - FIRST)
    k = [a for a in range(z0["fpaths"], z0["fplow"], 4) if W(a) == 0x2DCF0000 | FIRSTPEAK - 64]; assert len(k) == 1; put_(k[0], W(k[0]), 0x2DCF0000 | last - 64)
    for r in PATHS: put_(FX_ROWS + 20 * r + 4, FIRSTPEAK - 1, LASTPEAK)
    for r, d in (*zip(PEAKROWS, range(FIRSTPEAK, 83)), *((r, GLIDE) for r in GLIDEROWS)): byte_(L["tables"]["MAP"] + r, d)
    return bytes(img), dict(lab, peak=z, peak_sites=sites, peak_places=areas, peak_all=allnew, peak_pairs=pairs, peak_room=end - free), n
def changed(): out = SPACE_.changed(); out.update({a: "peak" for a in build()[1]["peak_sites"]}); return out
if __name__ == "__main__":
    assert not {"POSPLAIN", "SWINGOFF", "PAGEOFF"} & set(os.environ); img, lab, n = build(); open(OUT, "wb").write(img)
    print("; ".join("%s: %d bytes at %X" % (k, v[1], v[0]) for k, v in lab["peak_places"].items() if not k.startswith("name")), "; %d bytes left; %d words changed in place; sha256 %s" % (lab["peak_room"], len(lab["peak_sites"]), hashlib.sha256(img).hexdigest()))

#!/usr/bin/env python3
"""Main OS 1.5.0.2 "DOT" = TOUCH (build_touch_patch.py) + a dot that moves along the line under a knob with the modulation. Flashes nothing.

While a voice plays the sound of the page, a block of 3 x 3 dots on the line shows where the setting is now. One knob every 3.3 ms,
so each about 38 times a second. The main loop sends the picture to the display all the time (0x9D03DA1C -> 0x9D0637BC, four rows a pass);
the dot only changes the picture before that. Several voices with this sound: the one that started last.
Where the position comes from:
  - our targets (Trim Start/End, Length, Loop Start, Crush, Rate): the value LIVE has worked out and sent to the SAM, any source;
  - Freq and Level of osc 3 and 4: the sum in the voice processor (questions F4h, ECh, FBh, EDh of stock), any source;
  - all other settings: added up here, if every source on them is Velocity, Note, Pad Pressure, a slider, a pedal, bend, wheel, breath or
    expression. With an LFO, envelope, Noise or Random on them there is NO dot: only the voice processor knows those, and has no question for it.
Also: the bright part of the line is right for the Freq of an oscillator now. A full amount moves it by 64 of its 120 semitones.
RAM: 176 bytes at 0xA001D940, the first ones behind the variables. The heap there has size 0 and the stack ends 9.9 KB above.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_touch_patch as TO
from build_touch_patch import *                            # the constants, for the tests
from build_mod_patch import KEEP, STORED, ASK
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.DOT.bin"); RAM, SCREEN, VOICES, MAIN, REFRESH = 0xA001D940, 0xA0000A8C, 0xA000EB38, 0x9D03DA1C, 0x9D0637BC; FREQ, MARK, SAVED = 17, 14, 0x90        # dots for a full amount on a frequency, 32 for others; brightness of the block (nothing else uses 14), what it covers
AREA = put(((0x9D07DEB0, 0x9D07E180), (0x9D07E490, 0x9D07E7A0), (0x9D07E7B0, 0x9D07E860)), ((0x9D043CD0, 0x9D043EC0), (0x9D07CF10, 0x9D07D000), (0x9D07B840, 0x9D07B900), (0x9D07A540, 0x9D07A600), (0x9D07AF50, 0x9D07B000), (0x9D07E190, 0x9D07E280), (0x9D07B260, 0x9D07B300), (0x9D07E7B0, 0x9D07E860)))
AREAS = (*TO.AREAS, *AREA); QUESTION = {3: 0xF400, 4: 0xEC00, 7: 0xFB00, 8: 0xED00}; SETTINGS = tuple(r[0] for r in LV.SLOTS)
# RAM: +0 clock at the last step, +4 counter of knobs, +5 counter of notes, +8 eight knobs (setting, x, y, highest value), +30h six voices:
# ten values as sent, +0Ah number of the note, +0Ch one bit for each value that is there; +90h for each knob: middle of its block and the
# three dots of the line under it
KEPT = """
# LIVE works out a note that starts: voice s2, number s4
nstart:
    lui   $t0, RAMHI
    addiu $t0, $t0, RAMLO
    sll   $t1, $s4, 4
    addu  $t1, $t1, $t0
    sh    $zero, 0x3c($t1)
    lbu   $t2, 5($t0)
    addiu $t2, $t2, 1
    sb    $t2, 5($t0)
    j     core
    sb    $t2, 0x3a($t1)
# LIVE has the value s1 for slot s0; v0 = the setting
store:
    lui   $t0, RAMHI
    addiu $t0, $t0, RAMLO
    sll   $t1, $s4, 4
    addu  $t1, $t1, $t0
    addu  $t2, $t1, $s0
    sb    $s1, 0x30($t2)
    ori   $t2, $zero, 1
    sllv  $t2, $t2, $s0
    lhu   $t3, 0x3c($t1)
    or    $t2, $t2, $t3
    lw    $t0, 0x64($sp)           # what stood here in LIVE: at a note start only send what differs from the setting
    bnez  $t0, salways
    sh    $t2, 0x3c($t1)
    beq   $s1, $v0, snone
    nop
salways:
    j     malways
    nop
snone:
    j     mdone
    nop
"""
NOTE = """
# before a line is drawn: a0 x, a1 y, a2 and a3 reach down and up, value and highest value on the stack; s1 setting
note:
    lui   $t0, RAMHI
    addiu $t0, $t0, RAMLO
    srl   $t1, $a0, 5              # no two knobs of a page have the same x / 32
    andi  $t1, $t1, 7
    sll   $t1, $t1, 2
    addu  $t1, $t1, $t0
    lw    $t2, 0x14($sp)
    sb    $s1, 8($t1)
    sb    $a0, 9($t1)
    sb    $a1, 10($t1)
    sb    $t2, 11($t1)
    lui   $t1, MAPHI
    addiu $t1, $t1, MAPLO
    addu  $t1, $t1, $s1
    lbu   $t1, 0($t1)
    addiu $t1, $t1, -1
    sltiu $t1, $t1, 5
    beqz  $t1, nbar
    sll   $t1, $a2, 4              # frequency: * 17 / 32
    addu  $a2, $a2, $t1
    sra   $a2, $a2, 5
    sll   $t1, $a3, 4
    addu  $a3, $a3, $t1
    sra   $a3, $a3, 5
nbar:
    j     bar
    nop
"""
TICK = """
# in the main loop, before four rows go to the display
tick:
    lui   $t0, RAMHI
    addiu $t0, $t0, RAMLO
    lw    $t1, 0($t0)
tclock:
    mfc0  $t3, $9
    subu  $t1, $t3, $t1
    lui   $t2, 2                   # 3.3 ms
    sltu  $t1, $t1, $t2
    bnez  $t1, trefresh
    lbu   $t1, 4($t0)
    sw    $t3, 0($t0)
    addiu $t1, $t1, 1
    sb    $t1, 4($t0)
    andi  $t1, $t1, 7
    sll   $t1, $t1, 2
    addu  $t1, $t1, $t0
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s0, 0x20($sp)
    sw    $s1, 0x1c($sp)
    sw    $s2, 0x18($sp)
    sw    $s3, 0x14($sp)
    sw    $s4, 0x10($sp)
    addiu $s4, $t1, SAVED          # what the block of this knob covers
    lbu   $s0, 8($t1)              # setting
    lbu   $t3, 9($t1)
    lbu   $t2, 10($t1)
    lbu   $s3, 11($t1)             # highest value
    sltiu $t4, $t2, 40
    beqz  $t4, tend
    sltiu $t4, $s0, COUNT
    beqz  $t4, tend
    sll   $t2, $t2, 8
    addu  $t2, $t2, $t3
    lui   $s1, LINEHI
    addiu $s1, $s1, LINELO
    jal   uncover
    addu  $s1, $s1, $t2            # left end of the line
    addiu $s2, $zero, -1           # dot of the set value
    move  $t0, $zero
tscan:                             # is the line on the screen: 33 dots with its brightnesses, one of them the set value
    addu  $t2, $s1, $t0
    lbu   $t2, 0($t2)
    ori   $t3, $zero, VALUE
    beq   $t2, $t3, tfound
    ori   $t3, $zero, TRACK
    beq   $t2, $t3, tok
    ori   $t3, $zero, REACH
    bne   $t2, $t3, tend
    nop
tok:
    addiu $t0, $t0, 1
    sltiu $t2, $t0, 33
    bnez  $t2, tscan
    nop
    bltz  $s2, tend
    nop
    jal   where
    nop
    jal   cover
    nop
tend:
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    lw    $s1, 0x1c($sp)
    lw    $s2, 0x18($sp)
    lw    $s3, 0x14($sp)
    lw    $s4, 0x10($sp)
    addiu $sp, $sp, 0x28
trefresh:
    j     REFRESH
    nop
tfound:
    bgez  $s2, tend
    nop
    b     tok
    move  $s2, $t0
"""
UNCOVER = """
# give the line at s1 back the dots that the block covers; if the page was drawn again since, there are none
uncover:
    lbu   $t1, 0($s4)              # its middle
    move  $t0, $zero
uloop:
    addu  $t2, $s1, $t0
    lbu   $t3, 0($t2)
    addiu $t3, $t3, -MARK
    bnez  $t3, unext
    subu  $t3, $t0, $t1
    addiu $t3, $t3, 1
    sltiu $t4, $t3, 3
    beqz  $t4, unext
    addu  $t3, $t3, $s4
    lbu   $t3, 1($t3)
    sb    $t3, 0($t2)
unext:
    addiu $t0, $t0, 1
    sltiu $t2, $t0, 33
    bnez  $t2, uloop
    nop
    jr    $ra
    nop
"""
COVER = """
# the line at s1 with the set value at s2: the rows above and below it, and the block at v0 (-1: none)
cover:
    addiu $t1, $v0, -1
    sb    $v0, 0($s4)
    move  $t0, $zero
cloop:
    addu  $t3, $s1, $t0
    bne   $t0, $s2, cdark
    move  $t2, $zero
    ori   $t2, $zero, VALUE
cdark:
    bltz  $v0, cput
    subu  $t4, $t0, $t1
    sltiu $t5, $t4, 3
    beqz  $t5, cput
    addu  $t4, $t4, $s4
    lbu   $t5, 0($t3)
    sb    $t5, 1($t4)
    ori   $t2, $zero, MARK
    sb    $t2, 0($t3)
cput:
    sb    $t2, -256($t3)
    sb    $t2, 256($t3)
    addiu $t0, $t0, 1
    sltiu $t2, $t0, 33
    bnez  $t2, cloop
    nop
    jr    $ra
    nop
"""
WHERE = """
# s0 setting, s2 dot of its set value, s3 its highest value -> v0: the dot where it is now, or -1
where:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s4, 0x20($sp)
    sw    $s5, 0x1c($sp)
    sw    $s6, 0x18($sp)
    lhu   $t0, -0x7e12($gp)
    lw    $t1, STBEAT($gp)
    bne   $t0, $t1, wdout          # the page shows another beat
    addiu $t0, $zero, -1
    lbu   $t1, STSOUND($gp)
    lui   $t2, VOICEHI
    addiu $t2, $t2, VOICELO
    lui   $t3, RAMHI
    addiu $t3, $t3, RAMLO
    lbu   $t4, 5($t3)
    addiu $s4, $zero, -1
    ori   $t5, $zero, 256
    move  $t6, $zero
wvoice:
    lbu   $t7, 0xc($t2)
    bne   $t7, $t1, wnextv
    lbu   $t7, 0x23($t2)
    beqz  $t7, wnextv              # silent
    lbu   $t7, 0x3a($t3)
    subu  $t7, $t4, $t7
    andi  $t7, $t7, 0xff           # how many notes ago it started
    sltu  $t8, $t7, $t5
    beqz  $t8, wnextv
    nop
    move  $t5, $t7
    move  $s4, $t6
    move  $s5, $t2
    move  $s6, $t3
wnextv:
    addiu $t6, $t6, 1
    addiu $t3, $t3, 16
    sltiu $t7, $t6, 6
    bnez  $t7, wvoice
    addiu $t2, $t2, 0x70
    bltz  $s4, wdout
    nop
    j     value
    nop
wdout:
    move  $v0, $t0
    lw    $ra, 0x24($sp)
    lw    $s4, 0x20($sp)
    lw    $s5, 0x1c($sp)
    lw    $s6, 0x18($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
"""
WHICH = """
# in the frame of where: voice s4, record s5, its row in our RAM s6
value:
    lui   $t2, IDSHI
    addiu $t2, $t2, IDSLO
    move  $t3, $zero
wslot:
    addu  $t4, $t2, $t3
    lbu   $t4, 0($t4)
    beq   $t4, $s0, wours
    addiu $t3, $t3, 1
    sltiu $t4, $t3, 10
    bnez  $t4, wslot
    nop
    jal   stock
    nop
    beqz  $v1, wgood
    addiu $t0, $zero, -1
    b     wclip
    addu  $t0, $v0, $s2
wours:
    addiu $t3, $t3, -1
    lhu   $t4, 0x3c($s6)
    srlv  $t4, $t4, $t3
    andi  $t4, $t4, 1
    beqz  $t4, wclip               # nothing moved it in this note
    move  $t0, $s2
    addu  $t4, $s6, $t3
    lbu   $t4, 0x30($t4)
    sll   $t4, $t4, 5
    div   $zero, $t4, $s3
    mflo  $t0
wclip:
    bgez  $t0, whigh
    move  $v0, $t0
    move  $v0, $zero
whigh:
    sltiu $t1, $v0, 33
    bnez  $t1, wgood
    move  $t0, $v0
    ori   $t0, $zero, 32
wgood:
    j     wdout
    nop
"""
STOCK = """
# setting s0 in voice s4, record s5 -> v0: how many dots the modulation moves it, v1 = 0: not known here
stock:
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s0, 0x28($sp)
    sw    $s1, 0x24($sp)
    sw    $s2, 0x20($sp)
    sw    $s6, 0x1c($sp)
    sw    $s7, 0x18($sp)
    lui   $t0, MAPHI
    addiu $t0, $t0, MAPLO
    addu  $t0, $t0, $s0
    lbu   $s0, 0($t0)              # destination
    ori   $s6, $zero, 32
    addiu $t0, $s0, -1
    sltiu $t0, $t0, 5
    beqz  $t0, kask
    nop
    ori   $s6, $zero, FREQ
kask:                              # osc 3 and 4: the voice processor tells its sum
    ori   $a0, $zero, 0xf400
    addiu $t0, $s0, -3
    beqz  $t0, kgo
    addiu $t0, $s0, -4
    ori   $a0, $zero, 0xec00
    beqz  $t0, kgo
    addiu $t0, $s0, -7
    ori   $a0, $zero, 0xfb00
    beqz  $t0, kgo
    addiu $t0, $s0, -8
    ori   $a0, $zero, 0xed00
    beqz  $t0, kgo
    nop
    j     paths
    nop
kgo:
    move  $a1, $s4
    jal   ASK
    addiu $a2, $zero, 3
    sll   $v0, $v0, 16
    sra   $v0, $v0, 16
    mul   $v0, $v0, $s6
    ori   $t0, $zero, 0x4000
    addu  $v0, $v0, $t0
    sra   $v0, $v0, 15
    ori   $v1, $zero, 1
kout:
    lw    $ra, 0x2c($sp)
    lw    $s0, 0x28($sp)
    lw    $s1, 0x24($sp)
    lw    $s2, 0x20($sp)
    lw    $s6, 0x1c($sp)
    lw    $s7, 0x18($sp)
    jr    $ra
    addiu $sp, $sp, 0x30
"""
PATHSUM = """
# in the frame of stock: the eight paths of the sound
paths:
    lui   $t0, ALLHI
    addiu $t0, $t0, ALLLO
    addu  $t0, $t0, $s0
    lbu   $s1, 0($t0)              # the destination that means all of them
    move  $s7, $zero
    move  $s2, $zero
gpath:
    jal   take
    addiu $a2, $s2, 0x5e
    beqz  $v0, gnext
    nop
    beq   $v0, $s0, gsource
    nop
    bne   $v0, $s1, gnext
    nop
gsource:
    jal   take
    addiu $a2, $s2, 0x5c
    beqz  $v0, gnext
    nop
    jal   sourceval
    move  $a0, $v0
    beqz  $v1, gend
    sw    $v0, 0x14($sp)
    jal   take
    addiu $a2, $s2, 0x5d
    addiu $v0, $v0, -127
    lw    $t0, 0x14($sp)
    mul   $t0, $t0, $v0
    addu  $s7, $s7, $t0
gnext:
    addiu $s2, $s2, 3
    sltiu $t0, $s2, 24
    bnez  $t0, gpath
    ori   $t1, $zero, 16129
    mul   $t0, $s7, $s6
    bgez  $t0, ground
    addiu $t2, $zero, 8064
    addiu $t2, $zero, -8064
ground:
    addu  $t0, $t0, $t2
    div   $zero, $t0, $t1
    mflo  $v0
    ori   $v1, $zero, 1
gend:
    j     kout
    nop
take:
    lhu   $a0, -0x7e12($gp)
    j     GET
    lbu   $a1, 0xc($s5)
"""
SOURCE = """
# source a0 for voice s5 -> v0: its value now, v1 = 0: only the voice processor knows it
sourceval:
    ori   $v1, $zero, 1
    addiu $t0, $a0, -8
    beqz  $t0, vend
    lbu   $v0, 2($s5)              # velocity
    addiu $t0, $a0, -9
    beqz  $t0, vend
    lbu   $v0, 1($s5)              # note
    addiu $t0, $a0, -12
    beqz  $t0, vend
    lbu   $v0, 3($s5)              # pressure
    addiu $t0, $a0, -13
    sltiu $t1, $t0, 10
    beqz  $t1, vend
    move  $v1, $t1
    lui   $t1, STOREDHI
    addiu $t1, $t1, STOREDLO
    addu  $t1, $t1, $t0
    lbu   $t2, 0($t1)
    lui   $t4, KEEPHI
    addiu $t4, $t4, KEEPLO
    sltiu $t3, $t2, 6
    bnez  $t3, vkept
    nop
    addiu $t4, $t4, 1
    addiu $t2, $t2, -6
vkept:
    sll   $t3, $t2, 7
    sll   $t2, $t2, 4
    subu  $t3, $t3, $t2
    addu  $t4, $t4, $t3
    addiu $t0, $a0, -19
    bnez  $t0, vend
    lbu   $v0, 0($t4)
    addiu $v0, $v0, -0x20          # pitch bend, 20h = middle
    sll   $v0, $v0, 2
vend:
    slti  $t0, $v0, 128
    bnez  $t0, vout
    nop
    ori   $v0, $zero, 127
vout:
    jr    $ra
    nop
"""
PIECES = dict(TICK=TICK, UNCOVER=UNCOVER, COVER=COVER, KEPT=KEPT, NOTE=NOTE, WHERE=WHERE, WHICH=WHICH, STOCK=STOCK, PATHSUM=PATHSUM, SOURCE=SOURCE)
def build():
    raw, lab, n = TO.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put_ = lambda a, v: struct.pack_into("<I", img, at(a), v); jump = lambda a: 2 << 26 | a >> 2 & 0x3FFFFFF; T = lab["touch"]
    data = bytes(SETTINGS) + bytes(STORED); known = dict(core=lab["core"], malways=lab["malways"], mdone=lab["mdone"], bar=T["bar"], GET=TP.GET, ASK=ASK, REFRESH=REFRESH); assert len(data) == 20
    def text(t, ids):
        t = t.replace("COUNT", str(max(TARGET) + 1)).replace("STBEAT", str(STATE + 0x13C)).replace("STSOUND", str(STATE + 0x52)).replace("$zero, FREQ", "$zero, %d" % FREQ).replace("$zero, MARK", "$zero, %d" % MARK).replace("-MARK", "-%d" % MARK).replace("$t1, SAVED", "$t1, %d" % SAVED)
        for name, v in (("TRACK", TRACK), ("REACH", REACH), ("VALUE", VALUE)): t = t.replace("$zero, " + name, "$zero, %d" % v)
        for name, a in (("RAM", RAM), ("LINE", SCREEN + 22 * 256 - 4), ("VOICE", VOICES), ("IDS", ids), ("STORED", ids + 10), ("KEEP", KEEP), ("MAP", lab["tables"]["MAP"]), ("ALL", lab["tables"]["ALL"])): t = t.replace(name + "HI", hex(MP.hi(a))).replace(name + "LO", str(MP.lo(a)))
        return t.splitlines()
    size = {k: 4 * len([1 for z in text(s, BASE) if z.split("#")[0].strip() and not z.split("#")[0].strip().endswith(":")]) for k, s in PIECES.items()}; left = [list(a) for a in AREA]; place = {}
    for k in sorted(size, key=size.get, reverse=True) + ["DATA"]:                       # the largest first, each into the first area with room
        z = size.get(k, 20); area = next((a for a in left if a[1] - a[0] >= z), None); assert area, "no room for %s, %d bytes: %s" % (k, z, left); place[k] = area[0]; area[0] += z
    labels = {}; [labels.update({k: BASE for k in (z.split("#")[0].strip()[:-1] for z in s.splitlines()) if k and " " not in k and k + ":" in s}) for s in PIECES.values()]
    for _ in range(2):                                                                  # the pieces call each other: first only the places
        code = {}; new = {}
        for k, s in PIECES.items(): code[k], z = D.assemble(text(s, place["DATA"]), place[k], {**known, **labels}); own = {q.split("#")[0].strip()[:-1] for q in s.splitlines() if q.split("#")[0].strip().endswith(":")}; assert not own & (set(new) | set(known)), "label twice"; new.update({q: z[q] for q in own})
        labels = new
    code["DATA"] = data
    for k, b in code.items(): a = place[k]; assert all(x == 0xFF for x in img[at(a):at(a) + len(b)]), "%s: area not free" % k; img[at(a):at(a) + len(b)] = b
    first = next(a for a in range(lab["chance"], lab["core"], 4) if W(a) == P4.jal(lab["core"])); m = lab["mput"]; line = next(a for a in range(T["knob"], T["knob"] + 0xF0, 4) if W(a) == P4.jal(T["bar"]))
    assert (W(m), W(m + 8), W(MAIN), W(MAIN + 4)) == (0x8FA80064, 0, P4.jal(REFRESH), 0) and W(m + 4) >> 16 == 0x1500, "places"
    sites = {first: P4.jal(labels["nstart"]), m: jump(labels["store"]), m + 4: 0, line: P4.jal(labels["note"]), MAIN: P4.jal(labels["tick"])}; [put_(a, v) for a, v in sites.items()]
    return bytes(img), dict(lab, dot=labels, sites=sites, places={k: (a, len(code[k])) for k, a in place.items()}), n
def changed(): out = TO.changed(); out[MAIN] = "dot"; return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("%d bytes in %d pieces: %s; sha256 %s" % (sum(b for a, b in lab["places"].values()), len(lab["places"]), ", ".join("%s %#x+%d" % (k, a, b) for k, (a, b) in lab["places"].items()), hashlib.sha256(img).hexdigest()))

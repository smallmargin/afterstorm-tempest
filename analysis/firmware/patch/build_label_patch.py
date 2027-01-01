#!/usr/bin/env python3
"""Main OS 1.5.0.2 "LABEL" = SHARE (build_share_patch.py) + the knobs of a drum engine carry its own names. Flashes nothing.

The five drum engines of the SAM (FLASH11) are sound numbers 633-637 of osc 3 and 4, and the four settings of the Sample page
(Trim Start, Trim End, Loop Start, Length) are their knobs. With this build the page shows what each knob does while the oscillator has an
engine: under the knob and in the top line, for example Drop, Time, Click, Drive for 633 (Kick). Nothing else changes: the same settings,
values, saved sounds and messages. A knob that is modulated shows source and amount under it, as before; the top line has the name.
  Stored sound number = shown number - 1: 632-636, high part (setting 0Fh osc 3, 15h osc 4) = 4 and low part (0Eh, 14h) = 120-124.
Two hooks: the call that draws the top line of names in DRAW (0x9D013B84) and the call of TOUCH's `label` in its knob routine.
**First build that uses room which held DSI code:** two of the zones that Tempester OS erases as dead and that nothing in our image leads
into (study_room.py; the build runs that scan and stops if it finds anything): code in 0x9D054270 (408 bytes, the command sequence
that erases a whole NOR flash chip, which nothing calls), names in 0x9D05E100 (516 bytes, a USB helper that nothing calls). DSI base only so far.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_share_patch as SH, layout, study_room
from build_share_patch import *                            # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.LABEL.bin"); HEADER, HEADCALL, GET = 0x9D00582C, 0x9D013B84, TP.GET
CODEZONE, DATAZONE = (0x9D054270, 408), (0x9D05E100, 516)
ENGINES = (("Kick", "Drop", "Time", "Click", "Drive"), ("FM Drum", "FM", "Ratio", "FM Dcy", "Drop"), ("Snare", "Noise", "Colour", "N Decay", "Body FM"), ("Clap", "Colour", "Spacing", "Tail", "Drive"),
           ("Metal", "FM", "Tuning", "Decay", "Low End"))      # engine, then its knobs: Trim Start, Trim End, Loop Start, Length
KNOBOF = {0x94: 0, 0x95: 1, 0x9B: 2, 0x98: 3, 0x96: 4, 0x97: 5, 0x93: 6, 0x99: 7}       # setting -> knob 0-3, + 4 for osc 4
FIRSTENGINE = 632                                          # stored number of 633
CODE = """
# a0 beat, a1 sound, a2 setting -> v0: the engine's name for that knob, or 0
ename:
    addiu $t0, $a2, -0x93
    sltiu $t1, $t0, 9
    beqz  $t1, enone
    lui   $t1, MAPHI
    addiu $t1, $t1, MAPLO
    addu  $t1, $t1, $t0
    lbu   $t0, 0($t1)              # knob 0-3, + 4 for osc 4; FFh = no knob of an engine
    sltiu $t1, $t0, 8
    bnez  $t1, esome
    nop
enone:
    jr    $ra
    move  $v0, $zero
esome:
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s0, 0x20($sp)
    sw    $s1, 0x1c($sp)
    sw    $s2, 0x18($sp)
    move  $s0, $a0
    move  $s1, $a1
    move  $s2, $t0
    andi  $t1, $t0, 4              # the sound number of osc 3 is at 0Eh/0Fh, that of osc 4 six further
    srl   $t2, $t1, 1
    addu  $t1, $t1, $t2
    jal   GET
    addiu $a2, $t1, 0x0f           # high part
    addiu $v0, $v0, -4
    bnez  $v0, ezero
    andi  $t1, $s2, 4
    srl   $t2, $t1, 1
    addu  $t1, $t1, $t2
    move  $a0, $s0
    move  $a1, $s1
    jal   GET
    addiu $a2, $t1, 0x0e           # low part
    addiu $v0, $v0, -120
    sltiu $t0, $v0, 5
    beqz  $t0, ezero
    sll   $v0, $v0, 2              # four names an engine
    andi  $t0, $s2, 3
    addu  $v0, $v0, $t0
    sll   $v0, $v0, 3              # eight bytes a name
    lui   $t0, NAMESHI
    addiu $t0, $t0, NAMESLO
    b     eout
    addu  $v0, $v0, $t0
ezero:
    move  $v0, $zero
eout:
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    lw    $s1, 0x1c($sp)
    lw    $s2, 0x18($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
# in the place of the routine that draws the top line: a0-a3 = the names of the four columns, s0 = the page's state
header:
    addiu $sp, $sp, -0x30
    sw    $ra, 0x2c($sp)
    sw    $s1, 0x28($sp)
    sw    $a0, 0x10($sp)
    sw    $a1, 0x14($sp)
    sw    $a2, 0x18($sp)
    sw    $a3, 0x1c($sp)
    move  $s1, $zero
hnext:
    sll   $t0, $s1, 2
    addu  $t0, $t0, $s0
    lw    $a2, 0x15c($t0)          # the setting of this column
    lw    $a0, 0x13c($s0)          # beat
    jal   ename
    lbu   $a1, 0x52($s0)           # sound
    beqz  $v0, hkeep
    sll   $t0, $s1, 2
    addu  $t0, $t0, $sp
    sw    $v0, 0x10($t0)
hkeep:
    addiu $s1, $s1, 1
    sltiu $t0, $s1, 4
    bnez  $t0, hnext
    nop
    lw    $a0, 0x10($sp)
    lw    $a1, 0x14($sp)
    lw    $a2, 0x18($sp)
    lw    $a3, 0x1c($sp)
    lw    $ra, 0x2c($sp)
    lw    $s1, 0x28($sp)
    j     HEADER
    addiu $sp, $sp, 0x30
# in the place of TOUCH's `label`, called from its knob routine (s1 setting, s2 beat, s3 sound; the name it was given is at 0x30 of its frame)
klabel:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   LABEL
    nop
    bnez  $v0, kdone               # modulated: source and amount go under the knob
    move  $a0, $s2
    move  $a1, $s3
    jal   ename
    move  $a2, $s1
    beqz  $v0, kdone
    nop
    sw    $v0, 0x48($sp)           # the name in the caller's frame
    move  $v0, $zero
kdone:
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
"""
def data():
    """Nine bytes for settings 93h-9Bh, then 20 names of eight bytes."""
    m = bytes(KNOBOF.get(s, 0xFF) for s in range(0x93, 0x9C)).ljust(12, b"\xFF"); assert all(len(k) <= 7 for e in ENGINES for k in e[1:])
    return m + b"".join(k.encode().ljust(8, b"\0") for e in ENGINES for k in e[1:])
def build():
    assert not layout.BASEOS, "LABEL is built for DSI's base only so far"
    raw, lab, n = SH.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF
    zones = [z for z in study_room.zones() if z in (CODEZONE, DATAZONE)]; assert len(zones) == 2, "not Tempester's zones"
    used = study_room.in_use(raw); assert not [z for z in zones if z[0] in used], "something leads into a zone: %s" % {hex(a): used[a][:2] for a, _ in zones if a in used}
    blob = data(); (clo, croom), (dlo, droom) = CODEZONE, DATAZONE; assert len(blob) <= droom
    knob = lab["touch"]["knob"] if "touch" in lab and "knob" in lab["touch"] else lab["knob"]; label = lab["touch"]["label"] if "touch" in lab and "label" in lab["touch"] else lab["label"]
    sym = dict(GET=GET, HEADER=HEADER, LABEL=label, MAPHI=hex(dlo + 0x8000 >> 16), MAPLO=str((dlo & 0xFFFF) - (0x10000 if dlo & 0x8000 else 0)), NAMESHI=hex(dlo + 12 + 0x8000 >> 16), NAMESLO=str((dlo + 12 & 0xFFFF) - (0x10000 if dlo + 12 & 0x8000 else 0)))
    text = CODE
    for k in ("MAPHI", "MAPLO", "NAMESHI", "NAMESLO"): text = text.replace(k, sym[k])
    code, z = D.assemble(text.splitlines(), clo, dict(GET=GET, HEADER=HEADER, LABEL=label)); assert len(code) <= croom, "%d bytes of code, room for %d" % (len(code), croom)
    img[at(clo):at(clo) + len(code)] = code; img[at(dlo):at(dlo) + len(blob)] = blob
    put_(HEADCALL, jal(HEADER), jal(z["header"]))
    a = next(k for k in range(knob, knob + 0x60, 4) if W(k) == jal(label)); assert W(a + 4) == 0x27A70018 and W(knob) == 0x27BDFFC0 and W(a + 16) == 0x8FA60030, "TOUCH's knob routine is not as read"
    put_(a, jal(label), jal(z["klabel"]))
    return bytes(img), dict(lab, label_=z, label_sites=sites, label_places={"code": (clo, len(code)), "names": (dlo, len(blob))}), n
def changed(): out = SH.changed(); out.update({a: "label" for a in build()[1]["label_sites"]}); return out
AREAS = (*SH.AREAS, (CODEZONE[0], sum(CODEZONE)), (DATAZONE[0], sum(DATAZONE)))
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); p = lab["label_places"]
    print("%s; %d words changed; sha256 %s" % (", ".join("%s %d bytes at %#x" % (k, p[k][1], p[k][0]) for k in p), len(lab["label_sites"]), hashlib.sha256(img).hexdigest()))

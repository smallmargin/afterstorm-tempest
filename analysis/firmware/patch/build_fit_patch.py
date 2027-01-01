#!/usr/bin/env python3
"""Main OS FIT = WAVE (build_wave_patch.py) + own names cut to the width of their box. Flashes nothing.

Why: on the oscillator page the sound's number and name stand in a box 96 dots wide (lines at x = 2 and x = 98, text from x = 4).
NAMES shows the first 18 letters of an own name, as many as the longest factory name has. The font's letters are 2 to 6 dots
wide, so 18 wide letters do not fit: the last letter of a long name such as "476. LongNameOfASound-01" stood outside the box,
and a name of capital W's runs into the next knob.

What: NAMES's `sname` ends with a call of the stock string-append routine. That call now goes to `nfit`. For an own name it appends
and then takes letters off the end until the stock width routine (0x9D064464, large font) gives 93 dots or less for the whole
text: the last lit dot is then at x = 96, one dark column before the box's line. Built-in names (factory sounds, "User n") go to
the stock routine as before, also the two factory names that DSI's own layout lets run over the box (157 and 364).
One word of NAMES changes in place; 112 bytes of new code in two pieces of unused DSI code.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_wave_patch as WP
from build_wave_patch import *                             # the constants, for the tests
OUT = WP.OUT.replace("WAVE.bin", "WAVE.FIT.bin"); BOX = 93
NFIT = """
# in the place of the string-append call at the end of `sname`: a0 = the display text so far ("476. "), a1 = the name to add.
# An own name lies in the caller's frame at 0x20; a built-in one in the flash
nfit:
    addiu $t0, $sp, 0x20
    beq   $a1, $t0, nfown
    nop
    j     STRCAT
    nop
nfown:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $s0, 0x18($sp)
    jal   STRCAT
    move  $s0, $a0
    j     nfit1
    nop
"""
NFIT1 = """
nfit1:
    move  $a0, $s0
    lui   $a1, BIGHI
    jal   WIDTH
    addiu $a1, $a1, BIGLO
    sltiu $t0, $v0, BOX1
    bnez  $t0, nfdone              # it fits
    move  $t1, $s0
nfend:
    lbu   $t2, 1($t1)
    bnez  $t2, nfend
    addiu $t1, $t1, 1
    b     nfit1                    # one letter less, and measure again
    sb    $zero, -1($t1)
nfdone:
    lw    $ra, 0x1c($sp)
    lw    $s0, 0x18($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
"""
TEXTS = (("nfit", NFIT), ("nfit1", NFIT1))
def build():
    raw, lab, n = WP.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]
    end = [0x3C089D07, 0x8D04F4E0, None, 0x02002821, 0x8FBF005C, 0x8FB00058, 0x03E00008, 0x27BD0060]       # `ncat` in build_names_patch.py: lui, lw $a0 (the display text), jal, move $a1, $s0, and the way out
    found = [a for a in range(BASE, BASE + len(img) - 32, 4) if all(w is None or W(a + 4 * k) == w for k, w in enumerate(end))]; assert len(found) == 1 and W(found[0] + 8) >> 26 == 3, "the end of `sname` is not as read: %s" % found
    site = found[0] + 8
    strcat = BASE & 0xF0000000 | (W(site) & 0x3FFFFFF) << 2; jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF
    sym = dict(BIGHI=hi(BIGFONT), BIGLO=lo(BIGFONT), BOX1=str(BOX + 1)); calls = dict(STRCAT=strcat, WIDTH=WIDTH)
    texts = [(nm, WP.fix(t, sym).splitlines()) for nm, t in TEXTS]; own = set(re.findall(r"^(\w+):", "".join(t for _, t in TEXTS), re.M))
    size = {nm: len(D.assemble(t, BASE, dict(calls, **{x: BASE for x in own}))[0]) for nm, t in texts}
    zones = sorted(list(SP.free_zones(raw)) + WP.tails(raw), key=lambda z: -z[1]); room = [[a, n_] for a, n_ in zones]; where = {}
    for nm in sorted(size, key=lambda x: -size[x]):         # the larger piece into the smallest zone that takes it
        fit = sorted((z for z in room if z[1] >= size[nm]), key=lambda z: z[1]); assert fit, "no zone for %s (%d bytes); zones left: %s" % (nm, size[nm], sorted((z[1] for z in room), reverse=True))
        where[nm] = fit[0][0]; fit[0][0] += size[nm]; fit[0][1] -= size[nm]
    z = dict(calls)
    for rnd in (0, 1):
        z0 = dict(z if rnd else dict(calls, **{x: BASE for x in own}))
        for nm, t in texts:
            code, z0 = D.assemble(t, where[nm], z0)
            if rnd: img[at(where[nm]):at(where[nm]) + len(code)] = code
        z = z0
    struct.pack_into("<I", img, at(site), jal(z["nfit"]))
    return bytes(img), dict(lab, fit={k: z[k] for k in own}, fit_sites={site: jal(z["nfit"])}, fit_places={nm: (where[nm], size[nm]) for nm in size}, fit_room=sorted((r[1] for r in room if r[1]), reverse=True), fit_strcat=strcat), n
def changed(): out = WP.changed(); out.update({a: "fit" for a in build()[1]["fit_sites"]}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); p = lab["fit_places"]
    print("%s; 1 word changed in place (%X); %d bytes in %d pieces; sha256 %s" % (", ".join("%s %d at %X" % (k, p[k][1], p[k][0]) for k in p), next(iter(lab["fit_sites"])), sum(v[1] for v in p.values()), len(p), hashlib.sha256(img).hexdigest()))
    print("room left in the zones looked at: %d bytes, the largest %s" % (sum(lab["fit_room"]), lab["fit_room"][:6]))

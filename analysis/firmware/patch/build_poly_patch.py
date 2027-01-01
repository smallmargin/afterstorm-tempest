#!/usr/bin/env python3
"""Main OS POLY = FILTER (build_filter_patch.py) + polyphonic aftertouch from a MIDI keyboard. Flashes nothing.

Stock reads the messages with pressure for one key (A0h, key, value) and throws them away, at both inputs. Here they go where the pressure of
a pad goes, source 12 "Pad Pressure" of the modulation paths; nothing new is saved.
  The synth's channel: every sounding voice of the synth sound that plays this key, counted from the Tempest's transpose as at the note's start.
  The drums' channel (or all channels): the pad this key plays, while the key holds it, by the routine that serves the real pads.
Channel pressure stays as it was: all voices of the synth sound together.

Where: the serial input's case for A0h (9D060A28), one entry of the USB input's table (9D078730), the event routine's case for D0h
(9D02313C, two words). The queue takes the event with DSI's own routine 9D03FB14, which nothing used. Code behind SWING's.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_filter_patch, layout
from build_filter_patch import *                           # the constants, for the tests
import build_filter_patch as FILTER_
OUT = FILTER_.OUT.replace("FILTER.bin", "FILTER.POLY.bin")
SERIAL, USBTABLE, CASE = 0x9D060A28, 0x9D078714, 0x9D02313C; USBSLOT = USBTABLE + 4 * (0xA - 3)
POLYNAMES = dict(BYTEIN=0x9D0608C8, SERIALBACK=0x9D06095C, POST=0x9D03FB14, ADVANCE=0x9D0648D8, EVENTEND=0x9D01F950, CHANNEL=0x9D023148, LIMIT=0x9D0449A0, PADPRESS=0x9D030864)
SRC = """
# serial MIDI: s1 = channel, two bytes wait
aserial:
    .same 0x9D0609A0 7 a22df77ebca6b301      # both bytes are read and made the message's arguments, as the original does it for the other messages of three bytes
    jal   POST
    ori   $a0, $zero, 1
    j     SERIALBACK
    lui   $t4, 0xa002
# USB MIDI: s0 = the packets, the one to read at gp - 7E50h
ausb:
    lhu   $t0, -0x7e50($gp)
    sll   $t0, $t0, 2
    addu  $t0, $t0, $s0
    lbu   $a1, 1($t0)
    andi  $a1, $a1, 15
    lbu   $a2, 2($t0)
    lbu   $a3, 3($t0)
    jal   POST
    ori   $a0, $zero, 2
    j     ADVANCE
    nop
# the event: s2 = the event (+4 channel, +8 what, +Ch key, +10h value), v1 = what
aevent:
    ori   $fp, $zero, 0xd0
    beq   $v1, $fp, achannel
    ori   $t0, $zero, 0xa0
    bne   $v1, $t0, aend
    lui   $s3, 0xa001
    addiu $s3, $s3, -0x3494        # the MIDI settings
    lw    $s0, 4($s2)
    lbu   $v0, 0xf($s3)            # drums' channel, 0 = all
    beqz  $v0, adrum
    addiu $v0, $v0, -1
    beq   $s0, $v0, adrum
    lbu   $v0, 0x74($s3)           # the synth's channel, 0 = none
    beqz  $v0, aend
    addiu $v0, $v0, -1
    bne   $s0, $v0, aend
    ori   $a0, $zero, 60           # the voice's key, worked out as at the note's start
    lw    $a1, 12($s2)
    lbu   $t0, 0x77($s3)
    subu  $a1, $a1, $t0
    jal   LIMIT
    ori   $a2, $zero, 0x77
    andi  $s6, $v0, 0xff
    lui   $s4, 0xa001
    addiu $s4, $s4, -0x14c8        # the voices
    move  $s0, $zero
avoice:
    lbu   $t0, 0xc($s4)
    lbu   $t1, 0x76($s3)
    bne   $t0, $t1, anext          # another sound
    lbu   $t0, 0x23($s4)
    beqz  $t0, anext               # silent
    lbu   $t0, 1($s4)
    bne   $t0, $s6, anext          # another key
    lbu   $a0, 0x10($s2)
    sb    $a0, 3($s4)
    ori   $a0, $a0, 0xc000
    jal   PRESS
    move  $a1, $s0
anext:
    addiu $s0, $s0, 1
    sltiu $t0, $s0, 6
    bnez  $t0, avoice
    addiu $s4, $s4, 0x70
aend:
    j     EVENTEND
    move  $a1, $zero
achannel:
    j     CHANNEL
    nop
adrum:
    lbu   $t0, 0x5b($s3)           # keys do something else than play pads
    bnez  $t0, aend
    lui   $t0, 0xa001
    addiu $t0, $t0, -0x32c8        # the pad of each key
    lw    $t1, 12($s2)
    addu  $t0, $t0, $t1
    lbu   $a0, 0($t0)
    sltiu $t0, $a0, 16
    beqz  $t0, aend
    sll   $t0, $a0, 2
    addu  $t0, $t0, $a0
    sll   $t0, $t0, 2
    lui   $t1, 0xa000
    addu  $t0, $t0, $t1
    lbu   $t0, 0x78dc($t0)         # held?
    beqz  $t0, aend
    lbu   $a1, 0x10($s2)
    jal   PADPRESS
    nop
    j     EVENTEND
    move  $a1, $zero
"""
def build():
    raw, lab, n = FILTER_.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}; j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    a, size = lab["swing_places"]["swing"]; a += size; room = lab["swing_room"]; assert all(x == 0xFF for x in img[at(a):at(a) + room])
    code, z = D.assemble(SRC.splitlines(), a, dict(POLYNAMES, PRESS=lab["press"] if "press" in lab else 0x9D07CB60)); assert len(code) <= room; img[at(a):at(a) + len(code)] = code
    get = 3 << 26 | POLYNAMES["BYTEIN"] >> 2 & 0x3FFFFFF; assert layout.mark(img, (at(SERIAL), 16)) == "ceeb5709e74256a7", "the place for serial MIDI is not as read"      # 9D060A30 is the program change's case, it stays
    put_(SERIAL, get, j(z["aserial"])); put_(USBSLOT, POLYNAMES["ADVANCE"], z["ausb"]); assert W(USBSLOT + 4) != POLYNAMES["ADVANCE"]
    assert layout.mark(img, (at(CASE), 16)) == "4edb1c988485e139", "the place in the events is not as read"; put_(CASE, 0x241E00D0, j(z["aevent"])); put_(CASE + 4, W(CASE + 4), 0)
    own = {k: v for k, v in z.items() if k not in POLYNAMES and k != "PRESS"}
    return bytes(img), dict(lab, poly=own, poly_sites=sites, poly_places={"poly": (a, len(code))}, poly_room=room - len(code)), n
def changed(): out = FILTER_.changed(); out.update({a: "poly" for a in build()[1]["poly_sites"]}); return out
if __name__ == "__main__":
    assert not {"POSPLAIN", "SWINGOFF", "PAGEOFF"} & set(os.environ); img, lab, n = build(); open(OUT, "wb").write(img); a, size = lab["poly_places"]["poly"]
    print("%d bytes at %X, %d left there; words changed in place: %s; sha256 %s" % (size, a, lab["poly_room"], " ".join("%X" % s for s in lab["poly_sites"]), hashlib.sha256(img).hexdigest()))

#!/usr/bin/env python3
"""Main OS AHEAD = STARTS (build_starts_patch.py) + USB packets of our own commands move without the wait for the timer. Flashes nothing.

How the stock Main OS moves USB MIDI (read from the image): a routine in the Timer 3 interrupt, once a
millisecond, takes ONE received packet (64 bytes, 16 events) into the event queue, and only when the queue is empty; and it hands
ONE packet to the host. A block message is 53 events, so it needs four of those turns; a read reply is 25 packets, 25 turns.

Two pieces of new code, both only on the path of our own commands (the stock parser, DSI's firmware update and every stock
sender are untouched):

  pull     what the timer routine does for a received packet, called from our wait for the next event (qwait) while the queue
           is empty: if the packet has come (the buffer descriptor is ours again), is nothing but SysEx (F0, F7 or a data byte
           first in every event; anything else, MIDI clock above all, is left to the timer routine, which has more to do for
           it) and the queue has room, it copies the events, clears the buffer and makes the endpoint ready again with the stock
           routine (9D05DFF4, Microchip's USBTransferOnePacket). Interrupts are off for those 100 or so instructions, because
           the timer routine does the same work.
  reply2   the 1,024 bytes of a read reply, packed 7 in 8 as the stock packer (9D043404) packs them. Every byte goes through the
           stock routine but the one that fills a packet: for that one `emit` hands the packet to the host itself, if what the
           timer routine checks holds (configured, not suspended, no packet waiting for it, the last one gone, no clock bytes
           waiting). Otherwise the byte takes the stock way. The stock code then waits until the host has fetched the packet.

Three words change in place: the first two of qwait (a jump to the new one) and the call that starts the read reply.
The new code lies in two of the zones that Tempester OS erases as unused code (study_room.py; the build runs that scan and stops
if anything leads into them): 9D056844 (476 bytes) and 9D056530 (380 bytes). The LABEL build uses two others.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_starts_patch as ST, layout, study_room
from build_starts_patch import *                           # the constants, for the tests
OUT = ST.OUT.replace("STARTS.bin", "AHEAD.bin"); ZONES = (0x9D056844, 476), (0x9D056530, 380)
DI, EI, USBARM, SENT, HDR, BYTE = 0x9D06AD8C, 0x9D06AD94, 0x9D05DFF4, 0x9D064EC4, D.FUN_HDR, D.FUN_BYTE
QTIME = 8                                                  # 80000h turns of the longer loop: about the time of the old 200000h
FETCH = """
# qwait2 -> v0 = the next event, or 0 when none came in time. As qwait, but it fetches a waiting packet itself
qwait2:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    lui   $t2, QTIME
    sw    $t2, 0x10($sp)
q2loop:
    lhu   $t0, -0x7e50($gp)
    lhu   $t1, -0x7e1a($gp)
    bne   $t0, $t1, q2got
    nop
    jal   pull
    nop
    lw    $t2, 0x10($sp)
    addiu $t2, $t2, -1
    bnez  $t2, q2loop
    sw    $t2, 0x10($sp)
    b     q2out
    move  $v0, $zero
q2got:
    lui   $t1, 0xa001
    sll   $t0, $t0, 2
    addu  $t1, $t1, $t0
    lw    $v0, -0x11e8($t1)
q2out:
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
# pull: a received packet of nothing but SysEx goes into the event queue now
pull:
    lw    $t0, -0x7d64($gp)        # configured?
    sltiu $t0, $t0, 0x20
    bnez  $t0, pnone
    lw    $t0, -0x7fac($gp)        # the receive that is under way
    beqz  $t0, pnone
    lbu   $t1, 0($t0)
    andi  $t1, $t1, 0x80           # still the USB module's: nothing has come
    bnez  $t1, pnone
    nop
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   DI
    nop
    sw    $v0, 0x10($sp)
    lw    $t0, -0x7fac($gp)        # again, now that the timer routine cannot come in between
    beqz  $t0, pend
    nop
    lbu   $t1, 0($t0)
    andi  $t1, $t1, 0x80
    bnez  $t1, pend
    lhu   $t7, -0x7e16($gp)        # events in the queue: room for 16 more?
    sltiu $t1, $t7, 48
    beqz  $t1, pend
    lui   $t2, 0xa001
    addiu $t2, $t2, -0x6c64        # the packet
    move  $t3, $t2
    addiu $t4, $zero, 16
pchk:
    lbu   $t5, 1($t3)
    sltiu $t6, $t5, 0x80
    bnez  $t6, pok
    addiu $t5, $t5, -0xf0
    beqz  $t5, pok
    addiu $t5, $t5, -7
    bnez  $t5, pend                # not SysEx: the timer routine's
    nop
pok:
    addiu $t4, $t4, -1
    bnez  $t4, pchk
    addiu $t3, $t3, 4
    lhu   $t6, -0x7e1a($gp)
    lui   $t8, 0xa001
    addiu $t8, $t8, -0x11e8        # the queue
    addiu $t4, $zero, 16
pcopy:
    lbu   $t5, 0($t2)
    beqz  $t5, pnext               # an empty place
    lw    $t3, 0($t2)
    sll   $t5, $t6, 2
    addu  $t5, $t5, $t8
    sw    $t3, 0($t5)
    sw    $zero, 0($t2)
    addiu $t6, $t6, 1
    andi  $t6, $t6, 0x3f
    addiu $t7, $t7, 1
pnext:
    addiu $t4, $t4, -1
    bnez  $t4, pcopy
    addiu $t2, $t2, 4
    sh    $t6, -0x7e1a($gp)
    sh    $t7, -0x7e16($gp)
    addiu $a0, $zero, 1            # ready for the next packet
    move  $a1, $zero
    addiu $a2, $t2, -0x40
    jal   USBARM
    addiu $a3, $zero, 0x40
    sw    $v0, -0x7fac($gp)
pend:
    jal   EI
    lw    $a0, 0x10($sp)
    lw    $ra, 0x14($sp)
    addiu $sp, $sp, 0x18
pnone:
    jr    $ra
    nop
"""
REPLY = """
# reply2: from the read handler, with its 1,024 bytes at sp + 10h; a0 = 2 and a1 = 55h are set
reply2:
    jal   FUN_HDR
    nop
    sh    $zero, -0x7f06($gp)      # the stock packer's count, as the old code left it
    addiu $s1, $sp, 0x10
    addiu $s2, $sp, 0x410
rgroup:
    move  $a1, $zero
    addiu $t0, $zero, 6
rhigh:                             # bit i = the top bit of byte i; beyond the end: 0
    addu  $t1, $s1, $t0
    sltu  $t2, $t1, $s2
    beqz  $t2, rnone
    sll   $a1, $a1, 1
    lbu   $t3, 0($t1)
    srl   $t3, $t3, 7
    or    $a1, $a1, $t3
rnone:
    bnez  $t0, rhigh
    addiu $t0, $t0, -1
    jal   emit
    move  $s3, $zero
rlow:
    addu  $t1, $s1, $s3
    sltu  $t2, $t1, $s2
    beqz  $t2, rpad
    move  $a1, $zero
    lbu   $a1, 0($t1)
    andi  $a1, $a1, 0x7f
rpad:
    jal   emit
    addiu $s3, $s3, 1
    sltiu $t0, $s3, 7
    bnez  $t0, rlow
    nop
    addiu $s1, $s1, 7
    sltu  $t0, $s1, $s2
    bnez  $t0, rgroup
    nop
    j     FINISH
    nop
# emit(a1 = a data byte): the stock way, but for the byte that fills the packet
emit:
    lhu   $t0, -0x7f6e($gp)
    addiu $t1, $zero, 0x3f
    beq   $t0, $t1, elast
    nop
    j     FUN_BYTE
    addiu $a0, $zero, 2
elast:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   DI
    nop
    sw    $v0, 0x10($sp)
    lw    $t2, -0x7d64($gp)        # what the timer routine asks before it hands a packet over
    sltiu $t2, $t2, 0x20
    bnez  $t2, eslow
    lui   $t3, 0xbf88
    lw    $t3, 0x5080($t3)
    andi  $t3, $t3, 2
    bnez  $t3, eslow
    lbu   $t4, -0x7df5($gp)        # a packet is waiting for the timer
    bnez  $t4, eslow
    lw    $t5, -0x7fa8($gp)
    beqz  $t5, efree
    nop
    lbu   $t6, 0($t5)
    andi  $t6, $t6, 0x80           # the last packet has not gone
    bnez  $t6, eslow
    nop
efree:
    lhu   $t6, -0x7e8e($gp)        # clock bytes go first, and the timer routine sends them
    lhu   $t7, -0x7e90($gp)
    bne   $t6, $t7, eslow
    lui   $a2, 0xa001
    addiu $a2, $a2, -0x1228
    sb    $a1, 0x3f($a2)
    addiu $t0, $zero, 0x40
    sh    $t0, -0x7f6e($gp)
    .same 0x9D03B3C4 5 7f5b89fc61e2809c      # the buffer is made ready for the next 64 bytes and its handle kept where the original keeps it: the original's own call
    jal   EI
    lw    $a0, 0x10($sp)
    lw    $ra, 0x14($sp)
    j     SENT                     # stock: wait until the host has it, clear the buffer, start a new packet
    addiu $sp, $sp, 0x18
eslow:
    jal   EI
    lw    $a0, 0x10($sp)
    lw    $ra, 0x14($sp)
    addiu $sp, $sp, 0x18
    j     FUN_BYTE
    addiu $a0, $zero, 2
"""
def rooms(raw, sizes):
    """Where the pieces go: the two zones, on either base, after the scan of this very image."""
    zones = [z for z in study_room.zones() if z in ZONES]; assert len(zones) == 2, "not Tempester's zones"
    used = study_room.in_use(raw); assert not [z for z in zones if z[0] in used], "something leads into a zone: %s" % {hex(a): used[a][:2] for a, _ in zones if a in used}
    assert all(n <= z[1] for n, z in zip(sizes, ZONES)), (sizes, ZONES); return [z[0] for z in ZONES]
def build():
    raw, lab, n = ST.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; sites = {}
    def put_(a, old, new): assert W(a) == old, ("not as read", hex(a), hex(W(a)), hex(old)); struct.pack_into("<I", img, at(a), new); sites[a] = new
    j = lambda to: 2 << 26 | to >> 2 & 0x3FFFFFF; jal = lambda to: 3 << 26 | to >> 2 & 0x3FFFFFF
    def one(*words):                                        # the one place in our part of the image with these words in a row
        k = [a for a in range(BASE + 0x79648, BASE + 0x7F000, 4) if all(W(a + 4 * i) == w for i, w in enumerate(words))]; assert len(k) == 1, ([hex(w) for w in words], [hex(a) for a in k]); return k[0]
    qwait = one(0x3C0A0020, 0x978881B0, 0x978981E6)         # lui $t2, 0x20; lhu $t0, -0x7e50($gp); lhu $t1, -0x7e1a($gp)
    pack = one(jal(HDR), 0x24050055, 0xA78080FA) + 20       # jal FUN_HDR; addiu $a1, $zero, 0x55; sh $zero, -0x7f06($gp)
    finish = next(a for a in range(pack, pack + 0x80, 4) if W(a) == 0x24040002 and W(a + 4) == jal(BYTE) and W(a + 8) == 0x240500F7)
    sym = dict(DI=DI, EI=EI, USBARM=USBARM, SENT=SENT, FUN_HDR=HDR, FUN_BYTE=BYTE, FINISH=finish); texts = [FETCH.replace("QTIME", str(QTIME)), REPLY]
    sizes = [len(D.assemble(t.splitlines(), BASE, dict(sym, pull=BASE, emit=BASE))[0]) for t in texts]; at0 = rooms(raw, sizes); z = dict(sym); places = {}
    for name, t, a in zip(("fetch", "reply"), texts, at0):
        code, z = D.assemble(t.splitlines(), a, z)
        img[at(a):at(a) + len(code)] = code; places[name] = (a, len(code))
    put_(qwait, 0x3C0A0020, j(z["qwait2"])); put_(qwait + 4, 0x978881B0, 0)                 # lui $t2, 0x20; lhu $t0, -0x7e50($gp)
    assert W(pack - 16) == 0x24050055 and W(pack - 24) == 0x24040002, "the read reply is not as read"; put_(pack - 20, jal(HDR), j(z["reply2"]))
    return bytes(img), dict(lab, ahead=z, ahead_sites=sites, ahead_places=places), n
def changed(): out = ST.changed(); out.update({a: "ahead" for a in build()[1]["ahead_sites"]}); return out
AREAS = (*ST.AREAS, *((a, a + n_) for a, n_ in ZONES))
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); p = lab["ahead_places"]
    print("%s; %d words changed; sha256 %s" % (", ".join("%s %d bytes at %#x" % (k, p[k][1], p[k][0]) for k in p), len(lab["ahead_sites"]), hashlib.sha256(img).hexdigest()))

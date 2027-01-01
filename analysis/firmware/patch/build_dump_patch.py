#!/usr/bin/env python3
"""
build_dump_patch.py — the first step: assemble a dump command and splice it into
a copy of the Main OS image. Flashes nothing.

It reads the memory chip of the main processor: 4 MB, the store of sounds, beats and
projects. When this was written that chip was taken for the sample memory; the samples
are in another one, behind the sample chip (build_relay_patch.py is the first step that
reads there). The dump command is not part of the firmware any more. The script stays
because every later step uses its assembler.

Produces a patched raw image (Tempest_Main_1.5.0.2.PATCHED.bin). It does NOT touch the
user's .syx; the recipe/encode step is separate.

What it installs:
  1. FUN_dump(cable)  at 0x9D079680  — reads the whole 4 MB chip and streams it out as
     SysEx wire-format v1 (request already consumed by the hook). Reuses the stock
     flash read FUN_9d053ca0 and the stock SysEx TX primitives.
  2. tramp            at 0x9D079648  — the detour body for the RX hook.
  3. hook             at 0x9D023538  — overwrites 2 insns in FUN_9d01f6d4's 0xF0 SysEx
     dispatch with `j tramp ; nop`. tramp re-executes the 2 displaced insns on the normal
     path, and on cmd==0x50 calls FUN_dump then returns 0.

Both the patch area (0x79648..0x7D000) and the overwritten insns were verified free/safe.
Assembly is done by a tiny MIPS32 assembler here.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, struct, sys, os

# ----------------------------------------------------------------------------
# addresses
# ----------------------------------------------------------------------------
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from layout import FOLDER
BASE        = 0x9D000000
IMG_IN      = os.path.join(os.path.dirname(__file__),
                           "..", FOLDER, "Tempest_Main_1.5.0.2.bin")
IMG_OUT     = os.path.join(os.path.dirname(__file__),
                           "..", FOLDER, "Tempest_Main_1.5.0.2.PATCHED.bin")

ADDR_TRAMP  = 0x9D079648     # detour body (free 0xFF region)
ADDR_DUMP   = 0x9D079680     # FUN_dump (16-aligned, in free region)
ADDR_HOOK   = 0x9D023538     # site in FUN_9d01f6d4 we overwrite (addiu $v0,$t1,-0x5c)
HOOK_BACK   = 0x9D023540     # where the non-dump path resumes (beqz $t7, ...)
EPILOGUE    = 0x9D01F950     # common return (does move $v0,$a1; the return value is $a1)

# stock routines reused (verified addresses)
FUN_INIT    = 0x9D054780     # claim bus + config PMP + verify flash id
FUN_READ    = 0x9D053CA0     # (word_addr, buf, nBYTES) raw read; length is bytes, address is words
FUN_HDR     = 0x9D060678     # (cable, cmd) -> emit F0 01 28 cmd
FUN_BYTE    = 0x9D060608     # (cable, byte) -> emit one literal byte (port demux)
FUN_PACK    = 0x9D043404     # (cable, byte) -> 7-in-8 packer
FUN_TXFLUSH = 0x9D061150     # push TX queue to UART

GP_COUNT    = -0x7F06        # gp-relative: packer group count (reset to 0 per message)

TOTAL_WORDS = 0x200000       # 4 MiB / 2 (SST39VF3201B/3202B)
CHUNK_WORDS = 0x200          # 512 words = 1024 bytes per message (host BYTES_PER_MSG)

# Which MIDI port the dump replies on (FUN_9d060608 demux): 2 = USB only, 1 = DIN only,
# 3 = both. USB is strongly preferred: the DIN drain FUN_9d061150 blocks until the 2 KB
# UART ring empties at 31.25 kbaud, so any build that feeds DIN runs the whole dump
# at ~3 KB/s (~50 min); USB-only runs in minutes. USB delivery is reliable because an F7
# (SysEx end) forces FUN_9d064f10 to flush its packet. Override on the command line.
CABLE = int(sys.argv[1], 0) if len(sys.argv) > 1 else 2

# ----------------------------------------------------------------------------
# tiny MIPS32 assembler (one machine instruction per source line)
# ----------------------------------------------------------------------------
REG = {'zero':0,'at':1,'v0':2,'v1':3,'a0':4,'a1':5,'a2':6,'a3':7,
       't0':8,'t1':9,'t2':10,'t3':11,'t4':12,'t5':13,'t6':14,'t7':15,
       's0':16,'s1':17,'s2':18,'s3':19,'s4':20,'s5':21,'s6':22,'s7':23,
       't8':24,'t9':25,'k0':26,'k1':27,'gp':28,'sp':29,'fp':30,'s8':30,'ra':31}

def _r(tok):
    tok = tok.strip()
    assert tok.startswith('$'), f"expected register, got {tok!r}"
    return REG[tok[1:]]

def _imm(tok):
    return int(tok.strip(), 0)

def _rtype(rs,rt,rd,sa,funct):
    return (rs<<21)|(rt<<16)|(rd<<11)|((sa&0x1f)<<6)|funct
def _itype(op,rs,rt,imm):
    return (op<<26)|(rs<<21)|(rt<<16)|(imm&0xffff)
def _jtype(op,target):
    assert target & 3 == 0
    return (op<<26)|((target>>2)&0x03ffffff)

def _memop(op, args, addr):
    # "rt, off(base)"
    rt = _r(args[0]); m = args[1].strip()
    off, base = m.split('(')
    base = base.rstrip(')')
    return _itype(op, _r(base), rt, _imm(off) if off.strip() else 0)

def encode(line, addr, labels):
    """Encode one instruction at `addr`. Returns a 32-bit int."""
    line = line.strip()
    mn, _, rest = line.partition(' ')
    args = [a for a in rest.split(',')] if rest.strip() else []
    a = args
    def L(tok):              # resolve a label or absolute number
        tok = tok.strip()
        return labels[tok] if tok in labels else int(tok, 0)
    def braddr(tok):         # 16-bit branch displacement from addr
        d = (L(tok) - (addr+4)) >> 2
        assert -0x8000 <= d < 0x8000, f"branch out of range to {tok}"
        return d & 0xffff

    if mn == 'nop':      return 0
    if mn == 'addiu':    return _itype(0x09, _r(a[1]), _r(a[0]), _imm(a[2]))
    if mn == 'addu':     return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x21)
    if mn == 'subu':     return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x23)
    if mn == 'and':      return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x24)
    if mn == 'or':       return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x25)
    if mn == 'andi':     return _itype(0x0c, _r(a[1]), _r(a[0]), _imm(a[2]))
    if mn == 'ori':      return _itype(0x0d, _r(a[1]), _r(a[0]), _imm(a[2]))
    if mn == 'xori':     return _itype(0x0e, _r(a[1]), _r(a[0]), _imm(a[2]))
    if mn == 'lui':      return _itype(0x0f, 0,       _r(a[0]), _imm(a[1]))
    if mn == 'sll':      return _rtype(0, _r(a[1]), _r(a[0]), _imm(a[2]), 0x00)
    if mn == 'srl':      return _rtype(0, _r(a[1]), _r(a[0]), _imm(a[2]), 0x02)
    if mn == 'sllv':     return _rtype(_r(a[2]), _r(a[1]), _r(a[0]), 0, 0x04)
    if mn == 'srlv':     return _rtype(_r(a[2]), _r(a[1]), _r(a[0]), 0, 0x06)
    if mn == 'slt':      return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x2a)
    if mn == 'sltu':     return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x2b)
    if mn == 'slti':     return _itype(0x0a, _r(a[1]), _r(a[0]), _imm(a[2]))
    if mn == 'sltiu':    return _itype(0x0b, _r(a[1]), _r(a[0]), _imm(a[2]))
    if mn == 'lw':       return _memop(0x23, a, addr)
    if mn == 'sw':       return _memop(0x2b, a, addr)
    if mn == 'lhu':      return _memop(0x25, a, addr)
    if mn == 'sh':       return _memop(0x29, a, addr)
    if mn == 'lbu':      return _memop(0x24, a, addr)
    if mn == 'sb':       return _memop(0x28, a, addr)
    if mn == 'move':     return _rtype(_r(a[1]), 0, _r(a[0]), 0, 0x21)      # addu rd,rs,zero
    if mn == 'jr':       return _rtype(_r(a[0]), 0, 0, 0, 0x08)
    if mn == 'jalr':     return _rtype(_r(a[0]), 0, 31, 0, 0x09)
    if mn == 'j':        return _jtype(0x02, L(a[0]))
    if mn == 'jal':      return _jtype(0x03, L(a[0]))
    if mn == 'b':        return _itype(0x04, 0, 0, braddr(a[0]))            # beq zero,zero
    if mn == 'beq':      return _itype(0x04, _r(a[0]), _r(a[1]), braddr(a[2]))
    if mn == 'bne':      return _itype(0x05, _r(a[0]), _r(a[1]), braddr(a[2]))
    if mn == 'beqz':     return _itype(0x04, _r(a[0]), 0, braddr(a[1]))
    if mn == 'bnez':     return _itype(0x05, _r(a[0]), 0, braddr(a[1]))
    if mn == 'xor':      return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x26)
    if mn == 'sra':      return _rtype(0, _r(a[1]), _r(a[0]), _imm(a[2]), 0x03)
    if mn == 'mul':      return 0x1c << 26 | _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x02)
    if mn == 'div':      return _rtype(_r(a[1]), _r(a[2]), 0, 0, 0x1a)      # div $zero, rs, rt
    if mn == 'divu':     return _rtype(_r(a[1]), _r(a[2]), 0, 0, 0x1b)      # divu $zero, rs, rt
    if mn == 'mflo':     return _rtype(0, 0, _r(a[0]), 0, 0x12)
    if mn == 'mfhi':     return _rtype(0, 0, _r(a[0]), 0, 0x10)
    if mn == 'movz':     return _rtype(_r(a[1]), _r(a[2]), _r(a[0]), 0, 0x0a)   # rd = rs if rt is 0
    if mn == 'mfc0':     return _itype(0x10, 0, _r(a[0]), _imm(a[1].strip().lstrip('$')) << 11)
    if mn == 'blez':     return _itype(0x06, _r(a[0]), 0, braddr(a[1]))
    if mn == 'bltz':     return _itype(0x01, _r(a[0]), 0, braddr(a[1]))
    if mn == 'bgez':     return _itype(0x01, _r(a[0]), 1, braddr(a[1]))
    raise ValueError(f"unknown mnemonic: {mn!r} in {line!r}")

_stock = []
def same(place, count, mark):
    """`.same PLACE COUNT MARK`: COUNT instructions as the user's own copy of the original has them at PLACE (they must work at
    any place: no branches). These scripts know them by the fingerprint MARK only."""
    if not _stock: _stock.append(open(IMG_IN, "rb").read())
    o = int(place, 0) - BASE; b = _stock[0][o:o + 4 * int(count, 0)]
    if hashlib.sha256(b).hexdigest()[:16] != mark: raise ValueError("the original is not as read at %s" % place)
    return b

def assemble(program, start_addr, labels):
    """program: list of 'label:' or 'insn' strings. Two-pass. Returns (bytes, labels)."""
    # pass 1: addresses
    addr = start_addr
    for line in program:
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        if line.endswith(':'):
            labels[line[:-1]] = addr
        elif line.startswith('.same'):
            addr += 4 * int(line.split()[2], 0)
        else:
            addr += 4
    # pass 2: encode
    out = bytearray(); addr = start_addr
    for line in program:
        line = line.split('#', 1)[0].strip()
        if not line or line.endswith(':'):
            continue
        if line.startswith('.same'):
            out += same(*line.split()[1:]); addr = start_addr + len(out)
            continue
        word = encode(line, addr, labels)
        out += struct.pack('<I', word & 0xffffffff)
        addr += 4
    return bytes(out), labels

# ----------------------------------------------------------------------------
# the patch sources
# ----------------------------------------------------------------------------
SYMBOLS = {
    'FUN_dump': ADDR_DUMP, 'tramp': ADDR_TRAMP,
    'FUN_INIT': FUN_INIT, 'FUN_READ': FUN_READ, 'FUN_HDR': FUN_HDR,
    'FUN_BYTE': FUN_BYTE, 'FUN_PACK': FUN_PACK, 'FUN_TXFLUSH': FUN_TXFLUSH,
    'HOOK_BACK': HOOK_BACK, 'EPILOGUE': EPILOGUE,
}

# trampoline: t1=cmd, a3=1 on entry (set by the stock code just before the hook site)
TRAMP = """
    ori   $t9, $zero, 0x50
    beq   $t1, $t9, do_dump
    addiu $v0, $t1, -0x5c          # delay slot: re-exec displaced insn 1 (v0 = cmd-0x5c)
    sltiu $t7, $v0, 0x19           # re-exec displaced insn 2
    j     HOOK_BACK                # resume stock dispatch (beqz $t7, ...)
    nop
do_dump:
    addiu $a0, $zero, %CABLE%      # cable (2=USB, 1=DIN, 3=both)
    jal   FUN_dump
    nop
    j     EPILOGUE                 # return 0 via common epilogue (move $v0,$a1)
    move  $a1, $zero               # delay slot: return value 0
"""

# FUN_dump(a0 = cable).  Frame 0x440; buffer at sp+0x10 (1024 bytes).
DUMP = """
    addiu $sp, $sp, -0x440
    sw    $ra, 0x430($sp)
    sw    $s0, 0x410($sp)
    sw    $s1, 0x414($sp)
    sw    $s2, 0x418($sp)
    sw    $s3, 0x41c($sp)
    sw    $s4, 0x420($sp)
    sw    $s5, 0x424($sp)
    sw    $s6, 0x428($sp)
    sw    $s7, 0x42c($sp)
    move  $s4, $a0                 # s4 = cable
    lw    $v0, -0x7fa0($gp)        # stock "flash ok" flag; stock only inits when it is 0,
    bnez  $v0, init_ok             # because FUN_INIT pulses the SAM3716 RESET/ line (RC1)
    nop
    jal   FUN_INIT
    nop
init_ok:
    move  $s0, $zero               # s0 = word address
    move  $s1, $zero               # s1 = seq
    move  $s3, $zero               # s3 = checksum32
    lui   $s7, 0x20                # s7 = 0x00200000 (total words)
msg_loop:
    move  $a0, $s0                 # read 0x400 BYTES (0x200 words) at word s0 -> buffer
    addiu $a1, $sp, 0x10
    addiu $a2, $zero, 0x400
    jal   FUN_READ
    nop
    move  $a0, $s4                 # begin data message: header(cable, 0x51)
    addiu $a1, $zero, 0x51
    jal   FUN_HDR
    nop
    sh    $zero, -0x7f06($gp)      # reset packer count = 0
    move  $a0, $s4                 # seqH
    srl   $a1, $s1, 7
    andi  $a1, $a1, 0x7f
    jal   FUN_BYTE
    nop
    move  $a0, $s4                 # seqL
    andi  $a1, $s1, 0x7f
    jal   FUN_BYTE
    nop
    addiu $s5, $sp, 0x10           # s5 = buf ptr
    addiu $s6, $zero, 0x400        # s6 = 1024 bytes
byte_loop:
    lbu   $a1, 0($s5)
    addu  $s3, $s3, $a1            # checksum += byte
    move  $a0, $s4
    jal   FUN_PACK
    nop
    addiu $s5, $s5, 1
    addiu $s6, $s6, -1
    bnez  $s6, byte_loop
    nop
flush_loop:
    lhu   $v0, -0x7f06($gp)        # manual clean flush: feed 0 until count==0
    beqz  $v0, flush_done
    nop
    move  $a0, $s4
    move  $a1, $zero
    jal   FUN_PACK
    nop
    b     flush_loop
    nop
flush_done:
    move  $a0, $s4                 # end data message: F7
    .same 0x9D041144 5 1c948ebc04810065      # F7 is sent as the last byte and the queue pushed out: the original's own two calls
    addiu $s1, $s1, 1              # seq++
    addiu $s0, $s0, 0x200          # addr += CHUNK_WORDS
    slt   $v0, $s0, $s7
    bnez  $v0, msg_loop
    nop
    move  $a0, $s4                 # trailer: header(cable, 0x52)
    addiu $a1, $zero, 0x52
    jal   FUN_HDR
    nop
    move  $a0, $s4                 # total_words 0x200000 -> septets 0,0,0,1
    move  $a1, $zero
    jal   FUN_BYTE
    nop
    move  $a0, $s4
    move  $a1, $zero
    jal   FUN_BYTE
    nop
    move  $a0, $s4
    move  $a1, $zero
    jal   FUN_BYTE
    nop
    move  $a0, $s4
    addiu $a1, $zero, 1
    jal   FUN_BYTE
    nop
    move  $a0, $s4                 # checksum32 -> 5 septets LSB first
    andi  $a1, $s3, 0x7f
    jal   FUN_BYTE
    nop
    move  $a0, $s4
    srl   $v0, $s3, 7
    andi  $a1, $v0, 0x7f
    jal   FUN_BYTE
    nop
    move  $a0, $s4
    srl   $v0, $s3, 14
    andi  $a1, $v0, 0x7f
    jal   FUN_BYTE
    nop
    move  $a0, $s4
    srl   $v0, $s3, 21
    andi  $a1, $v0, 0x7f
    jal   FUN_BYTE
    nop
    move  $a0, $s4
    srl   $v0, $s3, 28
    andi  $a1, $v0, 0x7f
    jal   FUN_BYTE
    nop
    move  $a0, $s4                 # trailer F7
    .same 0x9D041144 5 1c948ebc04810065      # F7 is sent as the last byte and the queue pushed out: the original's own two calls
    lw    $ra, 0x430($sp)
    lw    $s0, 0x410($sp)
    lw    $s1, 0x414($sp)
    lw    $s2, 0x418($sp)
    lw    $s3, 0x41c($sp)
    lw    $s4, 0x420($sp)
    lw    $s5, 0x424($sp)
    lw    $s6, 0x428($sp)
    lw    $s7, 0x42c($sp)
    jr    $ra
    addiu $sp, $sp, 0x440
"""

HOOK = """
    j     tramp
    nop
"""

def lines(src):
    return [l for l in src.splitlines()]

def main():
    labels = dict(SYMBOLS)
    # assemble in two rounds so forward refs across blobs resolve (tramp refs FUN_dump etc.)
    dump_bytes, labels = assemble(lines(DUMP),  ADDR_DUMP,  labels)
    tramp_bytes, labels = assemble(lines(TRAMP.replace("%CABLE%", str(CABLE))), ADDR_TRAMP, labels)
    hook_bytes, labels  = assemble(lines(HOOK),  ADDR_HOOK,  labels)

    print(f"FUN_dump: {len(dump_bytes)} bytes  @ {ADDR_DUMP:#x}..{ADDR_DUMP+len(dump_bytes):#x}")
    print(f"tramp:    {len(tramp_bytes)} bytes  @ {ADDR_TRAMP:#x}..{ADDR_TRAMP+len(tramp_bytes):#x}")
    print(f"hook:     {len(hook_bytes)} bytes  @ {ADDR_HOOK:#x}")
    assert ADDR_TRAMP+len(tramp_bytes) <= ADDR_DUMP, "tramp overruns FUN_dump"
    assert ADDR_DUMP+len(dump_bytes) < 0x9D07D000, "FUN_dump overruns free region"

    data = bytearray(open(IMG_IN,"rb").read())
    assert len(data) == 0x80000
    # record original hook bytes for the recipe + sanity
    o = ADDR_HOOK-BASE
    orig = bytes(data[o:o+8])
    assert orig == bytes.fromhex("a4ff2225" "19004f2c"), f"hook site mismatch: {orig.hex()}"

    def splice(addr, blob):
        off = addr-BASE
        # patch target must currently be erased (0xFF) unless it is the hook site
        if addr != ADDR_HOOK:
            assert all(b==0xFF for b in data[off:off+len(blob)]), \
                f"target {addr:#x} not free (0xFF)"
        data[off:off+len(blob)] = blob

    splice(ADDR_DUMP, dump_bytes)
    splice(ADDR_TRAMP, tramp_bytes)
    splice(ADDR_HOOK, hook_bytes)

    open(IMG_OUT,"wb").write(data)
    import hashlib
    print(f"\nwrote {IMG_OUT}")
    print(f"  sha256 {hashlib.sha256(data).hexdigest()}")
    print(f"  patched bytes: FUN_dump {len(dump_bytes)}, tramp {len(tramp_bytes)}, hook 8")

    # emit a machine-readable patch description for the recipe step
    import json
    patch = {
        "base_sha256": hashlib.sha256(open(IMG_IN,"rb").read()).hexdigest(),
        "patched_sha256": hashlib.sha256(data).hexdigest(),
        "edits": [
            {"off": ADDR_HOOK-BASE, "orig": orig.hex(), "new": hook_bytes.hex()},
            {"off": ADDR_TRAMP-BASE, "orig": "ff"*len(tramp_bytes), "new": tramp_bytes.hex()},
            {"off": ADDR_DUMP-BASE,  "orig": "ff"*len(dump_bytes),  "new": dump_bytes.hex()},
        ],
    }
    pj = os.path.join(os.path.dirname(__file__), "dump_patch.json")
    json.dump(patch, open(pj,"w"), indent=1)
    print(f"  patch description -> {pj}")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH4 = FLASH3 (the flash commands; an earlier step that is not kept apart here) + a block message and a name query. Flashes nothing.

New messages, both taken before the stock command checks (so damaged data can never look like the stock 12h command):
  F0 01 28 58 <152> F7   152 = 7-in-8 packing of 133 bytes: block number (address / 64; 3 bytes, high first), 64 words
                         (low byte first), two sums over the first 131 bytes: s0 += b, s1 += s0; low byte of each.
                         Programs the block under the same rules as operation B, then answers 4 bytes:
                         A5h, status (0 ok, 1..4 as 5A01..5A04, 5 damaged message), words left, low byte of the sum of the first three.
  F0 01 28 5A hh ll F7   name of sound hh*128+ll in the newest list -> 32 bytes: A5h, 30 characters, their sum (low byte).
                         All zero when there is no name.
Everything below is as in FLASH3.

Works with the installed RELAY Main OS, which passes on only two things: 3nh nibbles, and 53h = 8 x 20h.
  3nh  shift a nibble into the 32-bit pointer (while a load is open: into the load buffer instead)
  20h  top nibble of the pointer = operation, then cleared, so the next 20h is a plain read:
    0  read: send 64 words from the pointer, then pointer += 64
    8  send 64 words from the pointer read in CFI mode
    9  send 64 words from the pointer read in ID (autoselect) mode
    A  open a load: the next 256 nibbles fill the 64-word buffer; sends the old buffer
    E  send the load buffer
    B  program the buffer at the pointer; sends a status block: word 0 = 5A00h ok / error, word 1 = words left
Status: 5A01 no fresh full load, 5A02 address not allowed, 5A03 a 0 bit would have to become 1, 5A04 timeout.
There is no erase command. B accepts only pages A0h-1FFh (blank half of the 64 MB chip and up) and 64-word aligned addresses.
The flash commands are the standard ones of this kind of chip (AMD command set: unlock at 555h and 2AAh, A0h to program, F0h to leave).
The config table's second sound bank is switched on at page 00A0h; no "Bank" header there = stock behaviour.
That needs the guard below: when the stock lookup (07E5h) finds no header in an enabled second bank, it leaves
through 083Bh before DP0 points at the channel record, and stores 06E8h, 0000h at DP0+8/+9 of its caller. For a
program change that is RAM 0008h/0009h = the free-voice links of voices 0-3, and the second note then takes voice
232 of 63 (the first FLASH build froze on the unit). The guard checks the header before the stock search.
Lists form a chain from page 00A0h: word 2 of each list names the page of the next. The newest live list is used, so
sounds are added by writing a new list and then one link word; clearing word 0 of the newest list undoes it.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, re, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import importlib.util
def load(n, p):
    s = importlib.util.spec_from_file_location(n, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
dis = load("p16dis", os.path.join(HERE, "../../../tools/p16dis.py")); PATS = dis.build(dis.TABLE)
STOCK = os.path.join(HERE, "../tempest_os_1.5.0.2/Tempest_Sam_1.1.bin"); OUT = os.path.join(HERE, "../tempest_os_1.5.0.2/Tempest_Sam_1.1.FLASH4.bin")
HOOK, NEW, EXIT, LIMIT, CFG, LOOK, PAGE = 0x1F22, 0x2C20, 0x1F7C, 0x3F80, 0x1DF1, 0x07E9, 0x1304
EARLY, INBULK, RAWLEN = 0x1F01, 0x5BB5, 152               # block message: 1039h state, 103Ch count, 103Dh high bits, 103Eh/103Fh sums
PTR, CNT, ACC, FLAG, DUMMY, BUF = 0x1034, 0x1036, 0x1037, 0x1038, 0x103A, 0x1040     # RAM page 0900h
ARMED, FULL, LOPAGE, HIPAGE = 0x5AA5, 0xA55A, 0x00A0, 0x0200
SRC = """
    CLRW R4                 ; displaced: parser state = 0 (R1 = 5 here)
    STX R4,DP0+R1
    LI R6,F700h             ; last packet word must be F7 00
    CMP R0,R6
    JNZ @out
    LI R1,{PTR}
    LW R4,R5
    ANI R4,FFF0h
    CPI R4,0630h
    JNZ @notnib
    LX R2,DP0+R1+4          ; FLAG
    CPI R2,{ARMED}
    JZ @loadnib
    LX R2,DP0+R1            ; hi = hi<<4 | lo>>12
    SHL R2,4
    LX R7,DP0+R1+1
    LW R4,R7
    SHR R4,8
    SHR R4,4
    ADD R2,R4
    STX R2,DP0+R1
    SHL R7,4                ; lo = lo<<4 | nibble
    ANI R5,0Fh
    ADD R7,R5
    STX R7,DP0+R1+1
out:
    LJMP {EXIT}
loadnib:
    LX R7,DP0+R1+3          ; ACC = ACC<<4 | nibble
    SHL R7,4
    ANI R5,0Fh
    ADD R7,R5
    STX R7,DP0+R1+3
    LX R2,DP0+R1+2          ; CNT counts 256..1
    DECW R2
    STX R2,DP0+R1+2
    LW R4,R2
    ANI R4,03h
    JRNZ R4,@out
    SHR R2,2
    LI R3,{BUFEND}
    SUB R3,R2
    STX R7,DP0+R3           ; word number 63 - CNT/4
    JRNZ R2,@out
    LI R7,{FULL}
    STX R7,DP0+R1+4
    SJMP @out
notnib:
    CPI R5,0620h
    JNZ @out
    LX R2,DP0+R1
    LW R4,R2
    ANI R4,F000h
    ANI R2,0FFFh
    STX R2,DP0+R1           ; operation is used once
    STW R2,DP1H
    LX R3,DP0+R1+1
    STW R3,DP1L
    JRZ R4,@stream
    CPI R4,E000h
    JZ @sendbuf
    LX R5,DP0+R1+4          ; any other operation uses up a load
    CLRW R0
    STX R0,DP0+R1+4
    CPI R4,8000h
    JZ @cfi
    CPI R4,9000h
    JZ @ident
    CPI R4,A000h
    JZ @arm
    CPI R4,B000h
    JZ @prog
sendbuf:
    LIW DP1H,0900h
    LIW DP1L,{BUF}
    LI R1,{DUMMY}           ; the stream advances this instead of the pointer
stream:
    LI R7,40h
    CLRW R2
loop:
    LX R6,DP1+R2++
    LW R3,R6
    ANI R3,FFh
    SCALL @send
    JRZ R5,@stop
    LW R3,R6
    SHR R3,8
    SCALL @send
    JRZ R5,@stop
    DJNZ R7,@loop
    LX R2,DP0+R1+1
    ADI R2,40h
    STX R2,DP0+R1+1
stop:
    CLRW DP1L
    CLRW DP1H
    LJMP {EXIT}
send:                       ; send R3 when the port can take a byte; R5 = 0 on timeout
    LI R5,FFFFh
    LI R0,01h
spoll:
    RDIO R4
    JBNZ R4L,4,@ready
    DJNZ R5,@spoll
    RET
ready:
    LI R0,06h
    WRIO R3
    RET
arm:
    LI R0,0100h
    STX R0,DP0+R1+2
    LI R0,{ARMED}
    STX R0,DP0+R1+4
    SJMP @sendbuf
cfi:
    SCALL @page1
    LI R1,55h
    LI R0,98h
    STX R0,DP1+R1
    SJMP @grab
ident:
    SCALL @page1
    LI R1,0555h
    LI R0,AAh
    STX R0,DP1+R1
    LI R1,02AAh
    LI R0,55h
    STX R0,DP1+R1
    LI R1,0555h
    LI R0,90h
    STX R0,DP1+R1
grab:
    LI R1,{PTR}             ; copy 64 words to the buffer, then leave the mode
    LX R0,DP0+R1
    STW R0,DP1H
    LX R0,DP0+R1+1
    STW R0,DP1L
    LI R7,40h
    CLRW R2
    LI R3,{BUF}
copy:
    LX R0,DP1+R2++
    STX R0,DP0+R3++
    DJNZ R7,@copy
    SCALL @page1
    LI R0,F0h               ; reset, AMD style
    STX R0,DP1
    LI R0,FFh               ; reset, Intel style
    STX R0,DP1
    LI R0,F0h               ; some parts want it again
    STX R0,DP1
    SJMP @sendbuf
page1:
    LIW DP1H,0001h
    CLRW DP1L
    RET
prog:
    LI R6,5A01h
    LI R7,40h
    CPI R5,{FULL}
    JNZ @status
    LI R6,5A02h
    CPI R2,{LOPAGE}
    JNC @status             ; below
    CPI R2,{HIPAGE}
    JC @status              ; not below
    LW R4,R3                ; R3 = pointer low word
    ANI R4,3Fh
    JRNZ R4,@status
    LI R6,5A03h
    CLRW DP1L               ; from here DP1 = page:0000, R2 = offset
    LW R2,R3
    LI R3,{BUF}
check:
    LX R0,DP1+R2++
    LX R4,DP0+R3++
    AND R0,R4
    CMP R0,R4
    JNZ @status
    DJNZ R7,@check
    LI R6,5A04h
    LI R7,40h
    SBI R2,0040h
    LI R3,{BUF}
word:
    LX R4,DP0+R3++
    LX R0,DP1+R2
    CMP R0,R4
    JZ @next                ; already right
    LI R1,0555h
    LI R0,AAh
    STX R0,DP1+R1
    LI R1,02AAh
    LI R0,55h
    STX R0,DP1+R1
    LI R1,0555h
    LI R0,A0h
    STX R0,DP1+R1
    STX R4,DP1+R2
    LI R5,FFFFh
poll:
    LX R0,DP1+R2            ; bit 7 is inverted until the word is done
    CMP R0,R4
    JZ @next
    DJNZ R5,@poll
    LI R0,F0h
    STX R0,DP1
    SJMP @status
next:
    INCW R2
    DJNZ R7,@word
    LI R6,5A00h
status:
    LI R3,{PTR}
    LX R4,DP0+R3+5
    CPI R4,{INBULK}
    JNZ @long
    LJMP @short
long:
    LI R3,{BUF}
    STX R6,DP0+R3
    STX R7,DP0+R3+1
    LJMP @sendbuf
guard:                      ; called at 07E9h: R7 = first list page, R2 = config table, DP1 = 0; keeps R2, R4, R5
    CLRW R1                 ; R1 = 1 and R7 = its page once a live list is found
    CPI R7,FFFFh
    JZ @gret
    LW R6,R7
glist:                      ; list header: 6142h (0 = undone), 6B6Eh, page of the next list (FFFFh = none yet)
    STW R6,DP1H
    LX R0,DP1+1
    CPI R0,6B6Eh
    JNZ @gout
    LX R0,DP1
    CPI R0,6142h
    JNZ @glink
    LI R1,01h
    LW R7,R6
glink:
    LX R0,DP1+2
    CPI R0,{HIPAGE}
    JC @gout                ; none, or not a page of this chip
    CMP R6,R0
    JC @gout                ; links only go up, so this always ends
    LW R6,R0
    SJMP @glist
gout:
    CLRW DP1H
gret:
    RET
page:                       ; called at 1304h: R6 = record word 0Fh with the sample's address bits 24-26 in bits 6-8
    LW R6,[7Fh]
    LW R5,R6
    ANI R5,FE3Fh            ; the envelope code (1773h) also reads [7Fh]; every factory sound has 0 there
    STW R5,[7Fh]
    SHR R6,6
    RET
early:                      ; every message packet comes here first; R5 = type and byte 1, R6 = bytes 2 and 3
    LI R1,{PTR}             ; only R0, R1, R4 may change for packets that are not ours
    LX R4,DP0+R1+5
    CPI R4,{INBULK}
    JZ @inbulk
    CPI R5,0458h
    JZ @first
    CPI R5,045Ah
    JZ @first
    CPI R5,04F0h
    JZ @fresh
normal:
    LI R1,0005h             ; displaced
    LJMP 1F03h
fresh:                      ; a message begins: forget one cut off after F0 01 28 (stock would lose this one)
    LI R1,0005h
    CLRW R4
    STX R4,DP0+R1
    SJMP @normal
first:
    LI R1,0005h
    LX R4,DP0+R1
    CPI R4,0001h            ; only right after F0 01 28
    JNZ @normal
    CLRW R4
    STX R4,DP0+R1
    CPI R5,0458h
    JZ @open
    LJMP @name
open:
    LI R1,{PTR}
    STX R4,DP0+R1           ; R4 = 0: block number, load flag, count, sums
    STX R4,DP0+R1+1
    STX R4,DP0+R1+4
    STX R4,DP0+R1+8
    STX R4,DP0+R1+10
    STX R4,DP0+R1+11
    LI R4,{INBULK}
    STX R4,DP0+R1+5
    SJMP @two               ; this packet holds the command and two bytes
inbulk:
    LW R4,R5
    SHR R4,8
    CPI R4,0004h
    JNZ @ending
    CPI R5,04F0h
    JZ @broken              ; a new message has begun
    LW R0,R5
    ANI R0,7Fh
    SCALL @bput
two:
    LW R0,R6
    SHR R0,8
    ANI R0,7Fh
    SCALL @bput
    LW R0,R6
    ANI R0,7Fh
    SCALL @bput
    LJMP {EXIT}
broken:
    CLRW R4
    STX R4,DP0+R1+5
    CPI R5,04F0h
    JZ @fresh
    SJMP @normal
ending:
    CPI R4,000Fh            ; a clock or other single byte in between
    JZ @normal
    CPI R4,0008h
    JC @broken              ; a channel message: the block message was cut off
    LX R0,DP0+R1+8
    CPI R5,05F7h
    JNZ @bad
    CPI R0,{RAWLEN}
    JNZ @bad
    LX R2,DP0+R1            ; address = block number * 64
    LX R3,DP0+R1+1
    SHL R2,6
    LW R4,R3
    SHR R4,8
    SHR R4,2
    ADD R2,R4
    SHL R3,6
    STW R2,DP1H
    LI R5,{FULL}
    LJMP @prog
bad:
    LI R6,5A05h
    LI R7,40h
short:                      ; R6 = status, R7 = words left
    CLRW DP1L
    CLRW DP1H
    LI R1,{PTR}
    CLRW R4
    STX R4,DP0+R1+5
    LI R3,A5h
    SCALL @bsend
    LW R3,R6
    ANI R3,0Fh
    SCALL @bsend
    LW R3,R7
    SCALL @bsend
    LW R3,R6
    ANI R3,0Fh
    ADD R3,R7
    ADI R3,A5h
    ANI R3,FFh
    SCALL @bsend
    LJMP {EXIT}
bsend:
    LCALL @send
    RET
bput:                       ; one 7-bit byte in R0; keeps R1, R3, R5, R6
    LX R2,DP0+R1+8
    LW R4,R2
    INCW R2
    STX R2,DP0+R1+8
    ANI R4,07h
    JRNZ R4,@low7
    STX R0,DP0+R1+9         ; the high bits of the next seven, first one in bit 0
    RET
low7:
    LX R4,DP0+R1+9
    LW R7,R4
    SHR R7,1
    STX R7,DP0+R1+9
    ANI R4,01h
    SHL R4,7
    ADD R0,R4
    SBI R2,02h              ; number of the byte = count - count/8 - 1, count before this byte
    LW R4,R2
    ADI R4,01h
    SHR R4,3
    SUB R2,R4
    CPI R2,0083h
    JC @sums
    LX R4,DP0+R1+10
    ADD R4,R0
    STX R4,DP0+R1+10
    LX R7,DP0+R1+11
    ADD R7,R4
    STX R7,DP0+R1+11
    CPI R2,0003h
    JC @data
    LX R4,DP0+R1            ; block number = block number * 256 + byte
    SHL R4,8
    LX R7,DP0+R1+1
    LW R2,R7
    SHR R2,8
    ADD R4,R2
    STX R4,DP0+R1
    SHL R7,8
    ADD R7,R0
    STX R7,DP0+R1+1
    RET
data:
    ADI R2,{BUFBYTE}        ; byte address of the buffer, less 3
    LW R4,R0
    STX R4L,DP0+R2
    RET
sums:
    LX R4,DP0+R1+10
    CPI R2,0083h
    JZ @cmps
    LX R4,DP0+R1+11
    CPI R2,0084h
    JNZ @wrong              ; too long
cmps:
    ANI R4,FFh
    CMP R4,R0
    JZ @bret
wrong:
    LI R4,1000h             ; spoils the count, which is checked at the end
    STX R4,DP0+R1+8
bret:
    RET
name:                       ; R6 = hh ll
    LW R4,R6
    SHR R4,8
    SHL R4,7
    LW R0,R6
    ANI R0,7Fh
    ADD R4,R0
    LI R7,{LOPAGE}
    LCALL @guard
    JRZ R1,@none
    STW R7,DP1H
    CLRW DP1L
    LX R2,DP1+3             ; name table: offset, entries
    LX R5,DP1+4
    CPI R2,0800h
    JNC @none
    CPI R2,FFFFh
    JZ @none
    JRZ R5,@none
    CPI R5,0281h
    JC @none
find:
    LX R0,DP1+R2
    CMP R0,R4
    JZ @found
    ADI R2,0010h
    DJNZ R5,@find
none:
    LI R3,A5h
    SCALL @bsend
    LI R7,1Fh
zero:
    CLRW R3
    SCALL @bsend
    DJNZ R7,@zero
    SJMP @nend
found:
    LI R3,A5h
    SCALL @bsend
    LI R7,0Fh
    CLRW R6                 ; sum
    INCW R2
char:
    LX R1,DP1+R2
    LW R3,R1
    ANI R3,FFh
    ADD R6,R3
    LCALL @send
    LW R3,R1
    SHR R3,8
    ADD R6,R3
    LCALL @send
    INCW R2
    DJNZ R7,@char
    LW R3,R6
    ANI R3,FFh
    LCALL @send
nend:
    CLRW DP1L
    CLRW DP1H
    LJMP {EXIT}
"""
TABLES = {}
def tables(stock):
    """As `find_tables`, the same image searched once in a process (tests build some twenty times)."""
    k = tuple(stock)
    if k not in TABLES: TABLES[k] = find_tables(stock)
    return tuple(dict(t) for t in TABLES[k])
def find_tables(stock):
    """Mnemonic -> opcode, by decoding every 16-bit value; encodings the stock image uses win."""
    one, two, used = {}, {}, set(stock)
    for w in sorted(range(65536), key=lambda w: (w not in used, w)):
        r = dis.decode([w, 0x1234, 0, 0], 0, 0, PATS); t = re.sub(r"\s+", " ", r[0].strip())
        if t.startswith("DW"): continue
        if r[1] == 1 and not (r[2] and r[2][1] is not None): one.setdefault(t, w)
        if r[1] == 2 and "1234h" in t: two.setdefault(t.replace("1234h", "#"), w)
    return one, two
REL = {"SJMP": 0x78, "SCALL": 0xE6, "JZ": 0xE2, "JNZ": 0xE3, "JC": 0xE0, "JNC": 0xE1}
BREG = ["R4L", "R4H", "R5L", "R5H", "R6L", "R6H", "R7L", "R7H"]
_own = []
def same(place, count, mark):
    """`.same PLACEh COUNT MARK`: COUNT words as the user's own copy of the original chip program has them at PLACE (they must work at
    any place: no short jumps). These scripts know them by the fingerprint MARK only."""
    if not _own: d = open(STOCK, "rb").read(); _own.append(struct.unpack("<%dH" % (len(d) // 2), d))
    o = int(place.rstrip("h"), 16) + 0x80; w = list(_own[0][o:o + int(count)])
    if hashlib.sha256(struct.pack("<%dH" % len(w), *w)).hexdigest()[:16] != mark: raise ValueError("the original is not as read at %s" % place)
    return w
def assemble(stock):
    one, two = tables(stock); sym = {k: "%04Xh" % v for k, v in dict(PTR=PTR, ARMED=ARMED, FULL=FULL, BUF=BUF, BUFEND=BUF + 63, DUMMY=DUMMY, LOPAGE=LOPAGE, HIPAGE=HIPAGE, EXIT=EXIT, INBULK=INBULK, RAWLEN=RAWLEN, BUFBYTE=2 * BUF - 3).items()}
    items, lab, a = [], {}, NEW
    for l in SRC.format(**sym).splitlines():
        l = l.split(";")[0].strip()
        if not l: continue
        if l.endswith(":"): lab[l[:-1]] = a; continue
        l = re.sub(r"\s+", " ", l); n = 1
        if l.startswith(".same "): n = int(l.split()[2])
        elif l.startswith(("LJMP @", "LCALL @")): n = 2
        elif "@" not in l and l not in one:
            m = re.search(r"\b([0-9A-F]{4})h", l); assert m and l.replace(m[0], "#") in two, "no encoding for " + l; n = 2
        items.append((a, l, n)); a += n
    w = []
    for a, l, n in items:
        if l.startswith(".same "): w += same(*l.split()[1:]); continue
        if "@" in l:
            head, t = l.split("@"); d = lab[t] - (a + 1); op, _, arg = head.strip().partition(" "); arg = arg.rstrip(",")
            if op in ("LJMP", "LCALL"): w += [0xD0CE if op == "LJMP" else 0xD0CF, lab[t]]; continue
            if op in REL: hi = REL[op]
            elif op in ("JRZ", "JRNZ"): hi = (0xB0 if op == "JRZ" else 0xB8) | int(arg[1])
            elif op == "DJNZ": hi = 0x68 | int(arg[1])
            elif op in ("JBZ", "JBNZ"): r, bit = arg.split(","); assert r in BREG and 0 <= int(bit) < 8 and 1 <= d <= 16; w.append((0xE880 if op == "JBNZ" else 0xE800) | BREG.index(r) << 8 | int(bit) << 4 | d - 1); continue      # bit test and a jump of 1 to 16 words ahead
            assert -128 <= d < 128, (l, d); w.append(hi << 8 | d & 0xFF)
        elif n == 1: w.append(one[l])
        else: m = re.search(r"\b([0-9A-F]{4})h", l); w += [two[l.replace(m[0], "#")], int(m[1], 16)]
    i = 0                                                    # decode it all back and compare
    for a, l, n in items:
        if l.startswith(".same "): i += n; continue
        t, size, fl = dis.decode(w + [0, 0], i, NEW, PATS); t = re.sub(r"\s+", " ", t.strip())
        exp = re.sub(r"@(\w+)", lambda m: "%04Xh" % lab[m[1]], l); assert (t, size) == (exp, n), (hex(a), t, exp); i += n
    return w, lab, items
def build():
    d = open(STOCK, "rb").read(); img = list(struct.unpack("<%dH" % (len(d) // 2), d)); code, lab, items = assemble(img); o = lambda a: a + 0x80
    assert img[o(HOOK):o(HOOK) + 3] == [0x7A04, 0xCC90, 0x7857], "unexpected stock code at hook"
    assert NEW + len(code) <= LIMIT and not any(img[o(NEW):o(NEW) + len(code)]), "target area not empty"
    assert img[o(CFG):o(CFG) + 4] == [1, 0, 0xFFFF, 0xFFFF], "unexpected config table"
    assert img[o(LOOK):o(LOOK) + 5] == [0xD749, 0xFFFF, 0xE207, 0xD0A3, 0xE607], "unexpected lookup code"
    img[o(LOOK):o(LOOK) + 3] = [0xD0CF, lab["guard"], 0xB107]     # LCALL guard; JRZ R1,07F3h (was CPI R7,FFFFh; JZ 07F3h)
    assert img[o(PAGE):o(PAGE) + 3] == [0x867F, 0xF6D6, 0x1E07], "unexpected note-start code"
    img[o(PAGE):o(PAGE) + 2] = [0xD0CF, lab["page"]]              # LCALL page; ANI R6,07h stays (was LW R6,[7Fh]; SHR R6,6)
    assert img[o(EARLY):o(EARLY) + 5] == [0xD148, 0x0005, 0xC490, 0x8006, 0xB41F], "unexpected message code"
    img[o(EARLY):o(EARLY) + 2] = [0xD0CE, lab["early"]]           # LJMP early (was LI R1,0005h)
    img[o(HOOK):o(HOOK) + 2] = [0xD0CE, NEW]; img[o(NEW):o(NEW) + len(code)] = code; img[o(CFG) + 2:o(CFG) + 4] = [LOPAGE, 0]
    return img, lab, items, code
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out)
    print("%d words at %04Xh; sha256 %s" % (len(code), NEW, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %-10s %s" % (a, " ".join("%04X" % x for x in code[a - NEW:a - NEW + n]), l))

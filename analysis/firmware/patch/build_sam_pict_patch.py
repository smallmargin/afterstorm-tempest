#!/usr/bin/env python3
# The Afterstorm sample-chip program in this file has an additional
# permission under GNU GPLv3 section 7. See ADDITIONAL-PERMISSION.md
# at the repository root.
"""FLASH20 = FLASH19 (build_sam_raw_patch.py) + pictures of sounds, handed out by the name question. Flashes nothing.

Why: the Main OS is to draw a sound's waveform on the Sample page. It cannot read the sample memory itself without moving the
chip's shared read pointer (and so disturbing a transfer that is under way), and the sound may be megabytes long. So a small
picture of each sound is stored in the flash once (tools/tempest_sounds.py, `pictures`), and the chip hands it out on request,
without keeping anything in mind.

  F0 01 28 5A hh ll F7    the name question, index = hh << 7 | ll, as before. New: an index with bit 13 set (2000h + sound,
                          hh = 40h + (sound >> 7)) asks for that sound's picture.
  answer to a picture     A5h, the picture's 128 bytes (64 words, low byte first), low byte of their sum: 130 bytes.
                          No picture for that sound, or no list: A5h and 129 zeros. The length depends on the question alone.
  answer to a name        unchanged: A5h, 30 characters, sum; A5h and 31 zeros without a name.

Where a picture is: the list's name table (word 3 = offset, word 4 = entries; an entry is 16 words and starts with its index)
holds one entry per picture: index 2000h + sound, then the picture's offset and its page. The picture itself is 64 words
anywhere in the flash that do not cross a 64K page. A picture is 256 levels of 4 bits (tempest_sounds.picture); its first byte
is never 0, so an answer of zeros means "none".

Three changes to the name question (build_sam_bulk_patch.py, `name`), all inside it:
  the table may have 1,408 entries (was 640): 640 names, 640 pictures, and some to spare
  the search stops at the first entry above the index asked for. The table is sorted (tempest_sounds.build always wrote it so),
  and names come before pictures, so a name is found, or found missing, as fast as before pictures were there
  at "found" and at "none" a jump to the new code

Room: the new code is 24 words. It lies in the old programming loop at 2CF0h-2D0Bh (28 words), which nothing has reached since
FLASH18 took its place with the write buffer (2CEEh jumps to 3E05h; the only jumps into 2CF0h-2D0Dh go to 2D0Ch, `status`).
The four words below 3F00h stay free.
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import build_sam_raw_patch as R
T, B = R.T, R.B; OUT = R.OUT.replace("FLASH19", "FLASH20")
OLD, OLDEND = 0x2CF0, 0x2D0C                                # the dead programming loop: from behind `word`'s jump to `status`
PICS, MOST = 0x2000, 1408                                  # index of the first picture entry; most entries in a name table
HERE_SRC = """
name:                       ; R6 = hh ll
    LW R4,R6
    SHR R4,8
    SHL R4,7
    LW R0,R6
    ANI R0,7Fh
    ADD R4,R0
    LI R7,{LOPAGE}
    LCALL {GUARD}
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
    CPI R5,{TOOMANY}
    JC @none
find:
    LX R0,DP1+R2
    CMP R0,R4
    JZ @found
    JC @none                ; new: the entry is above the index asked for, and the table is sorted
    ADI R2,0010h
    DJNZ R5,@find
none:
    LJMP {NONE2}            ; new (was LI R3,A5h; SCALL bsend; LI R7,1Fh)
zero:                       ; these four words stay: CLRW R3; SCALL bsend; DJNZ R7,zero; SJMP nend
    CLRW R3
    CLRW R3
    CLRW R3
    CLRW R3
found:
    LJMP {PICT}             ; new (was LI R3,A5h; SCALL bsend); behind it LI R7,0Fh (now passed over); CLRW R6; INCW R2; char: ...
"""
SRC = """
none2:                      ; nothing found. R4 = the index (guard and the search keep it)
    LI R7,1Fh               ; a name: A5h and 31 zeros, as before
    JBZ R4H,5,@nsend
    LI R7,0081h             ; a picture: A5h and 129 zeros
nsend:
    LI R3,A5h
    LCALL {SEND}
    LJMP {ZERO}
pict:                       ; found. DP1+R2 = the entry's index word
    LI R7,0Fh               ; a name: the 15 words behind the index
    JBZ R4H,5,@psend
    INCW R2
    LX R1,DP1+R2            ; a picture: the entry holds its offset and its page
    INCW R2
    LX R7,DP1+R2
    STW R7,DP1H
    LW R2,R1
    DECW R2                 ; the sending loop steps on before the first word
    LI R7,40h               ; 64 words
psend:
    LI R3,A5h
    LCALL {SEND}
    LJMP {SUM}              ; CLRW R6; INCW R2; char: send R7 words from DP1+R2, then the sum; then DP1 back to 0
"""
def build():
    img, lab, items0, code0 = R.build(); img = list(img); o = lambda a: a + 0x80; nm = lab["name"]; old = list(img)
    assert img[o(lab["word"]):o(lab["word"]) + 2] == [0xD0CE, lab["s_store"] if "s_store" in lab else img[o(lab["word"]) + 1]] and lab["word"] + 2 == OLD and lab["status"] == OLDEND, "the old programming loop is not where it was read"
    far = [a for a in range(0x400, R.END) if img[o(a)] in (0xD0CE, 0xD0CF) and OLD <= img[o(a) + 1] < OLDEND and not OLD <= a < OLDEND]; assert not far, "something jumps into the old programming loop: %s" % far
    assert lab["none"] == nm + 0x1F and lab["zero"] == nm + 0x22 and lab["found"] == nm + 0x26 and lab["char"] == nm + 0x2B, "the name question is not as read"
    assert img[o(lab["none"]):o(lab["none"]) + 3] == [0x03A5, 0xE600 | (lab["bsend"] - lab["none"] - 2) & 0xFF, 0x071F] and img[o(lab["found"]):o(lab["found"]) + 5] == [0x03A5, 0xE600 | (lab["bsend"] - lab["found"] - 2) & 0xFF, 0x070F, 0x7A06, 0x7C02], "the name question's answers are not as read"
    sym = dict(SEND=lab["send"], ZERO=lab["zero"], SUM=lab["found"] + 3)
    code, lab20, items = T.assemble(list(img), OLD, SRC, sym); assert len(code) <= OLDEND - OLD, "%d words for %d" % (len(code), OLDEND - OLD)
    here, labh, itemsh = T.assemble(list(img), nm, HERE_SRC, dict(LOPAGE=B.LOPAGE, GUARD=lab["guard"], TOOMANY=MOST + 1, NONE2=lab20["none2"], PICT=lab20["pict"]))
    assert labh["zero"] == lab["zero"] and labh["found"] == lab["found"] and labh["none"] == lab["none"] + 1 and len(here) == lab["found"] + 2 - nm
    img[o(OLD):o(OLDEND)] = code + [0] * (OLDEND - OLD - len(code))
    img[o(nm):o(lab["zero"])] = here[:lab["zero"] - nm]; img[o(lab["found"]):o(lab["found"]) + 2] = here[-2:]
    return img, dict(lab, **{"p_" + k: v for k, v in lab20.items()}, pictcode=OLD, p_find=labh["find"], p_none=labh["none"], p_limit=labh["find"] - 3), items + itemsh, code
def serves(img):
    """What tools/tempest_sounds.py looks for in the chip's program to know that pictures are handed out."""
    lab = build()[1]; return (lab["p_limit"], [0xD549, MOST + 1], lab["found"], [0xD0CE, lab["p_pict"]])
if __name__ == "__main__":
    img, lab, items, code = build(); out = struct.pack("<%dH" % len(img), *img); open(OUT, "wb").write(out); top = max(a for a in range(R.END) if img[a + 0x80])
    print("%d words at %04Xh, %d of the old loop's words left; %d words of room below 3F00h; sha256 %s" % (len(code), OLD, OLDEND - OLD - len(code), R.END - 1 - top, hashlib.sha256(out).hexdigest()))
    if "-l" in sys.argv:
        for a, l, n in items: print("%04X  %s" % (a, l))

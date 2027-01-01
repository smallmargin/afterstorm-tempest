#!/usr/bin/env python3
"""Main OS 1.5.0.2 "TOUCH", fourth version = LIVE (build_live_patch.py) + modulation that is assigned by turning a knob, and shown on the pages. Flashes nothing.

Assign: hold Mod Paths and turn a knob. The knob's setting becomes the target of a modulation path; the setting itself stays as it is.
  - The target has a path already: its amount changes (the path shown on the Mod Paths page is preferred, then the lowest number).
  - Otherwise the path shown there is used if its destination is Off, else the first path that is Off. Source: see below. All eight in use: nothing happens, the page says "8 used".
  - Endless knobs change the amount step by step. The five pots (Lowpass, Resonance, Audio Mod, Highpass, Feedback) set it: position of the pot
    minus the set value; up to 2 steps away counts as 0.
  - Amount 0: the path is Off again. It keeps its source and stays the shown path, so turning on through 0 goes on with the same one.
  - All oscillators, or osc 1 and 2 for Shape: one path to "Osc All Freq" or "Osc 1/2 Pulsewidth", not one for each. Only with the
    knobs of the panel; a soft knob stands for one oscillator, also on the page with the pitch of all four.
  - Settings that are no modulation target, the soft knobs on the Mod Paths page, and everything that comes over MIDI: as before.
Source: while the key is held, the third field at the bottom of the screen names the source that a new assignment gets: the one of the shown
  path, or LFO 1. The BPM knob scrolls through them. Right after an assignment it changes the source of that path; before one it chooses the
  source for the next, which is kept in a path that is Off. All eight in use and nothing assigned yet: the knob does nothing.
  Since version 4 the same source also stands under every knob of the page that could take it, "LFO1 +0", until the key is let go.
The page stays while the key is held (since version 2; before, the Mod Paths page opened at once and took the soft knobs away):
  - On the pages of a sound (oscillators to LFO) a press of Mod Paths only marks the key: bit 31 of its key word. A knob that is assigned, or
    any other key or the BPM knob, takes the mark away. Bit 30: something was assigned since the key was pressed. Let go with the mark still there: the press is delivered now, and the page opens as usual.
  - With a Shift key held, on the Mod Paths and Misc pages and on all other screens the key acts at once, as before.
Show: the name of a setting is on its page twice, in the top line and under the knob. If a path leads to it, the lower one becomes source and
  amount, for example "LFO1 +23"; "&" = more than one path. A path to "all" of a kind counts for each of them.
How: 0x9D047E04 (beat, sound, setting, steps) is where every knob ends; the key word of Mod Paths is at 0x4930(gp), bit 0 = held. A knob
  of a sound is drawn from 0x9D00C958, a framed value from 0x9D005B44. Changes go through the stock routine, so voices, limits and Tempester's reports work as with a turn on the page.
No RAM, no change of the saved format, same SAM firmware as LIVE (FLASH10).
"""
if not __debug__: raise SystemExit("Run this without -O and without PYTHONOPTIMIZE: these scripts check the original by assertions, which that mode skips.")
import hashlib, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_live_patch as LV
from build_live_patch import *                             # the constants, for the tests
OUT = D.IMG_IN.replace("1.5.0.2.bin", "1.5.0.2.TOUCH.bin"); CODE3, END3, CODE4, END4 = put((0x9D07E868, 0x9D07ED00, 0x9D07ED00, 0x9D07F000), (0x9D07B340, 0x9D07B800, 0x9D07E490, 0x9D07E7A0))
CODE5, END5, CODE6, END6 = put((0x9D07CC30, 0x9D07CE00, 0x9D07CE00, 0x9D07CF00), (0x9D07CD70, 0x9D07CF00, 0x9D07A300, 0x9D07A400)); CODE7, END7 = put((0x9D07BB00, 0x9D07C000), (0x9D043890, 0x9D043EC0)); AREAS = ((CODE3, END3), (CODE4, END4), (CODE5, END5), (CODE6, END6), (CODE7, END7)); PRESS, RELEASE, EVENT, MODKEY, PAGES0, PAGES1 = 0x9D051778, 0x9D0517B0, 0x9D05FCD8, 6, 0x9D017F34, 0x9D018BD4; SOFT0, SOFT1 = 0x9D018BD0, 0x9D019400; TURN, KNOBEVENT, BPM, STATUS, TEMPO, CLEARFIELD, FIELDTEXT, OPENED = 0x9D031A98, 0x9D05FCFC, 8, 0x9D00BE10, 0x9D00BC58, 0x9D0625E8, 0x9D0626FC, 0x9D0770E4; LINE, COLOUR, COLOUR2 = 0x9D063930, -0x7D30, -0x7D2C
TRACK, REACH, VALUE = 3, 8, 15; KNOB, DRAWKNOB, DRAWN1, FRAME, SMALL = 0x9D047E04, 0x9D062340, 0x9D00C958, 0x9D005B44, 0x9D005A28      # small text at (x, y)
POTS = (0x9D0238B8, 0x9D023918, 0x9D023970, 0x9D0239C4, 0x9D023A14); KEY, STATE = 0x4930, -0x7B68          # where the pots call KNOB; from gp
SOURCES = ("Off", "PEnv", "FEnv", "AEnv", "Aux1", "Aux2", "LFO1", "LFO2", "Vel", "Note", "Nois", "Rand", "Pres", "Sld1", "Sld2", "SlP1", "SlP2", "Ped1", "Ped2", "Bend", "Whl", "Brth", "Expr")
LONG = ("Off", "Pitch Env", "Filter Env", "Amp Env", "Aux 1 Env", "Aux 2 Env", "LFO 1", "LFO 2", "Velocity", "Note", "Noise", "Random", "Pad Press", "Slider 1", "Slider 2", "Slid Prs 1", "Slid Prs 2", "Pedal 1", "Pedal 2", "Pitch Bend",
        "Mod Wheel", "Breath", "Expression")                                                                                 # for the field at the bottom, 10 letters at most
TARGET = {0x00: 1, 0x06: 2, 0x0C: 3, 0x12: 4, 0x1C: 6, 0x1E: 7, 0x1F: 8, 0x02: 9, 0x08: 10, 0x1D: 12, 0x21: 13, 0x22: 14, 0x23: 15, 0x27: 16, 0x29: 17, 0x2B: 18, 0x2E: 18, 0x2F: 20, 0x34: 21, 0x31: 23, 0x36: 24,
          0x3B: 26, 0x25: 27, 0x2C: 28, 0x4D: 29, 0x55: 30, 0x3E: 32, 0x43: 33, 0x48: 34, 0x50: 35, 0x58: 36, 0x3F: 38, 0x44: 39, 0x49: 40, 0x51: 41, 0x59: 42, 0x41: 44, 0x46: 45, 0x4B: 46, 0x53: 47, 0x5B: 48,
          0x94: 58, 0x96: 59, 0x95: 61, 0x97: 62, 0x98: 64, 0x99: 65, 0x9B: 67, 0x93: 68, 0x9F: 70, 0xA0: 71}                 # setting -> destination
ALL = {**{k: 5 for k in range(1, 5)}, 9: 11, 10: 11, 20: 22, 21: 22, 23: 25, 24: 25, **{k: 31 for k in range(26, 31)}, **{k: 37 for k in range(32, 37)}, **{k: 43 for k in range(38, 43)}, **{k: 49 for k in range(44, 49)},
       58: 60, 59: 60, 61: 63, 62: 63, 64: 66, 65: 66, 67: 69, 68: 69}                                                       # destination -> the one that means all of them
SRC3 = """
assign:                            # a0 beat, a1 sound, a2 setting, a3 steps; t0 = key word
    andi  $t0, $t0, 1
    beqz  $t0, orig
    lui   $t1, 0x9d03
    sltu  $t1, $ra, $t1            # a knob, not MIDI
    beqz  $t1, orig
    sltiu $t1, $a2, COUNT
    beqz  $t1, orig
    lui   $t2, MAPHI
    addiu $t2, $t2, MAPLO
    addu  $t2, $t2, $a2
    lbu   $t0, 0($t2)
    beqz  $t0, orig
    lui   $t4, SOFTHI
    addiu $t4, $t4, SOFTLO
    subu  $t4, $ra, $t4
    sltiu $t4, $t4, SOFTLEN        # a soft knob: always one oscillator
    bnez  $t4, ago
    lw    $t3, STOSC($gp)          # the chosen oscillators
    sltiu $t1, $t0, 5
    beqz  $t1, apair
    andi  $t4, $t3, 15
    ori   $t5, $zero, 15
    bne   $t4, $t5, ago
    ori   $t5, $zero, 1
    beq   $t0, $t5, ago
    ori   $t0, $zero, 5
    jr    $ra                      # the other three of "all oscillators"
    nop
apair:
    addiu $t1, $t0, -9
    sltiu $t1, $t1, 2
    beqz  $t1, ago
    andi  $t4, $t3, 3
    ori   $t5, $zero, 3
    bne   $t4, $t5, ago
    ori   $t5, $zero, 9
    beq   $t0, $t5, ago
    ori   $t0, $zero, 11
    jr    $ra
    nop
orig:
    addiu $sp, $sp, -0x20
    j     KNOB3
    sw    $s1, 0x14($sp)
ago:
    lw    $t1, KEY($gp)            # used: letting go of the key opens nothing
    sll   $t1, $t1, 1
    srl   $t1, $t1, 1
    sw    $t1, KEY($gp)
    addiu $sp, $sp, -0x38
    sw    $ra, 0x34($sp)
    sw    $s0, 0x30($sp)
    sw    $s1, 0x2c($sp)
    sw    $s2, 0x28($sp)
    sw    $s3, 0x24($sp)
    sw    $s4, 0x20($sp)
    sw    $s5, 0x1c($sp)
    sw    $s6, 0x18($sp)
    sw    $s7, 0x14($sp)
    move  $s0, $a0
    move  $s1, $a1
    move  $s2, $t0                 # destination
    move  $s3, $a3                 # steps
    ori   $s4, $zero, 0            # s4 = 1: a pot, s3 is the amount itself
    lui   $t2, POTHI
    addiu $t2, $t2, POTLO
    ori   $t3, $zero, 5
apot:
    lw    $t4, 0($t2)
    beq   $t4, $ra, aispot
    addiu $t3, $t3, -1
    bnez  $t3, apot
    addiu $t2, $t2, 4
    b     afind
    nop
aispot:
    ori   $s4, $zero, 1
    addiu $t4, $s3, 2
    sltiu $t4, $t4, 5              # -2..2
    beqz  $t4, afind
    nop
    move  $s3, $zero
afind:
    lbu   $s6, STPATH($gp)         # the shown path
    andi  $s6, $s6, 7
    jal   dest
    move  $s5, $s6
    beq   $v0, $s2, afound
    move  $s7, $v0                 # what the shown path does
    move  $s5, $zero
aloop:
    jal   dest
    nop
    beq   $v0, $s2, afound
    nop
    addiu $s5, $s5, 1
    sltiu $t0, $s5, 8
    bnez  $t0, aloop
    nop
    beqz  $s3, aout                # nothing to set
    nop
    beqz  $s7, anew
    move  $s5, $s6
    move  $s5, $zero
aloop2:
    jal   dest
    nop
    beqz  $v0, anew
    nop
    addiu $s5, $s5, 1
    sltiu $t0, $s5, 8
    bnez  $t0, aloop2
    nop
    b     aout                     # all eight in use
    nop
anew:
    jal   first
    ori   $a3, $zero, 127
    jal   set
    addiu $a2, $s7, 1
    jal   source                   # the shown path's, else LFO 1
    move  $t0, $s6
    b     asource
    nop
afound:
    jal   first
    nop
    jal   get
    move  $a2, $s7
    bnez  $v0, asource
    nop
    ori   $v0, $zero, 6
asource:
    move  $a2, $s7
    jal   set
    move  $a3, $v0
    addiu $a2, $s7, 2
    jal   set
    move  $a3, $s2
    addiu $s7, $s7, 1              # its amount
    ori   $v0, $zero, 127
    bnez  $s4, aset
    nop
    jal   get
    move  $a2, $s7
aset:
    addu  $s3, $s3, $v0            # new amount, 0-254
    bgez  $s3, alow
    slti  $t0, $s3, 255
    move  $s3, $zero
    ori   $t0, $zero, 1
alow:
    bnez  $t0, ahigh
    nop
    ori   $s3, $zero, 254
ahigh:
    move  $a2, $s7
    jal   set
    move  $a3, $s3
    ori   $t0, $zero, 127
    bne   $s3, $t0, ashow
    addiu $a2, $s7, 1
    jal   set                      # amount 0: destination Off
    move  $a3, $zero
ashow:
    jal   shown
    lui   $t3, 0x4000              # bit 30: assigned
aout:
    lw    $ra, 0x34($sp)
    lw    $s0, 0x30($sp)
    lw    $s1, 0x2c($sp)
    lw    $s2, 0x28($sp)
    lw    $s3, 0x24($sp)
    lw    $s4, 0x20($sp)
    lw    $s5, 0x1c($sp)
    lw    $s6, 0x18($sp)
    lw    $s7, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x38
# s7 = first setting of path s5, the source
first:
    sll   $s7, $s5, 1
    addu  $s7, $s7, $s5
    jr    $ra
    addiu $s7, $s7, 0x5c
# v0 = destination of path s5; v0 = setting a2. Sound: s0, s1
dest:
    sll   $a2, $s5, 1
    addu  $a2, $a2, $s5
    addiu $a2, $a2, 0x5e
get:
    move  $a0, $s0
    j     GET
    move  $a1, $s1
# setting a2 becomes a3, as if turned there
set:
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $a2, 0x18($sp)
    jal   get
    sw    $a3, 0x14($sp)
    lw    $a3, 0x14($sp)
    lw    $a2, 0x18($sp)
    subu  $a3, $a3, $v0
    beqz  $a3, sout
    move  $a0, $s0
    jal   orig
    move  $a1, $s1
sout:
    lw    $ra, 0x1c($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
"""
DRAW = """
# draw a knob of a sound: a0 x, a1 y, a2 name, a3 value as text, two more on the stack; s1 setting, s2 beat, s3 sound
knob:
    addiu $sp, $sp, -0x40
    sw    $ra, 0x3c($sp)
    sw    $a0, 0x38($sp)
    sw    $a1, 0x34($sp)
    sw    $a2, 0x30($sp)
    sw    $a3, 0x2c($sp)
    move  $a0, $s2
    move  $a1, $s3
    move  $a2, $s1
    jal   label
    addiu $a3, $sp, 0x18
    bnez  $v0, kown
    move  $a2, $v0
    lw    $a2, 0x30($sp)
kown:
    sw    $v0, 0x30($sp)
    lw    $t0, 0x50($sp)
    lw    $t1, 0x54($sp)
    sw    $t0, 0x10($sp)
    sw    $t1, 0x14($sp)
    lw    $a0, 0x38($sp)
    lw    $a1, 0x34($sp)
    jal   DRAWKNOB
    lw    $a3, 0x2c($sp)
    lw    $t0, 0x30($sp)
    beqz  $t0, kout                # not modulated
    lw    $a2, 0x24($sp)
    lw    $a3, 0x28($sp)
    or    $t0, $a2, $a3
    beqz  $t0, kout                # "8 used", or amounts of 0
    lw    $t0, 0x50($sp)
    lw    $t1, 0x54($sp)
    sw    $t0, 0x10($sp)
    sw    $t1, 0x14($sp)
    lw    $a0, 0x38($sp)
    jal   BAR
    lw    $a1, 0x34($sp)
kout:
    lw    $ra, 0x3c($sp)
    jr    $ra
    addiu $sp, $sp, 0x40
# the name under a framed value (oscillator shape): a0 row of the setting; s2 x, s1 y, s4 beat, s3 sound, s0 setting -> a1 y, a2 name
frame:
    addiu $sp, $sp, -0x38
    sw    $ra, 0x34($sp)
    lw    $t0, 0xc($a0)
    sw    $t0, 0x30($sp)
    move  $a0, $s4
    move  $a1, $s3
    move  $a2, $s0
    jal   label
    addiu $a3, $sp, 0x18
    beqz  $v0, fown
    lw    $a2, 0x30($sp)
    move  $a0, $s2
    addiu $a1, $s1, 14
    jal   SMALL                    # drawn here, because the text lives in this frame
    move  $a2, $v0
    lui   $a2, NONEHI
    addiu $a2, $a2, NONELO         # nothing more to draw
fown:
    lw    $ra, 0x34($sp)
    addiu $a1, $s1, 14
    jr    $ra
    addiu $sp, $sp, 0x38
"""
SHOW = """
# a0 beat, a1 sound, a2 setting, a3 room for 12 characters and two words -> v0: what modulates it, as text, or 0; the words: how far down and up
label:
    sltiu $t1, $a2, COUNT
    beqz  $t1, wnone
    lui   $t2, MAPHI
    addiu $t2, $t2, MAPLO
    addu  $t2, $t2, $a2
    lbu   $t3, 0($t2)
    bnez  $t3, wsome
    nop
wnone:
    jr    $ra
    move  $v0, $zero
wsome:
    addiu $sp, $sp, -0x38
    sw    $ra, 0x34($sp)
    sw    $s0, 0x30($sp)
    sw    $s1, 0x2c($sp)
    sw    $s2, 0x28($sp)
    sw    $s3, 0x24($sp)
    sw    $s4, 0x20($sp)
    sw    $s5, 0x1c($sp)
    sw    $s6, 0x18($sp)
    move  $s0, $a0
    move  $s1, $a1
    move  $s2, $t3                 # destination
    move  $s3, $a3
    lui   $t2, ALLHI
    addiu $t2, $t2, ALLLO
    addu  $t2, $t2, $s2
    lbu   $s6, 0($t2)              # its "all"
    move  $s5, $zero
    move  $s4, $zero               # paths found: number << 8 | first
    sw    $zero, 0x14($sp)         # is there a path that is Off?
    sw    $zero, 12($s3)
    sw    $zero, 16($s3)
wpath:
    jal   dest
    nop
    bnez  $v0, wused
    nop
    ori   $t0, $zero, 1
    b     wmore
    sw    $t0, 0x14($sp)
wused:
    beq   $v0, $s2, whit
    nop
    bne   $v0, $s6, wmore
    nop
whit:
    bnez  $s4, wagain
    addiu $s4, $s4, 0x100
    or    $s4, $s4, $s5
wagain:
    sll   $a2, $s5, 1
    addu  $a2, $a2, $s5
    jal   get
    addiu $a2, $a2, 0x5c
    beqz  $v0, wmore               # source Off
    sw    $v0, 0x10($sp)
    sll   $a2, $s5, 1
    addu  $a2, $a2, $s5
    jal   get
    addiu $a2, $a2, 0x5d
    addiu $v0, $v0, -127
    lw    $t0, 0x10($sp)
    lw    $t1, 12($s3)
    lw    $t2, 16($s3)
    lui   $t4, 8                   # sources that go both ways, one bit each: LFO 1 and 2, bend
    sltiu $t3, $s2, 58
    beqz  $t3, wours
    ori   $t5, $t4, 0x2c0          # and Note for our targets (worked out in the main system)
    ori   $t5, $t4, 0xcc0          # and Noise, Random for stock targets (in the voice processor)
wours:
    srlv  $t5, $t5, $t0
    andi  $t5, $t5, 1
    bnez  $t5, wboth
    nop
    bltz  $v0, wdown
    nop
    b     wkeep
    addu  $t2, $t2, $v0
wdown:
    b     wkeep
    addu  $t1, $t1, $v0
wboth:
    bgez  $v0, wpos
    nop
    subu  $v0, $zero, $v0
wpos:
    addu  $t2, $t2, $v0
    subu  $t1, $t1, $v0
wkeep:
    sw    $t1, 12($s3)
    sw    $t2, 16($s3)
wmore:
    addiu $s5, $s5, 1
    sltiu $t0, $s5, 8
    bnez  $t0, wpath
    nop
    bnez  $s4, wtext
    lw    $t0, KEY($gp)
    andi  $t0, $t0, 1
    beqz  $t0, wout                # nothing here, and Mod Paths is not held
    move  $v0, $zero
    lw    $t0, 0x14($sp)
    bnez  $t0, wnext
    lui   $t1, FULLHI
    b     wout
    addiu $v0, $t1, FULLLO
wnext:                             # what an assignment would give it: the source at the bottom, +0
    lbu   $t0, STPATH($gp)
    jal   source
    andi  $t0, $t0, 7
    b     wsource
    addiu $s5, $zero, -1
wtext:
    andi  $s5, $s4, 0xff
    sll   $t0, $s5, 1
    addu  $s5, $s5, $t0
    jal   get
    addiu $a2, $s5, 0x5c
wsource:
    sll   $t0, $v0, 2
    addu  $t0, $t0, $v0
    lui   $t1, NAMEHI
    addiu $t1, $t1, NAMELO
    addu  $t1, $t1, $t0            # name of the source, 5 bytes
    move  $s6, $s3
wname:
    lbu   $t0, 0($t1)
    beqz  $t0, wnumber
    addiu $t1, $t1, 1
    sb    $t0, 0($s6)
    b     wname
    addiu $s6, $s6, 1
wnumber:
    bltz  $s5, wzero
    ori   $v0, $zero, 127
    jal   get
    addiu $a2, $s5, 0x5d
wzero:
    ori   $t0, $zero, 32
    sb    $t0, 0($s6)
    addiu $v0, $v0, -127
    bgez  $v0, wplus
    ori   $t0, $zero, 43
    subu  $v0, $zero, $v0
    ori   $t0, $zero, 45
wplus:
    sb    $t0, 1($s6)
    addiu $s6, $s6, 2
    ori   $t2, $zero, 100
    move  $t3, $zero               # a digit has been written
wdigit:
    ori   $t0, $zero, 48
wsub:
    sltu  $t1, $v0, $t2
    bnez  $t1, wput
    nop
    subu  $v0, $v0, $t2
    ori   $t3, $zero, 1
    b     wsub
    addiu $t0, $t0, 1
wput:
    addiu $t1, $t2, -1             # the last digit is always written
    beqz  $t1, wone
    nop
    beqz  $t3, wskip
    nop
wone:
    sb    $t0, 0($s6)
    addiu $s6, $s6, 1
wskip:
    addiu $t0, $t2, -100
    beqz  $t0, wdigit
    ori   $t2, $zero, 10
    addiu $t0, $t0, 90
    beqz  $t0, wdigit
    ori   $t2, $zero, 1
    srl   $t0, $s4, 9              # two or more
    beqz  $t0, wend
    ori   $t0, $zero, 38
    sb    $t0, 0($s6)
    addiu $s6, $s6, 1
wend:
    sb    $zero, 0($s6)
    move  $v0, $s3
wout:
    lw    $ra, 0x34($sp)
    lw    $s0, 0x30($sp)
    lw    $s1, 0x2c($sp)
    lw    $s2, 0x28($sp)
    lw    $s3, 0x24($sp)
    lw    $s4, 0x20($sp)
    lw    $s5, 0x1c($sp)
    lw    $s6, 0x18($sp)
    jr    $ra
    addiu $sp, $sp, 0x38
"""
BARS = """
# under the name of a knob at (a0, a1): 33 dots for its range, the part modulation can reach, the set value. a2 down, a3 up (127 = all); value, limit on the stack
bar:
    addiu $sp, $sp, -0x38
    sw    $ra, 0x34($sp)
    sw    $s0, 0x30($sp)
    sw    $s1, 0x2c($sp)
    sw    $s2, 0x28($sp)
    sw    $s3, 0x24($sp)
    sw    $s4, 0x20($sp)
    lw    $t0, COLOUR($gp)
    lhu   $t1, COLOUR2($gp)
    sw    $t0, 0x1c($sp)
    sw    $t1, 0x18($sp)
    addiu $s0, $a0, -4             # left end
    addiu $s1, $a1, 22
    lw    $t0, 0x48($sp)
    lw    $t1, 0x4c($sp)
    sll   $t0, $t0, 5              # value * 32 / limit
    move  $s2, $zero
bdiv:
    sltu  $t2, $t0, $t1
    bnez  $t2, bdone
    sltiu $t2, $s2, 32
    beqz  $t2, bdone
    nop
    subu  $t0, $t0, $t1
    b     bdiv
    addiu $s2, $s2, 1
bdone:
    subu  $a2, $zero, $a2
    addiu $a2, $a2, 2
    srl   $a2, $a2, 2              # 127 -> 32
    subu  $s3, $s2, $a2
    bgez  $s3, blow
    nop
    move  $s3, $zero
blow:
    addiu $a3, $a3, 2
    srl   $a3, $a3, 2
    addu  $s4, $s2, $a3
    slti  $t0, $s4, 33
    bnez  $t0, bhigh
    nop
    ori   $s4, $zero, 32
bhigh:
    ori   $t0, $zero, TRACK
    move  $a0, $s0
    jal   level
    addiu $a2, $s0, 32
    ori   $t0, $zero, REACH
    addu  $a0, $s0, $s3
    jal   level
    addu  $a2, $s0, $s4
    ori   $t0, $zero, VALUE
    jal   shade
    addu  $a0, $s0, $s2
    move  $a2, $a0
    addiu $a1, $s1, -1
    jal   LINE
    addiu $a3, $s1, 1
    lw    $t0, 0x1c($sp)
    lw    $t1, 0x18($sp)
    sw    $t0, COLOUR($gp)
    sh    $t1, COLOUR2($gp)
    lw    $ra, 0x34($sp)
    lw    $s0, 0x30($sp)
    lw    $s1, 0x2c($sp)
    lw    $s2, 0x28($sp)
    lw    $s3, 0x24($sp)
    lw    $s4, 0x20($sp)
    jr    $ra
    addiu $sp, $sp, 0x38
# line from a0 to a2 in the row of the bar, brightness t0
level:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   shade
    move  $a1, $s1
    jal   LINE
    move  $a3, $s1
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
shade:
    sll   $t1, $t0, 8
    or    $t0, $t0, $t1
    sll   $t1, $t0, 16
    or    $t1, $t1, $t0
    sw    $t1, COLOUR($gp)
    jr    $ra
    sh    $t0, COLOUR2($gp)
"""
HOLD = """
press:                             # a0 = key; the jump's delay slot has made t1 = 4 * key
    lw    $t0, KEY($gp)
    ori   $t2, $zero, MODKEY
    bne   $a0, $t2, pother
    lui   $t3, 0xa001
    sll   $t0, $t0, 2              # nothing turned, nothing assigned yet
    srl   $t0, $t0, 2
    sw    $t0, KEY($gp)
    lw    $t2, SHIFT1($gp)
    lw    $t4, SHIFT2($gp)
    or    $t2, $t2, $t4
    andi  $t2, $t2, 1
    bnez  $t2, pstock              # Shift + Mod Paths: the Misc page
    lw    $t2, STFN($gp)
    lui   $t4, PAGEHI
    addiu $t4, $t4, PAGELO
    subu  $t2, $t2, $t4
    sltiu $t2, $t2, PAGELEN
    beqz  $t2, pstock              # not on a page of a sound
    lui   $t4, 0x8000
    ori   $t0, $t0, 0x7fc
    addiu $t0, $t0, -0x7fc         # bits 2-10 off
    ori   $t0, $t0, 0xf1           # as stock: held, the counter for a long press at 1Eh
    or    $t0, $t0, $t4            # and the mark
    j     redraw                   # with the source at the bottom and under the knobs
    sw    $t0, KEY($gp)
pother:
    sll   $t0, $t0, 1
    srl   $t0, $t0, 1
    sw    $t0, KEY($gp)
pstock:
    j     PRESS8
    nop
release:                           # a0 = key; the delay slot has made a2 = 4 * key
    ori   $t2, $zero, MODKEY
    bne   $a0, $t2, rstock
    lui   $t1, 0xa001
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    lw    $t0, KEY($gp)
    sll   $t2, $t0, 2
    srl   $t2, $t2, 2
    bgez  $t0, rnot
    sw    $t2, KEY($gp)
    jal   EVENT
    ori   $a1, $zero, 1            # the press, now
rnot:
    ori   $a0, $zero, MODKEY
    sll   $a2, $a0, 2
    jal   RELEASE8
    lui   $t1, 0xa001
    lw    $ra, 0x14($sp)
    b     redraw                   # without the name of the source
    addiu $sp, $sp, 0x18
rstock:
    j     RELEASE8
    nop
# the page draws itself again, if it is one of a sound
redraw:
    lw    $t0, STFN($gp)
    lui   $t4, PAGEHI
    addiu $t4, $t4, PAGELO
    subu  $t2, $t0, $t4
    sltiu $t2, $t2, PAGELEN
    beqz  $t2, rout
    lui   $a1, OPENEDHI
    addiu $a1, $a1, OPENEDLO
    jr    $t0
    addiu $a0, $gp, STFN
rout:
    jr    $ra
    nop
# the line at the bottom: the tempo as stock, then the source
status:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    jal   TEMPO
    nop
    lw    $ra, 0x14($sp)
    addiu $sp, $sp, 0x18
field:
    lw    $t1, KEY($gp)
    andi  $t1, $t1, 1
    beqz  $t1, rout
    lw    $t0, STFN($gp)
    lui   $t4, PAGEHI
    addiu $t4, $t4, PAGELO
    subu  $t2, $t0, $t4
    sltiu $t2, $t2, PAGELEN
    beqz  $t2, rout
    nop
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $s0, 0x18($sp)
    sw    $s1, 0x14($sp)
    jal   CLEARFIELD
    ori   $a0, $zero, 6
    lw    $s0, STBEAT($gp)
    lbu   $s1, STSOUND($gp)
    lbu   $t0, STPATH($gp)
    jal   source
    andi  $t0, $t0, 7
    sll   $t1, $v0, 3              # 11 letters each
    sll   $t2, $v0, 1
    addu  $t1, $t1, $t2
    addu  $t1, $t1, $v0
    lui   $a2, LONGHI
    addiu $a2, $a2, LONGLO
    addu  $a2, $a2, $t1
    sw    $zero, COLOUR($gp)
    sh    $zero, COLOUR2($gp)
    ori   $a0, $zero, 6
    jal   FIELDTEXT
    ori   $a1, $zero, 1
    lw    $ra, 0x1c($sp)
    lw    $s0, 0x18($sp)
    lw    $s1, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
# v0 = source of path t0 of sound s0, s1, or LFO 1
source:
    addiu $sp, $sp, -0x18
    sw    $ra, 0x14($sp)
    sll   $a2, $t0, 1
    addu  $a2, $a2, $t0
    jal   get
    addiu $a2, $a2, 0x5c
    bnez  $v0, sfound
    nop
    ori   $v0, $zero, 6
sfound:
    lw    $ra, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x18
# path s5 is the shown one from now on; t3 = what comes into the key word, whose mark goes
shown:
    lw    $t1, KEY($gp)
    sll   $t1, $t1, 1
    srl   $t1, $t1, 1
    or    $t1, $t1, $t3
    sw    $t1, KEY($gp)
    sb    $s5, STPATH($gp)
    lbu   $t1, STTOP($gp)          # and the list of the page moves with it: three rows from here. Without this, Page Down to that page
    sltu  $t0, $s5, $t1            # drew the frame of a path above or below the list outside the memory of the screen
    bnez  $t0, atop
    move  $t2, $s5
    addiu $t2, $s5, -2
    slt   $t0, $t1, $t2
    beqz  $t0, akeep
    nop
atop:
    sb    $t2, STTOP($gp)
akeep:
    ori   $t0, $zero, 1
    sllv  $t0, $t0, $s5
    jr    $ra
    sb    $t0, STBITS($gp)
# a knob: a0 number, a1 steps. BPM while Mod Paths is held, on a page of a sound: the source
turn:
    ori   $t0, $zero, BPM
    bne   $a0, $t0, tstock
    lw    $t1, KEY($gp)
    andi  $t1, $t1, 1
    beqz  $t1, tstock
    lw    $t0, STFN($gp)
    lui   $t4, PAGEHI
    addiu $t4, $t4, PAGELO
    subu  $t2, $t0, $t4
    sltiu $t2, $t2, PAGELEN
    beqz  $t2, tstock
    nop
    addiu $sp, $sp, -0x28
    sw    $ra, 0x24($sp)
    sw    $s0, 0x20($sp)
    sw    $s1, 0x1c($sp)
    sw    $s3, 0x18($sp)
    sw    $s5, 0x14($sp)
    move  $s3, $a1
    lw    $s0, STBEAT($gp)
    lbu   $s1, STSOUND($gp)
    lbu   $s5, STPATH($gp)
    andi  $s5, $s5, 7
    jal   source
    move  $t0, $s5
    addu  $s3, $s3, $v0            # new source, 1-22
    slti  $t0, $s3, 1
    beqz  $t0, tlow
    slti  $t0, $s3, 23
    ori   $s3, $zero, 1
    ori   $t0, $zero, 1
tlow:
    bnez  $t0, thigh
    nop
    ori   $s3, $zero, 22
thigh:
    jal   dest
    nop
    beqz  $v0, thave               # the shown path is Off: for the next assignment
    lw    $t1, KEY($gp)
    sll   $t1, $t1, 1
    bltz  $t1, thave               # assigned since the key was pressed: this path
    nop
    move  $s5, $zero
tfree:
    jal   dest
    nop
    beqz  $v0, thave
    nop
    addiu $s5, $s5, 1
    sltiu $t0, $s5, 8
    bnez  $t0, tfree
    nop
    b     tout                     # all in use, nothing assigned yet
    nop
thave:
    sll   $a2, $s5, 1
    addu  $a2, $a2, $s5
    addiu $a2, $a2, 0x5c
    jal   set
    move  $a3, $s3
    jal   shown
    move  $t3, $zero
    jal   redraw
    nop
tout:
    lw    $ra, 0x24($sp)
    lw    $s0, 0x20($sp)
    lw    $s1, 0x1c($sp)
    lw    $s3, 0x18($sp)
    lw    $s5, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x28
tstock:
    j     KNOBEVENT
    nop
"""
def build():
    raw, lab, n = LV.build(); img = bytearray(raw); at = lambda a: a - BASE; W = lambda a: struct.unpack_from("<I", img, at(a))[0]; put_ = lambda a, v: struct.pack_into("<I", img, at(a), v); jump = lambda a: 2 << 26 | a >> 2 & 0x3FFFFFF
    count = max(TARGET) + 1; tables = {}; place = CODE3; blob = b""
    for name, b in (("POT", b"".join(struct.pack("<I", a + 8) for a in POTS)), ("MAP", bytes(TARGET.get(k, 0) for k in range(count))), ("ALL", bytes(ALL.get(k, 0) for k in range(LAST + 1))),
                    ("NAME", b"".join(x.encode().ljust(5, b"\0") for x in SOURCES)), ("FULL", b"8 used\0"), ("NONE", b"\0")): tables[name] = place + len(blob); blob += b
    base = place + len(blob) + 3 & ~3; blob = blob.ljust(base - place, b"\xFF"); names = dict(GET=TP.GET, KNOB3=KNOB + 8, DRAWKNOB=DRAWKNOB, SMALL=SMALL)
    def text(t):
        t = t.replace("COUNT", str(count)).replace("STOSC", str(STATE + 8)).replace("STPATH", str(STATE + 0x6D)).replace("STTOP", str(STATE + 0x6C)).replace("STBITS", str(STATE + 0x14)).replace("KEY(", str(KEY) + "(").replace("COLOUR2", str(COLOUR2)).replace("COLOUR", str(COLOUR))
        for name, v in (("TRACK", TRACK), ("REACH", REACH), ("VALUE", VALUE)): t = t.replace("$zero, " + name, "$zero, %d" % v)
        for name, v in (("MODKEY", MODKEY), ("SHIFT1", KEY + 4 * (41 - MODKEY)), ("SHIFT2", KEY + 4 * (47 - MODKEY)), ("STFN", STATE), ("SOFTHI", hex(MP.hi(SOFT0))), ("SOFTLO", MP.lo(SOFT0)), ("SOFTLEN", SOFT1 - SOFT0), ("STBEAT", STATE + 0x13C), ("STSOUND", STATE + 0x52), ("BPM", BPM), ("OPENEDHI", hex(MP.hi(OPENED))), ("OPENEDLO", MP.lo(OPENED)), ("LONGHI", hex(MP.hi(CODE7))), ("LONGLO", MP.lo(CODE7)), ("PAGEHI", hex(MP.hi(PAGES0))), ("PAGELO", MP.lo(PAGES0)), ("PAGELEN", PAGES1 - PAGES0)): t = t.replace(name, str(v))
        for name, a in tables.items(): t = t.replace(name + "HI", hex(MP.hi(a))).replace(name + "LO", str(MP.lo(a)))
        return t.splitlines()
    long = b"".join(x.encode().ljust(11, b"\0") for x in LONG); long = long.ljust(len(long) + 3 & ~3, b"\xFF"); assert len(LONG) == 23 and max(map(len, LONG)) < 11
    stocks = dict(PRESS8=PRESS + 8, RELEASE8=RELEASE + 8, EVENT=EVENT, TEMPO=TEMPO, CLEARFIELD=CLEARFIELD, FIELDTEXT=FIELDTEXT, KNOBEVENT=KNOBEVENT); hold = lambda l: D.assemble(text(HOLD), CODE7 + len(long), dict(stocks, **{k: l[k] for k in ("get", "set", "dest")}))
    lab6 = hold(dict(get=BASE, set=BASE, dest=BASE))[1]                     # the two pieces call each other: first only the places
    code, lab2 = D.assemble(text(SRC3), base, dict(names, source=lab6["source"], shown=lab6["shown"])); code5 = long + hold(lab2)[0]; code3, lab4 = D.assemble(text(BARS), CODE5, dict(LINE=LINE)); code2, lab3 = D.assemble(text(SHOW), CODE4, dict(names, dest=lab2["dest"], get=lab2["get"], source=lab6["source"])); code4, lab5 = D.assemble(text(DRAW), CODE6, dict(names, label=lab3["label"], BAR=lab4["bar"])); lab2 = {**lab6, **lab5, **lab4, **lab3, **lab2}
    for a, b, end in ((place, blob + code, END3), (CODE4, code2, END4), (CODE5, code3, END5), (CODE6, code4, END6), (CODE7, code5, END7)): assert a + len(b) <= end and all(x == 0xFF for x in img[at(a):at(a) + len(b)]), "area %#x not free or too small: %d" % (a, len(b)); img[at(a):at(a) + len(b)] = b
    assert (W(KNOB), W(KNOB + 4)) == (0x27BDFFE0, 0xAFB10014), "knob"; put_(KNOB, jump(lab2["assign"])); put_(KNOB + 4, 0x8F880000 | KEY)          # j assign; lw $t0, KEY($gp)
    assert W(DRAWN1) == P4.jal(DRAWKNOB), "knob drawing"; put_(DRAWN1, P4.jal(lab2["knob"]))
    assert (W(FRAME), W(FRAME + 4)) == (0x8C86000C, 0x2625000E), "frame drawing"; put_(FRAME, P4.jal(lab2["frame"])); put_(FRAME + 4, 0)             # the row stays in a0
    assert (W(PRESS), W(PRESS + 4), W(RELEASE), W(RELEASE + 4)) == (0x3C0BA001, 0x00044880, 0x3C09A001, 0x00043080), "keys"; put_(PRESS, jump(lab2["press"])); put_(RELEASE, jump(lab2["release"]))      # the second word stays, as the delay slot
    assert W(TURN) == jump(KNOBEVENT) and W(STATUS) == P4.jal(TEMPO), "BPM"; put_(TURN, jump(lab2["turn"])); put_(STATUS, P4.jal(lab2["status"]))
    for a in POTS: assert W(a) == P4.jal(KNOB), hex(a)
    return bytes(img), dict(lab, touch=lab2, tables=tables, used=dict(lab["used"], touch=place + len(blob + code), show=CODE4 + len(code2), bar=CODE5 + len(code3), draw=CODE6 + len(code4), hold=CODE7 + len(code5))), n
def changed(): out = LV.changed(); out.update({a: "touch" for a in (KNOB, KNOB + 4, DRAWN1, FRAME, FRAME + 4, PRESS, RELEASE, TURN, STATUS)}); return out
if __name__ == "__main__":
    img, lab, n = build(); open(OUT, "wb").write(img); print("ends: %s; sha256 %s" % (", ".join("%s %#x" % z for z in lab["used"].items()), hashlib.sha256(img).hexdigest()))

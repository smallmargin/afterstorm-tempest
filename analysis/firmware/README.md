# Source of the changed firmware

The patcher holds our changes as finished bytes. This is what they are made from: one script per step, each with the assembly text of what it adds and the places in the original it changes. Every step builds on the one before.

```
python3 tools/build_firmware.py OFFICIAL_UPDATE.zip
```

builds the main system from your copy of the official update and compares it, byte for byte, with what the patcher makes. Needs Python 3.8 or newer, nothing else, and takes about a minute. It never talks to the Tempest.

- **Main system** (MIPS): `build_even_patch.py` is the last step. Its first lines name the step before it, and so on back to `build_dump_patch.py`, which also holds the assembler.
- **Sample chip** (Dream SAM3716): `build_sam_quick_patch.py` is the last step, `build_sam_bulk_patch.py` the first one. Their assembly text is here to read. **It cannot be built from this repository yet:** the assembler for this chip needs a table of how its instructions are written as numbers, and we have no source for that table that we may pass on. The patcher makes the chip's file all the same, from our finished bytes. What that means under the licence: [ADDITIONAL-PERMISSION.md](../../ADDITIONAL-PERMISSION.md).
- `study_room.py` checks that code of the original which we write over is really not used. Where to look we know from [Tempester OS](../../tools/sample_manager/CREDITS.md), whose authors found those places first.

**Run the scripts with plain `python3`.** Their checks of the original are assertions, which Python skips under `-O` or `PYTHONOPTIMIZE`; each script refuses to start then.

**What of the original is in here:** no file and no routine. A script checks the place it changes by one or two instructions of the original (the chip: up to five words), so that it stops if the file is not the one it was written for. Where it needs more, it knows the place by a fingerprint. Our own assembly equals the original only where any code for these processors would, and for four instructions at most: entering and leaving a routine, the arguments of a call, the call, and taking or testing its result. Anything else falls together with the original for three instructions at most. This holds for every piece of assembly in these scripts, also one that a later step of the build writes over. Where our code needs more exactly as the original has it (four stretches of the main system, of five to seven instructions, and one of the chip, of six), the build takes it from your copy (`.same` in the assembly text).

Some comments name tests and builds that are not in this repository: they contain or need Sequential's code.

**If you change something:** a mistake in the main system can leave a Tempest that does not start any more and needs a programmer inside the unit. We try every step in an emulator first.

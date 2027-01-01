# Patcher

Makes the changed firmware files from your own copy of the official update. No file and no routine of Sequential is in this repository. The build scripts hold single instruction values of the original, to check that each change lands where it should.

```
python3 patcher.py OFFICIAL_UPDATE.zip --out NEW_FOLDER
```

- Needs the official Main OS 1.5.0.2 and SAM 1.1 (`.syx`, a folder or a `.zip`). Every other version is refused.
- Writes the two new files, numbered in the order to send them, the originals in `going-back`, and `READ-ME-FIRST.txt`. Please read that one.
- Checks the originals and the results by fingerprint. It never talks to the Tempest.
- Python 3.8 or newer, nothing else.

You don't need it if you use the sample manager: its first start does the same.

| File | What |
|---|---|
| `patcher.py` | the program |
| `changes.json` | our own bytes, and "copy from there" notes for bytes that come from the original |
| `make_changes.py`, `about.txt` | how `changes.json` was written; the version number is given there |

# Credits and licences

Tempest is an instrument of Dave Smith Instruments / Sequential. This project is unofficial. It contains none of their files and none of their routines; the firmware is made on your computer from your own copy of the official update.

- **Tempester** (https://github.com/onedevinap/tempester, GPL-3.0-or-later): its authors found out which parts of the official main system are never used, and wrote it down. The list of 34 such places in `analysis/firmware/patch/study_room.py` (address and length of each) is taken from Tempester's file `patch/dead_code_reclaim.json`, Copyright © Tempester contributors, under that licence. The script checks each place again on the official system with our additions before anything is put there. That made room for the additions here. Nothing else of Tempester is in this project: no code and no other recipe.
- **Pyodide** (https://github.com/pyodide/pyodide, version 314.0.8, Mozilla Public License 2.0, https://mozilla.org/MPL/2.0/): runs Python in the web page. It is passed on unchanged in the folder `pyodide`; its source is at the address above.
- **Python** (https://www.python.org, Python Software Foundation License): the text is in `pyodide/PYTHON-LICENSE.txt` of the web page.
- **mido** (MIT), **python-rtmidi** and **RtMidi** (MIT), **sounddevice** (MIT), **PortAudio** (MIT): used by the application on a Mac, installed from the Python package index at the first start, not passed on here.

#!/bin/zsh
# Double-click to start the sample manager. The first start installs the libraries for MIDI and recording into .venv next to this file.
# In a terminal, add --demo to practise on a Tempest that exists only in memory.
cd "${0:A:h}" || exit 1
if [[ ! -x .venv/bin/python ]] || ! .venv/bin/python -c "import mido, rtmidi, sounddevice" 2>/dev/null; then
  echo "First start: installing the libraries for MIDI and recording (needs the internet once) ..."
  python3 -m venv .venv && .venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt || { echo "That did not work. Is Python 3 installed?"; read -k 1 "?Press any key."; exit 1; }
fi
exec .venv/bin/python manager.py "$@"

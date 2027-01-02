```text
              .--~~~--.
         .-~~(         )~-.   .-~~-.                            v
     .-~(                  )-(      )-.                  v
    (                                  )                      v
     `--.___.--~--.____.--~--.___.--.-'
       '      /   '     '         '                       |
|        '   /_      '        '                     \     |     /
||    '       /    '      '                           .-'''''-.
|||||.       '|.       '                        `-. .'         '. .-'
|||||||||...  |||||..     ||..      .              /             \
|||||||||||---||||||------|||------------------------------------------
|||||||||'''  |||||''     ||''      '               ~~~~~~~~~~~~~
|||||'        |'                                      ~~~~~~~~~
||                                                       ~~~~
|

    _     _____  _____  _____  ____   ____  _____  ___   ____   __  __
   / \   |  ___||_   _|| ____||  _ \ / ___||_   _|/ _ \ |  _ \ |  \/  |
  / _ \  | |_     | |  |  _|  | |_) |\___ \  | | | | | || |_) || |\/| |
 / ___ \ |  _|    | |  | |___ |  _ <  ___) | | | | |_| ||  _ < | |  | |
/_/   \_\|_|      |_|  |_____||_| \_\|____/  |_|  \___/ |_| \_\|_|  |_|

          own samples and more for the Tempest, by smallmargin
```

# Afterstorm

New life for the Dave Smith Instruments / Sequential **Tempest** drum machine. Your own sounds first of all: up to 168 of them next to the 464 factory samples, or in place of factory ones, over USB, without opening it, with their names on the display. Then filters, drum synth engines and more modulation.

Version 0.9.2, a **beta**, by smallmargin. What is new: [CHANGELOG.md](CHANGELOG.md).

> [!IMPORTANT]
> **This is a beta, and it will change.** Anything Afterstorm adds can still be changed, moved or taken out again from one version to the next: pages, names of knobs, what a setting does, the numbers of the drum engines. A sound or project that uses these additions may then need to be set again. Keep copies of your projects and of your own samples on the computer.

**Unofficial and experimental.** Sequential and Dave Smith Instruments have nothing to do with it and will not help with it. It runs on one Tempest every day; yours would be one of the first others. You use it at your own risk. Please read the [guide](tools/sample_manager/GUIDE.md) before you send anything.

> [!CAUTION]
> If the power fails during the few seconds in which the Tempest writes its main system, it does not start any more and has to be repaired with a programmer inside the unit. The same is true for every official update. The guide says what to watch for.

## What you need
- A Tempest, and a USB cable straight to the computer.
- The official update from [Sequential's support page](https://sequential.com/support/), with Main OS 1.5.0.2 and SAM 1.1. It is not in this repository: the changed firmware is made on your computer from your own copy.
- The sample manager. As a web page there is nothing to install: open https://smallmargin.github.io/afterstorm-web/ in Chrome on a computer. It has been tried on a Mac, not yet on Windows or Linux. On Windows the page hands you one of the two firmware files to send with MIDI-OX, because Chrome there cannot send it; on Linux a long MIDI message can lose parts on its way, so the page tells you to go by the Tempest's screen. As the application it needs a Mac with Python 3.

## What you get
**Samples**
- Add sounds, or let a factory sound's number play yours. 44 of the 64 MB are for your own sounds, about 8½ minutes in all.
- The factory sounds are never erased, so every one can be brought back. The space of your own deleted sounds is not given back yet.
- Cut, loop, rename, chop a loop at its hits, back up and restore, undo.
- A cut start lands on a quiet point, so that it doesn't click. Or tick "Exactly as it is", and not one sample is changed.
- A Sample page on the Tempest for osc 3 and 4: start, end, loop and length, with a picture of the wave.

**Also in it, and off until you use it**
- A filter for each of osc 3 and 4, bit crush and rate, random start.
- More modulation destinations, and modulations set by holding Mod Paths and turning a knob.
- [Macro pads](tools/sample_manager/GUIDE.md#macro-pads): press a pad harder to change many sounds at once. Aftertouch for single keys from a MIDI keyboard.
- Five drum synth engines as sounds 633 to 637: kick, FM drum, snare, clap, metal.

**What changes even if you use none of it**
- The Pitch knob of osc 3 and 4 moves a sounding note.
- A modulated knob shows its source and amount in place of its name.
- The Mod Paths page opens when the key is let go.

Your sounds and projects load, play and save as before, and there is a [way back](tools/sample_manager/GUIDE.md#5-go-back-to-the-official-firmware) to the official firmware.

## Parts
| Folder | What |
|---|---|
| [`tools/sample_manager`](tools/sample_manager) | the sample manager: application for the Mac, and the same as a [web page](https://smallmargin.github.io/afterstorm-web/) |
| [`tools/patcher`](tools/patcher) | makes the changed firmware from your copy of the official update |
| `tools/*.py` | reading, writing and converting sounds, used by the sample manager |
| [`analysis/firmware`](analysis/firmware) | the source of the changed firmware, and how to build and check it yourself |

**Licence:** [GNU GPL, version 3](LICENSE). You may use, change and pass on all of it; whoever passes on a changed version gives its source too, under the same licence. It comes without any warranty. It does not cover Sequential's firmware and sounds, which are not in this repository. The sample chip's program comes with one additional permission, because its assembler is not part of this repository: [ADDITIONAL-PERMISSION.md](ADDITIONAL-PERMISSION.md).

Whose work is used, and under which licences: [CREDITS.md](tools/sample_manager/CREDITS.md).

## If something goes wrong
The guide has a [table of what to do](tools/sample_manager/GUIDE.md#if-something-does-not-work). When you report a problem, please say which version you use (it stands at the top of the sample manager's window), what you pressed, and what the Tempest's screen showed. Do not attach firmware files, factory sounds or your safety copy: they contain Sequential's work.

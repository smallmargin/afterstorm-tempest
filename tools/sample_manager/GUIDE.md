# Your own samples on the Tempest: a guide for the first time

Afterstorm puts your own sounds on a Dave Smith Instruments / Sequential Tempest, next to the 464 factory samples: up to 168 more, with their names on the display. A sound of yours can also take the place of a factory sound; the factory one is not erased and can be brought back.

**It is unofficial.** Sequential and Dave Smith Instruments have nothing to do with it and will not help with it. You do it at your own risk.

**It is a beta.** What Afterstorm adds can still be changed, moved or taken out again from one version to the next. A sound or project that uses it may then need to be set again; the [list of changes](../../CHANGELOG.md) says what is different in each version. Keep copies of your projects and of your own samples on the computer.

## What you need
- A Tempest and a USB cable straight to the computer, without a hub.
- The official Tempest update from Sequential with Main OS 1.5.0.2 and SAM 1.1, as the zip you download from [Sequential's support page](https://sequential.com/support/). It is not part of this download.
- The sample manager: as a web page at https://smallmargin.github.io/afterstorm-web/ in Chrome, or as the application on a Mac. The page has been tried on a Mac, not yet on Windows or Linux. On Windows it cannot send the main system's file, because Chrome there passes on no MIDI message that long: the page gives you the file and says how to send it with MIDI-OX. On Linux a long MIDI message can lose parts on its way to the Tempest: go by the Tempest's screen after each file, as the page and the table below say. Use one of the two, never both at the same time. After the first visit the web page also works without internet.
- About half an hour. Most of it is waiting.

## 1. Save your projects first
Your projects, beats and sounds stay where they are during all this. Save them anyway.

1. On the computer, open a program that records SysEx: SysEx Librarian on a Mac, MIDI-OX on Windows. Let it record.
2. On the Tempest press Save/Load and choose "Export file over MIDI" with soft knob 1. Press Next.
3. Choose "All" with soft knob 4. Press Next.
4. Choose USB with soft knob 3. Press Export Now.
5. Save what the computer recorded. Close that program.

These are the steps of the Tempest's manual (version 1.4, page 65).

## 2. Install
Open the sample manager. The first time it leads you through three steps.

1. **The official update.** Drop the zip into the window. It is checked, and the changed firmware is made from it on your computer.
2. **The firmware.** Tick that your projects are saved. Send the sample chip's file (about 10 seconds). Wait until the Tempest's screen says that it is finished, then switch the Tempest off and on. Send the main system's file (about a minute). Wait until the FX 1 LEDs have reached the top and stopped moving, as its screen tells you, then switch it off and on again. Press "Check the Tempest".
3. **The safety copy.** The whole sample memory is copied to your computer, about 10 minutes. Leave the Tempest alone meanwhile. If the connection breaks, press the button again: it goes on where it stopped. In the web page, also save the copy as a file.

> **After a file has arrived, the Tempest writes it into its own memory. Never switch it off then.** For the main system the screen says: "Writing!!! Do not power down until FX 1 LEDs reach the top and stop moving, then restart the Tempest". Wait for exactly that: the screen keeps this text when the writing is over, and the LEDs standing still at the top are the sign. If the power fails during these seconds, the Tempest does not start any more and has to be repaired with a programmer inside the unit. The same is true for every official update.

Before the writing starts, nothing is changed: the Tempest first receives and checks the whole file. If the cable comes off or the sending seems to stop, look at the Tempest's screen first. If it says that it is writing, it has not stopped: wait for the sign named in step 2. Only if it still counts and the number no longer moves, switch the Tempest off and on and send the file again.

The firmware comes first: it changes the Tempest's programs, not its sample memory. Before the sample manager changes any sound, it makes and checks a complete copy of the sample memory.

## 3. Add a sound
1. Drop a sound file, several files or a whole folder into the window. WAV, AIFF, MP3 and others work; it is converted to 16-bit mono.
2. Listen to it. Move the start and end if you like, and give it a name. The start marker goes to a quiet point close by, so that the sound doesn't click. A sound that stops abruptly gets a fade of 5 ms at its end.
3. Press Send. When it is done, the sound is on the Tempest: choose its number, 465 or higher, on osc 3 or 4.

- **Cut by ear.** While a sound plays, a line runs along its wave. Click into the wave to listen from there. For a sound that waits under "To send": press S while it plays to set the start where the line is, E to set the end.
- **Exactly as it is.** Tick this and not one sample is changed: no fades, no smoothed joint, and the markers stay where you put them. It can then click where the sound starts or ends loud. Only a file that is not 16-bit mono at 44.1 kHz is still converted, because the Tempest plays nothing else.
- **Size:** next to its length each sound shows what it takes, about 86 KB a second. A sound that plays another number's audio takes almost nothing.
- **Send several sounds together.** Every Send uses at least 128 KB of the memory for good, even if you delete the sounds later.
- **Changed your mind?** "Undo last change" brings back the state before.
- **Back up** saves all your own sounds in one file. "Restore" puts back what is missing.
- A sound can also take the place of a factory sound. The factory one is not erased and comes back with Undo or Remove.

## 4. What is different on the Tempest
- Osc 3 and 4 have a Sample page: start, end, loop and length, with a picture of the wave.
- Length on that page starts at Full, the whole sound. Turn it down to shorten the sound, turn it up until it says Full again. When Loop Start is on, it goes down from 10 seconds.
- There are more pages and modulation targets. All of it is off until you use it.
- The Pitch knob of osc 3 and 4 also moves a note that is sounding.
- A knob with a modulation shows its source and amount in place of its name.
- The Mod Paths page opens when you let go of the key. Holding the key and turning a knob sets a modulation.
- An LFO or envelope moves the new settings of osc 3 and 4 only while osc 4 is on "Osc Off", and only one LFO or envelope per sound. Trim, Length and Loop Start take its value once, when a note starts. So set the LFO's Restart to Off, or every note gets the same value.

### Set a modulation by hand
1. Open the page with the knob that should move, for example Cutoff.
2. Hold Mod Paths and turn the BPM knob until the source you want is shown, for example Mod Wheel.
3. Still holding Mod Paths, turn the knob itself. That sets the amount. Let go.

### Macro pads
Five pads can work like a mod wheel or a pedal: press harder, and the sound changes more. One pad can move many sounds at once, also while a beat runs.

1. In each sound that should follow, set a modulation as above with one of these sources: Mod Wheel (pad 12), Breath (13), Expression (14), Pedal 1 (15), Pedal 2 (16).
2. Hold Mod Paths and press Pads. The Pads key blinks: the macro pads are on.
3. Press pad 12 to 16. Letting go takes the change back.
4. Hold Mod Paths and press Pads again to switch them off.

While they are on, pads 12 to 16 play no sounds and set no steps in 16 Time Steps; the other pads work as usual. To set steps 12 to 16, switch the macro pads off for that. After switching the Tempest on they are off.

Your sounds and projects load, play and save as before.

## 5. Go back to the official firmware
1. **In every sound that uses one of your own samples, choose a factory sample (1 to 464) and save.** The official firmware plays a factory sample for such a sound, but opening its osc 3 or 4 page can hang the Tempest until it is switched off and on.
2. In the sample manager press "Firmware…" and open "Go back to the official firmware".
3. Send the official main system. Wait until the FX 1 LEDs have reached the top and stopped moving, then switch off and on. Send the official sample chip's file. Wait until the screen says that it is finished, then switch off and on. On Windows the web page's buttons for this stay off, for the reason in the table of section "If something does not work": quit Chrome and send both files of the official update with MIDI-OX, as its read-me describes, in this order and with the same waiting.

Your own samples stay in the memory. They play again when you install the patch again. The same step 1 helps when you give a sound to someone without this patch.

## If something does not work
| What you see | What to do |
|---|---|
| "No Tempest found" | Check the cable and that the Tempest is on. Leave out hubs. Close other MIDI programs, then try again. |
| The web page says it may not use MIDI | Allow it: click the symbol beside the address. |
| On Linux, a firmware file or a sound from the web page seems not to arrive | Not tried on Linux; this comes from reading Chrome's and Linux's source. Chrome passes a long MIDI message on in pieces without waiting, and the system drops a piece when its buffer for the device is full. **For firmware, look at the Tempest's screen first.** If it is writing, leave it switched on and wait for the sign named in section 2. If the number has stopped before the end and the writing has not begun, follow the row about the number that stops, below. A page that stays silent, or a progress bar that has run through, is no reason to switch off or to send the next file. **For a sound,** some of it may be stored already. Let the page finish or report an error. If it still says that it is connected, press "Disconnect". Press "Connect" and wait until the list has been read again. Look at the list, and at what still stands under "To send", before you send anything again. A system setting that others report to help is described in `web/README.md`; nobody has tried it with a Tempest. |
| On Windows, the web page's button for the main system's file stays off | Chrome on Windows, as it comes, passes on no MIDI message longer than 256 KB, and that file is one message of about 600 KB. Send the sample chip's file from the page. Then press "Save the files", unpack the zip and quit Chrome. With MIDI-OX, the way the read-me of the official update describes it, send the file from the zip's top folder whose name begins with "2_afterstorm" and contains "for-Main-OS". Leave the folder "going-back" alone during the installation: it holds the official firmware. Wait until the FX 1 LEDs have reached the top and stopped moving, switch the Tempest off and on, open the page again and press "Check the Tempest". |
| "The Tempest is connected, but the new main system does not answer" | This alone does not tell which firmware is on the Tempest. With the official firmware it is expected. Otherwise the Tempest was not switched off and on after the main system's file, or something disturbs the connection: check the cable, leave out hubs, close other MIDI programs. If the Tempest's screen says that it is writing, do not switch it off; the window says what to wait for and which file comes next. |
| The copy stopped | Press the button again. It goes on where it was. |
| A sound clicks at the start or end | Move the start or end a little, or untick "Exactly as it is". |
| No samples play after an update, or the power failed while the sample chip was written | Switch the Tempest off and on. Play nothing, touch no knob, stop everything that sends MIDI. Send the sample chip's file again, wait until the screen says that it is finished, then switch off and on. If the Tempest hangs before you have started to send the file, switch it off and on and start again. Once the file is on its way, the next row applies. |
| The number on the Tempest's screen stops while a file is being sent | Look at the screen. If it says that it is writing, do not switch off: wait for the sign named in section 2. If it still shows the number and the number no longer moves, nothing has been written yet: switch the Tempest off and on and send the file again. |
| The firmware window asks for the official update again | The sample manager has another firmware now, or the files it had made were changed or removed. Drop the update again; the files are made anew. This alone does not mean that the Tempest needs the firmware again: press "Check the Tempest", it tells you what is on it. |

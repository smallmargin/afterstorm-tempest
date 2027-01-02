# Changes

**Every version before 1.0 is a beta.** What Afterstorm adds can still be changed, moved or taken out again from one version to the next, and a sound or project that uses it may then need to be set again. This list says so each time, under "Changed" or "Removed".

Numbers: 0.9.1 and 0.9.2 repair 0.9. So far Afterstorm has run on one Tempest, the author's. It becomes 1.0 once other owners have run it on theirs without new problems. New features after that count as 1.1, 1.2 and so on.

## 0.9.2, beta, 2 January 2027
Small repairs. The firmware for the Tempest is the same as in 0.9.

- The sample manager as a web page is online: https://smallmargin.github.io/afterstorm-web/ For Chrome on a computer; tried on a Mac, not yet on Windows or Linux.
- On Windows the web page no longer offers to send the main system's file. Chrome on Windows, as it comes, passes on no MIDI message that long, and the page of 0.9.1 said "Sent" although nothing had left the browser. Now the page says so at once, gives you the files and tells you how to send that one with MIDI-OX, and goes on after "Check the Tempest". This comes from reading Chrome's source; nobody has tried the page on Windows yet.
- On Linux the web page now says that it has not been tried there, that a long MIDI message can lose parts on its way to the Tempest, and that after each firmware file the Tempest's screen counts, not the page.
- In the note of which firmware files were sent, a step counts only if it holds the date and time that the sample manager wrote there.
- An unfinished safety copy that is larger than the Tempest's sample memory is refused and left as it is. Before, it could be taken for a complete copy.

## 0.9.1, beta, 2 January 2027
Repairs. The firmware for the Tempest is the same as in 0.9.

- An update of the sample manager that brings no new firmware no longer asks for the official update again, and it still knows which files were sent.
- The folder with the firmware files is never changed or emptied any more. If a file in it is damaged, new ones go into a folder beside it; the window says so if it needs the official update again for that. The download of all firmware files holds exactly those and the instructions, nothing else that lies in the folder.
- The note of which firmware files were sent, and the file of an unfinished safety copy, are looked at more strictly before they are used.
- The web page carries the licence texts of the Python runtime it uses, with a link to them and to the source at the bottom right.
- The web page's Python program lies in its folder `app` file by file, no longer packed, so that anyone can read what it runs.
- The web page's waiting times no longer depend on the computer's clock being right.

## 0.9, beta, 1 January 2027
The first public version, and a beta: it has run on one Tempest only, and its features are not final.

- Own samples: 44 MB of room, up to 168 numbers next to the 464 factory samples, names on the display. A sound of yours can also take a factory sample's number; the factory sample is not erased and can be brought back.
- The sample manager, as an application for the Mac and as a web page for Chrome. It shows the size of a sound and the room that is left in minutes. A line runs along the sound that plays, and two keys cut it there.
- A Sample page for osc 3 and 4, with the picture of the wave and a playhead.
- A filter for each of osc 3 and 4, bit crush and rate, random start.
- More modulation destinations, macro pads, aftertouch for single keys.
- Five drum synth engines.
- Made for Main OS 1.5.0.2 and SAM 1.1.

Known, and harmless:
- While a macro pad moves Trim Start, single hits can come 5 to 20 ms late. The next one is on time again.
- While the start moves, the playhead can be missing for a moment.
- The lines on the waveform don't follow modulation yet; the sound does.

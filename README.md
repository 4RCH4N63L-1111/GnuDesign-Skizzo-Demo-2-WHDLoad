# Skizzo Demo 2 (Gnu Design, 1993) – WHDLoad install

A [WHDLoad](https://www.whdload.de) install of **Skizzo Demo 2** by Gnu Design,
the four-disk Amiga demo released at Computer Crossroads '93. It runs the
floppy-only demo from hard disk and fixes the bugs that stopped it on faster
Amigas.

[![Skizzo Demo 2 running under WHDLoad: the logo, the 3D faces and the first effects](media/skizzo2.gif)](https://www.youtube.com/watch?v=W1WG5q5Mf4A)

*Skizzo Demo 2 running from this install in FS-UAE (A1200, 68020). Click the
clip to watch the whole demo with sound on YouTube (RetroDemoScene,
"Gnu Design - Skizzo Demo 2 - Amiga Demo").*

## Installing

You need the four original disks or ADF images of them; they are not included
here.

1. **Download** [Skizzo2-Install.lha](https://github.com/4RCH4N63L-1111/GnuDesign-Skizzo-Demo-2-WHDLoad/raw/main/dist/Skizzo2-Install.lha)
   (6 KB) and copy it to your Amiga.
2. **Unpack** it, for example in a Shell:

   ```
   lha x Skizzo2-Install.lha RAM:
   ```

   This creates the drawer `Skizzo2-Install`, with its own icon, holding the
   installer, the slave, the demo icon and the ReadMe.
3. **Start the installer**: open the `Skizzo2-Install` drawer and double-click
   **Install**. Choose where the demo should go; a drawer called `Skizzo2` is
   created there.
4. **Insert the disks** when the installer asks for them: pick *Original floppy
   disks in DF0:* and put each disk into DF0: in turn. DIC (from the WHDLoad
   package) copies each disk to `disk.1` … `disk.4`. Workbench shows the disks
   as `DF0:????`, *NDOS* or *BAD*, which is normal: they have no AmigaDOS
   filesystem.
5. **Run the demo** by opening the new `Skizzo2` drawer and double-clicking the
   `Skizzo2` icon. Press **F10** to quit back to Workbench at any time.

Already have the disks as ADF images (901120 bytes each, not DMS)? Pick *ADF
disk image files* in step 4 instead and select the four files in order.

Requirements:

- WHDLoad 10 or newer, with DIC, in `C:` or the path
- Installer 43.3 or newer
- Kickstart 2.0 or newer (needed by WHDLoad)
- 512K chip memory plus at least 512K of other memory
- any CPU from 68000 to 68060, OCS, ECS or AGA

The demo is often listed as A1200-only, but it is not: the original disks play
right through on a 1 MB A500 (68000, Kickstart 1.3, 512K chip + 512K slow).

## Quitting the demo

Press **F10** at any time to quit the demo and return to Workbench. The end
picture show, and the hidden part after it, loop forever as in the original.

## The hidden printer messages

The demo has a secret most people never saw: if a printer is connected to the
parallel port and switched on, the demo prints text while it runs. The intro
prints a header, *"Gnu Design presents Skizzo Demo II – Keep your printer turned
on for some more text"*, and the main part prints a new message each time the
music moves on to its next module, 19 of them in all. In them Sportsman
(graphics) and Tax (code) explain that the music is made of 20 modules timed to
the graphics with the tracker's unused command 8, that it took Tax 3 hours with
the Hardware Reference Manual to write the 20-line printer routine, give a tour
of their home town, recommend *"Epson mode"* if the printout looks wrong, and
end with *"STAY FRESH, STAY YOUNG, STAY ALIVE AND REMEMBER: YOU HATE TECHNO!!!"*

The routine drives the parallel port hardware directly. It skips a message if the
printer reports busy and stops when it reports paper out, so with no printer
connected nothing happens. The slave leaves it unchanged, so on a real Amiga with a
printer attached the messages should print under WHDLoad too (not tested with
a printer). One message hints at a
hidden part: on the end picture show, press both mouse buttons, let go, then
press fire on the joystick (port 2); this starts the hidden part (found in the
code; not yet tried in a test run).

## What the slave changes

Loading:

- the demo uses its own file system and loader (Tax's *Protection & Trackloader
  System V5.1*): files are XOR-encrypted, checksummed and mostly packed, and
  spread over all four disks. The slave keeps the loader and replaces only its
  sector reader with WHDLoad's `resload_DiskLoad`; decryption and checksums
  work as before, and a request for another disk switches the disk image
- the loader's hardware set-up is replaced: memory is set up as on a 1 MB A500
  (512K chip + 512K "slow" memory from WHDLoad's ExpMem), and the drive, CPU
  and cache code no longer touch the hardware
- if the disk images were installed in the wrong order, WHDLoad stops with a
  message saying which image is wrong
- the keyboard interrupt stays on in every part, so the quit key works

Fixes:

- the intro switched DMA off just as its interrupt started a blit, then waited
  for that blit forever: it froze on fast machines (the original also freezes
  on an A1200 with fast RAM)
- the intro logo ("SKIZZO DEMO 2") is drawn in stages while the next part
  loads. From floppy that took about 25 seconds; with instant loading the logo
  was skipped. The intro now waits for the logo and shows it for 5 seconds (the
  left mouse button still skips it)
- a counter effect in the main part re-read the current part's screen data
  every frame. When the music switched to the next part while it ran, it wrote
  into that part's data and crashed (seen on a 68040); the effect now ends when
  the part changes

Every patch, and the original code it replaces, is documented in
[`src/Skizzo2.asm`](src/Skizzo2.asm).

## Tested

FS-UAE with WHDLoad 20.1, the whole demo played through to the end picture
show:

| Machine | CPU | Kickstart | Memory | Result |
|---|---|---|---|---|
| A500 | 68000 | 2.04 | 512K chip + 2 MB fast | plays to the end |
| A1200 | 68020 | 3.1 | 2 MB chip + 8 MB fast | plays to the end |
| A1200 | 68030, 68040, 68060 | 3.1 | 2 MB chip + 8 MB fast | plays to the end |

The original disks were used as the reference on an A500 (Kickstart 1.3, 512K
chip + 512K slow) and an A1200 (68020, 2 MB chip). F10 was checked to return to
Workbench in the intro and in the main part, and swapped disk images give the
"wrong disk" message.

The installation was run on Workbench 3.1 (A1200, Kickstart 3.1, Installer
43.3, LhA 2.15, WHDLoad 20.1): the archive unpacks, the drawers show their
icons, the ADF route copies four images identical to the originals, DIC reads
the disk in DF0: into an identical image, installing over an existing drawer
asks first, and the demo starts from its icon. Real hardware has not been
tried.

## Building

The slave is assembled with [`tools/asm68k.py`](tools/asm68k.py), a small
assembler for the instructions it uses, against `whdload.i` from the WHDLoad
developer package:

```sh
WHDINC=/path/to/WHDLoad/Include/whdload.i ./build.sh
```

`build.sh` also regenerates the icons with `tools/mkicon.py` and the archive
with `tools/mklha.py`.

## Tools

| File | Purpose |
|---|---|
| `tools/undms.py` | DMS to ADF converter |
| `tools/sk2files.py` | lists and extracts the files of the demo's own file system (decrypts, checks, unpacks GP11) |
| `tools/dis68k.py` | 68000 disassembler using the system Capstone library |
| `tools/asm68k.py` | assembler for the slave |
| `tools/mkicon.py` | Workbench icon writer |
| `tools/mklha.py` | LHA archive writer (`-lh5-`), used for the release archive |
| `test/run.sh`, `test/sway.sh` | run FS-UAE on a private headless sway output and take screenshots |
| `test/click.asm` | small Amiga tool that sends mouse clicks and keys through input.device, used to drive Workbench and the installer in emulation |

## Credits

Skizzo Demo 2 is by Gnu Design. WHDLoad is by Bert Jahn (Wepl). This install is
by 4RCH4N63L-1111.

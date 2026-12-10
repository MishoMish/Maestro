# Маестро

A standalone device that trains musical hearing and memory. It plays a melody by light, sound or both, and you repeat it on 8 piano keys. Built on an Arduino Uno by Богомил Стоянов and Михаил Доброславски.

The step-by-step build guide, with the wiring, is in [docs/index.html](docs/index.html).

## Hardware

Arduino Uno, 8 push-button keys on one resistor ladder (A0), 8 LEDs, a 16×2 LCD, a piezo and a potentiometer knob, in a 3D-printed case.

| Part | Pins |
| --- | --- |
| Keys (resistor ladder) | A0 |
| Knob | A1 |
| LEDs, До to До' | 6, 7, 9, 10, 13, A2, A3, A4 |
| Piezo | 8 |
| LCD (RS, E, D4–D7) | 12, 11, 5, 4, 3, 2 |
| Random seed (left unconnected) | A5 |

## Build and upload

Install [PlatformIO](https://platformio.org/install/ide?install=vscode), connect the Uno by USB, and run:

```
cd code
pio run -t upload
```

## Using the device

Turn the knob to choose and press any key to confirm. Turning the knob one tick during a game opens "Quit?". On Yes/No screens, each tick switches between No (red keys) and Yes (green keys).

| Tick | Item | What it does |
| --- | --- | --- |
| 1 | Light only | Melody on the keys' lights, in silence |
| 2 | Sound only | Melody on the speaker, with the key lights off |
| 3 | Light + sound | Both |
| 4 | Ear | A low До, then a mystery note: find its key |
| 5 | Music | Free play (the keys play like a small piano), or any song played in full |
| 6 | Records | Best scores, per mode and piece |
| 7 | Reset records | Clears all records |

You have 3 lives; Easy mode has no limit. If you stop playing for 8 s, the melody replays with no life lost.

### Checking the wiring

When the game starts, every LED lights once in key order with a rising scale. The menu should go from 1/7 to 7/7 as the knob turns. In Music → Free play, each key should light its LED, play its note and show its name.

| Problem | Fix |
| --- | --- |
| Menu moves the wrong way | Set `KNOB_REVERSED = true` in `code/src/config.h` |
| A tick shows the wrong item | Adjust `KNOB_FIRST_MARK` and `KNOB_LAST_MARK` in `code/src/config.h` |
| A key reads as its neighbour | Check the resistor ladder (expected A0: 1023, 878, 743, 614, 490, 368, 248, 125) |
| Keys trigger by themselves | The A0 wire or the 10 kΩ pull-down is loose |
| LCD shows blocks or nothing | Adjust the contrast pot, then check the RS, E and D4–D7 wires |

## Songs

The songs are text files in [songs/](songs/). [songs/README.md](songs/README.md) explains the format and how they get into the firmware.

## Code

| File | What it does |
| --- | --- |
| [code/src/main.cpp](code/src/main.cpp) | The state machine with all the game rules: menus, modes, lives, rhythm, Ear, scoring |
| [code/src/input.cpp](code/src/input.cpp) | Reads the keys and knob, with debouncing and hysteresis |
| [code/src/output.cpp](code/src/output.cpp) | Drives the LEDs, piezo and LCD, and holds the sound and light signals |
| [code/src/records.cpp](code/src/records.cpp) | Stores high scores in EEPROM |
| [code/src/config.h](code/src/config.h) | Pins and every tunable number: lives, timings, points |
| [code/src/melodies_data.h](code/src/melodies_data.h) | The songs, generated from `songs/` |

## Other folders

| Path | What it is |
| --- | --- |
| [report/](report/) | The project description (`maestro.tex`) and the slides (`presentation.tex`), in LaTeX. Build with `latexmk -xelatex` |
| [docs/index.html](docs/index.html) | The build guide |
| [print/maestro_case/](print/maestro_case/) | The 3D-printed case: [assembly and wiring](print/maestro_case/README.md), [print plates](print/maestro_case/plates/HOW_TO_PRINT.md) |

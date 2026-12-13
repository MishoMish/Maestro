# Songs

Each `.txt` file here is one piece. The device shows them in file-name order. After any change, run:

```
python3 songs/make_songs.py
cd code && pio run -t upload
```

The script checks every song and writes `code/src/melodies_data.h`, plus a WAV preview of each song in `songs/preview/`. If anything is wrong it lists every problem with its line number, and writes nothing.

## A song file

```
# Ode to Joy, full theme in C.
title=Ode to Joy     # name on the LCD, up to 16 Latin characters
short=ODE            # name on the Records page, up to 5 characters
tempo=100            # quarter notes per minute
max_notes=62         # the check fails above this

Mi/4 Mi/4 Fa/4 Sol/4 |
Sol/4 Fa/4 Mi/4 Re/4 |
```

- A note is a key name and a length in sixteenths: `Do Re Mi Fa Sol La Si Do'`, and `/4` is a quarter note. Lengths go from 1 to 31.
- `|` ends a level. Level 1 is everything up to the first `|`, level 2 up to the second, and so on.
- `#` starts a comment.
- There are no sharps and no rests: there is nowhere to press them. Add a rest's length to the note before it.

## What the check enforces

- 8 to 12 levels per piece.
- No gap shorter than 200 ms at the song's tempo. Lower the tempo if a song fails this.
- At most 7 songs: the piece list lights one key per song, plus one for Back.

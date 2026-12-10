#!/usr/bin/env python3
"""Turn the song files in songs/*.txt into code/src/melodies_data.h and WAV previews.

    python3 songs/make_songs.py

Uses only the Python standard library. Song format: see songs/README.md.
"""
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SONG_DIR = ROOT / "songs"
PREVIEW_DIR = SONG_DIR / "preview"
HEADER = ROOT / "code" / "src" / "melodies_data.h"

NOTES = ["Do", "Re", "Mi", "Fa", "Sol", "La", "Si", "Do'"]
NOTE_HZ = [262, 294, 330, 349, 392, 440, 494, 523]  # same as the firmware

MIN_LEVELS, MAX_LEVELS = 8, 12      # levels per piece
MAX_LENGTH = 31                     # 5 bits in the stored byte
MIN_GAP_MS = 200                    # fastest press a beginner is asked for
MAX_TITLE = 16                      # LCD width
MAX_SHORT = 5                       # name on the Records page
MAX_NOTES = 255                     # stored in one byte
MAX_SONGS = 7                       # the piece list lights one key per song, plus Back
SOUND_FRACTION = 0.85               # the firmware's SOUND_PERCENT
SAMPLE_RATE = 22050


class SongError(Exception):
    pass


def parse_song(text, source="song"):
    """Return a song dict, or raise SongError listing every problem found."""
    fields, notes, cuts, errors = {}, [], [], []
    for line_no, raw in enumerate(text.splitlines(), 1):
        # A comment is a # on its own, so that a typed sharp like Do#/4 gets a clear error.
        line = " ".join(raw.partition(" #")[0].split())
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            key, value = line.split("=", 1)
            fields[key.strip()] = value.strip()
            continue
        for token in line.split():
            if token == "|":
                if notes and (not cuts or cuts[-1] != len(notes)):
                    cuts.append(len(notes))
                continue
            name, slash, length = token.partition("/")
            if name not in NOTES:
                errors.append(f"line {line_no}: '{name}' is not a key. Use one of: {' '.join(NOTES)}")
            elif not slash or not length.isdigit() or not 1 <= int(length) <= MAX_LENGTH:
                errors.append(f"line {line_no}: '{token}' needs a length from 1 to {MAX_LENGTH}, like {name}/4")
            else:
                notes.append((NOTES.index(name), int(length)))
    if notes and (not cuts or cuts[-1] != len(notes)):
        cuts.append(len(notes))

    title = fields.get("title", "")
    if not title or len(title) > MAX_TITLE or not title.isascii():
        errors.append(f"title must be 1-{MAX_TITLE} Latin characters, got '{title}'")
    short = fields.get("short", "")
    if not short or len(short) > MAX_SHORT or not short.isascii():
        errors.append(f"short must be 1-{MAX_SHORT} Latin characters, got '{short}'")
    tempo = fields.get("tempo", "")
    max_notes = fields.get("max_notes", "")
    if not tempo.isdigit() or int(tempo) == 0:
        errors.append("tempo= must be quarter notes per minute")
    if not max_notes.isdigit():
        errors.append("max_notes= must be a number")
    if errors:
        raise SongError(f"{source}:\n  " + "\n  ".join(errors))

    if not notes:
        raise SongError(f"{source}:\n  no notes found")
    sixteenth_ms = round(15000 / int(tempo))
    if len(notes) > MAX_NOTES:
        errors.append(f"{len(notes)} notes, the firmware can hold at most {MAX_NOTES}")
    elif len(notes) > int(max_notes):
        errors.append(f"{len(notes)} notes, but max_notes={max_notes}. Raise max_notes or remove notes")
    if not MIN_LEVELS <= len(cuts) <= MAX_LEVELS:
        errors.append(f"{len(cuts)} levels, must be {MIN_LEVELS}-{MAX_LEVELS}. Levels end at each |")
    shortest = min(length for _, length in notes[:-1]) * sixteenth_ms
    if shortest < MIN_GAP_MS:
        errors.append(f"shortest gap is {shortest} ms, minimum is {MIN_GAP_MS} ms. Lower the tempo")
    if errors:
        raise SongError(f"{source}:\n  " + "\n  ".join(errors))
    return {"title": title, "short": short, "sixteenth_ms": sixteenth_ms, "notes": notes, "cuts": cuts}


def load_songs():
    """Every song in name order. Raises SongError listing every problem found."""
    songs, problems = [], []
    for path in sorted(SONG_DIR.glob("*.txt")):
        try:
            song = parse_song(path.read_text(encoding="utf-8"), path.name)
            song["stem"] = path.stem
            songs.append(song)
        except SongError as err:
            problems.append(str(err))
    if problems:
        raise SongError("\n".join(problems))
    if not songs:
        raise SongError(f"no songs found in {SONG_DIR}")
    if len(songs) > MAX_SONGS:
        raise SongError(f"{len(songs)} songs, but the piece list holds at most {MAX_SONGS}")
    return songs


def song_lines(songs, prefix):
    """The PROGMEM arrays for the songs, and one Song entry per song."""
    arrays, entries = [], []
    for i, song in enumerate(songs):
        name = f"{prefix}{i}"
        data = ", ".join(f"0x{(key << 5) | length:02X}" for key, length in song["notes"])
        cuts = ", ".join(str(c) for c in song["cuts"])
        arrays += [
            f'static const char {name}_TITLE[] PROGMEM = "{song["title"]}";',
            f'static const char {name}_SHORT[] PROGMEM = "{song["short"]}";',
            f"static const uint8_t {name}_NOTES[] PROGMEM = {{{data}}};",
            f"static const uint8_t {name}_CUTS[] PROGMEM = {{{cuts}}};",
            "",
        ]
        entries.append(
            f"{{{name}_TITLE, {name}_SHORT, {name}_NOTES, {name}_CUTS, "
            f'{song["sixteenth_ms"]}, {len(song["notes"])}, {len(song["cuts"])}}}'
        )
    return arrays, entries


def header_text(songs):
    arrays, entries = song_lines(songs, "SONG")
    out = [
        "// GENERATED by songs/make_songs.py. Do not edit: change songs/*.txt instead.",
        "#pragma once",
        "#include <Arduino.h>",
        "",
        "// One byte per note: top 3 bits = key (0 = Do ... 7 = Do'), low 5 bits = length in sixteenths.",
        "#define SONG_NOTE(b) ((uint8_t)(b) >> 5)",
        "#define SONG_LEN(b) ((uint8_t)(b) & 0x1F)",
        "",
        "struct Song {",
        "  const char* title;      // PROGMEM",
        "  const char* shortName;  // PROGMEM",
        "  const uint8_t* notes;   // PROGMEM",
        "  const uint8_t* cuts;    // PROGMEM: note count at the end of each level",
        "  uint16_t sixteenthMs;",
        "  uint8_t noteCount;",
        "  uint8_t levelCount;",
        "};",
        "",
        *arrays,
        f"#define SONG_COUNT {len(songs)}",
        "static const Song SONGS[SONG_COUNT] PROGMEM = {",
        *[f"  {entry}," for entry in entries],
        "};",
        "",
    ]
    return "\n".join(out)


def render_wav(song, path):
    """Square wave, like the piezo. Each note sounds for 85% of its length."""
    audio = bytearray()
    for key, length in song["notes"]:
        total = int(SAMPLE_RATE * length * song["sixteenth_ms"] / 1000)
        sounding = int(total * SOUND_FRACTION)
        half_periods = 2 * NOTE_HZ[key] / SAMPLE_RATE
        audio += bytes(188 if int(i * half_periods) % 2 == 0 else 68 for i in range(sounding))
        audio += bytes([128]) * (total - sounding)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(1)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(bytes(audio))
    return len(audio) / SAMPLE_RATE


def main():
    try:
        songs = load_songs()
    except SongError as err:
        print(f"Song errors, nothing was written:\n{err}", file=sys.stderr)
        return 1

    HEADER.write_text(header_text(songs), encoding="utf-8")
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    for song in songs:
        seconds = render_wav(song, PREVIEW_DIR / f"{song['stem']}.wav")
        print(f"{song['title']:<14} {len(song['notes']):>3} notes  {len(song['cuts']):>2} levels  "
              f"{seconds:>5.1f} s  cuts {song['cuts']}")
    print(f"Wrote {HEADER.relative_to(ROOT)} and previews in {PREVIEW_DIR.relative_to(ROOT)}/")

    return 0


if __name__ == "__main__":
    sys.exit(main())

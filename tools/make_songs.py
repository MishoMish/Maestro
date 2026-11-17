#!/usr/bin/env python3
"""Turn the song text files into firmware data and WAV previews.

    python3 tools/make_songs.py            check songs, write header and WAVs
    python3 tools/make_songs.py --upload   same, then upload the firmware to the Uno

Uses only the Python standard library. Song format: see tools/songs/README.md.

Songs in tools/songs/private/ (copyrighted ones) stay out of git: their data goes into
code/src/melodies_private.h, which git ignores, and they come after the public songs.
"""
import argparse
import subprocess
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SONG_DIR = ROOT / "tools" / "songs"
PRIVATE_DIR = SONG_DIR / "private"
PREVIEW_DIR = ROOT / "tools" / "preview"
FIRMWARE_DIR = ROOT / "code"
HEADER = FIRMWARE_DIR / "src" / "melodies_data.h"
PRIVATE_HEADER = FIRMWARE_DIR / "src" / "melodies_private.h"

NOTES = ["Do", "Re", "Mi", "Fa", "Sol", "La", "Si", "Do'"]
NOTE_HZ = [262, 294, 330, 349, 392, 440, 494, 523]  # same as the firmware

MIN_LEVELS, MAX_LEVELS = 8, 12      # DECISIONS.md Q4
MAX_LENGTH = 31                     # 5 bits in the stored byte
MIN_GAP_MS = 200                    # fastest press a beginner is asked for
MAX_TITLE = 16                      # LCD width
MAX_SHORT = 5                       # name on the Records page
MAX_NOTES = 255                     # stored in one byte
MAX_SONGS = 7                       # the piece list lights one key per song, plus Back
SOUND_FRACTION = 0.85               # DECISIONS.md Q22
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


def load_songs(song_dir=SONG_DIR, private_dir=PRIVATE_DIR):
    """The public songs in name order, then the private ones in name order."""
    songs, problems = [], []
    paths = [(path, False) for path in sorted(song_dir.glob("*.txt"))]
    if private_dir is not None and private_dir.is_dir():
        paths += [(path, True) for path in sorted(private_dir.glob("*.txt"))]
    for path, private in paths:
        try:
            song = parse_song(path.read_text(encoding="utf-8"), path.name)
            song["stem"] = path.stem
            song["private"] = private
            songs.append(song)
        except SongError as err:
            problems.append(str(err))
    if problems:
        raise SongError("\n".join(problems))
    if not any(not song["private"] for song in songs):
        raise SongError(f"no songs found in {song_dir}")
    stems = [song["stem"] for song in songs]
    for stem in sorted({stem for stem in stems if stems.count(stem) > 1}):
        problems.append(f"two songs are called {stem}.txt; rename one")
    if problems:
        raise SongError("\n".join(problems))
    if len(songs) > MAX_SONGS:
        raise SongError(f"{len(songs)} songs, but the piece list holds at most {MAX_SONGS}")
    return songs


def song_lines(songs, prefix):
    """The PROGMEM arrays for some songs, and one Song entry per song."""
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
    """melodies_data.h, which git tracks. It only ever holds the public songs."""
    public = [song for song in songs if not song.get("private")]
    arrays, entries = song_lines(public, "SONG")
    out = [
        "// GENERATED by tools/make_songs.py. Do not edit: change tools/songs/*.txt instead.",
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
        "// Songs from tools/songs/private/, kept out of git. The simulator tests leave them out.",
        "#if !defined(MAESTRO_PUBLIC_SONGS_ONLY) && __has_include(\"melodies_private.h\")",
        "#include \"melodies_private.h\"",
        "#endif",
        "#ifndef PRIVATE_SONG_COUNT",
        "#define PRIVATE_SONG_COUNT 0",
        "#define PRIVATE_SONGS",
        "#endif",
        "",
        f"#define PUBLIC_SONG_COUNT {len(public)}",
        "#define SONG_COUNT (PUBLIC_SONG_COUNT + PRIVATE_SONG_COUNT)",
        "static const Song SONGS[SONG_COUNT] PROGMEM = {",
        *[f"  {entry}," for entry in entries],
        "  PRIVATE_SONGS",
        "};",
        "",
    ]
    return "\n".join(out)


def private_header_text(songs):
    """melodies_private.h, which git ignores, or None when there are no private songs."""
    private = [song for song in songs if song.get("private")]
    if not private:
        return None
    arrays, entries = song_lines(private, "PRIVATE")
    return "\n".join([
        "// GENERATED by tools/make_songs.py from tools/songs/private/. Kept out of git. Do not edit.",
        "#pragma once",
        "",
        *arrays,
        f"#define PRIVATE_SONG_COUNT {len(private)}",
        "#define PRIVATE_SONGS \\",
        *[f"  {entry}, \\" for entry in entries],
        "",
        "",
    ])


def write_headers(songs):
    """Writes melodies_data.h, and melodies_private.h if there are private songs."""
    HEADER.parent.mkdir(parents=True, exist_ok=True)
    HEADER.write_text(header_text(songs), encoding="utf-8")
    private = private_header_text(songs)
    if private:
        PRIVATE_HEADER.write_text(private, encoding="utf-8")
    elif PRIVATE_HEADER.exists():
        PRIVATE_HEADER.unlink()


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
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--upload", action="store_true", help="also upload the firmware to the Uno")
    args = parser.parse_args()

    try:
        songs = load_songs()
    except SongError as err:
        print(f"Song errors, nothing was written:\n{err}", file=sys.stderr)
        return 1

    write_headers(songs)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    for song in songs:
        seconds = render_wav(song, PREVIEW_DIR / f"{song['stem']}.wav")
        print(f"{song['title']:<14} {len(song['notes']):>3} notes  {len(song['cuts']):>2} levels  "
              f"{seconds:>5.1f} s  cuts {song['cuts']}")
    print(f"Wrote {HEADER.relative_to(ROOT)} and previews in {PREVIEW_DIR.relative_to(ROOT)}/")

    if args.upload:
        if not (FIRMWARE_DIR / "platformio.ini").exists():
            print("Cannot upload yet: code/platformio.ini does not exist.", file=sys.stderr)
            return 1
        return subprocess.call(["pio", "run", "-d", str(FIRMWARE_DIR), "-e", "uno", "-t", "upload"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

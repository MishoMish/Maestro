#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10.2", "soundfile>=0.12", "numpy"]
# ///
"""Make a first-draft song file from a recording (MP3, WAV, FLAC or OGG).

    ./maestro from-audio song.mp3 --start 42 --end 70 --title "Sen Trope"
    uv run tools/audio_to_song.py song.mp3 ...        the same, without ./maestro

It follows the main tune (usually the voice), splits it into notes, lines them up with the
beat, moves them onto the 8 white keys Do..Do', splits them into 8-12 levels and writes
tools/songs/private/<n>_<name>.txt, which stays off GitHub (DECISIONS.md Q37).

The result is a draft: picking one tune out of a whole band is never exact. Listen with
./maestro listen <name>, compare with tools/preview/<name>_source.wav, and fix notes by hand.
Choose a short section, about 15-40 s, with --start and --end: it's faster and works better.

The libraries are fetched by uv on the first run (a few hundred MB, cached outside the project).
"""
import argparse
import math
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_songs  # noqa: E402

WHITE_KEYS = {60: 0, 62: 1, 64: 2, 65: 3, 67: 4, 69: 5, 71: 6, 72: 7}   # MIDI C4..C5 to Do..Do'
LOW, HIGH = 60, 72
SR = 22050
HOP = 256                      # pitch frames of about 12 ms
MAX_REST = 16                  # a longer gap between notes is shortened to a whole note


def parse_args():
    parser = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        epilog="Example: ./maestro from-audio ~/Downloads/song.mp3 --start 42 --end 70 --title \"Sen Trope\"")
    parser.add_argument("audio", type=Path, help="MP3, WAV, FLAC or OGG file")
    parser.add_argument("--start", type=float, default=0.0, help="seconds into the recording to start (default 0)")
    parser.add_argument("--end", type=float, help="seconds into the recording to stop (default: the end)")
    parser.add_argument("--title", help="name on the LCD, up to 16 Latin characters (default: from the file name)")
    parser.add_argument("--short", help="name on the Records page, up to 5 characters")
    parser.add_argument("--tempo", type=float, help="beats per minute, if the detected tempo is wrong")
    parser.add_argument("--max-notes", type=int, default=60, help="keep at most this many notes (default 60)")
    parser.add_argument("--min-note", type=int, default=120, help="ignore notes shorter than this many ms (default 120)")
    parser.add_argument("--no-separate", action="store_true",
                        help="don't try to pull the voice out of the band first (use for a solo instrument)")
    parser.add_argument("--public", action="store_true",
                        help="write to tools/songs/ (goes to GitHub) instead of tools/songs/private/")
    parser.add_argument("--out", type=Path, help="exact file to write, instead of the next free number")
    parser.add_argument("--force", action="store_true", help="overwrite the output file if it exists")
    return parser.parse_args()


# --- Listening to the recording ---
def load(path, start, end):
    import librosa
    duration = None if end is None else end - start
    y, _ = librosa.load(str(path), sr=SR, mono=True, offset=start, duration=duration)
    if len(y) < SR * 2:
        raise SystemExit("That section is shorter than 2 s. Check --start and --end.")
    return y


def separate_voice(y):
    """Keeps what changes, such as a voice, and removes what repeats, such as the backing.
    This is librosa's REPET-SIM method; it is rough, but it helps the pitch tracker a lot."""
    import librosa
    import numpy as np
    full, phase = librosa.magphase(librosa.stft(y))
    backing = librosa.decompose.nn_filter(full, aggregate=np.median, metric="cosine",
                                          width=int(librosa.time_to_frames(2, sr=SR)))
    backing = np.minimum(full, backing)
    mask = librosa.util.softmask(full - backing, 10 * backing, power=2)
    return librosa.istft(mask * full * phase, length=len(y))


def track_pitch(y):
    """MIDI pitch per frame, rounded to semitones, or -1 where there's no clear note."""
    import librosa
    import numpy as np
    f0, voiced, _ = librosa.pyin(y, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C6"),
                                 sr=SR, frame_length=2048, hop_length=HOP)
    midi = np.where(voiced, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan)
    # A short median smooths vibrato and slides, ignoring frames with no pitch.
    padded = np.pad(midi, 3, constant_values=np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(padded, 7)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            smooth = np.nanmedian(windows, axis=1)
    smooth = np.where(np.isnan(midi), np.nan, smooth)
    return np.where(np.isnan(smooth), -1, np.round(smooth)).astype(int)


def find_notes(pitch, onsets, min_note_s):
    """Runs of one pitch become notes: [start s, end s, midi]."""
    frame = HOP / SR
    max_gap = 0.06
    notes, current = [], None
    for i, p in enumerate(pitch):
        t = i * frame
        if p < 0:
            continue
        if current and p == current[2] and t - current[1] <= max_gap:
            current[1] = t + frame
        else:
            if current:
                notes.append(current)
            current = [t, t + frame, int(p)]
    if current:
        notes.append(current)
    notes = [n for n in notes if n[1] - n[0] >= min_note_s]
    # Removing a short blip can leave two halves of one held note: join them again.
    joined = []
    for note in notes:
        if joined and note[2] == joined[-1][2] and note[0] - joined[-1][1] <= 2 * max_gap:
            joined[-1][1] = note[1]
        else:
            joined.append(note)
    # A repeated note on one pitch looks like one long note: split it where a new sound starts.
    split = []
    for start, end, p in joined:
        cuts = [o for o in onsets if start + min_note_s <= o <= end - min_note_s]
        edges = [start] + cuts + [end]
        split += [[a, b, p] for a, b in zip(edges, edges[1:]) if b - a >= min_note_s]
    # A pitch is recognised a little after the note starts, and not always by the same amount.
    # Where a new sound starts close by, use that as the note's start, so the timing is even.
    for note in split:
        near = [o for o in onsets if abs(o - note[0]) <= 0.08]
        if near:
            note[0] = min(near, key=lambda o: abs(o - note[0]))
    return split


def detect_tempo(y):
    import librosa
    import numpy as np
    tempo, _ = librosa.beat.beat_track(y=y, sr=SR)
    return float(np.atleast_1d(tempo)[0])


# --- Turning notes into a song ---
def estimate_grid(notes, bpm_guess):
    """The length of a sixteenth note, in seconds, that best explains the gaps between notes.
    The beat tracker often hears double or half speed, so its guess is only one candidate."""
    gaps = [b[0] - a[0] for a, b in zip(notes, notes[1:]) if b[0] - a[0] > 0.05]
    if not gaps:
        return 15.0 / bpm_guess
    guess = 15.0 / bpm_guess
    shortest = sorted(gaps)[len(gaps) // 10]          # a typical short gap, ignoring outliers
    candidates = [guess * f for f in (0.5, 2 / 3, 0.75, 1, 4 / 3, 1.5, 2)] + [shortest, shortest / 2]
    candidates = [c for c in candidates if 0.06 <= c <= 0.5]

    def misfit(unit):
        return sum(abs(g / unit - max(1, round(g / unit))) for g in gaps) / len(gaps)

    best = min(misfit(c) for c in candidates)
    # Among grids that fit about as well, take the coarsest: the simplest rhythm that explains it.
    unit = max(c for c in candidates if misfit(c) <= best + 0.03)
    # Then fine-tune it to the measured gaps, so the tempo is right and not just close.
    for _ in range(3):
        counts = [max(1, round(g / unit)) for g in gaps]
        unit = sum(g * n for g, n in zip(gaps, counts)) / sum(n * n for n in counts)
    return unit


def quantize(notes, sixteenth):
    """Each gap between notes, in sixteenths. Measured gap by gap, so a tempo that is slightly
    off can't build up over the song. Returns [[midi, length in sixteenths]]."""
    result = []
    for i, (start, end, p) in enumerate(notes):
        if i + 1 < len(notes):
            gap = notes[i + 1][0] - start
        else:
            gap = end - start
        length = round(gap / sixteenth)
        if length == 0 and result:                    # two notes on one beat: keep the first
            continue
        result.append([p, max(1, min(length, MAX_REST))])
    return result


def playable_tempo(notes, bpm):
    """The tempo to write: slow enough that no gap is under 200 ms (DECISIONS.md Q12).
    Rather than play at under half speed, the fastest notes are merged into the note before.
    Changes notes in place. Returns (tempo, how many notes were merged away)."""
    def slowest_allowed():
        shortest = min(length for _, length in notes[:-1])
        return math.floor(15000 * shortest / make_songs.MIN_GAP_MS)

    dropped = 0
    tempo = min(round(bpm), slowest_allowed())
    while tempo < bpm / 2 and len(notes) > make_songs.MIN_LEVELS:
        shortest = min(length for _, length in notes[:-1])
        merged = []
        for i, (p, length) in enumerate(notes):
            fast = length == shortest and i < len(notes) - 1
            if fast and merged:
                merged[-1][1] += length       # its time goes to the note before
                dropped += 1
            elif fast:
                dropped += 1                  # a fast first note: start on the next one
            else:
                merged.append([p, length])
        if len(merged) == len(notes):
            break
        notes[:] = merged
        tempo = min(round(bpm), slowest_allowed())
    return max(tempo, 20), dropped


def fit_to_keys(midis):
    """Shifts the tune so the most notes land on white keys inside Do..Do'.
    Returns key numbers 0-7, the shift in semitones, and how many notes had to move."""
    def score(shift):
        moved = [m + shift for m in midis]
        on_white = sum(m % 12 in (0, 2, 4, 5, 7, 9, 11) for m in moved)
        in_range = sum(LOW <= m <= HIGH for m in moved)
        return on_white, in_range, -abs(shift)
    shift = max(range(-48, 49), key=score)
    keys, folded, snapped, previous = [], 0, 0, None
    for m in midis:
        m += shift
        if m > HIGH or m < LOW:
            folded += 1
            while m > HIGH:
                m -= 12
            while m < LOW:
                m += 12
        if m not in WHITE_KEYS:                       # a black key: take the nearer white one,
            snapped += 1                              # towards the previous note
            m = m - 1 if previous is None or previous < m else m + 1
            m = min(max(m, LOW), HIGH)
        keys.append(WHITE_KEYS[m])
        previous = m
    return keys, shift, folded, snapped


def choose_levels(lengths):
    """Ends each level near an even split, preferring the end of a long note (a phrase end)."""
    n = len(lengths)
    count = min(make_songs.MAX_LEVELS, max(make_songs.MIN_LEVELS, round(n / 5)))
    cuts, previous = [], 0
    for k in range(1, count):
        target = round(k * n / count)
        low = max(previous + 1, target - 2)
        high = min(n - (count - k), target + 2)
        if low > high:
            low = high = max(previous + 1, min(target, n - (count - k)))
        best = max(range(low, high + 1), key=lambda cut: (lengths[cut - 1], -abs(cut - target)))
        cuts.append(best)
        previous = best
    return cuts + [n]


# --- Naming and writing ---
def ascii_text(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[\(\[].*?[\)\]]", " ", text)       # drop "(Official Music Video)" and the like
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 '.,!-]", " ", text)).strip()


def output_path(args, title):
    if args.out:
        return args.out
    folder = make_songs.SONG_DIR if args.public else make_songs.PRIVATE_DIR
    existing = list(make_songs.SONG_DIR.glob("*.txt")) + list(make_songs.PRIVATE_DIR.glob("*.txt"))
    numbers = [int(m.group(1)) for p in existing if (m := re.match(r"(\d+)_", p.name))]
    slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "song"
    return folder / f"{max(numbers, default=0) + 1}_{slug}.txt"


def song_text(args, title, short, tempo, keys, lengths, cuts, info):
    names = make_songs.NOTES
    lines = [
        f"# {title}: a first draft made by tools/audio_to_song.py from {args.audio.name}",
        f"# Section {info['section']}. Measured tempo {info['bpm']:.0f} bpm, written at {tempo}.",
        f"# Moved {info['shift']:+d} semitones to fit the white keys; {info['folded']} notes moved by an octave,",
        f"# {info['snapped']} black-key notes moved to a white key, {info['dropped']} fast notes merged.",
        "# Check it by ear against tools/preview/<this file's name>_source.wav and fix it by hand.",
        f"title={title}",
        f"short={short}",
        f"tempo={tempo}",
        f"max_notes={max(len(keys), 40)}",
        "",
    ]
    start = 0
    for cut in cuts:
        lines.append(" ".join(f"{names[k]}/{n}" for k, n in zip(keys[start:cut], lengths[start:cut])) + " |")
        start = cut
    return "\n".join(lines) + "\n"


def main():
    args = parse_args()
    if not args.audio.is_file():
        raise SystemExit(f"No such file: {args.audio}")
    title = (args.title or ascii_text(args.audio.stem) or "Song")[:make_songs.MAX_TITLE].strip()
    if not title.isascii() or not title:
        raise SystemExit("--title must use Latin letters, for example --title \"Sen Trope\"")
    short = (args.short or re.sub(r"[^A-Za-z0-9]", "", title).upper()[:make_songs.MAX_SHORT]) or "SONG"
    out = output_path(args, title)
    if out.exists() and not args.force:
        raise SystemExit(f"{out} already exists. Use --force to replace it, or --out for another name.")

    import librosa
    import soundfile

    section = f"{args.start:g} s to {'the end' if args.end is None else f'{args.end:g} s'}"
    print(f"Reading {args.audio.name}, {section}...")
    y = load(args.audio, args.start, args.end)
    voice = y if args.no_separate else separate_voice(y)
    print("Following the tune (this can take a minute)...")
    pitch = track_pitch(voice)
    onsets = librosa.onset.onset_detect(y=voice, sr=SR, hop_length=HOP, units="time")
    notes = find_notes(pitch, onsets, args.min_note / 1000)
    if len(notes) < make_songs.MIN_LEVELS:
        raise SystemExit(f"Only {len(notes)} notes found. Try a longer section, --no-separate, or a lower --min-note.")
    if args.tempo:
        sixteenth = 15.0 / args.tempo
    else:
        sixteenth = estimate_grid(notes, detect_tempo(y))
    bpm = 15.0 / sixteenth
    quantized = quantize(notes, sixteenth)
    tempo, dropped = playable_tempo(quantized, bpm)
    if len(quantized) > args.max_notes:
        print(f"Keeping the first {args.max_notes} of {len(quantized)} notes. Use --end or --max-notes to change this.")
        quantized = quantized[:args.max_notes]
    if len(quantized) < make_songs.MIN_LEVELS:
        raise SystemExit(f"Only {len(quantized)} notes left. Try a longer section or a lower --min-note.")
    keys, shift, folded, snapped = fit_to_keys([p for p, _ in quantized])
    lengths = [length for _, length in quantized]
    cuts = choose_levels(lengths)
    info = {"section": section, "bpm": bpm, "shift": shift, "folded": folded, "snapped": snapped, "dropped": dropped}
    text = song_text(args, title, short, tempo, keys, lengths, cuts, info)

    song = make_songs.parse_song(text, out.name)          # the same checks as every other song
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    make_songs.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    preview = make_songs.PREVIEW_DIR / f"{out.stem}.wav"
    source = make_songs.PREVIEW_DIR / f"{out.stem}_source.wav"
    seconds = make_songs.render_wav(song, preview)
    soundfile.write(str(source), y, SR)

    folder = out.resolve().parent
    if folder == make_songs.PRIVATE_DIR.resolve():
        where = "private, kept off GitHub"
    elif folder == make_songs.SONG_DIR.resolve():
        where = "PUBLIC: this file goes to GitHub"
    else:
        where = "outside tools/songs, so the device won't use it"
    print(f"\nWrote {out.relative_to(make_songs.ROOT) if out.is_relative_to(make_songs.ROOT) else out} ({where})")
    print(f"  {len(keys)} notes, {len(cuts)} levels, {seconds:.1f} s at tempo {tempo} (measured {bpm:.0f} bpm)")
    print(f"  moved {shift:+d} semitones; {folded} notes moved by an octave, {snapped} off black keys, "
          f"{dropped} fast notes merged")
    try:
        make_songs.load_songs()
    except make_songs.SongError as err:
        print(f"\nWarning: the song list now has a problem:\n{err}")
    print(f"\nCompare by ear:  ./maestro listen {out.stem}   and   {source.relative_to(make_songs.ROOT)}")
    print("It's a draft: fix wrong notes in the file, then ./maestro upload")
    return 0


if __name__ == "__main__":
    sys.exit(main())

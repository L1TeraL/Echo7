"""Export procedural ECHO-7 audio cues to WAV files for off-line listening.

The game itself never needs this tool; it exists so every procedural cue can
be auditioned in any audio player (and compared with local overrides) without
opening the game.  Only the standard library and game synthesis are used.

Usage (from the repository root or echo7/):

    python echo7/tools/audio_export.py /tmp/echo7_audio --all
    python echo7/tools/audio_export.py /tmp/echo7_audio --sfx shard shoot_fan
    python echo7/tools/audio_export.py /tmp/echo7_audio --music title watch_calm boss_shepherd
    python echo7/tools/audio_export.py /tmp/echo7_audio --ambience station_day1 arena
    python echo7/tools/audio_export.py --list
"""
from __future__ import annotations

import argparse
import os
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from game import audio_synth as synth  # noqa: E402


def _write_wav(path: str, data, rate: int = synth.SR) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(data.tobytes())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export procedural ECHO-7 audio to WAV")
    parser.add_argument("outdir", nargs="?", help="output directory")
    parser.add_argument("--all", action="store_true", help="export every music/ambience/sfx cue")
    parser.add_argument("--music", nargs="*", default=[], help="music keys")
    parser.add_argument("--ambience", nargs="*", default=[], help="ambience keys")
    parser.add_argument("--sfx", nargs="*", default=[], help="effect keys")
    parser.add_argument("--list", action="store_true", help="print all available keys and exit")
    args = parser.parse_args(argv)

    if args.list:
        print("music:", ", ".join(sorted(synth.MUSIC_CONFIGS)))
        print("aliases:", ", ".join(f"{k}->{v}" for k, v in synth.MUSIC_ALIASES.items()))
        print("ambience:", ", ".join(sorted(synth.AMBIENCE_BUILDERS)))
        print("sfx:", ", ".join(sorted(synth.SFX_BUILDERS)))
        return 0
    if not args.outdir:
        parser.error("outdir is required unless --list is used")

    music = sorted(synth.MUSIC_CONFIGS) if args.all else args.music
    ambience = sorted(synth.AMBIENCE_BUILDERS) if args.all else args.ambience
    sfx = sorted(synth.SFX_BUILDERS) if args.all else args.sfx

    count = 0
    for name in music:
        canonical = synth.MUSIC_ALIASES.get(name, name)
        if canonical not in synth.MUSIC_CONFIGS:
            print("skip unknown music:", name)
            continue
        _write_wav(os.path.join(args.outdir, "music", canonical + ".wav"), synth.build_music(canonical))
        count += 1
    for name in ambience:
        data = synth.build_ambience(name)
        if data is None:
            print("skip unknown ambience:", name)
            continue
        _write_wav(os.path.join(args.outdir, "ambience", name + ".wav"), data)
        count += 1
    for name in sfx:
        data = synth.build_sfx(name)
        if data is None:
            print("skip unknown sfx:", name)
            continue
        _write_wav(os.path.join(args.outdir, "sfx", name + ".wav"), data)
        count += 1
    print(f"exported {count} file(s) to {os.path.abspath(args.outdir)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

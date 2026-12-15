"""Measure the visual language of screenshots.

Usage:
    python tools/visual_metrics.py screenshots
    python tools/visual_metrics.py screenshots/gameplay.png --json

The numbers mirror the visual audit: mean luminance, the share of deep
shadows and highlights, chroma above 60 and the hue-family split.  Images are
downsampled to 480x270 first so the statistics do not depend on the window
scale used to capture them.
"""
from __future__ import annotations

import argparse
import colorsys
import json
import os
import sys

try:
    from PIL import Image
except ImportError:  # pragma: no cover - Pillow is a packaging dependency
    print("Pillow is required: pip install Pillow", file=sys.stderr)
    raise SystemExit(1)

THUMB = (480, 270)


def family_for(hue: float) -> str:
    if hue < 20 or hue >= 340:
        return "red"
    if hue < 50:
        return "amber"
    if hue < 90:
        return "green"
    if hue < 170:
        return "cyan"
    if hue < 260:
        return "blue"
    return "magenta"


def measure(path: str) -> dict:
    image = Image.open(path).convert("RGB")
    image.thumbnail(THUMB)
    # Pillow 14 removes ``getdata`` in favour of ``get_flattened_data``.
    getter = getattr(image, "get_flattened_data", image.getdata)
    pixels = list(getter())
    count = len(pixels)

    luminance = [0.2126 * r + 0.7152 * g + 0.0722 * b for r, g, b in pixels]
    chroma = [max(pixel) - min(pixel) for pixel in pixels]

    families = {name: 0 for name in ("blue", "cyan", "green", "amber", "magenta", "red")}
    chromatic = 0
    for r, g, b in pixels:
        spread = max(r, g, b) - min(r, g, b)
        if spread <= 24:
            continue
        chromatic += 1
        hue, _, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        families[family_for(hue * 360)] += 1

    return {
        "file": os.path.basename(path),
        "mean_l": round(sum(luminance) / count, 1),
        "dark_pct": round(sum(value < 32 for value in luminance) / count * 100, 1),
        "bright_pct": round(sum(value > 160 for value in luminance) / count * 100, 1),
        "mean_chroma": round(sum(chroma) / count, 1),
        "chroma60_pct": round(sum(value > 60 for value in chroma) / count * 100, 1),
        "hue_families": {
            name: round(value / max(1, chromatic) * 100, 1)
            for name, value in families.items()
            if value
        },
    }


def markdown_row(result: dict) -> str:
    families = ", ".join(
        f"{name} {value:.1f}%"
        for name, value in sorted(result["hue_families"].items(), key=lambda item: -item[1])
    )
    return (
        f"| `{result['file']}` | {result['mean_l']:.1f} | {result['dark_pct']:.1f}% "
        f"| {result['bright_pct']:.1f}% | {result['mean_chroma']:.1f} "
        f"| {result['chroma60_pct']:.1f}% | {families} |"
    )


def collect(paths: list[str]) -> list[str]:
    files: list[str] = []
    for path in paths:
        if os.path.isdir(path):
            files.extend(
                os.path.join(path, name)
                for name in sorted(os.listdir(path))
                if name.lower().endswith(".png")
            )
        elif path.lower().endswith(".png"):
            files.append(path)
    return files


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="PNG files or directories")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)

    results = [measure(path) for path in collect(args.paths)]
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    print("| Screenshot | Mean L | L < 32 | L > 160 | Mean chroma | Chroma > 60 | Hue families |")
    print("|---|---:|---:|---:|---:|---:|---|")
    for result in results:
        print(markdown_row(result))


if __name__ == "__main__":
    main()

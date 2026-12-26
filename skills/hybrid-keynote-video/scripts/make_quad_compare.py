#!/usr/bin/env python3
"""
Combine 4 synchronized 1080p pilot MP4s into a single 1920x1080 2x2 quad-split
comparison video with crisp rounded-pill corner labels.

Uses Pillow PNG overlay instead of FFmpeg's `drawtext` filter so it works reliably
on macOS Homebrew FFmpeg builds without libfreetype.

Usage:
  python3 make_quad_compare.py \
    --out quad_compare_1080p.mp4 \
    --item "01 AI精选=01.mp4" \
    --item "02 导演混搭=02.mp4" \
    --item "03 纯实拍=03.mp4" \
    --item "04 零水印AI=04.mp4"
"""

import argparse
import os
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont


BADGE_STYLES = [
    ((180, 213, 166, 255), (180, 213, 166, 140)),  # sage
    ((255, 224, 138, 255), (255, 210, 110, 160)),  # warm gold (recommended)
    ((245, 248, 245, 255), (220, 230, 220, 120)),  # crisp white
    ((205, 218, 210, 255), (180, 195, 185, 120)),  # cool silver
]


def load_font(size: int = 20):
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def build_overlay(labels: list[str], out_png: str):
    w, h = 1920, 1080
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Crisp 2px neutral dark quadrant dividers
    draw.rectangle([959, 0, 960, h], fill=(52, 58, 66, 220))
    draw.rectangle([0, 539, w, 540], fill=(52, 58, 66, 220))

    font = load_font(20)
    positions = [(18, 16), (978, 16), (18, 556), (978, 556)]

    for idx, label in enumerate(labels[:4]):
        x, y = positions[idx]
        fg, border = BADGE_STYLES[idx % len(BADGE_STYLES)]
        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        pad_x, pad_y = 16, 8
        rect = [x, y, x + tw + pad_x * 2, y + th + pad_y * 2 + 4]
        draw.rounded_rectangle(rect, radius=10, fill=(14, 16, 20, 228), outline=border, width=2)
        draw.text((x + pad_x, y + pad_y), label, font=font, fill=fg)

    img.save(out_png)


def main():
    parser = argparse.ArgumentParser(description="Create a 2x2 synced 1080p comparison MP4 with rounded badges.")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument(
        "--item",
        action="append",
        required=True,
        help="Repeatable 'Label=/path/to/video.mp4' (provide exactly 4 items)",
    )
    parser.add_argument("--crf", type=int, default=15, help="x264 CRF quality (default 15)")
    args = parser.parse_args()

    if len(args.item) != 4:
        raise SystemExit(f"Expected exactly 4 --item arguments, got {len(args.item)}")

    labels, paths = [], []
    for raw in args.item:
        if "=" not in raw:
            raise SystemExit(f"Invalid --item '{raw}', expected 'Label=path.mp4'")
        lbl, p = raw.split("=", 1)
        if not os.path.exists(p):
            raise SystemExit(f"Input video not found: {p}")
        labels.append(lbl.strip())
        paths.append(p.strip())

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        overlay_png = os.path.join(tmpdir, "overlay.png")
        build_overlay(labels, overlay_png)

        cmd = [
            "ffmpeg",
            "-y",
            "-i", paths[0],
            "-i", paths[1],
            "-i", paths[2],
            "-i", paths[3],
            "-i", overlay_png,
            "-filter_complex",
            (
                "[0:v]scale=960:540[v0];"
                "[1:v]scale=960:540[v1];"
                "[2:v]scale=960:540[v2];"
                "[3:v]scale=960:540[v3];"
                "[v0][v1]hstack=inputs=2[top];"
                "[v2][v3]hstack=inputs=2[bot];"
                "[top][bot]vstack=inputs=2[grid];"
                "[grid][4:v]overlay=0:0[v]"
            ),
            "-map", "[v]",
            "-map", "0:a?",
            "-c:v", "libx264",
            "-crf", str(args.crf),
            "-preset", "fast",
            "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            args.out,
            "-loglevel", "warning",
        ]
        subprocess.run(cmd, check=True)
    print(f"Created 2x2 synced comparison video: {args.out}")


if __name__ == "__main__":
    main()

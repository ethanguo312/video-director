#!/usr/bin/env python3
"""
Detect static or jumping corner watermarks in AI-generated B-roll videos
and calculate the minimum mathematically safe centered scale factor.

Usage:
  python3 inspect_watermarks.py --video clip.mp4 --times 0.5,2.5,4.5,6.5,8.5
"""

import argparse
import os
import subprocess
import tempfile
import numpy as np
from PIL import Image


def probe_dims(video_path: str) -> tuple[int, int, float]:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height:format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            video_path,
        ],
        text=True,
    ).strip().splitlines()
    w, h = int(out[0]), int(out[1])
    dur = float(out[2]) if len(out) > 2 else 0.0
    return w, h, dur


def inspect_video(video_path: str, times: list[float], edge_thresh: int = 24, bright_thresh: int = 132):
    w, h, dur = probe_dims(video_path)
    print(f"Video: {os.path.basename(video_path)} ({w}x{h}, {dur:.2f}s)")

    # Corner ROIs: outer 14% vertically, outer 24% horizontally
    ry = int(h * 0.14)
    rx = int(w * 0.24)
    corners = {
        "TL": (0, ry, 0, rx),
        "TR": (0, ry, w - rx, w),
        "BL": (h - ry, h, 0, rx),
        "BR": (h - ry, h, w - rx, w),
    }

    max_v_inset = 0.0
    max_h_inset = 0.0
    active_corners: set[str] = set()

    with tempfile.TemporaryDirectory() as tmpdir:
        for t in times:
            if dur > 0 and t >= dur:
                continue
            frame_path = os.path.join(tmpdir, f"f_{t:.2f}.jpg")
            subprocess.run(
                ["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", video_path, "-frames:v", "1", "-q:v", "2", frame_path],
                stderr=subprocess.DEVNULL,
                check=True,
            )
            arr = np.array(Image.open(frame_path).convert("L"))
            summary = []
            for cname, (y0, y1, x0, x1) in corners.items():
                roi = arr[y0:y1, x0:x1]
                # Text strokes have sharp horizontal gradients + bright pixels
                grad = np.abs(np.diff(roi.astype(int), axis=1)) > edge_thresh
                bright = roi[:, :-1] > bright_thresh
                mask = grad & bright
                count = int(mask.sum())
                summary.append(f"{cname}={count:4d}")
                if count >= 120:
                    active_corners.add(cname)
                    ys, xs = np.where(mask)
                    if cname.startswith("T"):
                        v_inset = (y0 + int(ys.max())) / h
                    else:
                        v_inset = (h - (y0 + int(ys.min()))) / h
                    if cname.endswith("L"):
                        h_inset = (x0 + int(xs.max())) / w
                    else:
                        h_inset = (w - (x0 + int(xs.min()))) / w
                    max_v_inset = max(max_v_inset, v_inset)
                    max_h_inset = max(max_h_inset, h_inset)
            print(f"  t={t:5.2f}s | " + "  ".join(summary))

    print("-" * 64)
    if not active_corners:
        print("Result: No obvious bright text watermark detected in corners. Safe scale: 1.04..1.10 (standard Ken Burns).")
        return

    print(f"Detected watermark activity in corners: {', '.join(sorted(active_corners))}")
    if len(active_corners) > 1:
        print("WARNING: Dynamic JUMPING watermark detected across multiple corners!")

    # Centered scale s keeps [0.5 - 0.5/s, 0.5 + 0.5/s], cropping (0.5 - 0.5/s) from each edge.
    # Require (0.5 - 0.5/s) >= inset + 0.008 safety margin => s >= 0.5 / (0.5 - inset - 0.008)
    v_safe = 0.5 / max(0.05, 0.5 - (max_v_inset + 0.008))
    h_safe = 0.5 / max(0.05, 0.5 - (max_h_inset + 0.008))
    # Watermark only needs to clear either vertical OR horizontal boundary to be 100% outside viewport
    min_safe_scale = min(v_safe, h_safe)
    print(f"Measured max corner inset: vertical={max_v_inset*100:.1f}%, horizontal={max_h_inset*100:.1f}%")
    print(
        f"Recommended centered scale (100% watermark-free): "
        f"[{min_safe_scale:.2f}, {min_safe_scale + 0.06:.2f}] "
        f"(clears {'vertical' if v_safe <= h_safe else 'horizontal'} edge with margin)"
    )


def main():
    parser = argparse.ArgumentParser(description="Inspect AI video corner watermarks and compute safe crop scale.")
    parser.add_argument("--video", required=True, help="Path to input MP4/MOV video")
    parser.add_argument("--times", default="0.5,2.5,4.5,6.5,8.5", help="Comma-separated timestamps in seconds")
    args = parser.parse_args()
    times = [float(x.strip()) for x in args.times.split(",") if x.strip()]
    inspect_video(args.video, times)


if __name__ == "__main__":
    main()

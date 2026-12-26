#!/usr/bin/env python3
"""
Generate 7 Apple / Linear-grade rhythmic tactile UI SFX MP3s:
  whoosh, pop, duang, click, chime, scan, flip

Usage:
  python3 generate_keynote_sfx.py --out-dir public/audio/sfx
"""
from __future__ import annotations

import argparse
import math
import random
import struct
import subprocess
import wave
from pathlib import Path

SR = 44100


def write_mp3(out_dir: Path, name: str, samples: list[float], extra_af: str = "") -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    wav_path = out_dir / f"{name}.wav"
    mp3_path = out_dir / f"{name}.mp3"

    peak = max((abs(s) for s in samples), default=1.0)
    scale = 0.88 / peak if peak > 1e-6 else 1.0
    pcm = bytearray()
    for s in samples:
        v = max(-1.0, min(1.0, s * scale))
        pcm += struct.pack("<h", int(v * 32767))

    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm)

    cmd = ["ffmpeg", "-y", "-i", str(wav_path)]
    if extra_af:
        cmd += ["-af", extra_af]
    cmd += ["-codec:a", "libmp3lame", "-b:a", "192k", str(mp3_path)]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wav_path.unlink(missing_ok=True)
    print(f"Generated {mp3_path} ({mp3_path.stat().st_size} bytes)")


def gen_whoosh(out_dir: Path) -> None:
    dur = 0.48
    n = int(SR * dur)
    rng = random.Random(42)
    lp = 0.0
    lp2 = 0.0
    out: list[float] = []
    for i in range(n):
        t = i / SR
        p = t / dur
        env = math.sin(math.pi * p) ** 1.45
        noise = rng.uniform(-1.0, 1.0)
        cutoff = 340 + 1100 * math.sin(math.pi * p)
        alpha = min(0.55, (2 * math.pi * cutoff) / SR)
        lp += alpha * (noise - lp)
        lp2 += alpha * (lp - lp2)
        sub = 0.34 * math.sin(2 * math.pi * (82 + 52 * p) * t)
        out.append((lp2 * 2.0 + sub) * env)
    write_mp3(out_dir, "whoosh", out, "lowpass=f=2200,afade=t=in:d=0.03,afade=t=out:st=0.36:d=0.12")


def gen_pop(out_dir: Path) -> None:
    dur = 0.24
    n = int(SR * dur)
    out: list[float] = []
    phase = 0.0
    phase_sub = 0.0
    for i in range(n):
        t = i / SR
        env = math.exp(-t * 19.0) * (1.0 - math.exp(-t * 650.0))
        freq = 330.0 + 360.0 * math.exp(-t * 42.0)
        sub_f = 135.0 + 95.0 * math.exp(-t * 50.0)
        phase += 2 * math.pi * freq / SR
        phase_sub += 2 * math.pi * sub_f / SR
        val = (
            0.78 * math.sin(phase)
            + 0.26 * math.sin(phase * 2.0) * math.exp(-t * 28.0)
            + 0.32 * math.sin(phase_sub) * math.exp(-t * 24.0)
        )
        out.append(val * env)
    write_mp3(out_dir, "pop", out, "lowpass=f=3200,afade=t=out:st=0.18:d=0.06")


def gen_duang(out_dir: Path) -> None:
    dur = 0.42
    n = int(SR * dur)
    out: list[float] = []
    p_sub = 0.0
    p_mid = 0.0
    for i in range(n):
        t = i / SR
        sub_env = math.exp(-t * 14.0) * (1.0 - math.exp(-t * 900.0))
        sub_f = 72.0 + 135.0 * math.exp(-t * 36.0)
        p_sub += 2 * math.pi * sub_f / SR
        sub = 0.65 * math.sin(p_sub) * sub_env

        mid_env = math.exp(-t * 10.5) * (1.0 - math.exp(-t * 550.0))
        mid_f = 523.25 * (1.0 - 0.14 * math.exp(-t * 48.0))
        p_mid += 2 * math.pi * mid_f / SR
        mid = (
            0.55 * math.sin(p_mid)
            + 0.22 * math.sin(p_mid * 1.5) * math.exp(-t * 14.0)
            + 0.14 * math.sin(p_mid * 2.0) * math.exp(-t * 20.0)
        ) * mid_env

        spark = 0.18 * math.exp(-t * 120.0) * math.sin(2 * math.pi * 1568.0 * t)
        out.append(sub + mid + spark)
    write_mp3(out_dir, "duang", out, "lowpass=f=3800,afade=t=out:st=0.32:d=0.10")


def gen_click(out_dir: Path) -> None:
    dur = 0.10
    n = int(SR * dur)
    out: list[float] = []
    for i in range(n):
        t = i / SR
        env = math.exp(-t * 72.0) * (1.0 - math.exp(-t * 1600.0))
        val = (
            0.60 * math.sin(2 * math.pi * 920.0 * t)
            + 0.35 * math.sin(2 * math.pi * 1840.0 * t)
            + 0.28 * math.sin(2 * math.pi * 280.0 * t) * math.exp(-t * 55.0)
        )
        out.append(val * env)
    write_mp3(out_dir, "click", out, "lowpass=f=3400")


def gen_chime(out_dir: Path) -> None:
    dur = 0.85
    n = int(SR * dur)
    out = [0.0] * n
    notes = [
        (0.00, 523.25, 0.72),
        (0.075, 783.99, 0.88),
        (0.15, 1046.50, 0.56),
        (0.22, 1318.51, 0.34),
    ]
    for start, freq, amp in notes:
        s0 = int(start * SR)
        for i in range(s0, n):
            t = (i - s0) / SR
            env = math.exp(-t * 5.6) * (1.0 - math.exp(-t * 220.0))
            tone = math.sin(2 * math.pi * freq * t) + 0.16 * math.sin(4 * math.pi * freq * t) * math.exp(-t * 12.0)
            out[i] += tone * env * amp
    write_mp3(out_dir, "chime", out, "lowpass=f=3600,afade=t=out:st=0.66:d=0.19")


def gen_scan(out_dir: Path) -> None:
    dur = 0.60
    n = int(SR * dur)
    out: list[float] = []
    p1 = 0.0
    p2 = 0.0
    for i in range(n):
        t = i / SR
        p = t / dur
        env = math.sin(math.pi * p) ** 1.35
        f1 = 440.0 + 260.0 * p
        f2 = 660.0 + 390.0 * p
        p1 += 2 * math.pi * f1 / SR
        p2 += 2 * math.pi * f2 / SR
        val = 0.58 * math.sin(p1) + 0.36 * math.sin(p2)
        out.append(val * env)
    write_mp3(out_dir, "scan", out, "lowpass=f=2600")


def gen_flip(out_dir: Path) -> None:
    dur = 0.36
    n = int(SR * dur)
    rng = random.Random(108)
    lp = 0.0
    lp2 = 0.0
    phase = 0.0
    out: list[float] = []
    snap_start = 0.19
    for i in range(n):
        t = i / SR
        swish_p = min(1.0, t / 0.22)
        swish_env = (math.sin(math.pi * swish_p) ** 1.3) if t < 0.22 else 0.0
        noise = rng.uniform(-1.0, 1.0)
        cutoff = 340.0 + 1300.0 * math.sin(math.pi * swish_p)
        alpha = min(0.55, (2 * math.pi * cutoff) / SR)
        lp += alpha * (noise - lp)
        lp2 += alpha * (lp - lp2)
        air_freq = 155.0 + 105.0 * math.sin(math.pi * swish_p)
        phase += 2 * math.pi * air_freq / SR
        swish_sig = (lp2 * 2.0 + 0.26 * math.sin(phase)) * swish_env

        snap_sig = 0.0
        if t >= snap_start:
            ts = t - snap_start
            snap_env = math.exp(-ts * 28.0) * (1.0 - math.exp(-ts * 850.0))
            snap_freq = 140.0 + 180.0 * math.exp(-ts * 52.0)
            snap_body = math.sin(2 * math.pi * snap_freq * ts)
            snap_ping = 0.35 * math.exp(-ts * 38.0) * math.sin(2 * math.pi * 660.0 * ts)
            snap_sig = (snap_body + snap_ping) * snap_env * 0.95

        out.append(swish_sig + snap_sig)
    write_mp3(out_dir, "flip", out, "lowpass=f=3200,afade=t=in:d=0.015,afade=t=out:st=0.28:d=0.08")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 7 rhythmic tactile keynote SFX MP3s.")
    parser.add_argument("--out-dir", required=True, help="Directory to write SFX MP3 files")
    args = parser.parse_args()
    out_dir = Path(args.out_dir).resolve()
    gen_whoosh(out_dir)
    gen_pop(out_dir)
    gen_duang(out_dir)
    gen_click(out_dir)
    gen_chime(out_dir)
    gen_scan(out_dir)
    gen_flip(out_dir)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Synthesize a 3-layer 104-BPM tech-luxury BGM (warm cello bass + Rhodes maj7/9 pad +
pentatonic glass-marimba arpeggio) with automatic 50ms sidechain vocal ducking and
a 2.2 kHz vocal-pocket EQ carve driven directly by manifest.json.

Usage:
  uv run --with numpy python3 generate_ducked_bgm.py \
    --manifest public/audio/manifest.json \
    --out public/audio/bgm_ducked.mp3 \
    --ref-out public/audio/bgm_full.mp3
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 44100
BPM = 104.0
BEAT_SEC = 60.0 / BPM
BAR_SEC = BEAT_SEC * 4.0

# Fmaj7 -> G6 -> Em7 -> Am9
CHORD_PROGRESSION = [
    (
        87.31,
        [174.61, 220.00, 261.63, 329.63, 392.00],
        [329.63, 440.00, 523.25, 392.00, 440.00, 523.25, 659.25, 440.00],
    ),
    (
        98.00,
        [196.00, 246.94, 293.66, 329.63, 440.00],
        [293.66, 392.00, 440.00, 587.33, 440.00, 392.00, 523.25, 392.00],
    ),
    (
        82.41,
        [164.81, 196.00, 246.94, 293.66, 392.00],
        [329.63, 392.00, 493.88, 392.00, 587.33, 493.88, 392.00, 329.63],
    ),
    (
        110.00,
        [220.00, 261.63, 329.63, 392.00, 493.88],
        [440.00, 523.25, 659.25, 587.33, 523.25, 440.00, 392.00, 440.00],
    ),
]


def soft_triangle(phase: np.ndarray) -> np.ndarray:
    return np.sin(phase) - (1.0 / 9.0) * np.sin(3.0 * phase)


def synth_bgm_3layer(total_sec: float) -> np.ndarray:
    num_samples = int(np.ceil(total_sec * SAMPLE_RATE))
    left = np.zeros(num_samples, dtype=np.float64)
    right = np.zeros(num_samples, dtype=np.float64)
    num_bars = int(np.ceil(total_sec / BAR_SEC)) + 1

    for bar_idx in range(num_bars):
        bass_hz, chord_hzs, _ = CHORD_PROGRESSION[bar_idx % len(CHORD_PROGRESSION)]
        start_t = bar_idx * BAR_SEC
        seg_dur = BAR_SEC + 0.50
        start_i = int(start_t * SAMPLE_RATE)
        if start_i >= num_samples:
            break
        end_i = min(num_samples, int((start_t + seg_dur) * SAMPLE_RATE))
        n = end_i - start_i
        if n <= 0:
            continue

        t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
        env = np.ones(n, dtype=np.float64)
        att_n = min(n, int(0.28 * SAMPLE_RATE))
        if att_n > 0:
            env[:att_n] = 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, att_n)))
        rel_n = min(n, int(0.50 * SAMPLE_RATE))
        if rel_n > 0:
            env[-rel_n:] *= 0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, rel_n)))

        cello_bow = 0.72 + 0.28 * (1.0 - np.exp(-t / 0.22))
        bass_phase = 2.0 * np.pi * bass_hz * t
        bass_wave = (
            0.23 * np.sin(bass_phase)
            + 0.08 * soft_triangle(bass_phase)
            + 0.05 * np.sin(2.0 * bass_phase) * np.exp(-t / 1.4)
        ) * cello_bow

        pad_l = bass_wave.copy()
        pad_r = bass_wave.copy()

        ep_bloom = 0.62 + 0.38 * np.exp(-t / 0.95)
        tine_attack = 0.16 * np.exp(-t / 0.24) + 0.04
        for v_idx, f in enumerate(chord_hzs):
            detune = 0.42 if (v_idx % 2 == 0) else -0.42
            f_l, f_r = f - detune, f + detune
            w_l = (
                np.sin(2.0 * np.pi * f_l * t)
                + tine_attack * np.sin(2.0 * np.pi * (2.0 * f_l) * t)
                + 0.03 * np.exp(-t / 0.14) * np.sin(2.0 * np.pi * (3.0 * f_l) * t)
            )
            w_r = (
                np.sin(2.0 * np.pi * f_r * t)
                + tine_attack * np.sin(2.0 * np.pi * (2.0 * f_r) * t)
                + 0.03 * np.exp(-t / 0.14) * np.sin(2.0 * np.pi * (3.0 * f_r) * t)
            )
            voice_gain = 0.10 if v_idx == len(chord_hzs) - 1 else 0.15
            pan = 0.32 + 0.36 * (v_idx / max(1, len(chord_hzs) - 1))
            pad_l += voice_gain * (1.0 - pan * 0.45) * w_l * ep_bloom
            pad_r += voice_gain * (0.55 + pan * 0.45) * w_r * ep_bloom

        left[start_i:end_i] += pad_l * env
        right[start_i:end_i] += pad_r * env

    eighth_sec = BEAT_SEC / 2.0
    note_len = int(0.56 * SAMPLE_RATE)
    nt = np.arange(note_len, dtype=np.float64) / SAMPLE_RATE
    n_att = int(0.008 * SAMPLE_RATE)
    marimba_env = np.exp(-nt * 6.4)
    marimba_env[:n_att] *= 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, n_att)))

    delay_samples = int(0.75 * BEAT_SEC * SAMPLE_RATE)
    vel_pattern = [0.80, 0.36, 0.62, 0.40, 0.72, 0.34, 0.60, 0.44]

    for bar_idx in range(num_bars):
        _, _, arp_notes = CHORD_PROGRESSION[bar_idx % len(CHORD_PROGRESSION)]
        for step in range(8):
            if bar_idx % 2 == 1 and step == 7:
                continue
            note_t = bar_idx * BAR_SEC + step * eighth_sec
            idx0 = int(note_t * SAMPLE_RATE)
            if idx0 >= num_samples:
                break
            idx1 = min(num_samples, idx0 + note_len)
            m = idx1 - idx0
            freq = arp_notes[step]
            vel = vel_pattern[step] * 0.115
            tone = (
                np.sin(2.0 * np.pi * freq * nt[:m])
                + 0.22 * np.exp(-nt[:m] * 16.0) * np.sin(2.0 * np.pi * (2.0 * freq) * nt[:m])
                + 0.08 * np.exp(-nt[:m] * 26.0) * np.sin(2.0 * np.pi * (4.0 * freq) * nt[:m])
            ) * marimba_env[:m] * vel

            pan_r = 0.25 if (step % 2 == 0) else 0.75
            left[idx0:idx1] += tone * (1.0 - pan_r * 0.6)
            right[idx0:idx1] += tone * (0.4 + pan_r * 0.6)

            d0 = idx0 + delay_samples
            if d0 < num_samples:
                d1 = min(num_samples, d0 + m)
                dm = d1 - d0
                left[d0:d1] += tone[:dm] * 0.28 * (0.4 + pan_r * 0.6)
                right[d0:d1] += tone[:dm] * 0.28 * (1.0 - pan_r * 0.6)

    stereo = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(stereo))) or 1.0
    return stereo * (0.76 / peak)


def build_ducking_envelope(
    num_samples: int,
    video_dur_sec: float,
    voice_intervals: list[tuple[float, float]],
    duck_low: float,
    duck_high: float,
) -> np.ndarray:
    step_sec = 0.050
    total_sec = num_samples / SAMPLE_RATE
    n_steps = int(np.ceil(total_sec / step_sec)) + 1
    times = np.arange(n_steps, dtype=np.float64) * step_sec

    target = np.full(n_steps, duck_high, dtype=np.float64)
    for vs, ve in voice_intervals:
        mask = (times >= max(0.0, vs - 0.05)) & (times <= ve + 0.05)
        target[mask] = duck_low

    gain = np.empty(n_steps, dtype=np.float64)
    gain[0] = target[0]
    a_att = 1.0 - np.exp(-step_sec / 0.22)
    a_rel = 1.0 - np.exp(-step_sec / 0.36)
    for i in range(1, n_steps):
        alpha = a_att if target[i] < gain[i - 1] else a_rel
        gain[i] = gain[i - 1] + alpha * (target[i] - gain[i - 1])

    fade_start = max(0.0, video_dur_sec - 1.25)
    for i, t in enumerate(times):
        if t >= video_dur_sec:
            gain[i] = 0.0
        elif t >= fade_start:
            p = (t - fade_start) / max(0.05, video_dur_sec - fade_start)
            gain[i] *= 0.5 * (1.0 + np.cos(np.pi * p))

    sample_times = np.arange(num_samples, dtype=np.float64) / SAMPLE_RATE
    return np.interp(sample_times, times, gain)


def write_wav(path: Path, stereo: np.ndarray) -> None:
    clipped = np.clip(stereo, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def encode_mp3(wav_path: Path, mp3_path: Path, af: str) -> None:
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(wav_path),
            "-af",
            af,
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "192k",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "2",
            str(mp3_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize 3-layer 104-BPM auto-ducked BGM from manifest.json.")
    parser.add_argument("--manifest", required=True, help="Path to manifest.json generated by synthesize_keynote_voice.py")
    parser.add_argument("--out", required=True, help="Output path for ducked BGM MP3")
    parser.add_argument("--ref-out", default="", help="Optional output path for full-level unducked BGM MP3")
    parser.add_argument("--duck-low", type=float, default=0.36, help="BGM gain under speech (default: 0.36)")
    parser.add_argument("--duck-high", type=float, default=0.78, help="BGM gain on cover/outro (default: 0.78)")
    args = parser.parse_args()

    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    video_dur = float(manifest["totalDurationSec"])
    voice_intervals = [(float(s["voiceStartSec"]), float(s["voiceEndSec"])) for s in manifest["scenes"]]
    synth_dur = video_dur + 1.5

    print(f"Synthesizing 3-layer 104-BPM BGM ({synth_dur:.2f}s for {video_dur:.2f}s video)...")
    raw_stereo = synth_bgm_3layer(synth_dur)
    env = build_ducking_envelope(len(raw_stereo), video_dur, voice_intervals, args.duck_low, args.duck_high)
    ducked_stereo = raw_stereo * env[:, None]

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        if args.ref_out:
            ref_wav = tmp_dir / "bgm_full.wav"
            write_wav(ref_wav, raw_stereo)
            encode_mp3(
                ref_wav,
                Path(args.ref_out).resolve(),
                "highpass=f=36,lowpass=f=9500,loudnorm=I=-19:TP=-2.0:LRA=8",
            )
            print(f"Wrote full BGM:   {Path(args.ref_out).resolve()}")

        duck_wav = tmp_dir / "bgm_ducked.wav"
        write_wav(duck_wav, ducked_stereo)
        # Vocal-pocket EQ carve at 2.2 kHz keeps speech crystal clear even with warmer BGM presence
        af_duck = (
            "highpass=f=36,"
            "lowpass=f=8800,"
            "equalizer=f=2200:t=q:w=1.2:g=-3.5,"
            "equalizer=f=180:t=q:w=1.0:g=1.2"
        )
        encode_mp3(duck_wav, Path(args.out).resolve(), af_duck)
        print(f"Wrote ducked BGM: {Path(args.out).resolve()}")


if __name__ == "__main__":
    main()

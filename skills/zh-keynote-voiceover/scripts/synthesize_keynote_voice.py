#!/usr/bin/env python3
"""
Synthesize "Official Keynote" Chinese / bilingual voiceover MP3 files via edge-tts
with sentence-level dynamic pacing, WordBoundary-exact trimming, director-timed
breath pauses, FFmpeg voice mastering, and aligned JSON / TypeScript subtitle manifests.

Usage:
  uv run --with edge-tts python3 synthesize_keynote_voice.py \
    --script script.json \
    --audio-dir public/audio \
    --manifest-json public/audio/manifest.json \
    --manifest-ts src/data/audioManifest.ts
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import edge_tts

PRESETS: dict[str, dict[str, Any]] = {
    "official-keynote": {
        "voice": "zh-CN-XiaoxiaoNeural",
        "roles": {
            "listing": {"rate": "+17%", "pitch": "+0Hz", "pause_ms": 380},
            "standard": {"rate": "+14%", "pitch": "+0Hz", "pause_ms": 340},
            "metric": {"rate": "+9%", "pitch": "+0Hz", "pause_ms": 360},
            "reveal": {"rate": "+7%", "pitch": "+0Hz", "pause_ms": 360},
            "outro": {"rate": "+5%", "pitch": "+0Hz", "pause_ms": 180},
        },
        "master_filter": (
            "highpass=f=80,"
            "equalizer=f=210:t=q:w=1.1:g=1.4,"
            "equalizer=f=2800:t=q:w=1.3:g=0.6,"
            "equalizer=f=6500:t=q:w=1.8:g=-1.4,"
            "acompressor=threshold=-19dB:ratio=2.2:attack=15:release=160,"
            "loudnorm=I=-16:TP=-1.5:LRA=7.5"
        ),
    },
    "warm-narrative": {
        "voice": "zh-CN-XiaoxiaoNeural",
        "roles": {
            "listing": {"rate": "+12%", "pitch": "-1Hz", "pause_ms": 400},
            "standard": {"rate": "+8%", "pitch": "-1Hz", "pause_ms": 380},
            "metric": {"rate": "+5%", "pitch": "-1Hz", "pause_ms": 400},
            "reveal": {"rate": "+2%", "pitch": "-2Hz", "pause_ms": 420},
            "outro": {"rate": "+0%", "pitch": "-2Hz", "pause_ms": 220},
        },
        "master_filter": (
            "highpass=f=75,"
            "equalizer=f=190:t=q:w=1.0:g=2.0,"
            "equalizer=f=3200:t=q:w=1.4:g=-1.0,"
            "equalizer=f=6800:t=q:w=1.8:g=-1.6,"
            "acompressor=threshold=-20dB:ratio=2.0:attack=18:release=180,"
            "loudnorm=I=-16:TP=-1.5:LRA=8"
        ),
    },
    "brisk-demo": {
        "voice": "zh-CN-XiaoxiaoNeural",
        "roles": {
            "listing": {"rate": "+24%", "pitch": "+0Hz", "pause_ms": 280},
            "standard": {"rate": "+20%", "pitch": "+0Hz", "pause_ms": 260},
            "metric": {"rate": "+14%", "pitch": "+0Hz", "pause_ms": 300},
            "reveal": {"rate": "+12%", "pitch": "+0Hz", "pause_ms": 300},
            "outro": {"rate": "+10%", "pitch": "+0Hz", "pause_ms": 160},
        },
        "master_filter": (
            "highpass=f=85,"
            "equalizer=f=220:t=q:w=1.1:g=1.0,"
            "equalizer=f=3000:t=q:w=1.2:g=1.2,"
            "equalizer=f=6500:t=q:w=1.8:g=-1.2,"
            "acompressor=threshold=-18dB:ratio=2.4:attack=12:release=140,"
            "loudnorm=I=-16:TP=-1.5:LRA=7"
        ),
    },
}


@dataclass(frozen=True)
class SubtitleSpec:
    text: str
    highlight: Optional[str] = None


@dataclass(frozen=True)
class SentenceSpec:
    text: str
    rate: str
    pitch: str
    pause_after_ms: int
    chunks: list[SubtitleSpec]


@dataclass(frozen=True)
class SceneSpec:
    id: str
    title: str
    audio_delay_frames: int
    tail_pad_sec: float
    outro_extra_frames: int
    sentences: list[SentenceSpec]
    cinematic_title: Optional[str] = None
    cinematic_sub: Optional[str] = None


def strip_punct_and_space(text: str) -> str:
    out: list[str] = []
    for ch in text:
        if ch.isspace():
            continue
        cat = unicodedata.category(ch)
        if cat.startswith(("P", "S", "C", "Z")):
            continue
        out.append(ch)
    return "".join(out)


def probe_duration_sec(audio_path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    dur = float(result.stdout.strip())
    if dur <= 0:
        raise RuntimeError(f"Invalid audio duration {dur} for {audio_path}")
    return dur


def load_script(
    script_path: Path, voice_override: Optional[str], preset_override: Optional[str]
) -> tuple[dict[str, Any], list[SceneSpec]]:
    raw = json.loads(script_path.read_text(encoding="utf-8"))
    preset_name = preset_override or raw.get("preset") or "official-keynote"
    if preset_name not in PRESETS:
        raise ValueError(f"Unknown preset {preset_name!r}; choose from {sorted(PRESETS)}")
    preset = PRESETS[preset_name]

    voice = voice_override or raw.get("voice") or preset["voice"]
    fps = int(raw.get("fps", 30))
    bgm_file = raw.get("bgmFile", "audio/bgm_ducked.mp3")
    master_filter = raw.get("masterFilter") or preset["master_filter"]

    scenes: list[SceneSpec] = []
    for s_raw in raw["scenes"]:
        sentences: list[SentenceSpec] = []
        for sent_raw in s_raw["sentences"]:
            role = sent_raw.get("role", "standard")
            role_cfg = preset["roles"].get(role, preset["roles"]["standard"])
            rate = sent_raw.get("rate", role_cfg["rate"])
            pitch = sent_raw.get("pitch", role_cfg["pitch"])
            pause_ms = int(sent_raw.get("pauseAfterMs", role_cfg["pause_ms"]))

            raw_chunks = sent_raw.get("chunks")
            if raw_chunks:
                chunks = [
                    SubtitleSpec(text=c["text"], highlight=c.get("highlight"))
                    for c in raw_chunks
                ]
            else:
                chunks = [SubtitleSpec(text=sent_raw["text"])]

            sentences.append(
                SentenceSpec(
                    text=sent_raw["text"],
                    rate=rate,
                    pitch=pitch,
                    pause_after_ms=pause_ms,
                    chunks=chunks,
                )
            )

        scenes.append(
            SceneSpec(
                id=s_raw["id"],
                title=s_raw.get("title", s_raw["id"]),
                cinematic_title=s_raw.get("cinematicTitle"),
                cinematic_sub=s_raw.get("cinematicSub"),
                audio_delay_frames=int(s_raw.get("audioDelayFrames", 0)),
                tail_pad_sec=float(s_raw.get("tailPadSec", 0.35)),
                outro_extra_frames=int(s_raw.get("outroExtraFrames", 0)),
                sentences=sentences,
            )
        )

    meta = {
        "fps": fps,
        "voice": voice,
        "preset": preset_name,
        "bgmFile": bgm_file,
        "masterFilter": master_filter,
    }
    return meta, scenes


async def synth_sentence(
    sent: SentenceSpec, voice: str, tmp_dir: Path, idx: int
) -> tuple[Path, float, list[dict[str, Any]]]:
    joined_no_ws = "".join(c.text.replace(" ", "") for c in sent.chunks)
    expected_no_ws = sent.text.replace(" ", "")
    if joined_no_ws != expected_no_ws:
        raise ValueError(
            f"Sentence {idx} chunk mismatch:\n  chunks:   {joined_no_ws}\n  expected: {expected_no_ws}"
        )

    comm = edge_tts.Communicate(
        sent.text,
        voice=voice,
        rate=sent.rate,
        pitch=sent.pitch,
        boundary="WordBoundary",
    )

    audio_bytes = bytearray()
    word_boundaries: list[tuple[str, float, float]] = []

    async for chunk in comm.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            audio_bytes.extend(chunk["data"])
        elif ctype == "WordBoundary":
            start_sec = chunk["offset"] / 10_000_000.0
            end_sec = (chunk["offset"] + chunk["duration"]) / 10_000_000.0
            word_boundaries.append((chunk["text"], start_sec, end_sec))

    if not audio_bytes or not word_boundaries:
        raise RuntimeError(f"Sentence {idx}: empty audio or missing WordBoundary")

    raw_mp3 = tmp_dir / f"s{idx}_raw.mp3"
    raw_mp3.write_bytes(bytes(audio_bytes))
    raw_dur = probe_duration_sec(raw_mp3)

    wb_first = word_boundaries[0][1]
    wb_last = word_boundaries[-1][2]
    trim_start = max(0.0, wb_first - 0.025)
    trim_end = min(raw_dur, wb_last + 0.065)
    body_dur = max(0.08, trim_end - trim_start)
    pause_sec = sent.pause_after_ms / 1000.0

    clean_wav = tmp_dir / f"s{idx}_clean.wav"
    fade_out_st = max(0.0, body_dur - 0.018)
    af = (
        f"atrim=start={trim_start:.4f}:end={trim_end:.4f},"
        "asetpts=PTS-STARTPTS,"
        "afade=t=in:d=0.012,"
        f"afade=t=out:st={fade_out_st:.4f}:d=0.018,"
        f"apad=pad_dur={pause_sec:.4f}"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_mp3), "-af", af, "-ar", "44100", "-ac", "1", str(clean_wav)],
        check=True,
        capture_output=True,
        text=True,
    )
    seg_dur = probe_duration_sec(clean_wav)

    wb_concat = "".join(strip_punct_and_space(w[0]) for w in word_boundaries)
    spoken_concat = strip_punct_and_space(sent.text)
    if wb_concat != spoken_concat:
        raise RuntimeError(
            f"Sentence {idx} WordBoundary mismatch:\n  wb:     {wb_concat}\n  spoken: {spoken_concat}"
        )

    char_spans: list[tuple[float, float]] = []
    for wb_text, wb_start, wb_end in word_boundaries:
        clean_wb = strip_punct_and_space(wb_text)
        n = len(clean_wb)
        dur = max(0.01, wb_end - wb_start)
        for i in range(n):
            c_start = max(0.0, wb_start - trim_start + (i / n) * dur)
            c_end = max(c_start + 0.005, wb_start - trim_start + ((i + 1) / n) * dur)
            char_spans.append((c_start, c_end))

    sub_entries: list[dict[str, Any]] = []
    cursor = 0
    for spec in sent.chunks:
        if spec.highlight and spec.highlight not in spec.text:
            raise ValueError(f"highlight {spec.highlight!r} not in {spec.text!r}")
        m = len(strip_punct_and_space(spec.text))
        slice_spans = char_spans[cursor : cursor + m]
        cursor += m
        sub_entries.append(
            {
                "text": spec.text,
                "highlight": spec.highlight,
                "startSec": slice_spans[0][0],
                "endSec": slice_spans[-1][1],
            }
        )
    assert cursor == len(char_spans)
    return clean_wav, seg_dur, sub_entries


async def synthesize_scene(
    scene: SceneSpec,
    meta: dict[str, Any],
    audio_dir: Path,
    audio_url_prefix: str,
    timeline_start_frame: int,
) -> dict[str, Any]:
    fps = meta["fps"]
    out_mp3 = audio_dir / f"{scene.id}.mp3"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_dir = Path(tmpdir)
        wav_parts: list[Path] = []
        raw_subtitles: list[dict[str, Any]] = []
        offset_sec = 0.0

        for idx, sent in enumerate(scene.sentences):
            wav_p, seg_dur, sent_subs = await synth_sentence(sent, meta["voice"], tmp_dir, idx)
            wav_parts.append(wav_p)
            for sub in sent_subs:
                raw_subtitles.append(
                    {
                        "text": sub["text"],
                        "highlight": sub["highlight"],
                        "startSec": offset_sec + sub["startSec"],
                        "endSec": offset_sec + sub["endSec"],
                    }
                )
            offset_sec += seg_dur

        concat_list = tmp_dir / "list.txt"
        concat_list.write_text("\n".join(f"file '{p}'" for p in wav_parts), encoding="utf-8")
        merged_wav = tmp_dir / f"{scene.id}_merged.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(merged_wav)],
            check=True,
            capture_output=True,
            text=True,
        )
        merged_dur = probe_duration_sec(merged_wav)

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(merged_wav),
                "-af",
                meta["masterFilter"],
                "-codec:a",
                "libmp3lame",
                "-b:a",
                "192k",
                "-ar",
                "44100",
                "-ac",
                "1",
                str(out_mp3),
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    audio_dur = probe_duration_sec(out_mp3)
    scale = audio_dur / merged_dur if merged_dur > 0 else 1.0
    delay_sec = scene.audio_delay_frames / fps

    subtitles: list[dict[str, Any]] = []
    for i, sub in enumerate(raw_subtitles):
        start_s = delay_sec + (0.0 if i == 0 else sub["startSec"] * scale)
        if i < len(raw_subtitles) - 1:
            next_start = delay_sec + raw_subtitles[i + 1]["startSec"] * scale
            end_s = min(next_start, delay_sec + sub["endSec"] * scale + 0.30)
            if next_start - end_s < 0.16:
                end_s = next_start
        else:
            end_s = delay_sec + min(audio_dur, sub["endSec"] * scale + 0.24)

        start_r = round(start_s, 3)
        end_r = round(end_s, 3)
        if i > 0 and start_r < subtitles[-1]["endSec"]:
            start_r = subtitles[-1]["endSec"]
        if end_r <= start_r:
            end_r = round(start_r + 0.1, 3)

        item: dict[str, Any] = {
            "startSec": start_r,
            "endSec": end_r,
            "text": sub["text"],
        }
        if sub["highlight"]:
            item["highlight"] = sub["highlight"]
        subtitles.append(item)

    spoken_plus_pad_frames = math.ceil((audio_dur + scene.tail_pad_sec) * fps)
    duration_frames = scene.audio_delay_frames + spoken_plus_pad_frames + scene.outro_extra_frames
    duration_sec = round(duration_frames / fps, 3)

    timeline_start_sec = round(timeline_start_frame / fps, 3)
    first_word_sec = raw_subtitles[0]["startSec"] * scale
    last_word_sec = min(audio_dur, raw_subtitles[-1]["endSec"] * scale + 0.08)
    voice_start_sec = round(timeline_start_sec + delay_sec + first_word_sec, 3)
    voice_end_sec = round(timeline_start_sec + delay_sec + last_word_sec, 3)

    prefix = audio_url_prefix.strip("/")
    audio_rel = f"{prefix}/{scene.id}.mp3" if prefix else f"{scene.id}.mp3"

    entry: dict[str, Any] = {
        "id": scene.id,
        "title": scene.title,
        "audioFile": audio_rel,
        "audioDelayFrames": scene.audio_delay_frames,
        "audioDelaySec": round(delay_sec, 3),
        "audioDurationSec": round(audio_dur, 3),
        "tailPadSec": scene.tail_pad_sec,
        "durationSec": duration_sec,
        "durationFrames": duration_frames,
        "timelineStartFrame": timeline_start_frame,
        "timelineStartSec": timeline_start_sec,
        "voiceStartSec": voice_start_sec,
        "voiceEndSec": voice_end_sec,
        "subtitles": subtitles,
    }
    if scene.cinematic_title:
        entry["cinematicTitle"] = scene.cinematic_title
    if scene.cinematic_sub:
        entry["cinematicSub"] = scene.cinematic_sub
    return entry


def write_manifest_ts(ts_path: Path, manifest_obj: dict[str, Any]) -> None:
    ts_path.parent.mkdir(parents=True, exist_ok=True)
    fps = manifest_obj["fps"]
    total_frames = manifest_obj["totalDurationFrames"]
    total_sec = manifest_obj["totalDurationSec"]
    bgm_file = manifest_obj["bgmFile"]
    scenes = manifest_obj["scenes"]

    lines = [
        "// Auto-generated by zh-keynote-voiceover/scripts/synthesize_keynote_voice.py",
        "",
        "export interface SubtitleCue {",
        "  startSec: number;",
        "  endSec: number;",
        "  text: string;",
        "  highlight?: string;",
        "}",
        "",
        "export interface SceneAudio {",
        "  id: string;",
        "  title: string;",
        "  cinematicTitle?: string;",
        "  cinematicSub?: string;",
        "  audioFile: string;",
        "  audioDelayFrames: number;",
        "  audioDelaySec: number;",
        "  audioDurationSec: number;",
        "  tailPadSec: number;",
        "  durationSec: number;",
        "  durationFrames: number;",
        "  timelineStartFrame: number;",
        "  timelineStartSec: number;",
        "  voiceStartSec: number;",
        "  voiceEndSec: number;",
        "  subtitles: SubtitleCue[];",
        "}",
        "",
        f"export const VIDEO_FPS = {fps} as const;",
        f"export const TOTAL_DURATION_FRAMES = {total_frames} as const;",
        f"export const TOTAL_DURATION_SEC = {total_sec} as const;",
        f'export const BGM_DUCKED_FILE = "{bgm_file}" as const;',
        "",
        "export const AUDIO_MANIFEST: SceneAudio[] = "
        + json.dumps(scenes, ensure_ascii=False, indent=2)
        + ";",
        "",
        "export const SCENE_AUDIO: Record<string, SceneAudio> = Object.fromEntries(",
        "  AUDIO_MANIFEST.map((scene) => [scene.id, scene])",
        ");",
        "",
    ]
    ts_path.write_text("\n".join(lines), encoding="utf-8")


async def run(args: argparse.Namespace) -> None:
    script_path = Path(args.script).resolve()
    audio_dir = Path(args.audio_dir).resolve()
    audio_dir.mkdir(parents=True, exist_ok=True)

    meta, scenes = load_script(script_path, args.voice, args.preset)
    scenes_data: list[dict[str, Any]] = []
    cursor_frame = 0

    for scene in scenes:
        print(f"[{meta['preset']}] Synthesizing {scene.id} ({scene.title}) with {meta['voice']}...")
        data = await synthesize_scene(scene, meta, audio_dir, args.audio_url_prefix, cursor_frame)
        scenes_data.append(data)
        cursor_frame += data["durationFrames"]
        print(
            f"  -> {scene.id}.mp3: spoken={data['audioDurationSec']}s, "
            f"total={data['durationSec']}s ({data['durationFrames']}f)"
        )
        for sub in data["subtitles"]:
            print(f"     [{sub['startSec']:6.2f}..{sub['endSec']:6.2f}] {sub['text']}")

    total_frames = sum(s["durationFrames"] for s in scenes_data)
    total_sec = round(total_frames / meta["fps"], 3)

    manifest_obj = {
        "fps": meta["fps"],
        "voice": meta["voice"],
        "preset": meta["preset"],
        "bgmFile": meta["bgmFile"],
        "totalDurationFrames": total_frames,
        "totalDurationSec": total_sec,
        "scenes": scenes_data,
    }

    if args.manifest_json:
        j_path = Path(args.manifest_json).resolve()
        j_path.parent.mkdir(parents=True, exist_ok=True)
        j_path.write_text(json.dumps(manifest_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote JSON manifest: {j_path}")

    if args.manifest_ts:
        t_path = Path(args.manifest_ts).resolve()
        write_manifest_ts(t_path, manifest_obj)
        print(f"Wrote TS manifest:   {t_path}")

    print(f"\nDone! Total runtime: {total_sec}s ({total_frames} frames @ {meta['fps']}fps)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize Official Keynote Chinese voiceover + manifests.")
    parser.add_argument("--script", required=True, help="Path to input script.json")
    parser.add_argument("--audio-dir", required=True, help="Output directory for per-scene MP3 files")
    parser.add_argument("--audio-url-prefix", default="audio", help="Relative URL prefix recorded in manifest")
    parser.add_argument("--manifest-json", default="", help="Output JSON manifest path (for generate_ducked_bgm.py)")
    parser.add_argument("--manifest-ts", default="", help="Optional output TypeScript manifest path (for Remotion)")
    parser.add_argument("--voice", default=None, help="Override edge-tts voice (e.g. zh-CN-XiaoxiaoNeural)")
    parser.add_argument(
        "--preset",
        default=None,
        choices=sorted(PRESETS.keys()),
        help="Voice pacing & mastering preset (default: official-keynote)",
    )
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()

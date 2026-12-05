"""Turn one take of demo_video.py into a single MP4 with picture and sound.

Run from the repo root:  .venv/Scripts/python src/scripts/demo_video_join.py <take folder> [output.mp4]

The picture comes from `frames/` with the time each frame was drawn. The sound is mixed
here: the robot's lines at the moments the page played them (cut where the page cut them),
the guest's lines where the typing starts, and the interface tones rebuilt from the notes
the page made. Needs a full ffmpeg: on PATH, or the imageio-ffmpeg package. numpy is a
dev-only install as well.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

RATE = 44100
FPS = 30
FADE = int(RATE * 0.03)
TONE_PEAK = 0.09


def ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
    except ImportError:
        raise SystemExit("ffmpeg is missing: put it on PATH or pip install imageio-ffmpeg") from None
    return imageio_ffmpeg.get_ffmpeg_exe()


def decode(tool: str, path: Path) -> np.ndarray:
    raw = subprocess.run([tool, "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(RATE), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def tone(pitch: float, length: float) -> np.ndarray:
    """One interface tone as the page plays it: a triangle wave with a fast rise and a long fall."""
    t = np.arange(int(RATE * (length + 0.02))) / RATE
    wave_form = 2 * np.abs(2 * ((t * pitch) % 1) - 1) - 1
    rise = 0.0001 * (TONE_PEAK / 0.0001) ** np.clip(t / 0.012, 0, 1)
    fall = TONE_PEAK * (0.0001 / TONE_PEAK) ** np.clip((t - 0.012) / max(length - 0.012, 0.001), 0, 1)
    return (wave_form * np.where(t < 0.012, rise, fall)).astype(np.float32)


def lay(track: np.ndarray, sound: np.ndarray, at_ms: float) -> None:
    start = int(at_ms / 1000 * RATE)
    if start < 0:
        sound, start = sound[-start:], 0
    sound = sound[: max(0, len(track) - start)]
    track[start:start + len(sound)] += sound


def robot_lines(timeline: dict) -> list[tuple[str, float, float | None]]:
    """Each line the page played: clip file, start time, and where the page cut it short."""
    lines, playing = [], None
    for event in timeline["events"]:
        if event["kind"] == "playing":
            playing = [timeline["clips"].get(event["what"]), event["wall"] - event["extra"] * 1000, None]
            lines.append(playing)
        elif event["kind"] == "pause" and playing is not None:
            playing[2] = event["wall"]
            playing = None
        elif event["kind"] == "ended":
            playing = None
    return [tuple(line) for line in lines if line[0]]


def sound_track(tool: str, take: Path, timeline: dict) -> np.ndarray:
    zero = timeline["frames"][0]
    track = np.zeros(int((timeline["frames"][-1] - zero) / 1000 * RATE) + RATE, dtype=np.float32)
    for name, start, cut in robot_lines(timeline):
        sound = decode(tool, take / "clips" / name)
        if cut is not None and (cut - start) / 1000 * RATE < len(sound) - FADE:
            sound = sound[: max(FADE, int((cut - start) / 1000 * RATE))]
            sound[-FADE:] *= np.linspace(1, 0, FADE, dtype=np.float32)
        lay(track, sound, start - zero)
    for event in timeline["events"]:
        if event["kind"] == "guest" and event["what"]:
            lay(track, decode(tool, Path(event["what"])), event["wall"] - zero)
        elif event["kind"] == "tone":
            lay(track, tone(float(event["what"]), event["extra"]), event["wall"] - zero)
    peak = float(np.abs(track).max())
    return track / peak * 0.97 if peak > 0.97 else track


def main() -> int:
    take = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else take / "walkthrough.mp4"
    tool = ffmpeg()
    timeline = json.loads((take / "timeline.json").read_text(encoding="utf-8"))
    stamps = timeline["frames"]
    listing = take / "frames.txt"
    with listing.open("w", encoding="utf-8") as file:
        for number, (now, then) in enumerate(zip(stamps, stamps[1:] + [stamps[-1] + 1000 / FPS]), start=1):
            file.write(f"file 'frames/{number:06d}.jpg'\nduration {max(then - now, 1) / 1000:.4f}\n")
        file.write(f"file 'frames/{len(stamps):06d}.jpg'\n")
    track = sound_track(tool, take, timeline)
    with wave.open(str(take / "sound.wav"), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((np.clip(track, -1, 1) * 32767).astype(np.int16).tobytes())
    subprocess.run([tool, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(take / "sound.wav"),
                    "-vf", f"fps={FPS},scale=in_range=pc:out_range=tv,format=yuv420p", "-color_range", "tv", "-c:v", "libx264", "-crf", "17", "-preset", "slow",
                    "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out)], check=True, cwd=take)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

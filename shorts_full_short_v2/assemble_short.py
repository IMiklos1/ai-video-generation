"""Assemble 12-14 locally generated Wan clips into a narrated, captioned Short.

Requires FFmpeg/FFprobe (already installed on user's Windows PC).
Creates offline SAPI narration on Windows if --voice is omitted.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True,
    )
    value = float(result.stdout.strip())
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"Invalid audio/video duration: {path}")
    return value


def ass_time(seconds: float) -> str:
    cs = int(round(seconds * 100))
    hours, cs = divmod(cs, 360000)
    minutes, cs = divmod(cs, 6000)
    secs, cs = divmod(cs, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def captions_from_narration(text: str, audio_seconds: float) -> list[tuple[float, float, str]]:
    """Word-weighted approximation, not forced alignment to actual speech."""
    words = text.split()
    if not words:
        raise ValueError("The narration script is empty")
    chunks: list[list[str]] = []
    current: list[str] = []
    for word in words:
        current.append(word)
        if len(current) >= 6 or (len(current) >= 3 and word.endswith((".", "?", "!", ":"))):
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)
    weights = [sum(max(2, len(re.sub(r"[^A-Za-z0-9]", "", w))) for w in chunk)
               for chunk in chunks]
    total = sum(weights)
    elapsed = 0.0
    result = []
    for i, (chunk, weight) in enumerate(zip(chunks, weights)):
        end = audio_seconds if i == len(chunks) - 1 else elapsed + audio_seconds * weight / total
        result.append((elapsed, end, " ".join(chunk)))
        elapsed = end
    return result


def make_ass(captions: list[tuple[float, float, str]]) -> str:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,68,&H00FFFFFF,&H0000FFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,5,1,2,80,80,285,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for start, end, caption in captions:
        safe = caption.replace("{", "(").replace("}", ")").replace("\\", "")
        # Keep a caption around 2 lines, away from YouTube's bottom UI controls.
        words, rows, row = safe.split(), [], []
        for word in words:
            if row and len(" ".join(row + [word])) > 24:
                rows.append(" ".join(row))
                row = []
            row.append(word)
        if row:
            rows.append(" ".join(row))
        text = r"\N".join(rows)
        lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{text}")
    return header + "\n".join(lines) + "\n"


def concat_entry(path: Path) -> str:
    # FFmpeg concat demuxer single-quote escaping; use forward slashes on Windows.
    value = path.resolve().as_posix().replace("'", "'\\''")
    return f"file '{value}'"


def prepare_audio(project: dict, project_path: Path, build: Path,
                  voice_override: str | None) -> Path:
    if voice_override:
        path = Path(voice_override).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Voice file not found: {path}")
        return path
    wav = build / "narration.wav"
    script = build / "narration.txt"
    script.write_text(project["narration"], encoding="utf-8")
    powershell = shutil.which("powershell.exe") or shutil.which("powershell")
    if not powershell:
        raise RuntimeError("Windows PowerShell not found. Provide an existing WAV using --voice")
    subprocess.run(
        [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(ROOT / "tts_windows.ps1"), "-TextFile", str(script),
         "-OutputFile", str(wav), "-Rate", str(project.get("tts_rate", 1))],
        check=True,
    )
    return wav


def assemble(project_path: Path, voice_override: str | None = None,
             demo_clip: str | None = None, music_override: str | None = None,
             output_override: str | None = None) -> Path:
    project_path = project_path.resolve()
    project = json.loads(project_path.read_text(encoding="utf-8"))
    if not project.get("id") or not project.get("narration") or not project.get("scenes"):
        raise ValueError("Project requires id, narration, and scenes")
    project_root = project_path.parent
    build = project_root / "build" / project["id"]
    build.mkdir(parents=True, exist_ok=True)
    voice_path = prepare_audio(project, project_path, build, voice_override)
    voice_seconds = duration(voice_path)
    if not 20 <= voice_seconds <= 30:
        raise ValueError(
            f"Narration is {voice_seconds:.1f}s, outside our 20-30s target. "
            "Adjust narration text or tts_rate, or provide a different --voice."
        )

    clips = []
    if demo_clip:
        fallback = Path(demo_clip).resolve()
        if not fallback.is_file():
            raise FileNotFoundError(f"Demo clip not found: {fallback}")
    else:
        fallback = None
    for scene in project["scenes"]:
        clip = fallback or (project_root / "clips" / f"{scene['id']}.mp4")
        if not clip.is_file():
            raise FileNotFoundError(
                f"Missing {clip}. Generate each scene with batch_render.py, "
                "or use --demo-clip to test editing with one existing clip."
            )
        clips.append(clip)
    clip_durations = [duration(p) for p in clips]
    total_video = sum(clip_durations)
    if total_video < voice_seconds + 0.05:
        raise ValueError(
            f"Clips total {total_video:.1f}s but narration is {voice_seconds:.1f}s. "
            "Add more 2-second shots; do not cut the spoken sentence abruptly."
        )
    target_seconds = min(total_video, voice_seconds + 0.55)

    (build / "concat.txt").write_text(
        "\n".join(concat_entry(path) for path in clips) + "\n", encoding="utf-8"
    )
    captions = captions_from_narration(project["narration"], voice_seconds)
    (build / "captions.ass").write_text(make_ass(captions), encoding="utf-8")

    output = Path(output_override).resolve() if output_override else (
        project_root / "renders" / f"{project['id']}.mp4"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
               "-f", "concat", "-safe", "0", "-i", "concat.txt",
               "-i", str(voice_path)]
    if music_override:
        music = Path(music_override).resolve()
        if not music.is_file():
            raise FileNotFoundError(f"Music file not found: {music}")
        command += ["-stream_loop", "-1", "-i", str(music)]
    video_filter = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,setsar=1,ass=captions.ass[v]"
    )
    if music_override:
        audio_filter = (
            "[1:a]volume=1[voice];[2:a]volume=0.08[music];"
            "[voice][music]amix=inputs=2:duration=first:dropout_transition=0,apad[a]"
        )
    else:
        audio_filter = "[1:a]apad[a]"
    command += [
        "-filter_complex", video_filter + ";" + audio_filter,
        "-map", "[v]", "-map", "[a]", "-t", f"{target_seconds:.3f}",
        "-r", "24", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output),
    ]
    print(f"Rendering {target_seconds:.1f}s vertical Short ({len(clips)} clips, {voice_seconds:.1f}s narration)")
    subprocess.run(command, cwd=build, check=True)
    print(f"Ready for human review: {output}")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Assemble a full 20-30s narrated YouTube Short")
    parser.add_argument("--project", default=str(ROOT / "project_saturn.json"))
    parser.add_argument("--voice", help="Existing local WAV/MP3 narration (skip Windows SAPI)")
    parser.add_argument("--demo-clip", help="Repeat this one clip for an EDITOR TEST ONLY")
    parser.add_argument("--music", help="Optional licensed MP3/WAV background music")
    parser.add_argument("--output", help="Output MP4 path")
    args = parser.parse_args()
    assemble(Path(args.project), args.voice, args.demo_clip, args.music, args.output)

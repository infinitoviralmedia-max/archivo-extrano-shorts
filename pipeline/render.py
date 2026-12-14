"""Ensambla el short vertical: clips + voz + música + subtítulos palabra por palabra + gancho en pantalla."""
import random
import subprocess
from pathlib import Path

from . import config

W, H, FPS = config.WIDTH, config.HEIGHT, config.FPS


def _run(cmd, cwd=None):
    subprocess.run(cmd, check=True, cwd=cwd)


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def scene_durations(starts: list[float], total: float) -> list[float]:
    ends = starts[1:] + [total]
    return [max(0.8, e - s) for s, e in zip(starts, ends)]


def _segment(clip: Path, dur: float, out: Path, idx: int):
    # recorte "cover" a 9:16, leve zoom lento, un poco más oscuro para que resalte el texto
    zoom_dir = 1 if idx % 2 == 0 else -1
    z = f"1.06+{0.04 * zoom_dir}*t/{dur:.2f}"
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"scale=w='trunc({W}*({z})/2)*2':h=-2:eval=frame,crop={W}:{H},"
          f"eq=brightness=-0.06:saturation=0.85,fps={FPS},format=yuv420p")
    _run(["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-i", str(clip), "-t", f"{dur:.3f}",
          "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), str(out)])


def _ts(t: float) -> str:
    h, rem = divmod(max(t, 0), 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _chunks(words, max_words=3, max_chars=16):
    chunk = []
    for w in words:
        if chunk and (len(chunk) >= max_words or len(" ".join(x["w"] for x in chunk + [w])) > max_chars):
            yield chunk
            chunk = []
        chunk.append(w)
        if w["w"][-1:] in ".?!,;:":
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def build_ass(words, hook_text: str, total: float, path: Path):
    font = config.FONT_NAME
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},96,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,1,0,1,7,3,5,60,60,0,1
Style: Hook,{font},110,&H00FFFFFF,&H00FFFFFF,&H001010C8,&H00000000,-1,0,0,0,100,100,2,0,3,22,0,8,60,60,330,1
Style: Brand,{font},38,&H80FFFFFF,&H80FFFFFF,&H80000000,&H00000000,-1,0,0,0,100,100,3,0,1,2,0,2,60,60,90,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    yellow = r"{\c&H00E1FF&}"
    white = r"{\c&HFFFFFF&}"
    for ch in _chunks(words):
        texts = [x["w"].upper() for x in ch]
        c_end = ch[-1]["end"] + 0.08
        for i, w in enumerate(ch):
            start = w["start"]
            end = ch[i + 1]["start"] if i + 1 < len(ch) else c_end
            line = " ".join((yellow + t + white) if j == i else t for j, t in enumerate(texts))
            pop = r"{\fscx112\fscy112\t(0,90,\fscx100\fscy100)}" if i == 0 else ""
            ev.append(f"Dialogue: 1,{_ts(start)},{_ts(end)},Sub,,0,0,0,,{{\\pos({W // 2},{int(H * 0.62)})}}{pop}{line}")
    if hook_text:
        ev.append(f"Dialogue: 2,{_ts(0)},{_ts(min(2.6, total))},Hook,,0,0,0,,"
                  r"{\fad(0,250)\fscx120\fscy120\t(0,150,\fscx100\fscy100)}" + hook_text.upper())
    ev.append(f"Dialogue: 0,{_ts(0)},{_ts(total)},Brand,,0,0,0,,{config.CHANNEL_NAME.upper()}")
    path.write_text(header + "\n".join(ev) + "\n", encoding="utf-8")


def _music() -> Path | None:
    tracks = [p for p in config.MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav", ".ogg")]
    return random.choice(tracks) if tracks else None


def render(clips, durations, voice: Path, words, hook_text: str, workdir: Path, out: Path) -> Path:
    total = min(sum(durations), config.MAX_SECONDS)
    segs = []
    for i, (c, d) in enumerate(zip(clips, durations)):
        seg = workdir / f"seg_{i:02d}.mp4"
        _segment(c, d, seg, i)
        segs.append(seg)
    (workdir / "concat.txt").write_text("".join(f"file '{s.name}'\n" for s in segs))
    _run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "concat.txt",
          "-c", "copy", "visual.mp4"], cwd=workdir)

    build_ass(words, hook_text, total, workdir / "subs.ass")
    fonts_dir = config.ASSETS_DIR.resolve()

    music = _music()
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", "visual.mp4", "-i", str(voice.resolve())]
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music.resolve())]
        afilter = (f"[1:a]volume=1.0,apad[v];[2:a]volume={config.MUSIC_VOLUME}[m];"
                   f"[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    else:
        afilter = "[1:a]apad,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    cmd += ["-filter_complex", f"[0:v]subtitles=subs.ass:fontsdir='{fonts_dir}'[vout];{afilter}",
            "-map", "[vout]", "-map", "[a]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M",
            "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p", "-r", str(FPS), "-g", str(FPS * 2),
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(out.resolve())]
    _run(cmd, cwd=workdir)
    return out

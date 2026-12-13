"""Narración con edge-tts (voces neurales de Microsoft, gratis) + tiempos por palabra para subtítulos."""
import asyncio
import json
import subprocess
from pathlib import Path

from . import config


async def _synth(text: str, mp3: Path):
    import edge_tts

    kwargs = dict(rate=config.TTS_RATE, pitch=config.TTS_PITCH)
    try:
        comm = edge_tts.Communicate(text, config.TTS_VOICE, boundary="WordBoundary", **kwargs)
    except TypeError:  # versiones < 7
        comm = edge_tts.Communicate(text, config.TTS_VOICE, **kwargs)
    words = []
    with open(mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append({"w": chunk["text"], "start": start, "end": start + chunk["duration"] / 1e7})
    return words


def narrate(scenes: list[dict], workdir: Path) -> tuple[Path, list[dict], list[float]]:
    """Devuelve (audio, palabras con tiempos, hora de inicio de cada escena)."""
    text = " ".join(s["narration"].strip() for s in scenes)
    mp3 = workdir / "voice.mp3"
    words = asyncio.run(_synth(text, mp3))
    if not words:
        raise RuntimeError("edge-tts no devolvió tiempos por palabra")
    return mp3, words, scene_starts(scenes, words)


def scene_starts(scenes, words):
    """Asigna a cada escena el instante de su primera palabra."""
    starts, i = [], 0
    for s in scenes:
        starts.append(words[min(i, len(words) - 1)]["start"] if i < len(words) else words[-1]["end"])
        i += len(s["narration"].split())
    starts[0] = 0.0
    return starts


def fake_narration(scenes, workdir: Path, wps: float = 2.6):
    """Modo prueba sin internet: audio de silencio + tiempos estimados."""
    words, t = [], 0.3
    for s in scenes:
        for w in s["narration"].split():
            d = 0.12 + 0.055 * len(w)
            words.append({"w": w, "start": t, "end": t + d})
            t += d + 0.06
        t += 0.25
    dur = t + 0.5
    mp3 = workdir / "voice.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=110:duration={dur}", "-af", "volume=0.05", str(mp3)], check=True)
    return mp3, words, scene_starts(scenes, words)

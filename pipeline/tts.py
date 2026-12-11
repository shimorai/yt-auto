"""音声生成: 台本の各シーンを読み上げ音声(mp3/wav)にする。

使い方: python pipeline/tts.py [--engine edge|espeak]
edge: Microsoft Edge の音声(無料・高品質、ネット接続が必要)
espeak: オフラインのテスト用(品質は低い)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import day_dir, load_config, read_json, require, write_json  # noqa: E402


def duration(path: Path) -> float:
    out = subprocess.run(
        [require("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    )
    return float(json.loads(out.stdout)["format"]["duration"])


async def edge_tts(text: str, out: Path, voice: str, rate: str) -> None:
    import edge_tts

    await edge_tts.Communicate(text, voice, rate=rate).save(str(out))


def espeak(text: str, out: Path) -> None:
    subprocess.run([require("espeak-ng"), "-v", "ja", "-s", "420", "-w", str(out), text], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["edge", "espeak"])
    args = ap.parse_args()
    cfg = load_config()
    engine = args.engine or cfg["tts"]["engine"]

    d = day_dir()
    script = read_json(d / "script.json")
    audio_dir = d / "audio"
    audio_dir.mkdir(exist_ok=True)
    result = []
    for i, scene in enumerate(script["scenes"]):
        if engine == "edge":
            out = audio_dir / f"scene{i:02d}.mp3"
            asyncio.run(edge_tts(scene["text"], out, cfg["tts"]["voice"], cfg["tts"]["rate"]))
        else:
            out = audio_dir / f"scene{i:02d}.wav"
            espeak(scene["text"], out)
        result.append({"file": out.name, "seconds": round(duration(out), 3)})
    write_json(d / "audio.json", {"engine": engine, "scenes": result})
    total = sum(r["seconds"] for r in result)
    print(f"音声 {len(result)} 本、合計 {total:.1f} 秒")
    if total > cfg["video"]["max_seconds"]:
        sys.exit(f"音声が {cfg['video']['max_seconds']} 秒を超えました。台本を短くしてください。")


if __name__ == "__main__":
    main()

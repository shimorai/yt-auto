"""完成動画のチェック: 長さ・解像度・音声の有無を確かめる。

使い方: python pipeline/qa.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import day_dir, load_config, require  # noqa: E402


def main() -> None:
    cfg = load_config()
    d = day_dir()
    video = d / "video.mp4"
    if not video.exists():
        sys.exit("video.mp4 がありません")
    info = json.loads(subprocess.run(
        [require("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
        capture_output=True, text=True, check=True).stdout)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    problems = []
    if not v or (v["width"], v["height"]) != (cfg["video"]["width"], cfg["video"]["height"]):
        problems.append("解像度が 1080x1920 ではありません")
    if not a:
        problems.append("音声がありません")
    if not 10 <= dur <= 60:
        problems.append(f"長さ {dur:.1f} 秒(ショートは60秒以内)")
    if not (d / "thumbnail.png").exists():
        problems.append("サムネイルがありません")
    if problems:
        print("QA NG:", *problems, sep="\n - ")
        sys.exit(1)
    print(f"QA OK: {v['width']}x{v['height']}, {dur:.1f}秒")


if __name__ == "__main__":
    main()

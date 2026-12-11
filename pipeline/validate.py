"""台本チェック: data/<日付>/script.json の形と長さを確かめる。

使い方: python pipeline/validate.py
問題があれば内容を表示して終了コード1で終わる。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import day_dir, load_config, read_json  # noqa: E402

# 日本語ナレーションはおよそ1秒あたり7〜8文字(速度+15%)
CHARS_PER_SEC = 7.5
BANNED = ["絶対儲かる", "必ず稼げる", "100%", "衝撃の真実"]


def check(script: dict, cfg: dict) -> list[str]:
    errs = []
    for key in ("title", "description", "scenes", "source_links"):
        if not script.get(key):
            errs.append(f"{key} がありません")
    if errs:
        return errs
    title = script["title"]
    if len(title) > 90:
        errs.append(f"タイトルが長すぎます({len(title)}文字、90文字まで)")
    scenes = script["scenes"]
    if not 3 <= len(scenes) <= 9:
        errs.append(f"シーン数は3〜9にしてください(今は{len(scenes)})")
    for i, s in enumerate(scenes, 1):
        if not s.get("text") or not s.get("caption"):
            errs.append(f"シーン{i}: text と caption が必要です")
        if len(s.get("caption", "")) > 22:
            errs.append(f"シーン{i}: caption が長すぎます(22文字まで)")
    chars = sum(len(s.get("text", "")) for s in scenes)
    est = chars / CHARS_PER_SEC
    if est > cfg["video"]["max_seconds"]:
        errs.append(f"ナレーションが長すぎます(約{est:.0f}秒、{cfg['video']['max_seconds']}秒まで)。{chars}文字→{int(cfg['video']['max_seconds'] * CHARS_PER_SEC)}文字以内に")
    blob = title + script["description"] + "".join(s.get("text", "") for s in scenes)
    for w in BANNED:
        if w in blob:
            errs.append(f"誇張表現「{w}」は使わないでください")
    if not all(str(u).startswith("http") for u in script["source_links"]):
        errs.append("source_links はURLのリストにしてください")
    return errs


def main() -> None:
    path = day_dir() / "script.json"
    script = read_json(path)
    if script is None:
        sys.exit(f"{path} がありません")
    errs = check(script, load_config())
    if errs:
        print("台本の問題:")
        for e in errs:
            print(" -", e)
        sys.exit(1)
    print("台本OK:", script["title"])


if __name__ == "__main__":
    main()

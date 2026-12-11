"""Shared helpers: paths, config, per-day working folders."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("YT_AUTO_DATA", ROOT / "data"))
SECRETS = Path(os.environ.get("YT_AUTO_SECRETS", ROOT / "secrets"))
PLAYBOOK = Path(os.environ.get("YT_AUTO_PLAYBOOK", ROOT / "playbook.md"))
HISTORY = DATA / "videos.json"


def load_config() -> dict:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def today() -> str:
    return os.environ.get("YT_AUTO_DATE") or dt.date.today().isoformat()


def day_dir(date: str | None = None) -> Path:
    d = DATA / (date or today())
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_history() -> list[dict]:
    return read_json(HISTORY, [])


def save_history(items: list[dict]) -> None:
    write_json(HISTORY, items)


def find_font(cfg: dict) -> str:
    """Return a font file that can draw Japanese."""
    if cfg["video"].get("font"):
        return cfg["video"]["font"]
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
        "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
        "/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "C:/Windows/Fonts/meiryob.ttc",
        "C:/Windows/Fonts/YuGothB.ttc",
        "C:/Windows/Fonts/msgothic.ttc",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    raise SystemExit("日本語フォントが見つかりません。config.json の video.font にフォントファイルのパスを書いてください。")


def require(binary: str) -> str:
    path = shutil.which(binary)
    if not path:
        raise SystemExit(f"{binary} が見つかりません。インストールしてください。")
    return path

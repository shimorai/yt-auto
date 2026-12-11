"""動画生成・編集: 台本と音声から縦型ショート動画(1080x1920)とサムネイルを作る。

使い方: python pipeline/render.py
出力: data/<日付>/video.mp4, thumbnail.png
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, day_dir, find_font, load_config, read_json, require  # noqa: E402

SPLIT_RE = re.compile(r"(?<=[。！？!?、])")


def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def gradient(w: int, h: int, top: str, bottom: str) -> Image.Image:
    a, b = hex_rgb(top), hex_rgb(bottom)
    img = Image.new("RGB", (w, h))
    px = ImageDraw.Draw(img)
    for y in range(h):
        t = y / (h - 1)
        px.line([(0, y), (w, y)], fill=tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3)))
    return img


def wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if draw.textlength(cur + ch, font=font) > max_w and cur:
            # 句読点や閉じ括弧で行を始めない
            if ch in "、。，．！？」』）)":
                cur += ch
                continue
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def fit_caption(draw, fontfile, text, max_w, start):
    """見出しを2行以内・最後の行が1〜2文字だけにならない一番大きいサイズで組む。"""
    for size in range(start, 63, -4):
        font = ImageFont.truetype(fontfile, size)
        lines = wrap(draw, text, font, max_w)
        if len(lines) == 1 or (len(lines) == 2 and len(lines[-1]) >= 3):
            return font, lines
    # 収まらなければ真ん中で2行に分ける
    font = ImageFont.truetype(fontfile, 64)
    half = (len(text) + 1) // 2
    return font, wrap(draw, text[:half] + "\n" + text[half:], font, max_w)


def decorate(img: Image.Image, accent) -> Image.Image:
    """背景に光の円を置いて単調さを減らす。"""
    from PIL import ImageFilter

    w, h = img.size
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    dim = tuple(int(c * 0.35) for c in accent)
    g.ellipse([w * 0.55, h * 0.05, w * 1.25, h * 0.42], fill=dim)
    g.ellipse([-w * 0.3, h * 0.55, w * 0.45, h * 0.95], fill=tuple(int(c * 0.6) for c in dim))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    from PIL import ImageChops

    return ImageChops.add(img, glow)


def chunks(text: str, limit: int = 28) -> list[str]:
    """ナレーションを字幕1枚分ずつに分ける。"""
    parts = [p for p in SPLIT_RE.split(text) if p.strip()]
    out, cur = [], ""
    for p in parts:
        if cur and len(cur) + len(p) > limit:
            out.append(cur)
            cur = p
        else:
            cur += p
    if cur:
        out.append(cur)
    return out or [text]


def draw_centered(draw, lines, font, y, w, fill, spacing=1.25, stroke=0, stroke_fill=None):
    size = font.size
    for line in lines:
        lw = draw.textlength(line, font=font)
        draw.text(((w - lw) / 2, y), line, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
        y += int(size * spacing)
    return y


def frame(cfg, fontfile, base, scene, idx, total, subtitle, channel) -> Image.Image:
    v = cfg["video"]
    w, h = v["width"], v["height"]
    col = v["theme_colors"]
    img = base.copy()
    d = ImageDraw.Draw(img)
    accent, text = hex_rgb(col["accent"]), hex_rgb(col["text"])

    # 上部: チャンネル名と進捗バー
    f_small = ImageFont.truetype(fontfile, 44)
    d.text((70, 150), channel, font=f_small, fill=accent)
    bar_w = (w - 140) * (idx + 1) / total
    d.rounded_rectangle([70, 220, w - 70, 232], radius=6, fill=(60, 70, 110))
    d.rounded_rectangle([70, 220, 70 + bar_w, 232], radius=6, fill=accent)

    # 中央: 見出し(大きい文字)
    kind = scene.get("kind", "point")
    f_cap, lines = fit_caption(d, fontfile, scene["caption"], w - 160, 124 if kind == "hook" else 108)
    block_h = len(lines) * int(f_cap.size * 1.25)
    y = int(h * 0.36) - block_h // 2
    if kind != "hook":
        label = ImageFont.truetype(fontfile, 48)
        tag = "まとめ" if kind == "cta" else f"POINT {idx}"
        tw = d.textlength(tag, font=label)
        d.rounded_rectangle([(w - tw) / 2 - 30, y - 120, (w + tw) / 2 + 30, y - 40], radius=40, fill=accent)
        d.text(((w - tw) / 2, y - 112), tag, font=label, fill=hex_rgb(col["background_top"]))
    draw_centered(d, lines, f_cap, y, w, text, stroke=4, stroke_fill=(0, 0, 0))

    # 下部: 字幕(読み上げ中の文)
    f_sub = ImageFont.truetype(fontfile, 62)
    sub_lines = wrap(d, subtitle, f_sub, w - 180)
    sub_h = len(sub_lines) * int(f_sub.size * 1.3) + 60
    top = int(h * 0.70)
    d.rounded_rectangle([60, top - 30, w - 60, top - 30 + sub_h], radius=36, fill=(0, 0, 0))
    draw_centered(d, sub_lines, f_sub, top, w, (255, 255, 255), spacing=1.3)
    return img


def thumbnail(cfg, fontfile, text, channel, out: Path) -> None:
    w, h = 1280, 720
    col = cfg["video"]["theme_colors"]
    img = gradient(w, h, col["background_top"], col["background_bottom"])
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(fontfile, 110)
    lines = wrap(d, text, f, w - 120)[:3]
    y = (h - len(lines) * int(110 * 1.2)) // 2
    draw_centered(d, lines, f, y, w, hex_rgb(col["accent"]), spacing=1.2, stroke=6, stroke_fill=(0, 0, 0))
    d.text((40, h - 80), channel, font=ImageFont.truetype(fontfile, 44), fill=(255, 255, 255))
    img.save(out)


def main() -> None:
    cfg = load_config()
    ffmpeg = require("ffmpeg")
    fontfile = find_font(cfg)
    d = day_dir()
    script, audio = read_json(d / "script.json"), read_json(d / "audio.json")
    if not script or not audio:
        sys.exit("script.json と audio.json が必要です(tts.py を先に実行)")
    v = cfg["video"]
    channel = cfg["channel"]["name"]
    base = gradient(v["width"], v["height"], v["theme_colors"]["background_top"], v["theme_colors"]["background_bottom"])
    base = decorate(base, hex_rgb(v["theme_colors"]["accent"]))

    frames_dir = d / "frames"
    frames_dir.mkdir(exist_ok=True)
    for old in frames_dir.glob("*.png"):
        old.unlink()
    concat, n = [], 0
    scenes = script["scenes"]
    for i, (scene, a) in enumerate(zip(scenes, audio["scenes"])):
        subs = chunks(scene["text"])
        weights = [max(len(s), 1) for s in subs]
        for sub, wgt in zip(subs, weights):
            dur = a["seconds"] * wgt / sum(weights)
            path = frames_dir / f"f{n:03d}.png"
            frame(cfg, fontfile, base, scene, i, len(scenes), sub, channel).save(path)
            concat.append(f"file '{path.as_posix()}'\nduration {dur:.3f}")
            n += 1
    concat.append(f"file '{(frames_dir / f'f{n - 1:03d}.png').as_posix()}'")  # 最後のフレームの長さを確定させる
    (d / "frames.txt").write_text("\n".join(concat) + "\n", encoding="utf-8")

    alist = d / "audio.txt"
    alist.write_text("".join(f"file '{(d / 'audio' / a['file']).as_posix()}'\n" for a in audio["scenes"]), encoding="utf-8")
    narration = d / "narration.wav"
    subprocess.run([ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(alist),
                    "-ar", "44100", "-ac", "2", str(narration)], check=True)

    cmd = [ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(d / "frames.txt"), "-i", str(narration)]
    bgm = v.get("bgm")
    if bgm and (ROOT / bgm).exists():
        cmd += ["-stream_loop", "-1", "-i", str(ROOT / bgm),
                "-filter_complex", f"[2:a]volume={v['bgm_volume']}[b];[1:a][b]amix=inputs=2:duration=first[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    out = d / "video.mp4"
    cmd += ["-vf", f"fps={v['fps']},format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True)

    thumbnail(cfg, fontfile, script.get("thumbnail_text") or scenes[0]["caption"], channel, d / "thumbnail.png")
    print(f"動画を作成しました -> {out}")


if __name__ == "__main__":
    main()

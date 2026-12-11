"""投稿: 今日の動画を YouTube にアップロードし、data/videos.json に記録する。

使い方: python pipeline/upload.py [--privacy private|unlisted|public] [--dry-run]
公開範囲の既定値は config.json の youtube.privacy_status。
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import day_dir, load_config, load_history, read_json, save_history, today  # noqa: E402


def build_body(script: dict, cfg: dict, privacy: str) -> dict:
    yc = cfg["youtube"]
    title = script["title"]
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"
    sources = "\n".join(f"- {u}" for u in script["source_links"])
    description = f"{script['description']}\n\n参考:\n{sources}\n\n#Shorts #AI #テックニュース"
    tags = list(dict.fromkeys(yc["default_tags"] + script.get("tags", [])))
    return {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:30],
            "categoryId": yc["category_id"],
            "defaultLanguage": cfg["channel"]["language"],
            "defaultAudioLanguage": cfg["channel"]["language"],
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": yc["made_for_kids"],
            "containsSyntheticMedia": yc["contains_synthetic_media"],
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--privacy", choices=["private", "unlisted", "public"])
    ap.add_argument("--dry-run", action="store_true", help="アップロードせず送る内容だけ表示する")
    args = ap.parse_args()
    cfg = load_config()
    d = day_dir()
    script = read_json(d / "script.json")
    video = d / "video.mp4"
    if not script or not video.exists():
        sys.exit("script.json と video.mp4 が必要です")

    history = load_history()
    if any(v["date"] == today() and v.get("video_id") for v in history):
        sys.exit("今日の動画はもう投稿済みです(二重投稿防止)。")

    body = build_body(script, cfg, args.privacy or cfg["youtube"]["privacy_status"])
    if args.dry_run:
        import json
        print(json.dumps(body, ensure_ascii=False, indent=2))
        return

    from googleapiclient.http import MediaFileUpload
    from youtube import youtube

    yt = youtube()
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True))
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"アップロード中 {int(status.progress() * 100)}%")
    vid = resp["id"]
    thumb = d / "thumbnail.png"
    if thumb.exists():
        try:  # ショートでは使われないことがあり、未認証チャンネルでは失敗するので失敗しても続ける
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb))).execute()
        except Exception as e:  # noqa: BLE001
            print("サムネイル設定はスキップ:", e)

    history.append({
        "date": today(),
        "video_id": vid,
        "url": f"https://youtube.com/shorts/{vid}",
        "title": body["snippet"]["title"],
        "privacy": body["status"]["privacyStatus"],
        "topic": script.get("topic", ""),
        "hook": script["scenes"][0]["text"],
        "experiment": script.get("experiment", ""),
        "source_links": script["source_links"],
        "uploaded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    })
    save_history(history)
    print("投稿しました:", f"https://youtube.com/shorts/{vid}", f"({body['status']['privacyStatus']})")


if __name__ == "__main__":
    main()

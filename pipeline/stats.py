"""投稿後の分析用データ集め: 投稿済み動画の再生数・維持率などを取って data/stats.json に保存する。

使い方: python pipeline/stats.py [--fixture サンプル.json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, load_history, read_json, write_json  # noqa: E402

METRICS = "views,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained"


def fetch(history: list[dict]) -> list[dict]:
    from youtube import analytics, youtube

    ids = [v["video_id"] for v in history if v.get("video_id")][-50:]
    if not ids:
        return []
    yt = youtube()
    basic = {}
    for item in yt.videos().list(part="statistics,status", id=",".join(ids)).execute().get("items", []):
        s = item["statistics"]
        basic[item["id"]] = {
            "views": int(s.get("viewCount", 0)),
            "likes": int(s.get("likeCount", 0)),
            "comments": int(s.get("commentCount", 0)),
            "privacy": item["status"]["privacyStatus"],
        }

    detail = {}
    try:
        ya = analytics()
        start = min(v["date"] for v in history if v.get("video_id"))
        res = ya.reports().query(
            ids="channel==MINE", startDate=start, endDate=dt.date.today().isoformat(),
            metrics=METRICS, dimensions="video", filters=f"video=={','.join(ids)}", maxResults=50,
        ).execute()
        cols = [c["name"] for c in res.get("columnHeaders", [])]
        for row in res.get("rows", []):
            rec = dict(zip(cols, row))
            detail[rec.pop("video")] = rec
    except Exception as e:  # noqa: BLE001 アナリティクスは反映に1〜2日かかり、取れないこともある
        print("アナリティクスAPIは取得できませんでした:", e, file=sys.stderr)

    out = []
    for v in history:
        vid = v.get("video_id")
        if not vid:
            continue
        rec = {k: v.get(k) for k in ("date", "video_id", "title", "topic", "hook", "experiment")}
        rec.update(detail.get(vid, {}))  # 維持率など(反映が遅い)
        rec.update(basic.get(vid, {}))   # 再生数などはこちらの方が新しい
        out.append(rec)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture")
    args = ap.parse_args()
    rows = read_json(Path(args.fixture)) if args.fixture else fetch(load_history())
    write_json(DATA / "stats.json", {
        "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "videos": rows,
    })
    print(f"{len(rows)} 本の動画の数字を保存しました -> {DATA / 'stats.json'}")
    for r in rows[-10:]:
        print(f"{r['date']} views={r.get('views', '-')} 維持率={r.get('averageViewPercentage', '-')}% {r['title']}")


if __name__ == "__main__":
    main()

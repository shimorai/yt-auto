"""情報収集: RSS からAI・テック記事を集め、data/<日付>/research.json に保存する。

使い方: python pipeline/research.py [--fixture サンプル.json]
"""
from __future__ import annotations

import argparse
import calendar
import hashlib
import html
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import day_dir, load_config, load_history, read_json, write_json  # noqa: E402

TAG_RE = re.compile(r"<[^>]+>")


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", text or ""))).strip()


def item_id(title: str, link: str) -> str:
    return hashlib.sha1(f"{title.lower()}|{link}".encode()).hexdigest()[:12]


def fetch(cfg: dict) -> tuple[list[dict], list[str]]:
    import feedparser

    rcfg = cfg["research"]
    cutoff = time.time() - rcfg["max_age_hours"] * 3600
    items, errors = [], []
    for url in rcfg["feeds"]:
        try:
            feed = feedparser.parse(url, agent="yt-auto-research/1.0")
            if feed.bozo and not feed.entries:
                raise RuntimeError(str(feed.bozo_exception))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{url}: {e}")
            continue
        source = clean(feed.feed.get("title", url))
        for e in feed.entries[: rcfg["max_items_per_feed"]]:
            published = e.get("published_parsed") or e.get("updated_parsed")
            ts = calendar.timegm(published) if published else None
            if ts and ts < cutoff:
                continue
            title, link = clean(e.get("title", "")), e.get("link", "")
            if not title:
                continue
            items.append({
                "id": item_id(title, link),
                "title": title,
                "link": link,
                "summary": clean(e.get("summary", ""))[:600],
                "source": source,
                "published": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts)) if ts else None,
            })
    return items, errors


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", help="ネットに出られない環境でのテスト用。記事リストのJSONを読む")
    args = ap.parse_args()
    cfg = load_config()

    if args.fixture:
        items, errors = read_json(Path(args.fixture)), []
    else:
        items, errors = fetch(cfg)

    # 過去に動画にした記事は除外
    used = {link for v in load_history() for link in v.get("source_links", [])}
    seen, unique = set(), []
    for it in items:
        key = it["title"].lower()[:60]
        if key in seen or it["link"] in used:
            continue
        seen.add(key)
        unique.append(it)

    out = day_dir() / "research.json"
    write_json(out, {"items": unique, "errors": errors})
    print(f"{len(unique)} 件の記事を保存しました -> {out}")
    for err in errors:
        print("取得失敗:", err, file=sys.stderr)
    if not unique:
        sys.exit("記事が1件も集まりませんでした。")


if __name__ == "__main__":
    main()

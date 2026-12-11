"""Paperclip に YouTube 運用チーム(7エージェント)と毎日の定期実行(ルーチン)を登録する。

使い方(Paperclip サーバーを起動した状態で):
  python paperclip/setup.py [--company-id ID] [--time 06:00] [--timezone Asia/Tokyo]

もう一度実行すると、同じ名前のエージェントは作り直さずに指示書だけ更新します。
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = ROOT / "agents"

# (名前, 指示書ファイル, Paperclip上の役割, 肩書き)
TEAM = [
    ("プロデューサー", "producer.md", "ceo", "統括"),
    ("パフォーマンスアナリスト", "performance_analyst.md", "general", "投稿後の分析・改善"),
    ("リサーチャー", "researcher.md", "researcher", "情報収集"),
    ("トレンドアナリスト", "trend_analyst.md", "general", "分析・題材決め"),
    ("クリエイター", "creator.md", "general", "台本・音声・動画生成"),
    ("エディター", "editor.md", "general", "編集・品質チェック"),
    ("パブリッシャー", "publisher.md", "general", "YouTubeへ投稿"),
]
ROUTINE_TITLE = "毎日のショート動画制作"


class PcError(Exception):
    pass


def pc(*args: str, strict: bool = True) -> object:
    exe = shutil.which("pc") or shutil.which("paperclipai")
    cmd = [exe, *args, "--json"] if exe else ["npx", "-y", "paperclipai@latest", *args, "--json"]
    res = subprocess.run(cmd, capture_output=True, text=True, shell=sys.platform == "win32" and not exe)
    if res.returncode != 0:
        if not strict:
            raise PcError(res.stderr + res.stdout)
        sys.exit(f"失敗: pc {' '.join(args[:2])}\n{res.stderr[-1500:]}{res.stdout[-1500:]}")
    out = res.stdout
    start = min([i for i in (out.find("{"), out.find("[")) if i >= 0], default=-1)
    return json.loads(out[start:]) if start >= 0 else None


def instructions(file: str) -> dict:
    body = (AGENTS_DIR / file).read_text(encoding="utf-8") + (AGENTS_DIR / "_common.md").read_text(encoding="utf-8")
    return {"entryFile": "AGENTS.md", "files": {"AGENTS.md": body}}


def update_instructions(api_base: str, aid: str, content: str) -> None:
    """指示書(AGENTS.md)を最新の内容に置き換える。変わっていなければ何もしない。"""
    import urllib.request

    current = pc("agent", "instructions-file:get", aid, "--path", "AGENTS.md")
    if current.get("content") == content:
        return
    body = json.dumps({"path": "AGENTS.md", "content": content,
                       "baseRevisionId": (current.get("revision") or {}).get("id")}).encode()
    req = urllib.request.Request(f"{api_base.rstrip('/')}/api/agents/{aid}/instructions-bundle/file", data=body,
                                 method="PUT", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()


def resume_when_ready(aid: str) -> None:
    """作成直後は接続確認中(verifying)なので、終わるのを待ってから一時停止を解除する。"""
    import time

    for _ in range(60):
        status = pc("agent", "get", aid)["status"]
        if status == "paused":
            try:
                pc("agent", "resume", aid, strict=False)
                return
            except PcError as e:
                if "verifying" not in str(e):
                    raise SystemExit(f"エージェントの再開に失敗: {e}")
        if status != "verifying":
            return
        time.sleep(3)
    print(f"  注意: エージェント {aid} の接続確認が終わりません。画面で状態を確かめてください。")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--company-id")
    ap.add_argument("--time", default="06:00", help="毎日の開始時刻 HH:MM")
    ap.add_argument("--timezone", default="Asia/Tokyo")
    ap.add_argument("--api-base", default="http://127.0.0.1:3100", help="Paperclip サーバーのURL")
    args = ap.parse_args()

    company = args.company_id
    if not company:
        companies = [c for c in pc("company", "list") if c["status"] == "active"]
        if len(companies) != 1:
            sys.exit("会社が複数(または0)あります。--company-id で指定してください:\n" +
                     "\n".join(f"  {c['id']}  {c['name']}" for c in companies))
        company = companies[0]["id"]

    existing = {a["name"]: a for a in pc("agent", "list", "-C", company)}
    ids: dict[str, str] = {}
    manager = None
    for name, file, role, title in TEAM:
        payload = {
            "name": name, "role": role, "title": title,
            "adapterType": "claude_local",
            "adapterConfig": {"cwd": str(ROOT)},
            "instructionsBundle": instructions(file),
        }
        if manager:
            payload["reportsTo"] = manager
        if name in existing:
            aid = existing[name]["id"]
            update_instructions(args.api_base, aid, payload["instructionsBundle"]["files"]["AGENTS.md"])
            print(f"更新: {name}")
        else:
            aid = pc("agent", "create", "-C", company, "--payload-json", json.dumps(payload, ensure_ascii=False))["id"]
            print(f"作成: {name}")
        ids[name] = aid
        resume_when_ready(aid)
        manager = manager or aid

    hh, mm = args.time.split(":")
    routines = pc("routine", "list", "-C", company) or []
    routine = next((r for r in routines if r.get("title") == ROUTINE_TITLE), None)
    if routine is None:
        routine = pc("routine", "create", "-C", company, "--payload-json", json.dumps({
            "title": ROUTINE_TITLE,
            "description": "今日の日付(YYYY-MM-DD)で毎日の流れを始める。まず前日までの動画を分析して playbook.md を改善し、"
                           "終わったらリサーチャーに『<日付> 情報収集』を渡す。手順は自分の指示書(AGENTS.md)を見ること。",
            "assigneeAgentId": ids["パフォーマンスアナリスト"],
            "priority": "high",
        }, ensure_ascii=False))
        pc("routine", "trigger:create", routine["id"], "--payload-json", json.dumps({
            "kind": "schedule", "cronExpression": f"{int(mm)} {int(hh)} * * *", "timezone": args.timezone,
        }))
        print(f"ルーチン作成: 毎日 {args.time} ({args.timezone})")
    else:
        print("ルーチンはもうあります:", routine["id"])

    print("\n完了。今すぐ1回動かすには:")
    print(f"  pc routine run {routine['id']}")


if __name__ == "__main__":
    main()

"""考える作業(AIが担当): Claude Code (`claude -p`) に企画・台本・振り返りを頼む。

使い方:
  python pipeline/think.py plan     # トレンド分析 → data/<日付>/plan.json
  python pipeline/think.py script   # 台本作成   → data/<日付>/script.json (チェックに通るまで最大3回)
  python pipeline/think.py review   # 投稿後の分析 → data/reports/<日付>.md と playbook.md を更新
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import DATA, PLAYBOOK, ROOT, day_dir, load_config, load_history, read_json, require, today, write_json  # noqa: E402
from validate import check  # noqa: E402


def ask_claude(prompt: str) -> dict:
    cmd = [require("claude"), "-p", "--output-format", "text"]
    if os.environ.get("YT_AUTO_MODEL"):
        cmd += ["--model", os.environ["YT_AUTO_MODEL"]]
    res = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=900)
    if res.returncode != 0:
        sys.exit(f"claude の実行に失敗しました: {res.stderr[-2000:]}")
    text = res.stdout
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        sys.exit(f"AIの返事にJSONがありませんでした:\n{text[-2000:]}")
    return json.loads(m.group(0))


def fill(name: str, cfg: dict, **kw) -> str:
    tpl = (ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8")
    ch = cfg["channel"]
    return tpl.format(channel_name=ch["name"], channel_theme=ch["theme"], target_viewer=ch["target_viewer"],
                      playbook=PLAYBOOK.read_text(encoding="utf-8"), **kw)


def dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1)


def plan(cfg: dict) -> None:
    d = day_dir()
    research = read_json(d / "research.json")
    if not research:
        sys.exit("research.json がありません(research.py を先に実行)")
    recent = [{k: v.get(k) for k in ("date", "title", "topic", "experiment")} for v in load_history()[-14:]][::-1]
    stats = (read_json(DATA / "stats.json", {}) or {}).get("videos", [])[-14:]
    result = ask_claude(fill("plan", cfg, recent_videos=dumps(recent), recent_stats=dumps(stats),
                             research=dumps(research["items"][:60])))
    write_json(d / "plan.json", result)
    print("今日の題材:", result.get("topic"), "/ 実験:", result.get("experiment"))


def script(cfg: dict) -> None:
    d = day_dir()
    p = read_json(d / "plan.json")
    if not p:
        sys.exit("plan.json がありません(think.py plan を先に実行)")
    feedback = ""
    for attempt in range(1, 4):
        result = ask_claude(fill("script", cfg, plan=dumps(p), feedback=feedback))
        result.setdefault("source_links", p.get("source_links", []))
        result.setdefault("experiment", p.get("experiment", ""))
        errs = check(result, cfg)
        write_json(d / "script.json", result)
        if not errs:
            print("台本OK:", result["title"])
            return
        print(f"{attempt}回目の台本に問題:", *errs, sep="\n - ")
        feedback = "## 前回の台本の問題(必ず直すこと)\n" + "\n".join(f"- {e}" for e in errs) + \
                   "\n\n## 前回の台本\n" + dumps(result)
    sys.exit("3回作り直しても台本チェックに通りませんでした。")


def review(cfg: dict) -> None:
    stats = read_json(DATA / "stats.json")
    if not stats or not stats.get("videos"):
        print("まだ分析する動画がありません。")
        return
    scripts = {}
    for v in stats["videos"][-14:]:
        s = read_json(DATA / v["date"] / "script.json")
        if s:
            scripts[v["date"]] = {"title": s["title"], "experiment": s.get("experiment"),
                                  "scenes": [x["text"] for x in s["scenes"]]}
    result = ask_claude(fill("review", cfg, stats=dumps(stats["videos"][-14:]), scripts=dumps(scripts)))
    if not result.get("playbook") or "## " not in result["playbook"]:
        sys.exit("AIが返したプレイブックが不完全なので更新しませんでした。")
    reports = DATA / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / f"{today()}.md").write_text(result["report"], encoding="utf-8")
    backup = DATA / "playbook_history"
    backup.mkdir(exist_ok=True)
    (backup / f"{today()}.md").write_text(PLAYBOOK.read_text(encoding="utf-8"), encoding="utf-8")
    PLAYBOOK.write_text(result["playbook"], encoding="utf-8")
    print(f"分析レポート -> {reports / (today() + '.md')}\nプレイブックを更新しました(前の版は {backup})")


if __name__ == "__main__":
    steps = {"plan": plan, "script": script, "review": review}
    if len(sys.argv) != 2 or sys.argv[1] not in steps:
        sys.exit(__doc__)
    steps[sys.argv[1]](load_config())

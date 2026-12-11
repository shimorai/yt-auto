#!/usr/bin/env bash
# Paperclip を使わずに、毎日の流れを1本のスクリプトで動かす版。
# 分析・改善 → 情報収集 → 題材決め → 台本 → 音声 → 動画 → チェック → 投稿
# cron 例(毎朝6時): 0 6 * * * /path/to/yt-auto/daily.sh
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
[ -x .venv/bin/python ] && PY=.venv/bin/python

mkdir -p data/logs
LOG="data/logs/$(date +%F).log"
exec > >(tee -a "$LOG") 2>&1
echo "=== $(date '+%F %T') 開始 ==="

if [ -f data/videos.json ]; then
  $PY pipeline/stats.py || echo "数字の取得に失敗(続行します)"
  $PY pipeline/think.py review || echo "分析・改善に失敗(続行します)"
fi
$PY pipeline/research.py
$PY pipeline/think.py plan
$PY pipeline/think.py script
$PY pipeline/tts.py
$PY pipeline/render.py
$PY pipeline/qa.py
$PY pipeline/upload.py
echo "=== $(date '+%F %T') 完了 ==="

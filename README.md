# yt-auto — AIテックニュースのYouTubeショートを毎日自動で作って投稿する

AIエージェントのチームが毎日、次の流れを自動で回します。

```
分析・改善 → 情報収集 → 題材決め → 台本・音声・動画生成 → 編集・チェック → 投稿
    ↑                                                                        │
    └──────────── 次の日、投稿した動画の数字を見て playbook.md を書き直す ────┘
```

| 担当（Paperclipのエージェント） | やること | 使うもの |
|---|---|---|
| パフォーマンスアナリスト | 投稿済み動画の再生数・維持率を集め、効いたこと・効かなかったことを判断して `playbook.md` を書き直す | `pipeline/stats.py`, `prompts/review.md` |
| リサーチャー | RSSからAI・テックのニュースを集める | `pipeline/research.py` |
| トレンドアナリスト | 記事・過去の成績・プレイブックから今日の題材と「今日の実験」を決める | `prompts/plan.md` |
| クリエイター | 台本を書き、音声（Edgeの読み上げ）と縦型動画・サムネイルを作る | `prompts/script.md`, `pipeline/validate.py`, `tts.py`, `render.py` |
| エディター | 出典記事との事実チェック、画面の文字のチェック、手直し | `pipeline/qa.py` |
| パブリッシャー | YouTubeにアップロード（公開範囲は config.json に従う） | `pipeline/upload.py` |
| プロデューサー | 全体の統括。詰まった工程の立て直し、毎日のまとめ、週1回の方針提案 | — |

Paperclipを使わずに、同じ流れを1本のスクリプト（`daily.sh`）で動かすこともできます。

---

## 1. 必要なもの

- Python 3.10 以上
- ffmpeg（`brew install ffmpeg` / `sudo apt install ffmpeg` / Windowsは公式サイトから）
- Claude Code（`npm i -g @anthropic-ai/claude-code` のあと `claude` で一度ログイン）
- Paperclipを使う場合: Node.js 24 以上（`npx paperclipai up` で起動）
- 投稿先のYouTubeチャンネルを持つGoogleアカウント

```bash
git clone <このリポジトリ> yt-auto && cd yt-auto
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

## 2. YouTube APIの準備（最初の1回だけ）

1. [Google Cloud Console](https://console.cloud.google.com/) でプロジェクトを作る。
2. 「APIとサービス」→「ライブラリ」で **YouTube Data API v3** と **YouTube Analytics API** を有効にする。
3. 「OAuth同意画面」を作る（ユーザーの種類は「外部」、テストユーザーに自分のGoogleアカウントを追加）。
4. 「認証情報」→「認証情報を作成」→「OAuthクライアントID」→ 種類は **デスクトップアプリ**。
5. ダウンロードしたJSONを `secrets/client_secret.json` という名前で置く。
6. 認証する（ブラウザが開くので、投稿先チャンネルのアカウントで許可）:

```bash
python pipeline/youtube.py auth
```

`secrets/token.json` ができれば完了です。`secrets/` はGitに入りません。

> **注意（大事）**
> - Googleの審査（API監査）を受けていないプロジェクトからアップロードした動画は、**非公開に固定**されます。公開で自動投稿したくなったら、Googleの「YouTube API サービスの監査」を申請してください。それまでは非公開でテストする前提の設定（`privacy_status: "private"`）にしてあります。
> - OAuth同意画面が「テスト」のままだと、トークンが7日で切れます。毎日動かすなら同意画面を「本番」に切り替えてください。
> - アップロード1本でAPIの1日の上限（10,000ユニット）のうち約1,600を使います。1日1本なら問題ありません。

## 3. まず手で1本作ってみる

```bash
python pipeline/research.py        # ニュース収集
python pipeline/think.py plan      # 題材決め（Claude）
python pipeline/think.py script    # 台本（Claude、チェックに通るまで最大3回）
python pipeline/tts.py             # 音声
python pipeline/render.py          # 動画とサムネイル → data/<日付>/video.mp4
python pipeline/qa.py              # チェック
python pipeline/upload.py --dry-run   # 送る内容を確認
python pipeline/upload.py             # 非公開でアップロード
```

## 4. 毎日自動で動かす

### A. Paperclipで動かす（エージェントのチーム）

```bash
DATABASE_URL=... npx paperclipai up      # Paperclipを起動（常時起動しておく）
python paperclip/setup.py --time 06:00 --timezone Asia/Tokyo
```

7人のエージェントと、毎朝6時に流れを始めるルーチンが登録されます。すぐ1回動かすには、表示された `pc routine run <id>` を実行します。進み具合は Paperclip の画面（http://127.0.0.1:3100）の課題一覧で見られます。

PCを常時つけておけない場合は、安いVPSや家の小型PCで動かしてください。

### B. Paperclipなしで動かす（cron）

```bash
crontab -e
# 毎朝6時
0 6 * * * /path/to/yt-auto/daily.sh
```

ログは `data/logs/<日付>.log` に残ります。

## 5. 改善の仕組み

- 毎朝、前日までの動画の数字（再生数、平均視聴率、いいね、登録者増）を集めます。
- AIが「今日試したこと（experiment）」と結果を対応させ、`playbook.md` の「実験の記録」に1行足します。効いたことはルールに昇格させ、効かなかったことは外します。
- 題材決めと台本作成は毎回 `playbook.md` を読むので、改善が次の動画に反映されます。
- 書き直す前のプレイブックは `data/playbook_history/` に、毎日の分析は `data/reports/` に残ります。

## 6. 設定（config.json）

| 項目 | 内容 |
|---|---|
| `channel` | チャンネル名・テーマ・視聴者像（台本の口調や題材選びに効く） |
| `research.feeds` | ニュースを集めるRSSのURL |
| `video.theme_colors` / `font` / `bgm` | 見た目。BGMは著作権フリーの音源ファイルのパスを書く（YouTubeオーディオライブラリなど） |
| `tts.voice` / `rate` | 読み上げの声と速さ（例: `ja-JP-KeitaNeural` で男性の声） |
| `youtube.privacy_status` | `private` / `unlisted` / `public` |

## 7. テスト（ネットなしで）

```bash
export YT_AUTO_DATA=$PWD/tests/out YT_AUTO_PLAYBOOK=$PWD/tests/out/playbook.md
cp playbook.md tests/out/playbook.md
python pipeline/research.py --fixture tests/sample_research.json
python pipeline/think.py plan && python pipeline/think.py script
python pipeline/tts.py --engine espeak     # espeak-ng が必要（テスト用の機械音声）
python pipeline/render.py && python pipeline/qa.py
python pipeline/stats.py --fixture tests/sample_stats.json && python pipeline/think.py review
```

`tests/sample_*.json` は**架空の記事・数字**です。投稿には使わないでください。

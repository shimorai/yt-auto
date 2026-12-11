"""YouTube API の認証と共通処理。

初回だけ: python pipeline/youtube.py auth
  secrets/client_secret.json (Google Cloud で作るOAuthクライアント) を置いてから実行。
  ブラウザが開くので、投稿先チャンネルのGoogleアカウントで許可する。
  secrets/token.json が作られ、以後は自動で使われる。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SECRETS  # noqa: E402

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
CLIENT = SECRETS / "client_secret.json"
TOKEN = SECRETS / "token.json"


def credentials(interactive: bool = False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = None
    if TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif interactive:
        from google_auth_oauthlib.flow import InstalledAppFlow

        if not CLIENT.exists():
            sys.exit(f"{CLIENT} がありません。README の手順でOAuthクライアントを作って置いてください。")
        creds = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES).run_local_server(port=0)
    else:
        sys.exit("YouTube の認証がまだです。先に `python pipeline/youtube.py auth` を実行してください。")
    SECRETS.mkdir(exist_ok=True)
    TOKEN.write_text(creds.to_json(), encoding="utf-8")
    TOKEN.chmod(0o600)
    return creds


def youtube():
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=credentials(), cache_discovery=False)


def analytics():
    from googleapiclient.discovery import build

    return build("youtubeAnalytics", "v2", credentials=credentials(), cache_discovery=False)


if __name__ == "__main__":
    if sys.argv[1:] != ["auth"]:
        sys.exit("使い方: python pipeline/youtube.py auth")
    credentials(interactive=True)
    ch = youtube().channels().list(part="snippet", mine=True).execute()
    names = [c["snippet"]["title"] for c in ch.get("items", [])]
    print("認証できました。チャンネル:", ", ".join(names) or "(なし)")

"""One-time YouTube sign-in. Run it on a computer with a browser:

    python tools/youtube_auth.py path/to/client_secret.json

It opens Google sign-in, then writes secrets/youtube_token.json.
Copy that file to the same place on the server (it holds a refresh token: keep it secret).
"""
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

ROOT = Path(__file__).resolve().parent.parent
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

secret = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "secrets" / "youtube_client_secret.json"
flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
out = ROOT / "secrets" / "youtube_token.json"
out.parent.mkdir(exist_ok=True)
out.write_text(creds.to_json(), encoding="utf-8")
out.chmod(0o600)
print("saved", out)

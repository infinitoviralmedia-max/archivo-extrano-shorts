"""Ejecutar UNA vez en tu PC: abre el navegador, autorizas tu canal y guarda el token."""
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

from .. import config
from .youtube import SCOPES

if __name__ == "__main__":
    flow = InstalledAppFlow.from_client_secrets_file(config.YT_CLIENT_SECRETS, SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    Path(config.YT_TOKEN_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(config.YT_TOKEN_FILE).write_text(creds.to_json())
    print("Token guardado en", config.YT_TOKEN_FILE)

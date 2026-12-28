import json

from keyring.backends.Windows import WinVaultKeyring
from keyring.errors import PasswordDeleteError


SERVICE_NAME = "DL.Copernicus"
ACCOUNT_NAME = "SentinelHub"

_vault = WinVaultKeyring()


def load_api_credentials():
    raw = _vault.get_password(
        SERVICE_NAME,
        ACCOUNT_NAME
    )

    if not raw:
        return None

    data = json.loads(raw)

    client_id = data.get("client_id")
    client_secret = data.get("client_secret")

    if not client_id or not client_secret:
        return None

    return client_id, client_secret


def save_api_credentials(client_id, client_secret):
    client_id = client_id.strip()
    client_secret = client_secret.strip()

    if not client_id or not client_secret:
        raise ValueError(
            "Būtina nurodyti Client ID ir Client Secret."
        )

    data = json.dumps({
        "client_id": client_id,
        "client_secret": client_secret
    })

    _vault.set_password(
        SERVICE_NAME,
        ACCOUNT_NAME,
        data
    )


def delete_api_credentials():
    try:
        _vault.delete_password(
            SERVICE_NAME,
            ACCOUNT_NAME
        )
    except PasswordDeleteError:
        if _vault.get_password(
            SERVICE_NAME,
            ACCOUNT_NAME
        ) is not None:
            raise


def has_api_credentials():
    return load_api_credentials() is not None
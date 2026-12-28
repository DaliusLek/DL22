import requests
from credentials import load_api_credentials
TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/"
    "auth/realms/CDSE/protocol/openid-connect/token"
)
import threading
import time

class ApiAuthenticationError(RuntimeError):
    pass


_api_lock = threading.RLock()

_api_session = {
    "credentials": None,
    "access_token": None,
    "expires_at": 0.0,
}


def request_api_token(client_id, client_secret):
    try:
        response = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
            timeout=(10, 30),
        )

    except requests.exceptions.RequestException:
        raise ApiAuthenticationError(
            "Nepavyko prisijungti prie Copernicus API."
        ) from None

    if response.status_code in (400, 401, 403):
        raise ApiAuthenticationError(
            "Copernicus API atmetė prisijungimą. "
            "Patikrinkite Client ID ir Client Secret."
        )

    if response.status_code != 200:
        raise ApiAuthenticationError(
            f"Copernicus API klaida "
            f"(HTTP {response.status_code})."
        )

    try:
        data = response.json()
        token = data["access_token"]
        expires_in = int(data.get("expires_in", 600))

        if not isinstance(token, str) or not token:
            raise ValueError("Tuščias žetonas")

    except (ValueError, KeyError, TypeError):
        raise ApiAuthenticationError(
            "Gautas netinkamas autentifikavimo atsakymas."
        ) from None

    return token, expires_in


def clear_api_session():
    with _api_lock:
        _api_session["credentials"] = None
        _api_session["access_token"] = None
        _api_session["expires_at"] = 0.0


def get_access_token(force_refresh=False):
    with _api_lock:
        credentials = load_api_credentials()

        if credentials is None:
            clear_api_session()

            raise ApiAuthenticationError(
                "Nesukonfigūruoti Copernicus API raktai. "
                "Įveskite juos programos nustatymuose."
            )

        if (
            not force_refresh
            and credentials == _api_session["credentials"]
            and _api_session["access_token"]
            and time.monotonic() < _api_session["expires_at"]
        ):
            return _api_session["access_token"]

        clear_api_session()

        client_id, client_secret = credentials

        token, expires_in = request_api_token(
            client_id,
            client_secret
        )

        _api_session["credentials"] = credentials
        _api_session["access_token"] = token

        _api_session["expires_at"] = (
            time.monotonic()
            + max(0, expires_in - 60)
        )

        return token


def test_api_credentials(client_id, client_secret):
    request_api_token(
        client_id.strip(),
        client_secret.strip()
    )

    return True

_auth_lock = threading.RLock()
_session = {
    "username": None,
    "password": None,
    "access_token": None,
    "expires_at": 0.0,
}


def is_logged_in():
    with _auth_lock:
        return bool(
            _session["username"]
            and _session["password"]
        )


def clear_download_session():
    with _auth_lock:
        for key in _session:
            _session[key] = (
                0.0 if key == "expires_at" else None
            )


def get_download_token(
    username=None,
    password=None,
    progress_callback=None,
    force_refresh=False
):
    with _auth_lock:
        supplied_credentials = (
            username is not None
            or password is not None
        )

        if supplied_credentials:
            if not username or not password:
                raise ValueError(
                    "Įvesk Copernicus el. paštą ir slaptažodį."
                )

            if username != _session["username"]:
                _session["access_token"] = None
                _session["expires_at"] = 0.0

            active_username = username
            active_password = password

        else:
            active_username = _session["username"]
            active_password = _session["password"]

            if not active_username or not active_password:
                raise RuntimeError(
                    "Copernicus sesija neaktyvi. "
                    "Prisijunkite iš naujo."
                )

        if (
            not force_refresh
            and not supplied_credentials
            and _session["access_token"]
            and time.monotonic() < _session["expires_at"]
        ):
            return _session["access_token"]

        if progress_callback:
            progress_callback("Tikrinamas Copernicus prisijungimas...")

        try:
            response = requests.post(
                TOKEN_URL,
                data={
                    "client_id": "cdse-public",
                    "grant_type": "password",
                    "username": active_username,
                    "password": active_password,
                },
                timeout=30,
            )

        except requests.exceptions.Timeout:
            raise RuntimeError(
                "Copernicus serveris neatsakė laiku. "
                "Bandykite dar kartą."
            ) from None

        except requests.exceptions.ConnectionError:
            raise RuntimeError(
                "Nepavyko prisijungti prie Copernicus. "
                "Patikrinkite interneto ryšį."
            ) from None

        except requests.exceptions.RequestException:
            raise RuntimeError(
                "Įvyko tinklo klaida jungiantis prie Copernicus."
            ) from None

        if response.status_code in (400, 401):
            clear_download_session()
            raise RuntimeError(
                "Copernicus atmetė prisijungimą. "
                "Patikrinkite el. paštą, slaptažodį "
                "ir paskyros būseną."
            )

        if response.status_code == 429:
            raise RuntimeError(
                "Viršytas Copernicus užklausų limitas. "
                "Palaukite ir bandykite dar kartą."
            )

        if response.status_code >= 500:
            raise RuntimeError(
                "Copernicus serveris laikinai nepasiekiamas."
            )

        if response.status_code != 200:
            raise RuntimeError(
                "Copernicus prisijungimas nepavyko "
                f"(HTTP {response.status_code})."
            )

        try:
            data = response.json()
            token = data["access_token"]
            expires_in = int(data.get("expires_in", 600))

        except (ValueError, KeyError, TypeError):
            raise RuntimeError(
                "Copernicus grąžino netinkamą "
                "autentifikavimo atsakymą."
            ) from None

        if not token:
            raise RuntimeError(
                "Copernicus negrąžino prieigos žetono."
            )

        _session["username"] = active_username
        _session["password"] = active_password
        _session["access_token"] = token
        _session["expires_at"] = (
            time.monotonic() + max(0, expires_in - 60)
        )

        if progress_callback:
            progress_callback("Copernicus prisijungimas sėkmingas.")

        return token

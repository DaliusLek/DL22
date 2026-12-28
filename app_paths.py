import os
import json
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

APP_DATA_DIR = (
    Path(os.environ.get("LOCALAPPDATA") or Path.home())
    / "DL"
)

LOGS_DIR = APP_DATA_DIR / "logs"
INSTALLERS_DIR = APP_DATA_DIR / "installers"

BACKEND_SETTINGS_PATH = APP_DATA_DIR / "settings.json"

GUI_SETTINGS_PATH = (
    APP_DATA_DIR / ".sentinel_gui_settings.json"
)


def ensure_app_directories():
    for directory in (
        APP_DATA_DIR,
        LOGS_DIR,
        INSTALLERS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def resource_path(*parts):
    return BASE_DIR.joinpath(*parts)


def write_json_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = path.with_suffix(
        path.suffix + ".tmp"
    )

    with temporary_path.open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=4,
        )
        file.write("\n")

    os.replace(temporary_path, path)


def resolve_aoi_path(value):
    path = Path(value).expanduser()

    if not path.is_absolute():
        path = resource_path(path)

    return str(path.resolve())


def resolve_data_path(value):
    if not value or not value.strip():
        return ""

    path = Path(value).expanduser()

    if not path.is_absolute():
        raise ValueError(
            "Duomenų katalogo kelias turi būti absoliutus."
        )

    return str(path.resolve())
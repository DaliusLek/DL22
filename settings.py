
import json
from datetime import date
from pathlib import Path


SETTINGS_FILE = Path(__file__).resolve().parent / "settings.json"

DEFAULT_SETTINGS = {
    "aoi_file": "LR Teritorija.geojson",
    "start_date": "2026-05-01",
    "end_date": "2026-08-31",
    "max_cloud": 100,
    "min_coverage": 90,
    "max_cloud_over_lt": 20,
    "download_base_dir": ""
}


class SettingsError(Exception):
    """Nustatymu failo arba reiksmiu klaida."""
    pass


def _validate_required_fields(settings):
    for key in DEFAULT_SETTINGS:
        if key not in settings:
            raise SettingsError(f"Truksta nustatymo: {key}")


def _validate_dates(settings):
    for key in ("start_date", "end_date"):
        try:
            date.fromisoformat(settings[key])
        except (TypeError, ValueError) as error:
            raise SettingsError(
                f"Netinkama datos reiksme: {key}"
            ) from error

    if settings["start_date"] > settings["end_date"]:
        raise SettingsError(
            "Pradzios data negali buti velesne uz pabaigos data."
        )


def _validate_numeric_values(settings):
    for key in ("max_cloud", "min_coverage", "max_cloud_over_lt"):
        value = settings[key]

        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SettingsError(f"{key} turi buti skaicius.")

        if not 0 <= value <= 100:
            raise SettingsError(
                f"{key} turi buti intervale nuo 0 iki 100."
            )


def _validate_paths(settings):
    if not isinstance(settings["aoi_file"], str) or not settings["aoi_file"].strip():
        raise SettingsError("aoi_file turi buti netuscias kelias.")

    if not isinstance(settings["download_base_dir"], str):
        raise SettingsError("download_base_dir turi buti tekstas.")


def validate_settings(settings):
    if not isinstance(settings, dict):
        raise SettingsError("Nustatymai turi buti JSON objektas.")

    _validate_required_fields(settings)
    _validate_dates(settings)
    _validate_numeric_values(settings)
    _validate_paths(settings)

    return settings



def load_settings():
    if not SETTINGS_FILE.exists():
        raise SettingsError(
            f"Nerastas nustatymu failas: {SETTINGS_FILE}"
        )

    try:
        with SETTINGS_FILE.open("r", encoding="utf-8") as file:
            settings = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        raise SettingsError(
            f"Nepavyko nuskaityti settings.json: {error}"
        ) from error

    return validate_settings(settings)


def save_settings(settings):
    validate_settings(settings)

    try:
        with SETTINGS_FILE.open("w", encoding="utf-8") as file:
            json.dump(settings, file, ensure_ascii=False, indent=4)
            file.write("\n")
    except OSError as error:
        raise SettingsError(
            f"Nepavyko issaugoti nustatymu: {error}"
        ) from error

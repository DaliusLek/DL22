
from pathlib import Path

from settings import (
    load_settings,
    save_settings,
    SettingsError
)


SETTINGS_FIELDS = [
    ("start_date", "Pradzios data", "date"),
    ("end_date", "Pabaigos data", "date"),
    ("max_cloud", "Maksimalus produktu debesuotumas (%)", "number"),
    ("min_coverage", "Minimalus Lietuvos padengimas (%)", "number"),
    ("max_cloud_over_lt", "Maksimalus debesuotumas Lietuvoje (%)", "number"),
    ("aoi_file", "Lietuvos teritorijos GeoJSON failas", "path"),
    ("download_base_dir", "Atsisiuntimu katalogas", "path")
]


def format_value(value):
    return str(value)


def change_setting(settings, key, value_type):
    current = settings[key]

    print()
    print(f"Dabartine reiksme: {format_value(current)}")

    new_value = input(
        "Nauja reiksme (Enter - atsaukti): "
    ).strip()

    if not new_value:
        print("Pakeitimas atsauktas.")
        return

    if value_type == "number":
        try:
            number = float(new_value)

            if not 0 <= number <= 100:
                print("Reiksme turi buti nuo 0 iki 100.")
                return

            new_value = int(number) if number.is_integer() else number

        except ValueError:
            print("Ivesk tinkama skaiciu.")
            return

    if value_type == "path":
        new_value = str(Path(new_value.strip('"')))

    updated = settings.copy()
    updated[key] = new_value

    try:
        save_settings(updated)
    except SettingsError as error:
        print(f"Nepavyko issaugoti: {error}")
        return

    settings.update(updated)

    print("Nustatymas išsaugotas.")
    print("Grįžus į pagrindinį meniu, pakeitimai bus pritaikyti.")


def show_settings_menu():
    try:
        settings = load_settings()
    except SettingsError as error:
        print(f"Nustatymu klaida: {error}")
        return

    while True:
        print()
        print("=" * 55)
        print("PROGRAMOS NUSTATYMAI")
        print("=" * 55)

        for index, (key, label, _) in enumerate(
            SETTINGS_FIELDS, start=1
        ):
            print(f"{index}. {label}: {settings[key]}")

        print()
        print("0. Grizti i pagrindini meniu")

        choice = input("\nPasirinkimas: ").strip()

        if choice == "0":
            return

        try:
            index = int(choice) - 1

            if not 0 <= index < len(SETTINGS_FIELDS):
                raise ValueError

        except ValueError:
            print("Neteisingas pasirinkimas.")
            continue

        key, label, value_type = SETTINGS_FIELDS[index]

        print(f"\nKeiciamas nustatymas: {label}")
        change_setting(settings, key, value_type)

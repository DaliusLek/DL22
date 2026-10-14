import os

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from openpyxl.utils import get_column_letter

# from config import (
    # DOWNLOAD_BASE_DIR,
    # MIN_COVERAGE,
    # MAX_CLOUD_OVER_LT
# )
import config

from local_data import get_downloaded_dates


def export_dates_to_excel():

    dates = get_downloaded_dates()

    if not dates:
        print()
        print("Nėra duomenų Excel eksportui.")
        return False

    output_path = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        "Sentinel2_LT_datos.xlsx"
    )

    workbook = Workbook()

    sheet = workbook.active
    sheet.title = "Sentinel-2 datos"


    headers = [
        "Data",
        "Padengimas (%)",
        "Debesuotumas (%)",
        "Tinkama",
        "Pasirinkta produktų",
        "Atsisiųsta",
        "Išarchyvuota",
        "Rasteriai",
        "Validacija"
    ]

    sheet.append(headers)

    for cell in sheet[1]:

        cell.font = Font(
            bold=True
        )

        cell.alignment = Alignment(
            horizontal="center"
        )


    for item in dates:

        coverage = item.get(
            "coverage",
            0
        )

        cloud = item.get(
            "cloud",
            0
        )

        suitable = (
            coverage >= config.MIN_COVERAGE
            and cloud <= config.MAX_CLOUD_OVER_LT
        )

        selected = item.get(
            "selected_products",
            0
        )

        zip_count = item.get(
            "zip_count",
            0
        )

        safe_count = item.get(
            "safe_count",
            0
        )

        processed_count = item.get(
            "processed_count",
            0
        )

        validated = item.get(
            "validation_complete",
            False
        )

        sheet.append([
            item["date"],
            round(coverage, 2),
            round(cloud, 2),
            "TAIP" if suitable else "NE",
            selected,
            f"{zip_count}/{selected}",
            f"{safe_count}/{selected}",
            f"{processed_count}/12",
            "OK" if validated else "NEATLIKTA"
        ])


    for column in sheet.columns:

        max_length = 0

        column_number = column[0].column

        for cell in column:

            value = cell.value

            if value is None:
                continue

            value_length = len(
                str(value)
            )

            if value_length > max_length:
                max_length = value_length

        sheet.column_dimensions[
            get_column_letter(column_number)
        ].width = max_length + 3


    sheet.freeze_panes = "A2"


    sheet.auto_filter.ref = (
        sheet.dimensions
    )

    try:

        workbook.save(
            output_path
        )

    except PermissionError:

        print()
        print("Nepavyko išsaugoti Excel failo.")
        print(
            "Patikrink, ar failas nėra "
            "atidarytas Excel programoje."
        )

        return False

    except Exception as error:

        print()
        print(
            f"Excel eksporto klaida: {error}"
        )

        return False

    print()
    print("==============================================")
    print("EXCEL EKSPORTAS BAIGTAS")
    print("==============================================")

    print(
        f"Datų: {len(dates)}"
    )

    print(
        f"Failas: {output_path}"
    )

    return True
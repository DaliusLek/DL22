# import sys

# from qgis.core import QgsApplication


# def main():

#     if len(sys.argv) < 2:

#         print("KLAIDA: nenurodyta data.")

#         return 1

#     date = sys.argv[1]

#     action = "process"

#     if len(sys.argv) >= 3:
#         action = sys.argv[2]

#     print(f"QGIS gavo datą: {date}")
#     print(f"Veiksmas: {action}")

#     qgs = QgsApplication(
#         [],
#         False
#     )

#     qgs.initQgis()

#     try:

#         if action == "process":

#             from processing.core.Processing import Processing

#             Processing.initialize()

#             from raster_processing import process_all_rasters

#             success = process_all_rasters(
#                 date
#             )

#         elif action == "validate":

#             from validation import validate_processed_rasters

#             success = validate_processed_rasters(
#                 date
#             )

#         else:

#             print(
#                 f"Nežinomas veiksmas: {action}"
#             )

#             return 1

#         if success:
#             return 0

#         return 1

#     except Exception as error:

#         print()
#         print(
#             f"QGIS KLAIDA: {error}"
#         )

#         return 1

#     finally:

#         qgs.exitQgis()


# if __name__ == "__main__":
#     sys.exit(main())




import os
import sys

import config

# Perimamas duomenų katalogas iš pagrindinės GUI programos
download_dir = os.environ.get("SENTINEL_DOWNLOAD_BASE_DIR")

if download_dir:
    config.DOWNLOAD_BASE_DIR = os.path.normpath(download_dir)

# Perimamas naudotojo pasirinktas teritorijos failas
territory_file = os.environ.get("SENTINEL_AOI_FILE")

if territory_file:
    config.AOI_FILE = os.path.normpath(territory_file)

print(f"QGIS AOI_FILE: {config.AOI_FILE}")

print(f"QGIS DOWNLOAD_BASE_DIR: {config.DOWNLOAD_BASE_DIR}")


from qgis.core import QgsApplication


def main():

    if len(sys.argv) < 2:
        print("KLAIDA: nenurodyta data.")
        return 1

    date = sys.argv[1]

    action = "process"

    if len(sys.argv) >= 3:
        action = sys.argv[2]

    print(f"QGIS gavo datą: {date}")
    print(f"Veiksmas: {action}")

    qgs = QgsApplication([], False)
    qgs.initQgis()

    try:

        if action == "process":

            from processing.core.Processing import Processing
            Processing.initialize()

            from raster_processing import process_all_rasters
            success = process_all_rasters(date)

        elif action == "validate":

            from validation import validate_processed_rasters
            success = validate_processed_rasters(date)

        else:
            print(f"Nežinomas veiksmas: {action}")
            return 1

        return 0 if success else 1

    except Exception as error:

        print()
        print(f"QGIS KLAIDA: {error}")
        return 1

    finally:
        qgs.exitQgis()


if __name__ == "__main__":
    sys.exit(main())

# import os
# import zipfile

# # from config import DOWNLOAD_BASE_DIR
# import config


# def extract_products(date):

#     date_dir = os.path.join(
#         config.DOWNLOAD_BASE_DIR,
#         date
#     )

#     if not os.path.exists(date_dir):
#         print(f"Datos aplankas nerastas: {date_dir}")
#         return

#     zip_files = [
#         file
#         for file in os.listdir(date_dir)
#         if file.lower().endswith(".zip")
#     ]

#     if not zip_files:
#         print("ZIP failų nerasta.")
#         return

#     print()
#     print("==============================================")
#     print("PRODUKTŲ IŠARCHYVAVIMAS")
#     print("==============================================")
#     print(f"Data: {date}")
#     print(f"ZIP failų: {len(zip_files)}")
#     print()

#     extracted = 0
#     skipped = 0
#     failed = 0

#     for index, zip_name in enumerate(
#         zip_files,
#         start=1
#     ):

#         zip_path = os.path.join(
#             date_dir,
#             zip_name
#         )

#         product_name = os.path.splitext(
#             zip_name
#         )[0]

#         safe_dir = os.path.join(
#             date_dir,
#             f"{product_name}.SAFE"
#         )

#         print(
#             f"[{index}/{len(zip_files)}] "
#             f"{product_name}"
#         )

#         if os.path.exists(safe_dir):

#             print("  Jau išarchyvuota.")

#             skipped += 1
#             continue

#         try:

#             with zipfile.ZipFile(
#                 zip_path,
#                 "r"
#             ) as archive:

#                 archive.extractall(
#                     date_dir
#                 )

#             print("  Baigta.")

#             extracted += 1

#         except zipfile.BadZipFile:

#             print(
#                 "  KLAIDA: sugadintas arba "
#                 "nepilnas ZIP."
#             )

#             failed += 1

#         except Exception as error:

#             print(
#                 f"  KLAIDA: {error}"
#             )

#             failed += 1

#     print()
#     print("==============================================")
#     print("IŠARCHYVAVIMAS BAIGTAS")
#     print("==============================================")
#     print(f"Išarchyvuota: {extracted}")
#     print(f"Jau buvo:     {skipped}")
#     print(f"Nepavyko:     {failed}")





import os
import zipfile
import config


def extract_products(date, dataset_dir):
    date_dir = os.path.abspath(os.fspath(dataset_dir))

    if not os.path.isdir(date_dir):
        raise FileNotFoundError(f"Datos aplankas nerastas: {date_dir}")

    zip_files = [
        name for name in os.listdir(date_dir)
        if name.lower().endswith(".zip")
    ]

    if not zip_files:
        raise FileNotFoundError(
            f"ZIP failų nerasta datos aplanke: {date_dir}"
        )

    extracted = 0
    skipped = 0
    failed = []

    print("\n==============================================")
    print("PRODUKTŲ IŠARCHYVAVIMAS")
    print("==============================================")
    print(f"Data: {date}")
    print(f"ZIP failų: {len(zip_files)}")

    for index, zip_name in enumerate(zip_files, start=1):
        zip_path = os.path.join(date_dir, zip_name)
        product_name = os.path.splitext(zip_name)[0]
        safe_dir = os.path.join(date_dir, f"{product_name}.SAFE")

        print(f"[{index}/{len(zip_files)}] {product_name}")

        if os.path.isdir(safe_dir):
            print("  Jau išarchyvuota.")
            skipped += 1
            continue

        try:
            with zipfile.ZipFile(zip_path, "r") as archive:
                bad_file = archive.testzip()
                if bad_file:
                    raise zipfile.BadZipFile(
                        f"Pažeistas ZIP failo įrašas: {bad_file}"
                    )
                from pathlib import Path
                base = Path(date_dir).resolve()
                for member in archive.infolist():
                    member_name = member.filename.replace("\\", "/")
                    member_path = Path(member_name)
                    destination = (base / member_path).resolve()
                    if (
                        member_path.is_absolute()
                        or ".." in member_path.parts
                        or not destination.is_relative_to(base)
                        or (member.external_attr >> 16) & 0o170000 == 0o120000
                    ):
                        raise RuntimeError(
                            f"Nesaugus ZIP įrašas: {member.filename}"
                        )
                archive.extractall(date_dir)

            if not os.path.isdir(safe_dir):
                raise RuntimeError(
                    f"Išarchyvavus nerastas laukiamas aplankas: {safe_dir}"
                )

            print("  Baigta.")
            extracted += 1

        except Exception as error:
            print(f"  KLAIDA: {error}")
            failed.append({"file": zip_name, "error": str(error)})

    summary = {
        "date": date,
        "directory": date_dir,
        "total": len(zip_files),
        "extracted": extracted,
        "skipped": skipped,
        "failed": failed,
    }

    print("\n==============================================")
    print("IŠARCHYVAVIMO REZULTATAS")
    print("==============================================")
    print(f"Išarchyvuota: {extracted}")
    print(f"Jau buvo:     {skipped}")
    print(f"Nepavyko:     {len(failed)}")

    if failed:
        raise RuntimeError(
            f"Nepavyko išarchyvuoti {len(failed)} iš {len(zip_files)} ZIP failų."
        )

    return summary

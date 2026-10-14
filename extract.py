import os
import zipfile

# from config import DOWNLOAD_BASE_DIR
import config


def extract_products(date):

    date_dir = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date
    )

    if not os.path.exists(date_dir):
        print(f"Datos aplankas nerastas: {date_dir}")
        return

    zip_files = [
        file
        for file in os.listdir(date_dir)
        if file.lower().endswith(".zip")
    ]

    if not zip_files:
        print("ZIP failų nerasta.")
        return

    print()
    print("==============================================")
    print("PRODUKTŲ IŠARCHYVAVIMAS")
    print("==============================================")
    print(f"Data: {date}")
    print(f"ZIP failų: {len(zip_files)}")
    print()

    extracted = 0
    skipped = 0
    failed = 0

    for index, zip_name in enumerate(
        zip_files,
        start=1
    ):

        zip_path = os.path.join(
            date_dir,
            zip_name
        )

        product_name = os.path.splitext(
            zip_name
        )[0]

        safe_dir = os.path.join(
            date_dir,
            f"{product_name}.SAFE"
        )

        print(
            f"[{index}/{len(zip_files)}] "
            f"{product_name}"
        )

        if os.path.exists(safe_dir):

            print("  Jau išarchyvuota.")

            skipped += 1
            continue

        try:

            with zipfile.ZipFile(
                zip_path,
                "r"
            ) as archive:

                archive.extractall(
                    date_dir
                )

            print("  Baigta.")

            extracted += 1

        except zipfile.BadZipFile:

            print(
                "  KLAIDA: sugadintas arba "
                "nepilnas ZIP."
            )

            failed += 1

        except Exception as error:

            print(
                f"  KLAIDA: {error}"
            )

            failed += 1

    print()
    print("==============================================")
    print("IŠARCHYVAVIMAS BAIGTAS")
    print("==============================================")
    print(f"Išarchyvuota: {extracted}")
    print(f"Jau buvo:     {skipped}")
    print(f"Nepavyko:     {failed}")
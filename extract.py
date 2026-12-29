import os
import zipfile
import config

from pathlib import Path
from time import perf_counter


def extract_products(date, dataset_dir, log_callback=None):

    total_started = perf_counter()

    def log(message):
        if log_callback is not None:
            log_callback(message)
        else:
            print(message, flush=True)

    date_dir = os.path.abspath(os.fspath(dataset_dir))

    if not os.path.isdir(date_dir):
        raise FileNotFoundError(
            f"Datos aplankas nerastas: {date_dir}"
        )

    zip_files = sorted(
        name for name in os.listdir(date_dir)
        if name.lower().endswith(".zip")
        and os.path.isfile(os.path.join(date_dir, name))
    )

    if not zip_files:
        raise FileNotFoundError(
            f"ZIP failų nerasta datos aplanke: {date_dir}"
        )

    extracted = 0
    skipped = 0
    failed = []

    log("=" * 45)
    log("PRODUKTŲ IŠARCHYVAVIMAS")
    log("=" * 45)
    log(f"[INFO] Data: {date}")
    log(f"[INFO] Rasta ZIP failų: {len(zip_files)}")

    total_size = sum(
        os.path.getsize(os.path.join(date_dir, name))
        for name in zip_files
    )

    log(
        f"[INFO] Bendras ZIP dydis: "
        f"{total_size / 1024**3:.2f} GB"
    )

    for index, zip_name in enumerate(zip_files, start=1):

        product_started = perf_counter()

        zip_path = os.path.join(date_dir, zip_name)
        product_name = os.path.splitext(zip_name)[0]

        safe_dir = os.path.join(
            date_dir, f"{product_name}.SAFE"
        )

        size_mb = os.path.getsize(zip_path) / 1024**2

        log(
            f"[START] Produktas {index}/{len(zip_files)} "
            f"({size_mb:.2f} MB)"
        )

        log(f"[INFO] {product_name}")

        if os.path.isdir(safe_dir):
            log("[SKIP] Produktas jau išarchyvuotas")
            skipped += 1
            continue

        try:
            with zipfile.ZipFile(zip_path, "r") as archive:

                members = archive.infolist()

                file_count = sum(
                    not member.is_dir()
                    for member in members
                )

                unpacked_size = sum(
                    member.file_size
                    for member in members
                )

                log(
                    f"[INFO] Failų archyve: {file_count}"
                )

                log(
                    f"[INFO] Dydis išarchyvavus: "
                    f"{unpacked_size / 1024**3:.2f} GB"
                )

                # ZIP vientisumo patikra

                check_started = perf_counter()

                log("[START] Tikrinamas ZIP vientisumas")

                bad_file = archive.testzip()

                if bad_file:
                    raise zipfile.BadZipFile(
                        f"Pažeistas ZIP failo įrašas: {bad_file}"
                    )

                log(
                    "[OK] ZIP vientisumas patikrintas "
                    f"({perf_counter() - check_started:.2f} s)"
                )

                # ZIP įrašų saugumo patikra

                security_started = perf_counter()

                base = Path(date_dir).resolve()

                for member in members:

                    member_name = member.filename.replace(
                        "\\", "/"
                    )

                    member_path = Path(member_name)

                    destination = (
                        base / member_path
                    ).resolve()

                    if (
                        member_path.is_absolute()
                        or ".." in member_path.parts
                        or not destination.is_relative_to(base)
                        or (
                            (member.external_attr >> 16)
                            & 0o170000
                        ) == 0o120000
                    ):
                        raise RuntimeError(
                            f"Nesaugus ZIP įrašas: "
                            f"{member.filename}"
                        )

                log(
                    "[OK] ZIP įrašų saugumo patikra "
                    f"({perf_counter() - security_started:.2f} s)"
                )

                # Išarchyvavimas

                extraction_started = perf_counter()

                log(
                    f"[START] Išarchyvuojami "
                    f"{file_count} failai"
                )

                archive.extractall(date_dir)

                log(
                    "[OK] Failų išarchyvavimas baigtas "
                    f"({perf_counter() - extraction_started:.2f} s)"
                )

            if not os.path.isdir(safe_dir):
                raise RuntimeError(
                    "Išarchyvavus nerastas laukiamas "
                    f"aplankas: {safe_dir}"
                )

            extracted += 1

            log(
                "[OK] Produktas išarchyvuotas | "
                f"Trukmė: "
                f"{perf_counter() - product_started:.2f} s"
            )

        except Exception as error:

            log(
                f"[ERROR] {zip_name}: {error}"
            )

            failed.append({
                "file": zip_name,
                "error": str(error),
            })

    elapsed = perf_counter() - total_started

    summary = {
        "date": date,
        "directory": date_dir,
        "total": len(zip_files),
        "extracted": extracted,
        "skipped": skipped,
        "failed": failed,
        "elapsed_seconds": elapsed,
    }

    log("=" * 45)
    log("IŠARCHYVAVIMO REZULTATAS")
    log("=" * 45)

    log(f"[INFO] Išarchyvuota: {extracted}")
    log(f"[INFO] Praleista: {skipped}")
    log(f"[INFO] Nepavyko: {len(failed)}")

    if failed:

        log(
            "[ERROR] Išarchyvavimas baigtas su klaidomis | "
            f"Trukmė: {elapsed:.2f} s"
        )

        raise RuntimeError(
            f"Nepavyko išarchyvuoti {len(failed)} "
            f"iš {len(zip_files)} ZIP failų."
        )

    log(
        "[OK] Išarchyvavimas baigtas | "
        f"Trukmė: {elapsed:.2f} s"
    )

    return summary
import os
import shutil
# from config import DOWNLOAD_BASE_DIR
import config

def format_size(size_bytes):
    gb = size_bytes / (1024 ** 3)

    if gb >= 1:
        return f"{gb:.2f} GB"

    mb = size_bytes / (1024 ** 2)
    return f"{mb:.1f} MB"


def get_path_size(path):
    if not os.path.exists(path):
        return 0

    if os.path.isfile(path):
        return os.path.getsize(path)

    total_size = 0

    for root, dirs, files in os.walk(path):
        for file in files:
            file_path = os.path.join(root, file)

            try:
                total_size += os.path.getsize(file_path)
            except OSError:
                pass

    return total_size


def get_cleanup_info(date):
    date_dir = os.path.join(config.DOWNLOAD_BASE_DIR, date)
    processed_dir = os.path.join(date_dir, "processed")

    zip_files = [
        os.path.join(date_dir, file)
        for file in os.listdir(date_dir)
        if file.lower().endswith(".zip")
    ]

    safe_dirs = [
        os.path.join(date_dir, folder)
        for folder in os.listdir(date_dir)
        if folder.endswith(".SAFE")
        and os.path.isdir(os.path.join(date_dir, folder))
    ]

    temp_dir = os.path.join(processed_dir, "temp_reprojected")
    vrt_dir = os.path.join(processed_dir, "vrt")

    zip_size = sum(get_path_size(path) for path in zip_files)
    safe_size = sum(get_path_size(path) for path in safe_dirs)
    temp_size = get_path_size(temp_dir)
    vrt_size = get_path_size(vrt_dir)

    return {
        "zip_files": zip_files,
        "safe_dirs": safe_dirs,
        "temp_dir": temp_dir,
        "vrt_dir": vrt_dir,
        "zip_size": zip_size,
        "safe_size": safe_size,
        "temp_size": temp_size,
        "vrt_size": vrt_size,
    }


def delete_file(file_path):
    try:
        if os.path.isfile(file_path):
            os.remove(file_path)
            return True
    except Exception as error:
        print(f"Nepavyko ištrinti failo:")
        print(file_path)
        print(error)

    return False


def delete_directory(directory):
    try:
        if os.path.isdir(directory):
            shutil.rmtree(directory)
            return True
    except Exception as error:
        print(f"Nepavyko ištrinti katalogo:")
        print(directory)
        print(error)

    return False


def cleanup_date(date, full_cleanup=False):
    info = get_cleanup_info(date)

    before_free = shutil.disk_usage(config.DOWNLOAD_BASE_DIR).free

    print()
    print("==============================================")
    print("DUOMENŲ VALYMAS")
    print("==============================================")
    print(f"Data: {date}")
    print()

    if os.path.isdir(info["temp_dir"]):
        print(
            f"Šalinamas temp_reprojected "
            f"({format_size(info['temp_size'])})..."
        )
        delete_directory(info["temp_dir"])

    if os.path.isdir(info["vrt_dir"]):
        print(
            f"Šalinamas VRT katalogas "
            f"({format_size(info['vrt_size'])})..."
        )
        delete_directory(info["vrt_dir"])

    if full_cleanup:
        print()
        print("Šalinami pradiniai duomenys...")

        for zip_file in info["zip_files"]:
            delete_file(zip_file)

        for safe_dir in info["safe_dirs"]:
            delete_directory(safe_dir)

    after_free = shutil.disk_usage(config.DOWNLOAD_BASE_DIR).free
    freed = max(0, after_free - before_free)

    print()
    print("----------------------------------------------")
    print(f"Atlaisvinta vietos: {format_size(freed)}")
    print("----------------------------------------------")

    return True


def cleanup_menu(date):
    info = get_cleanup_info(date)

    temporary_size = (
        info["temp_size"]
        + info["vrt_size"]
    )

    full_size = (
        temporary_size
        + info["zip_size"]
        + info["safe_size"]
    )

    print()
    print("==============================================")
    print("APDOROJIMAS BAIGTAS IR PATIKRINTAS")
    print("==============================================")
    print(f"Data: {date}")
    print()
    print("Galimi valymo variantai:")
    print()
    print(
        f"1 - Išvalyti tik laikinus failus "
        f"(~{format_size(temporary_size)})"
    )
    print("    - temp_reprojected")
    print("    - vrt")
    print()
    print(
        f"2 - Pilnas valymas "
        f"(~{format_size(full_size)})"
    )
    print("    - ZIP")
    print("    - SAFE")
    print("    - temp_reprojected")
    print("    - vrt")
    print()
    print("0 - Nieko netrinti")
    print()

    choice = input("Pasirinkimas: ").strip()

    if choice == "1":
        cleanup_date(date, full_cleanup=False)

    elif choice == "2":
        print()
        print("DĖMESIO!")
        print("Bus pašalinti ir originalūs ZIP bei SAFE duomenys.")
        print("Liks tik galutiniai apdoroti rasteriai.")
        print()

        confirmation = input(
            "Tikrai atlikti pilną valymą? (taip/ne): "
        ).strip().lower()

        if confirmation in ["taip", "t", "yes", "y"]:
            cleanup_date(date, full_cleanup=True)
        else:
            print("Valymas atšauktas.")

    elif choice == "0":
        print("Failai palikti.")

    else:
        print("Neteisingas pasirinkimas.")
import os, json

from qgis.core import QgsRasterLayer
from raster_processing import get_target_crs, aoi_signature

# from config import DOWNLOAD_BASE_DIR
import config


EXPECTED_RASTERS = [
    "B01_60m_LT.tif",

    "B02_10m_LT.tif",
    "B03_10m_LT.tif",
    "B04_10m_LT.tif",

    "B05_20m_LT.tif",
    "B06_20m_LT.tif",
    "B07_20m_LT.tif",

    "B08_10m_LT.tif",
    "B8A_20m_LT.tif",

    "B09_60m_LT.tif",

    "B11_20m_LT.tif",
    "B12_20m_LT.tif",

    "SCL_20m_LT.tif",
    "TCI_10m_LT.tif",

    "AOT_10m_LT.tif",
    "WVP_10m_LT.tif"
]


def format_size(size_bytes):

    mb = size_bytes / (1024 * 1024)

    if mb < 1024:
        return f"{mb:.1f} MB"

    gb = mb / 1024

    return f"{gb:.2f} GB"


def validate_raster(file_path, expected_crs, expected_product_signature):

    result = {
        "exists": False,
        "valid": False,
        "crs": None,
        "width": 0,
        "height": 0,
        "size": 0,
        "error": None
    }

    if not os.path.exists(file_path):

        result["error"] = "Failas neegzistuoja"

        return result

    result["exists"] = True
    result["size"] = os.path.getsize(file_path)

    layer = QgsRasterLayer(
        file_path,
        os.path.basename(file_path)
    )

    if not layer.isValid():

        result["error"] = "QGIS negali atidaryti rasterio"

        return result

    result["valid"] = True

    result["crs"] = layer.crs().authid()
    result["width"] = layer.width()
    result["height"] = layer.height()

    if result["crs"] != expected_crs:
        result["error"] = (
            f"Netinkamas CRS: {result['crs']}, "
            f"tikėtasi {expected_crs}"
        )
        return result

    if result["width"] <= 0 or result["height"] <= 0:

        result["error"] = "Netinkami rasterio matmenys"

        return result

    
    if result["size"] <= 0:
        result["error"] = "Tuščias failas"
        return result

    signature_path = file_path + ".aoi.sha256"

    if not os.path.isfile(signature_path):
        result["error"] = (
            "Nerastas teritorijos identifikatorius. "
            "Rastrą reikia apdoroti iš naujo."
        )
        return result

    try:
        with open(signature_path, "r", encoding="utf-8") as file:
            saved_signature = file.read().strip()
    except OSError as error:
        result["error"] = f"Nepavyko nuskaityti AOI identifikatoriaus: {error}"
        return result

    expected_signature = aoi_signature(expected_crs)

    if saved_signature != expected_signature:
        result["error"] = (
            "Rastras priklauso kitai teritorijai. "
            "Reikia apdoroti iš naujo."
        )
        return result

    product_signature_path = file_path + ".products.sha256"

    try:
        with open(
            product_signature_path,
            "r",
            encoding="utf-8"
        ) as file:
            saved_product_signature = file.read().strip()

    except OSError:
        result["error"] = "Nerastas produkto rinkinio parašas."
        return result

    if saved_product_signature != expected_product_signature:
        result["error"] = (
            "Rastras sukurtas iš kito Sentinel-2 produktų rinkinio."
        )
        return result

    return result



def validate_processed_rasters(date):

    try:
        expected_crs = get_target_crs()
        print(f"Tikrinamas teritorijos CRS: {expected_crs}")
    except Exception as error:
        print(f"Nepavyko nustatyti teritorijos CRS: {error}")
        return False

    processed_dir = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date,
        "processed"
    )

    print()
    print("==============================================")
    print("REZULTATŲ PATIKRA")
    print("==============================================")
    print(f"Data: {date}")
    print()

    if not os.path.exists(processed_dir):

        print("Processed aplankas neegzistuoja:")
        print(processed_dir)

        return False

    metadata_path = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date,
        "metadata.json"
    )

    try:
        with open(metadata_path, "r", encoding="utf-8") as file:
            metadata = json.load(file)

        expected_product_signature = metadata["product_signature"]

        if not expected_product_signature:
            raise ValueError("Tuščias produktų parašas.")

    except (OSError, ValueError, KeyError) as error:
        print(f"Produktų metaduomenų klaida: {error}")
        return False
    
    success_count = 0
    failed_count = 0

    for filename in EXPECTED_RASTERS:

        file_path = os.path.join(
            processed_dir,
            filename
        )

        result = validate_raster(
            file_path,
            expected_crs,
            expected_product_signature
        )

        if (
            result["exists"]
            and result["valid"]
            and result["error"] is None
        ):

            success_count += 1

            print(
                f"[OK] {filename}"
            )

            print(
                f"     CRS: {result['crs']}"
            )

            print(
                f"     Dydis: "
                f"{result['width']} x "
                f"{result['height']}"
            )

            print(
                f"     Failas: "
                f"{format_size(result['size'])}"
            )

        else:

            failed_count += 1

            print(
                f"[KLAIDA] {filename}"
            )

            print(
                f"         {result['error']}"
            )

        print()

    total = len(EXPECTED_RASTERS)

    print("==============================================")
    print("PATIKROS REZULTATAS")
    print("==============================================")

    print(
        f"Sėkmingai: {success_count}/{total}"
    )

    print(
        f"Klaidos: {failed_count}"
    )

    if failed_count == 0:

        print()
        print(
            "Visi rasteriai sėkmingai sukurti."
        )

        return True

    print()
    print(
        "Dalis rasterių nepraėjo patikros."
    )

    return False
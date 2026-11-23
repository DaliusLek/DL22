
import os
import json

import numpy as np
from osgeo import gdal
from qgis.core import QgsRasterLayer

import config

from raster_processing import (
    get_target_crs,
    aoi_signature,
    RASTERS,
    resolve_processing_selection,
)

from index_processing import get_index_signature


gdal.UseExceptions()


def format_size(size_bytes):
    mb = size_bytes / (1024 * 1024)

    if mb < 1024:
        return f"{mb:.1f} MB"

    return f"{mb / 1024:.2f} GB"


def validate_raster(
    file_path,
    expected_crs,
    expected_product_signature
):
    result = {
        "exists": False,
        "valid": False,
        "crs": None,
        "width": 0,
        "height": 0,
        "size": 0,
        "error": None,
    }

    if not os.path.isfile(file_path):
        result["error"] = "Failas neegzistuoja"
        return result

    result["exists"] = True
    result["size"] = os.path.getsize(file_path)

    if result["size"] <= 0:
        result["error"] = "Tuščias failas"
        return result

    layer = QgsRasterLayer(
        file_path,
        os.path.basename(file_path)
    )

    if not layer.isValid():
        result["error"] = "QGIS negali atidaryti rastrinio failo"
        return result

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
        result["error"] = "Netinkami rastrinio failo matmenys"
        return result

    # Teritorijos parašo tikrinimas
    signature_path = file_path + ".aoi.sha256"

    if not os.path.isfile(signature_path):
        result["error"] = (
            "Nerastas teritorijos identifikatorius. "
            "Rastrą reikia apdoroti iš naujo."
        )
        return result

    try:
        with open(
            signature_path,
            "r",
            encoding="utf-8"
        ) as file:
            saved_signature = file.read().strip()

        expected_signature = aoi_signature(expected_crs)

        if saved_signature != expected_signature:
            result["error"] = (
                "Rastras priklauso kitai teritorijai."
            )
            return result

    except OSError as error:
        result["error"] = (
            f"AOI parašo nuskaitymo klaida: {error}"
        )
        return result

    # Sentinel-2 produktų rinkinio parašas
    product_signature_path = (
        file_path + ".products.sha256"
    )

    if not os.path.isfile(product_signature_path):
        result["error"] = (
            "Nerastas produktų rinkinio parašas."
        )
        return result

    try:
        with open(
            product_signature_path,
            "r",
            encoding="utf-8"
        ) as file:
            saved_product_signature = file.read().strip()

    except OSError as error:
        result["error"] = (
            f"Produktų parašo nuskaitymo klaida: {error}"
        )
        return result

    if saved_product_signature != expected_product_signature:
        result["error"] = (
            "Rastras sukurtas iš kito Sentinel-2 "
            "produktų rinkinio."
        )
        return result

    result["valid"] = True
    return result


def validate_index_raster(
    file_path,
    expected_crs,
    date_dir,
    index_name
):
    if not os.path.isfile(file_path):
        return "Indekso failas neegzistuoja"

    if os.path.getsize(file_path) <= 0:
        return "Indekso failas tuščias"

    dataset = gdal.Open(
        file_path,
        gdal.GA_ReadOnly
    )

    if dataset is None:
        return "GDAL negali atidaryti indekso"

    try:
        layer = QgsRasterLayer(
            file_path,
            os.path.basename(file_path)
        )

        if not layer.isValid():
            return "QGIS negali atidaryti indekso"

        if layer.crs().authid() != expected_crs:
            return (
                f"Netinkamas CRS: "
                f"{layer.crs().authid()}, "
                f"tikėtasi {expected_crs}"
            )

        if dataset.RasterCount != 1:
            return "Indeksas turi turėti vieną juostą"

        if (
            dataset.RasterXSize <= 0
            or dataset.RasterYSize <= 0
        ):
            return "Netinkami indekso matmenys"

        band = dataset.GetRasterBand(1)

        if band.DataType != gdal.GDT_Float32:
            return "Indeksas turi būti Float32 formato"

        nodata = band.GetNoDataValue()

        if nodata is None:
            return "Nenurodyta NoData reikšmė"

        if nodata != -9999:
            return (
                f"Netinkama NoData reikšmė: {nodata}"
            )

        valid_count = 0
        minimum = float("inf")
        maximum = float("-inf")

        # Skaitome dalimis, kad nenaudotume daug RAM.
        for y in range(
            0,
            dataset.RasterYSize,
            512
        ):
            rows = min(
                512,
                dataset.RasterYSize - y
            )

            for x in range(
                0,
                dataset.RasterXSize,
                512
            ):
                cols = min(
                    512,
                    dataset.RasterXSize - x
                )

                values = band.ReadAsArray(
                    x, y, cols, rows
                )

                if values is None:
                    return "Nepavyko nuskaityti pikselių"

                # NoData pikseliai neįtraukiami.
                valid = (
                    np.isfinite(values)
                    & (values != nodata)
                )

                if not np.any(valid):
                    continue

                valid_values = values[valid]

                valid_count += int(
                    np.count_nonzero(valid)
                )

                block_min = float(
                    np.min(valid_values)
                )
                block_max = float(
                    np.max(valid_values)
                )

                minimum = min(minimum, block_min)
                maximum = max(maximum, block_max)

                if (
                    block_min < -1.00001
                    or block_max > 1.00001
                ):
                    return (
                        "Indekso reikšmės už "
                        "leistino [-1; 1] intervalo"
                    )

        if valid_count == 0:
            return (
                "Indeksas neturi nė vieno "
                "galiojančio pikselio"
            )

        # Indekso kilmės parašo patikrinimas
        signature_path = file_path + ".signature"

        if not os.path.isfile(signature_path):
            return "Nerastas indekso kilmės parašas"

        try:
            expected_signature = get_index_signature(
                date_dir,
                index_name
            )

            with open(
                signature_path,
                "r",
                encoding="utf-8"
            ) as file:
                saved_signature = file.read().strip()

        except (OSError, ValueError) as error:
            return (
                f"Indekso parašo patikros klaida: {error}"
            )

        if saved_signature != expected_signature:
            return (
                "Indeksas sukurtas iš pasenusių "
                "arba kitų įvesties rastrų"
            )

        print(
            f"     Reikšmės: {minimum:.4f} – {maximum:.4f}"
        )
        print(
            f"     Galiojantys pikseliai: {valid_count:,}"
        )

        return None

    finally:
        dataset = None


def validate_processed_rasters(
    date,
    selected_rasters=None,
    selected_indices=None
):
    print()
    print("=" * 50)
    print("SENTINEL-2 REZULTATŲ VALIDACIJA")
    print("=" * 50)

    try:
        expected_crs = get_target_crs()

        selection = resolve_processing_selection(
            selected_rasters,
            selected_indices
        )

    except Exception as error:
        print(
            f"[KLAIDA] Pasirinkimų arba CRS klaida: {error}"
        )
        return False

    date_dir = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date
    )

    processed_dir = os.path.join(
        date_dir,
        "processed"
    )

    indices_dir = os.path.join(
        date_dir,
        "indices"
    )

    if not os.path.isdir(processed_dir):
        print(
            f"[KLAIDA] Nėra processed aplanko: "
            f"{processed_dir}"
        )
        return False

    # Pasirinktos juostos ir indeksams būtinos juostos.
    required_rasters = set(
        selection["required_rasters"]
    )

    selected_index_names = sorted(
        selection["indices"]
    )

    # RASTERS sąrašas gali turėti poras
    # (pavadinimas, failo šablonas).
    raster_names = []

    for item in RASTERS:
        if isinstance(item, (tuple, list)):
            name = item[0]
        else:
            name = item

        if name in required_rasters:
            raster_names.append(name)

    print(f"Data: {date}")
    print(f"CRS: {expected_crs}")
    print(f"Rastrų: {len(raster_names)}")
    print(f"Indeksų: {len(selected_index_names)}")
    print()

    if not raster_names and not selected_index_names:
        print(
            "[KLAIDA] Nepasirinktas nė vienas rezultatas."
        )
        return False

    metadata_path = os.path.join(
        date_dir,
        "metadata.json"
    )

    try:
        with open(
            metadata_path,
            "r",
            encoding="utf-8"
        ) as file:
            metadata = json.load(file)

        expected_product_signature = metadata[
            "product_signature"
        ]

        if not expected_product_signature:
            raise ValueError(
                "Tuščias produktų rinkinio parašas."
            )

    except (OSError, ValueError, KeyError) as error:
        print(
            f"[KLAIDA] Produktų metaduomenys: {error}"
        )
        return False

    success_count = 0
    failed_count = 0

    # 1. Įprastų rastrų validacija
    for name in raster_names:
        filename = f"{name}_LT.tif"

        file_path = os.path.join(
            processed_dir,
            filename
        )

        result = validate_raster(
            file_path,
            expected_crs,
            expected_product_signature
        )

        if result["valid"] and result["error"] is None:
            success_count += 1

            print(f"[OK] {filename}")
            print(f"     CRS: {result['crs']}")
            print(
                f"     Matmenys: "
                f"{result['width']} x {result['height']}"
            )
            print(
                f"     Dydis: {format_size(result['size'])}"
            )

        else:
            failed_count += 1

            print(f"[KLAIDA] {filename}")
            print(f"     {result['error']}")

        print()

    # 2. Spektrinių indeksų validacija
    for index_name in selected_index_names:
        filename = f"{index_name}.tif"

        file_path = os.path.join(
            indices_dir,
            filename
        )

        try:
            error = validate_index_raster(
                file_path,
                expected_crs,
                date_dir,
                index_name
            )

        except Exception as exc:
            error = str(exc)

        if error is None:
            success_count += 1
            print(f"[OK] {filename}")

        else:
            failed_count += 1
            print(f"[KLAIDA] {filename}")
            print(f"     {error}")

        print()

    total = len(raster_names) + len(
        selected_index_names
    )

    print("=" * 50)
    print("VALIDACIJOS REZULTATAS")
    print("=" * 50)

    print(
        f"Sėkmingai: {success_count}/{total}"
    )
    print(f"Klaidos: {failed_count}")

    if failed_count == 0:
        print()
        print(
            "[OK] Visi pasirinkti rezultatai "
            "sėkmingai patikrinti."
        )
        return True

    print()
    print(
        "[KLAIDA] Dalis rezultatų "
        "nepraėjo validacijos."
    )
    return False

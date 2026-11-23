import glob
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from sentinel_metadata import (
    read_reflectance_metadata,
    get_band_offset,
)

import processing
from osgeo import gdal
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsProject,
    QgsRasterLayer,
    QgsVectorLayer,
)

import config
from index_processing import generate_indices


RASTERS = [
    ("B01_60m", "*B01_60m.jp2"),
    ("B02_10m", "*B02_10m.jp2"),
    ("B03_10m", "*B03_10m.jp2"),
    ("B04_10m", "*B04_10m.jp2"),
    ("B05_20m", "*B05_20m.jp2"),
    ("B06_20m", "*B06_20m.jp2"),
    ("B07_20m", "*B07_20m.jp2"),
    ("B08_10m", "*B08_10m.jp2"),
    ("B8A_20m", "*B8A_20m.jp2"),
    ("B09_60m", "*B09_60m.jp2"),
    ("B11_20m", "*B11_20m.jp2"),
    ("B12_20m", "*B12_20m.jp2"),
    ("SCL_20m", "*SCL_20m.jp2"),
    ("TCI_10m", "*TCI_10m.jp2"),
    ("AOT_10m", "*AOT_10m.jp2"),
    ("WVP_10m", "*WVP_10m.jp2"),
]


INDEX_REQUIREMENTS = {
    "NDVI": {"B04_10m", "B08_10m"},
    "NDMI": {"B08_10m", "B11_20m"},
    "BSI": {
        "B02_10m",
        "B04_10m",
        "B08_10m",
        "B11_20m",
    },
}

DEFAULT_RASTERS = [name for name, pattern in RASTERS]
DEFAULT_INDICES = ["NDVI", "NDMI", "BSI"]
RASTER_ALGORITHM_VERSION = "reflectance-v3"

def resolve_processing_selection(
    selected_rasters=None,
    selected_indices=None
):
    if selected_rasters is None:
        selected_rasters = DEFAULT_RASTERS

    if selected_indices is None:
        selected_indices = DEFAULT_INDICES

    selected_rasters = set(selected_rasters)
    selected_indices = set(selected_indices)

    valid_rasters = set(DEFAULT_RASTERS)
    valid_indices = set(INDEX_REQUIREMENTS)

    unknown_rasters = selected_rasters - valid_rasters
    unknown_indices = selected_indices - valid_indices

    if unknown_rasters or unknown_indices:
        raise ValueError(
            "Nežinomi apdorojimo pasirinkimai: "
            f"{sorted(unknown_rasters | unknown_indices)}"
        )

    required_rasters = set(selected_rasters)

    for index_name in selected_indices:
        required_rasters.update(
            INDEX_REQUIREMENTS[index_name]
        )

    return {
        "output_rasters": selected_rasters,
        "required_rasters": required_rasters,
        "indices": selected_indices,
    }


def find_files(date_dir, pattern):
    # Neįtraukiame jau apdorotų / laikinųjų failų.
    return sorted(
        path for path in glob.glob(
            os.path.join(date_dir, "**", pattern), recursive=True
        )
        if "processed" not in Path(path).relative_to(date_dir).parts
    )


def get_raster_crs(file_path):
    layer = QgsRasterLayer(str(file_path), "temp")
    if not layer.isValid() or not layer.crs().isValid():
        raise RuntimeError(f"Nepavyko nustatyti rastrio CRS: {file_path}")
    return layer.crs().authid() or layer.crs().toWkt()


def is_valid_raster(file_path):
    if not os.path.isfile(file_path) or os.path.getsize(file_path) == 0:
        return False
    layer = QgsRasterLayer(str(file_path), os.path.basename(file_path))
    if not layer.isValid() or layer.width() <= 0 or layer.height() <= 0:
        return False
    dataset = gdal.Open(str(file_path), gdal.GA_ReadOnly)
    if dataset is None:
        return False
    try:
        if dataset.RasterCount < 1:
            return False
        for band_index in range(1, dataset.RasterCount + 1):
            band = dataset.GetRasterBand(band_index)
            if band is None or band.GetStatistics(False, True) is None:
                return False
        return True
    except Exception as error:
        print(f"Rasterio patikros klaida: {error}")
        return False
    finally:
        dataset = None

def get_aoi_layer():
    path = os.path.abspath(os.fspath(config.AOI_FILE))
    if not os.path.isfile(path):
        raise RuntimeError(f"Teritorijos failas nerastas: {path}")
    layer = QgsVectorLayer(path, "AOI", "ogr")
    if not layer.isValid() or not layer.crs().isValid() or layer.featureCount() == 0:
        raise RuntimeError(f"Teritorijos failas netinkamas arba be CRS: {path}")
    return layer


def get_target_crs():
    layer = get_aoi_layer()
    transform = QgsCoordinateTransform(
        layer.crs(),
        QgsCoordinateReferenceSystem("EPSG:4326"),
        QgsProject.instance(),
    )
    center = transform.transform(layer.extent().center())
    lon, lat = center.x(), center.y()
    if not (-180 <= lon <= 180 and -80 <= lat <= 84):
        raise RuntimeError("AOI centras nepatenka į palaikomas UTM ribas.")
    zone = min(60, max(1, int((lon + 180) // 6) + 1))
    epsg = (32600 if lat >= 0 else 32700) + zone
    return f"EPSG:{epsg}"


def aoi_signature(target_crs):
    """Identifikatorius pagal AOI geometriją ir tikslinę projekciją."""
    layer = get_aoi_layer()
    geometries = sorted(
        feature.geometry().asWkb().data().hex()
        for feature in layer.getFeatures()
        if feature.hasGeometry() and not feature.geometry().isEmpty()
    )
    if not geometries:
        raise RuntimeError("AOI faile nėra geometrijų.")
    payload = json.dumps(
        {"crs": layer.crs().toWkt(), "geometries": geometries,
         "target_crs": target_crs},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _read_signature(path):
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None


def _write_signature(path, signature):
    tmp_path = str(path) + ".tmp"
    Path(tmp_path).write_text(signature, encoding="utf-8")
    os.replace(tmp_path, path)


def get_product_signature(date):
    metadata_path = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date,
        "metadata.json"
    )

    with open(metadata_path, "r", encoding="utf-8") as file:
        metadata = json.load(file)

    signature = metadata.get("product_signature")

    if not signature or not isinstance(signature, str):
        raise RuntimeError(
            "metadata.json nėra product_signature."
        )

    return signature


def find_product_xml(jp2_path):
    """Suranda XML, priklausantį konkrečiam JP2 produktui."""
    path = Path(jp2_path).resolve()

    for parent in path.parents:
        if parent.name.endswith(".SAFE"):
            xml_path = parent / "MTD_MSIL2A.xml"
            if xml_path.is_file():
                return xml_path

    raise FileNotFoundError(
        f"Nerastas MTD_MSIL2A.xml produktui: {jp2_path}"
    )


def prepare_reflectance_raster(
    input_file,
    name,
    output_file,
    target_crs
):
    """Konvertuoja JP2 į Float32 atspindžio rastrą."""

    xml_path = find_product_xml(input_file)
    metadata = read_reflectance_metadata(xml_path)

    offset = get_band_offset(metadata, name)
    quantification = metadata["quantification"]

    source = gdal.Open(str(input_file))
    if source is None:
        raise RuntimeError(f"Nepavyko atidaryti {input_file}")

    os.makedirs(os.path.dirname(output_file), exist_ok=True)

    temp_file = output_file + ".tmp.tif"

    if os.path.exists(temp_file):
        os.remove(temp_file)

    # Reprojektuojame, išlaikydami DN reikšmes.
    # Sentinel-2 DN=0 yra NoData.
    warped = gdal.Warp(
        temp_file,
        source,
        dstSRS=target_crs,
        resampleAlg=gdal.GRA_NearestNeighbour,
        srcNodata=0,
        dstNodata=-9999,
        outputType=gdal.GDT_Float32,
        creationOptions=[
            "TILED=YES",
            "COMPRESS=LZW",
            "BIGTIFF=IF_SAFER",
        ],
    )

    if warped is None:
        raise RuntimeError("Nepavyko reprojektuoti rastrio.")

    warped = None
    source = None

    dataset = gdal.Open(temp_file, gdal.GA_Update)
    if dataset is None:
        raise RuntimeError("Nepavyko atidaryti laikino TIFF.")

    band = dataset.GetRasterBand(1)

    # Skaitome blokais, kad neužimtume visos RAM.
    block_size = 512

    for y in range(0, dataset.RasterYSize, block_size):
        rows = min(block_size, dataset.RasterYSize - y)

        for x in range(0, dataset.RasterXSize, block_size):
            cols = min(block_size, dataset.RasterXSize - x)

            values = band.ReadAsArray(
                x, y, cols, rows
            ).astype(np.float32)

            valid = (
                np.isfinite(values)
                & (values != -9999)
                & (values != 32767)
            )

            result = np.full(
                values.shape, -9999, dtype=np.float32
            )

            result[valid] = (
                values[valid] + offset
            ) / quantification

            band.WriteArray(result, x, y)

    band.SetNoDataValue(-9999)
    band.FlushCache()
    dataset.FlushCache()
    dataset = None

    os.replace(temp_file, output_file)

    print(
        f"Atspindžio rastras paruoštas: {name} "
        f"(offset={offset}, Q={quantification})"
    )

    return output_file


def process_raster(date, name, pattern, target_crs=None, signature=None):
    print(f"\n{'=' * 45}\nAPDOROJAMA: {name}\n{'=' * 45}")

    target_crs = target_crs or get_target_crs()
    signature = signature or aoi_signature(target_crs)
    date_dir = os.path.join(config.DOWNLOAD_BASE_DIR, date)
    output_dir = os.path.join(date_dir, "processed")
    temp_dir = os.path.join(output_dir, "temp_reprojected")
    vrt_dir = os.path.join(output_dir, "vrt")
    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(vrt_dir, exist_ok=True)

    clipped_path = os.path.join(output_dir, f"{name}_LT.tif")
    signature_path = clipped_path + ".aoi.sha256"
    product_signature = get_product_signature(date)
    product_signature_path = clipped_path + ".products.sha256"
    algorithm_signature_path = (
        clipped_path + ".algorithm"
    )

    expected_algorithm = (
        RASTER_ALGORITHM_VERSION
        if name.startswith("B")
        else "standard-v1"
    )

    if (
        is_valid_raster(clipped_path)
        and _read_signature(signature_path) == signature
        and _read_signature(product_signature_path)
            == product_signature
        and _read_signature(algorithm_signature_path)
            == expected_algorithm
    ):
        print(f"{name}: rezultatas jau tinkamas. Praleidžiama.")
        return True

    files = find_files(date_dir, pattern)
    if not files:
        print(f"{name}: failų pagal {pattern} nerasta.")
        return False

    print(f"Rasta failų: {len(files)} | Tikslinis CRS: {target_crs}")
    merge_files = []
    spectral_band = name.startswith("B")

    for index, input_file in enumerate(files, start=1):
        try:
            if not is_valid_raster(input_file):
                raise RuntimeError(f"Netinkamas pradinis rastras: {input_file}")
            source_crs = get_raster_crs(input_file)
            print(f"[{index}/{len(files)}] {os.path.basename(input_file)} ({source_crs})")

            if spectral_band:
                file_id = hashlib.sha256(
                    (
                        os.path.abspath(input_file)
                        + target_crs
                        + product_signature
                    ).encode("utf-8")
                ).hexdigest()[:20]

                reflectance_dir = os.path.join(
                    output_dir, "reflectance_temp"
                )

                os.makedirs(reflectance_dir, exist_ok=True)

                reflectance_path = os.path.join(
                    reflectance_dir,
                    f"{name}_{file_id}.tif"
                )

                # Kol kas perskaičiuojame kiekvieną kartą,
                # kad nenaudotume pasenusio laikino failo.
                prepare_reflectance_raster(
                    input_file,
                    name,
                    reflectance_path,
                    target_crs
                )

                merge_files.append(reflectance_path)
                continue

            if source_crs == target_crs:
                merge_files.append(input_file)
                continue

            file_id = hashlib.sha256(
                os.path.abspath(input_file).encode("utf-8")
            ).hexdigest()[:16]
            target_tag = target_crs.replace(":", "_")
            output_file = os.path.join(
                temp_dir, f"{name}_{file_id}_{target_tag}.tif"
            )
            temp_file = output_file + ".tmp.tif"

            if is_valid_raster(output_file):
                merge_files.append(output_file)
                continue

            if os.path.exists(temp_file):
                os.remove(temp_file)

            processing.run("gdal:warpreproject", {
                "INPUT": input_file,
                "SOURCE_CRS": source_crs,
                "TARGET_CRS": target_crs,
                "RESAMPLING": 0,
                "NODATA": None,
                "TARGET_RESOLUTION": None,
                "OPTIONS": "",
                "DATA_TYPE": 0,
                "TARGET_EXTENT": None,
                "TARGET_EXTENT_CRS": None,
                "MULTITHREADING": False,
                "EXTRA": "-wo NUM_THREADS=1",
                "OUTPUT": temp_file,
            })

            if not is_valid_raster(temp_file):
                raise RuntimeError(f"Reprojekcijos rezultatas netinkamas: {temp_file}")
            os.replace(temp_file, output_file)
            merge_files.append(output_file)

        except Exception as error:
            print(f"{name}: reprojekcijos klaida: {error}")
            return False

    if not merge_files:
        print(f"{name}: nėra rastrų mozaikai.")
        return False

    vrt_path = os.path.join(vrt_dir, f"{name}_mosaic.vrt")
    try:
        # VRT atkuriame kiekvieną kartą, nes pradinių produktų rinkinys gali keistis.
        if os.path.exists(vrt_path):
            os.remove(vrt_path)
        processing.run("gdal:buildvirtualraster", {
            "INPUT": merge_files,
            "RESOLUTION": 0,
            "SEPARATE": False,
            "PROJ_DIFFERENCE": False,
            "ADD_ALPHA": False,
            "ASSIGN_CRS": target_crs,
            "RESAMPLING": 0,
            # "SRC_NODATA": None, # if name == "TCI_10m" else "0",
            "SRC_NODATA": "-9999" if spectral_band else None,
            "EXTRA": "",
            "OUTPUT": vrt_path,
        })

        temp_clipped = clipped_path + ".tmp.tif"
        if os.path.exists(temp_clipped):
            os.remove(temp_clipped)

        print(f"Apkarpoma pagal AOI: {config.AOI_FILE}")
        processing.run("gdal:cliprasterbymasklayer", {
            "INPUT": vrt_path,
            "MASK": os.path.abspath(os.fspath(config.AOI_FILE)),
            "SOURCE_CRS": target_crs,
            "TARGET_CRS": target_crs,
            # "NODATA": None if name == "TCI_10m" else 0,
            # "ALPHA_BAND": name == "TCI_10m",
            # "NODATA": -9999 if name not in ("TCI_10m", "SCL_20m") else None,
            "NODATA": -9999 if spectral_band else (
                None if name == "TCI_10m" else 0
            ),
            "ALPHA_BAND": name == "TCI_10m",
            # "ALPHA_BAND": False,
            "CROP_TO_CUTLINE": True,
            "KEEP_RESOLUTION": True,
            "SET_RESOLUTION": False,
            "X_RESOLUTION": None,
            "Y_RESOLUTION": None,
            "MULTITHREADING": True,
            "OPTIONS": "TILED=YES|COMPRESS=LZW|BIGTIFF=IF_SAFER",
            # "DATA_TYPE": 0,
            "DATA_TYPE": 6 if spectral_band else 0, #tvarkyti
            "EXTRA": "-wo NUM_THREADS=ALL_CPUS",
            "OUTPUT": temp_clipped,
        })

        if not is_valid_raster(temp_clipped):
            raise RuntimeError("Apkarpymo rezultatas netinkamas arba tuščias.")

        # Pašaliname seną žymą PRIEŠ pakeisdami rezultatą.
        if os.path.exists(signature_path):
            os.remove(signature_path)
        if os.path.exists(product_signature_path):
            os.remove(product_signature_path)
        os.replace(temp_clipped, clipped_path)
        _write_signature(signature_path, signature)
        _write_signature(
            algorithm_signature_path,
            expected_algorithm
        )
        _write_signature(
            product_signature_path,
            product_signature
        )
        print(f"{name} BAIGTA: {clipped_path}")
        return True

    except Exception as error:
        print(f"{name}: VRT / apkarpymo klaida: {error}")
        return False


# def process_all_rasters(date):
#     print(f"\n{'=' * 45}\nSENTINEL-2 RASTERIŲ APDOROJIMAS\nData: {date}")
#     try:
#         target_crs = get_target_crs()
#         signature = aoi_signature(target_crs)
#     except Exception as error:
#         print(f"AOI klaida: {error}")
#         return False

#     print(f"AOI: {config.AOI_FILE}")
#     print(f"Tikslinis CRS: {target_crs}")
#     success_count = 0
#     failed_count = 0

#     for index, (name, pattern) in enumerate(RASTERS, start=1):
#         print(f"\n[{index}/{len(RASTERS)}] {name}")
#         try:
#             success = process_raster(
#                 date, name, pattern, target_crs=target_crs, signature=signature
#             )
#         except Exception as error:
#             print(f"{name}: netikėta klaida: {error}")
#             success = False
#         if success:
#             success_count += 1
#         else:
#             failed_count += 1

#     print(f"\nAPDOROJIMAS BAIGTAS | Sėkmingai: {success_count} | "
#           f"Nepavyko: {failed_count} | Iš viso: {len(RASTERS)}")
#     return failed_count == 0



def process_all_rasters(
    date,
    selected_rasters=None,
    selected_indices=None
):
    print(
        f"\n{'=' * 45}\n"
        f"SENTINEL-2 RASTERIŲ APDOROJIMAS\n"
        f"Data: {date}"
    )

    try:
        selection = resolve_processing_selection(
            selected_rasters,
            selected_indices
        )

        target_crs = get_target_crs()
        signature = aoi_signature(target_crs)

    except Exception as error:
        print(f"Apdorojimo nustatymų klaida: {error}")
        return False

    rasters_to_process = [
        (name, pattern)
        for name, pattern in RASTERS
        if name in selection["required_rasters"]
    ]

    print(f"AOI: {config.AOI_FILE}")
    print(f"Tikslinis CRS: {target_crs}")
    print(f"Apdorojamos juostos: {len(rasters_to_process)}")
    print(f"Pasirinkti indeksai: {sorted(selection['indices'])}")

    success_count = 0
    failed_count = 0

    for index, (name, pattern) in enumerate(
        rasters_to_process, start=1
    ):
        print(
            f"\n[{index}/{len(rasters_to_process)}] {name}"
        )

        try:
            success = process_raster(
                date,
                name,
                pattern,
                target_crs=target_crs,
                signature=signature
            )

        except Exception as error:
            print(f"{name}: netikėta klaida: {error}")
            success = False

        if success:
            success_count += 1
        else:
            failed_count += 1

    print(
        f"\nRASTRŲ APDOROJIMAS BAIGTAS | "
        f"Sėkmingai: {success_count} | "
        f"Nepavyko: {failed_count}"
    )

    
    if failed_count > 0:
        print(
            "\nKLAIDA: kai kurie rastrai nebuvo apdoroti. "
            "Indeksų generavimas nepradedamas."
        )
        return False

    selected_index_names = sorted(selection["indices"])

    if selected_index_names:
        print()
        print("=" * 45)
        print("SPEKTRINIŲ INDEKSŲ GENERAVIMAS")
        print("=" * 45)

        date_dir = os.path.join(
            config.DOWNLOAD_BASE_DIR,
            date
        )

        try:
            indices_success = generate_indices(
                date_dir,
                selected_indices=selected_index_names
            )

            if not indices_success:
                print("KLAIDA: indeksų generavimas nepavyko.")
                return False

        except Exception as error:
            print(
                f"KLAIDA generuojant indeksus: {error}"
            )
            return False

    print()
    print("=" * 45)
    print("VISAS APDOROJIMAS BAIGTAS SĖKMINGAI")
    print("=" * 45)

    return True


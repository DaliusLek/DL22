import os
import glob

from qgis.core import QgsRasterLayer
import processing

# from config import DOWNLOAD_BASE_DIR, AOI_FILE
import config


TARGET_CRS = "EPSG:32635"



def find_files(date_dir, pattern):
    """
    Rekursyviai suranda Sentinel-2 failus pagal pattern.
    """
    return glob.glob(
        os.path.join(date_dir, "**", pattern),
        recursive=True
    )


def get_raster_crs(file_path):

    layer = QgsRasterLayer(
        file_path,
        "temp"
    )

    if not layer.isValid():
        raise RuntimeError(
            f"Nepavyko atidaryti rasterio: {file_path}"
        )

    return layer.crs().authid()


def is_valid_raster(file_path):

    if not os.path.isfile(file_path):
        return False

    if os.path.getsize(file_path) == 0:
        return False

    layer = QgsRasterLayer(
        file_path,
        os.path.basename(file_path)
    )

    if not layer.isValid():
        return False

    if layer.width() <= 0 or layer.height() <= 0:
        return False

    from osgeo import gdal

    dataset = gdal.Open(file_path)

    if dataset is None:
        return False

    try:
        for band_index in range(1, dataset.RasterCount + 1):

            band = dataset.GetRasterBand(band_index)

            if band.GetStatistics(False, True) is None:
                return False

        return True

    except Exception as error:

        print(f"Rasterio patikros klaida: {error}")
        return False

    finally:
        dataset = None


def process_raster(date, name, pattern):

    print()
    print("==============================================")
    print(f"APDOROJAMA: {name}")
    print("==============================================")

    date_dir = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        date
    )

    output_dir = os.path.join(
        date_dir,
        "processed"
    )

    temp_dir = os.path.join(
        output_dir,
        "temp_reprojected"
    )

    vrt_dir = os.path.join(
        output_dir,
        "vrt"
    )

    os.makedirs(
        output_dir,
        exist_ok=True
    )

    os.makedirs(
        temp_dir,
        exist_ok=True
    )

    os.makedirs(
        vrt_dir,
        exist_ok=True
    )


    clipped_path = os.path.join(
        output_dir,
        f"{name}_LT.tif"
    )
    if is_valid_raster(clipped_path):

        print(
            f"{name}: galutinis failas jau egzistuoja."
        )

        print("Praleidžiama.")

        return True

    files = find_files(
        date_dir,
        pattern
    )

    print(f"DEBUG DOWNLOAD_BASE_DIR: {config.DOWNLOAD_BASE_DIR}")
    print(f"DEBUG DATE_DIR: {date_dir}")
    print(f"DEBUG DATE_DIR EXISTS: {os.path.isdir(date_dir)}")
    print(f"DEBUG JP2 COUNT: {len(find_files(date_dir, '*.jp2'))}")
    print(f"DEBUG FIRST JP2: {find_files(date_dir, '*.jp2')[:5]}")

    if not files:

        print(
            f"{name}: failų pagal {pattern} nerasta."
        )

        return False

    print(
        f"Rasta failų: {len(files)}"
    )

    epsg34_files = []
    epsg35_files = []

    for file_path in files:

        try:

            crs = get_raster_crs(
                file_path
            )

        except Exception as error:

            print(
                f"Nepavyko nustatyti CRS:"
                f"\n{file_path}"
                f"\n{error}"
            )

            continue

        if crs == "EPSG:32634":

            epsg34_files.append(
                file_path
            )

        elif crs == "EPSG:32635":

            epsg35_files.append(
                file_path
            )

        else:

            print(
                f"Nežinomas CRS: {crs}"
            )

            print(
                f"Failas: {file_path}"
            )

    print(
        f"EPSG:32634: {len(epsg34_files)}"
    )

    print(
        f"EPSG:32635: {len(epsg35_files)}"
    )

    if not epsg34_files and not epsg35_files:

        print(
            f"{name}: tinkamų rasterių nėra."
        )

        return False

    reprojected_files = []

    if epsg34_files:

        print()
        print(
            "Reprojektuojami EPSG:32634 -> EPSG:32635..."
        )

    for index, input_file in enumerate(
        epsg34_files,
        start=1
    ):

        base_name = os.path.splitext(
            os.path.basename(input_file)
        )[0]

        output_file = os.path.join(
            temp_dir,
            f"{name}_{base_name}_32635.tif"
        )

        temp_file = os.path.join(
            temp_dir,
            f"{name}_{base_name}_32635.tmp.tif"
        )

        print(
            f"[{index}/{len(epsg34_files)}] "
            f"{base_name}"
        )

        if os.path.exists(output_file):

            if is_valid_raster(output_file):

                print("Jau reprojektuotas ir patikrintas - skip")

                reprojected_files.append(output_file)
                continue

            print("Sugadintas TIFF - šalinamas")

            os.remove(output_file)

        if os.path.exists(temp_file):
            os.remove(temp_file)

        print("Reprojektuojama...")

        try:

            print("Tikrinamas originalus JP2...")

            if not is_valid_raster(input_file):
                print("ORIGINALUS JP2 YRA SUGADINTAS:")
                print(input_file)
                return False

            print("Originalus JP2 patikrintas - OK")

            processing.run(
                "gdal:warpreproject",
                {
                    "INPUT": input_file,
                    "SOURCE_CRS": "EPSG:32634",
                    "TARGET_CRS": TARGET_CRS,
                    "RESAMPLING": 0,
                    "NODATA": 0,
                    "TARGET_RESOLUTION": None,
                    "OPTIONS": "",
                    "DATA_TYPE": 0,
                    "TARGET_EXTENT": None,
                    "TARGET_EXTENT_CRS": None,

                    "MULTITHREADING": False,
                    "EXTRA": "-wo NUM_THREADS=1",

                    "OUTPUT": temp_file
                }
            )

            print("Tikrinamas sukurtas TIFF...")

            if not is_valid_raster(temp_file):

                raise RuntimeError(
                    f"Reprojekcijos rezultatas sugadintas: "
                    f"{temp_file}"
                )

            os.replace(
                temp_file,
                output_file
            )

            reprojected_files.append(
                output_file
            )

            print("Reprojekcija sėkminga.")

        except Exception as error:

            print("REPROJEKCIJOS KLAIDA:")
            print(error)

            if os.path.exists(temp_file):
                os.remove(temp_file)

            return False


    merge_files = (
        epsg35_files
        + reprojected_files
    )

    if not merge_files:

        print(
            f"{name}: nėra failų mozaikai."
        )

        return False

    print()
    print(
        f"Mozaikai naudojama failų: "
        f"{len(merge_files)}"
    )


    vrt_path = os.path.join(
        vrt_dir,
        f"{name}_mosaic.vrt"
    )

    print()
    print(
        "Kuriama virtuali VRT mozaika..."
    )

    try:

        processing.run(
            "gdal:buildvirtualraster",
            {
                "INPUT":
                    merge_files,

                "RESOLUTION":
                    0,

                "SEPARATE":
                    False,

                "PROJ_DIFFERENCE":
                    False,

                "ADD_ALPHA":
                    False,

                "ASSIGN_CRS":
                    TARGET_CRS,

                "RESAMPLING":
                    0,

                "SRC_NODATA":
                    "0",

                "EXTRA":
                    "",

                "OUTPUT":
                    vrt_path
            }
        )

    except Exception as error:

        print(
            "VRT KŪRIMO KLAIDA:"
        )

        print(error)

        return False

    print(
        f"VRT sukurta: {vrt_path}"
    )


    print()
    print(
        "Apkarpoma pagal LR teritoriją..."
    )

    try:

        processing.run(
            "gdal:cliprasterbymasklayer",
            {
                "INPUT":
                    vrt_path,

                "MASK":
                    config.AOI_FILE,

                "SOURCE_CRS":
                    TARGET_CRS,

                "TARGET_CRS":
                    TARGET_CRS,

                "NODATA":
                    0,

                "ALPHA_BAND":
                    False,

                "CROP_TO_CUTLINE":
                    True,

                "KEEP_RESOLUTION":
                    True,

                "SET_RESOLUTION":
                    False,

                "X_RESOLUTION":
                    None,

                "Y_RESOLUTION":
                    None,

                "MULTITHREADING":
                    True,

                "OPTIONS":
                    "TILED=YES|COMPRESS=LZW|BIGTIFF=IF_SAFER",

                "DATA_TYPE":
                    0,

                "EXTRA":
                    "-wo NUM_THREADS=ALL_CPUS",

                "OUTPUT":
                    clipped_path
            }
        )

    except Exception as error:

        print(
            "APKARPYMO KLAIDA:"
        )

        print(error)

        return False

    print()
    print(
        f"{name} BAIGTA."
    )

    print(
        f"Rezultatas: {clipped_path}"
    )

    return True


def process_all_rasters(date):

    print()
    print("==============================================")
    print("SENTINEL-2 RASTERIŲ APDOROJIMAS")
    print("==============================================")

    print(
        f"Data: {date}"
    )

    rasters = [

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
        ("WVP_10m", "*WVP_10m.jp2")
    ]

    success_count = 0
    failed_count = 0

    total = len(rasters)

    for index, (name, pattern) in enumerate(
        rasters,
        start=1
    ):

        print()
        print(
            f"[{index}/{total}] {name}"
        )

        try:

            success = process_raster(
                date,
                name,
                pattern
            )

            if success:
                success_count += 1

            else:
                failed_count += 1

        except Exception as error:

            print()
            print(
                f"{name} netikėta klaida:"
            )

            print(error)

            failed_count += 1

    print()
    print("==============================================")
    print("APDOROJIMAS BAIGTAS")
    print("==============================================")

    print(
        f"Sėkmingai: {success_count}"
    )

    print(
        f"Nepavyko: {failed_count}"
    )

    print(
        f"Iš viso: {total}"
    )

    return failed_count == 0
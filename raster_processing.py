# import os
# import glob

# from qgis.core import QgsRasterLayer
# import processing

# # from config import DOWNLOAD_BASE_DIR, AOI_FILE
# import config


# # TARGET_CRS = "EPSG:32635"

# from qgis.core import QgsVectorLayer, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject

# def get_target_crs():
#     layer = QgsVectorLayer(str(config.AOI_FILE), "AOI", "ogr")

#     if not layer.isValid():
#         raise RuntimeError(
#             f"Nepavyko atidaryti teritorijos failo: {config.AOI_FILE}"
#         )

#     if not layer.crs().isValid():
#         raise RuntimeError("Teritorijos CRS nenurodytas.")

#     extent = layer.extent()
#     center = extent.center()

#     transform = QgsCoordinateTransform(
#         layer.crs(),
#         QgsCoordinateReferenceSystem("EPSG:4326"),
#         QgsProject.instance()
#     )

#     center_wgs84 = transform.transform(center)

#     lon = center_wgs84.x()
#     lat = center_wgs84.y()

#     if not (-180 <= lon <= 180 and -80 <= lat <= 84):
#         raise RuntimeError(
#             "Teritorija nepatenka i palaikomas UTM ribas."
#         )

#     zone = min(60, max(1, int((lon + 180) / 6) + 1))

#     epsg = 32600 + zone if lat >= 0 else 32700 + zone

#     return f"EPSG:{epsg}"




# def find_files(date_dir, pattern):
#     """
#     Rekursyviai suranda Sentinel-2 failus pagal pattern.
#     """
#     return glob.glob(
#         os.path.join(date_dir, "**", pattern),
#         recursive=True
#     )


# def get_raster_crs(file_path):

#     layer = QgsRasterLayer(
#         file_path,
#         "temp"
#     )

#     if not layer.isValid():
#         raise RuntimeError(
#             f"Nepavyko atidaryti rasterio: {file_path}"
#         )

#     return layer.crs().authid()


# def is_valid_raster(file_path):

#     if not os.path.isfile(file_path):
#         return False

#     if os.path.getsize(file_path) == 0:
#         return False

#     layer = QgsRasterLayer(
#         file_path,
#         os.path.basename(file_path)
#     )

#     if not layer.isValid():
#         return False

#     if layer.width() <= 0 or layer.height() <= 0:
#         return False

#     from osgeo import gdal

#     dataset = gdal.Open(file_path)

#     if dataset is None:
#         return False

#     try:
#         for band_index in range(1, dataset.RasterCount + 1):

#             band = dataset.GetRasterBand(band_index)

#             if band.GetStatistics(False, True) is None:
#                 return False

#         return True

#     except Exception as error:

#         print(f"Rasterio patikros klaida: {error}")
#         return False

#     finally:
#         dataset = None


# def process_raster(date, name, pattern):

#     print()
#     print("==============================================")
#     print(f"APDOROJAMA: {name}")
#     print("==============================================")

#     date_dir = os.path.join(
#         config.DOWNLOAD_BASE_DIR,
#         date
#     )

#     output_dir = os.path.join(
#         date_dir,
#         "processed"
#     )

#     temp_dir = os.path.join(
#         output_dir,
#         "temp_reprojected"
#     )

#     vrt_dir = os.path.join(
#         output_dir,
#         "vrt"
#     )

#     os.makedirs(
#         output_dir,
#         exist_ok=True
#     )

#     os.makedirs(
#         temp_dir,
#         exist_ok=True
#     )

#     os.makedirs(
#         vrt_dir,
#         exist_ok=True
#     )


#     clipped_path = os.path.join(
#         output_dir,
#         f"{name}_LT.tif"
#     )
#     if is_valid_raster(clipped_path):

#         print(
#             f"{name}: galutinis failas jau egzistuoja."
#         )

#         print("Praleidžiama.")

#         return True

#     files = find_files(
#         date_dir,
#         pattern
#     )

#     print(f"DEBUG DOWNLOAD_BASE_DIR: {config.DOWNLOAD_BASE_DIR}")
#     print(f"DEBUG DATE_DIR: {date_dir}")
#     print(f"DEBUG DATE_DIR EXISTS: {os.path.isdir(date_dir)}")
#     print(f"DEBUG JP2 COUNT: {len(find_files(date_dir, '*.jp2'))}")
#     print(f"DEBUG FIRST JP2: {find_files(date_dir, '*.jp2')[:5]}")

#     if not files:

#         print(
#             f"{name}: failų pagal {pattern} nerasta."
#         )

#         return False

#     print(
#         f"Rasta failų: {len(files)}"
#     )

#     epsg34_files = []
#     epsg35_files = []

#     for file_path in files:

#         try:

#             crs = get_raster_crs(
#                 file_path
#             )

#         except Exception as error:

#             print(
#                 f"Nepavyko nustatyti CRS:"
#                 f"\n{file_path}"
#                 f"\n{error}"
#             )

#             continue

#         if crs == "EPSG:32634":

#             epsg34_files.append(
#                 file_path
#             )

#         elif crs == "EPSG:32635":

#             epsg35_files.append(
#                 file_path
#             )

#         else:

#             print(
#                 f"Nežinomas CRS: {crs}"
#             )

#             print(
#                 f"Failas: {file_path}"
#             )

#     print(
#         f"EPSG:32634: {len(epsg34_files)}"
#     )

#     print(
#         f"EPSG:32635: {len(epsg35_files)}"
#     )

#     if not epsg34_files and not epsg35_files:

#         print(
#             f"{name}: tinkamų rasterių nėra."
#         )

#         return False

#     reprojected_files = []

#     if epsg34_files:

#         print()
#         print(
#             "Reprojektuojami EPSG:32634 -> EPSG:32635..."
#         )

#     for index, input_file in enumerate(
#         epsg34_files,
#         start=1
#     ):

#         base_name = os.path.splitext(
#             os.path.basename(input_file)
#         )[0]

#         output_file = os.path.join(
#             temp_dir,
#             f"{name}_{base_name}_32635.tif"
#         )

#         temp_file = os.path.join(
#             temp_dir,
#             f"{name}_{base_name}_32635.tmp.tif"
#         )

#         print(
#             f"[{index}/{len(epsg34_files)}] "
#             f"{base_name}"
#         )

#         if os.path.exists(output_file):

#             if is_valid_raster(output_file):

#                 print("Jau reprojektuotas ir patikrintas - skip")

#                 reprojected_files.append(output_file)
#                 continue

#             print("Sugadintas TIFF - šalinamas")

#             os.remove(output_file)

#         if os.path.exists(temp_file):
#             os.remove(temp_file)

#         print("Reprojektuojama...")

#         try:

#             print("Tikrinamas originalus JP2...")

#             if not is_valid_raster(input_file):
#                 print("ORIGINALUS JP2 YRA SUGADINTAS:")
#                 print(input_file)
#                 return False

#             print("Originalus JP2 patikrintas - OK")

#             processing.run(
#                 "gdal:warpreproject",
#                 {
#                     "INPUT": input_file,
#                     "SOURCE_CRS": "EPSG:32634",
#                     "TARGET_CRS": TARGET_CRS,
#                     "RESAMPLING": 0,
#                     "NODATA": 0,
#                     "TARGET_RESOLUTION": None,
#                     "OPTIONS": "",
#                     "DATA_TYPE": 0,
#                     "TARGET_EXTENT": None,
#                     "TARGET_EXTENT_CRS": None,

#                     "MULTITHREADING": False,
#                     "EXTRA": "-wo NUM_THREADS=1",

#                     "OUTPUT": temp_file
#                 }
#             )

#             print("Tikrinamas sukurtas TIFF...")

#             if not is_valid_raster(temp_file):

#                 raise RuntimeError(
#                     f"Reprojekcijos rezultatas sugadintas: "
#                     f"{temp_file}"
#                 )

#             os.replace(
#                 temp_file,
#                 output_file
#             )

#             reprojected_files.append(
#                 output_file
#             )

#             print("Reprojekcija sėkminga.")

#         except Exception as error:

#             print("REPROJEKCIJOS KLAIDA:")
#             print(error)

#             if os.path.exists(temp_file):
#                 os.remove(temp_file)

#             return False


#     merge_files = (
#         epsg35_files
#         + reprojected_files
#     )

#     if not merge_files:

#         print(
#             f"{name}: nėra failų mozaikai."
#         )

#         return False

#     print()
#     print(
#         f"Mozaikai naudojama failų: "
#         f"{len(merge_files)}"
#     )


#     vrt_path = os.path.join(
#         vrt_dir,
#         f"{name}_mosaic.vrt"
#     )

#     print()
#     print(
#         "Kuriama virtuali VRT mozaika..."
#     )

#     try:

#         processing.run(
#             "gdal:buildvirtualraster",
#             {
#                 "INPUT":
#                     merge_files,

#                 "RESOLUTION":
#                     0,

#                 "SEPARATE":
#                     False,

#                 "PROJ_DIFFERENCE":
#                     False,

#                 "ADD_ALPHA":
#                     False,

#                 "ASSIGN_CRS":
#                     TARGET_CRS,

#                 "RESAMPLING":
#                     0,

#                 "SRC_NODATA":
#                     "0",

#                 "EXTRA":
#                     "",

#                 "OUTPUT":
#                     vrt_path
#             }
#         )

#     except Exception as error:

#         print(
#             "VRT KŪRIMO KLAIDA:"
#         )

#         print(error)

#         return False

#     print(
#         f"VRT sukurta: {vrt_path}"
#     )


#     print()
#     print(
#         "Apkarpoma pagal turimą teritoriją..."
#     )

#     try:

#         processing.run(
#             "gdal:cliprasterbymasklayer",
#             {
#                 "INPUT":
#                     vrt_path,

#                 "MASK":
#                     config.AOI_FILE,

#                 "SOURCE_CRS":
#                     TARGET_CRS,

#                 "TARGET_CRS":
#                     TARGET_CRS,

#                 "NODATA":
#                     0,

#                 "ALPHA_BAND":
#                     False,

#                 "CROP_TO_CUTLINE":
#                     True,

#                 "KEEP_RESOLUTION":
#                     True,

#                 "SET_RESOLUTION":
#                     False,

#                 "X_RESOLUTION":
#                     None,

#                 "Y_RESOLUTION":
#                     None,

#                 "MULTITHREADING":
#                     True,

#                 "OPTIONS":
#                     "TILED=YES|COMPRESS=LZW|BIGTIFF=IF_SAFER",

#                 "DATA_TYPE":
#                     0,

#                 "EXTRA":
#                     "-wo NUM_THREADS=ALL_CPUS",

#                 "OUTPUT":
#                     clipped_path
#             }
#         )

#     except Exception as error:

#         print(
#             "APKARPYMO KLAIDA:"
#         )

#         print(error)

#         return False

#     print()
#     print(
#         f"{name} BAIGTA."
#     )

#     print(
#         f"Rezultatas: {clipped_path}"
#     )

#     return True


# def process_all_rasters(date):

#     print()
#     print("==============================================")
#     print("SENTINEL-2 RASTERIŲ APDOROJIMAS")
#     print("==============================================")

#     print(
#         f"Data: {date}"
#     )

#     rasters = [

#         ("B01_60m", "*B01_60m.jp2"),

#         ("B02_10m", "*B02_10m.jp2"),
#         ("B03_10m", "*B03_10m.jp2"),
#         ("B04_10m", "*B04_10m.jp2"),

#         ("B05_20m", "*B05_20m.jp2"),
#         ("B06_20m", "*B06_20m.jp2"),
#         ("B07_20m", "*B07_20m.jp2"),

#         ("B08_10m", "*B08_10m.jp2"),
#         ("B8A_20m", "*B8A_20m.jp2"),

#         ("B09_60m", "*B09_60m.jp2"),

#         ("B11_20m", "*B11_20m.jp2"),
#         ("B12_20m", "*B12_20m.jp2"),

#         ("SCL_20m", "*SCL_20m.jp2"),
#         ("TCI_10m", "*TCI_10m.jp2"),
#         ("AOT_10m", "*AOT_10m.jp2"),
#         ("WVP_10m", "*WVP_10m.jp2")
#     ]

#     success_count = 0
#     failed_count = 0

#     total = len(rasters)

#     for index, (name, pattern) in enumerate(
#         rasters,
#         start=1
#     ):

#         print()
#         print(
#             f"[{index}/{total}] {name}"
#         )

#         try:

#             success = process_raster(
#                 date,
#                 name,
#                 pattern
#             )

#             if success:
#                 success_count += 1

#             else:
#                 failed_count += 1

#         except Exception as error:

#             print()
#             print(
#                 f"{name} netikėta klaida:"
#             )

#             print(error)

#             failed_count += 1

#     print()
#     print("==============================================")
#     print("APDOROJIMAS BAIGTAS")
#     print("==============================================")

#     print(
#         f"Sėkmingai: {success_count}"
#     )

#     print(
#         f"Nepavyko: {failed_count}"
#     )

#     print(
#         f"Iš viso: {total}"
#     )

#     return failed_count == 0




import glob
import hashlib
import json
import os
from pathlib import Path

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

    # Senasis pavadinimas paliekamas dėl validation.py suderinamumo.
    clipped_path = os.path.join(output_dir, f"{name}_LT.tif")
    signature_path = clipped_path + ".aoi.sha256"

    if (is_valid_raster(clipped_path)
            and _read_signature(signature_path) == signature):
        print(f"{name}: rezultatas šiai teritorijai jau yra. Praleidžiama.")
        return True

    files = find_files(date_dir, pattern)
    if not files:
        print(f"{name}: failų pagal {pattern} nerasta.")
        return False

    print(f"Rasta failų: {len(files)} | Tikslinis CRS: {target_crs}")
    merge_files = []

    for index, input_file in enumerate(files, start=1):
        try:
            if not is_valid_raster(input_file):
                raise RuntimeError(f"Netinkamas pradinis rastras: {input_file}")
            source_crs = get_raster_crs(input_file)
            print(f"[{index}/{len(files)}] {os.path.basename(input_file)} ({source_crs})")

            if source_crs == target_crs:
                merge_files.append(input_file)
                continue

            # Kelias unikalus net jei skirtinguose SAFE kataloguose failų vardai sutampa.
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
                "RESAMPLING": 0,  # nearest-neighbour: saugu ir SCL klasėms
                "NODATA": 0,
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
            "SRC_NODATA": "0",
            "EXTRA": "",
            "OUTPUT": vrt_path,
        })

        # Į laikiną failą rašome tam, kad nesėkmės atveju nepaliktume
        # dalinai perrašyto ankstesnio rezultato.
        temp_clipped = clipped_path + ".tmp.tif"
        if os.path.exists(temp_clipped):
            os.remove(temp_clipped)

        print(f"Apkarpoma pagal AOI: {config.AOI_FILE}")
        processing.run("gdal:cliprasterbymasklayer", {
            "INPUT": vrt_path,
            "MASK": os.path.abspath(os.fspath(config.AOI_FILE)),
            "SOURCE_CRS": target_crs,
            "TARGET_CRS": target_crs,
            "NODATA": 0,
            "ALPHA_BAND": False,
            "CROP_TO_CUTLINE": True,
            "KEEP_RESOLUTION": True,
            "SET_RESOLUTION": False,
            "X_RESOLUTION": None,
            "Y_RESOLUTION": None,
            "MULTITHREADING": True,
            "OPTIONS": "TILED=YES|COMPRESS=LZW|BIGTIFF=IF_SAFER",
            "DATA_TYPE": 0,
            "EXTRA": "-wo NUM_THREADS=ALL_CPUS",
            "OUTPUT": temp_clipped,
        })

        if not is_valid_raster(temp_clipped):
            raise RuntimeError("Apkarpymo rezultatas netinkamas arba tuščias.")

        # Pašaliname seną žymą PRIEŠ pakeisdami rezultatą.
        if os.path.exists(signature_path):
            os.remove(signature_path)
        os.replace(temp_clipped, clipped_path)
        _write_signature(signature_path, signature)
        print(f"{name} BAIGTA: {clipped_path}")
        return True

    except Exception as error:
        print(f"{name}: VRT / apkarpymo klaida: {error}")
        return False


def process_all_rasters(date):
    print(f"\n{'=' * 45}\nSENTINEL-2 RASTERIŲ APDOROJIMAS\nData: {date}")
    try:
        target_crs = get_target_crs()
        signature = aoi_signature(target_crs)
    except Exception as error:
        print(f"AOI klaida: {error}")
        return False

    print(f"AOI: {config.AOI_FILE}")
    print(f"Tikslinis CRS: {target_crs}")
    success_count = 0
    failed_count = 0

    for index, (name, pattern) in enumerate(RASTERS, start=1):
        print(f"\n[{index}/{len(RASTERS)}] {name}")
        try:
            success = process_raster(
                date, name, pattern, target_crs=target_crs, signature=signature
            )
        except Exception as error:
            print(f"{name}: netikėta klaida: {error}")
            success = False
        if success:
            success_count += 1
        else:
            failed_count += 1

    print(f"\nAPDOROJIMAS BAIGTAS | Sėkmingai: {success_count} | "
          f"Nepavyko: {failed_count} | Iš viso: {len(RASTERS)}")
    return failed_count == 0

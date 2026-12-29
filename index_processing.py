
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter
import numpy as np
from osgeo import gdal

gdal.UseExceptions()

NODATA = -9999.0
BLOCK_SIZE = 512
ALGORITHM_VERSION = "reflectance-indices-v2"

INDEX_REQUIREMENTS = {
    "NDVI": ("B04_10m", "B08_10m"),
    "NDMI": ("B08_10m", "B11_20m"),
    "BSI": (
        "B02_10m",
        "B04_10m",
        "B08_10m",
        "B11_20m",
    ),
}


def get_index_signature(date_dir, index_name):
    """Parašas, priklausantis nuo algoritmo ir įvesties failų."""
    date_dir = Path(date_dir)

    if index_name not in INDEX_REQUIREMENTS:
        raise ValueError(f"Nežinomas indeksas: {index_name}")

    digest = hashlib.sha256()
    digest.update(ALGORITHM_VERSION.encode("utf-8"))
    digest.update(index_name.encode("utf-8"))

    for name in sorted(INDEX_REQUIREMENTS[index_name]):
        path = date_dir / "processed" / f"{name}_LT.tif"

        if not path.is_file():
            raise FileNotFoundError(path)

        stat = path.stat()
        digest.update(name.encode("utf-8"))
        digest.update(str(stat.st_size).encode("utf-8"))
        digest.update(str(stat.st_mtime_ns).encode("utf-8"))

        for suffix in (".aoi.sha256", ".products.sha256"):
            signature_path = Path(str(path) + suffix)

            if not signature_path.is_file():
                raise FileNotFoundError(signature_path)

            digest.update(
                signature_path.read_bytes()
            )

    return digest.hexdigest()


def aligned_dataset(path, reference):
    """Sukuria virtualiai sulygiuotą rastrą."""
    gt = reference.GetGeoTransform()

    if abs(gt[2]) > 1e-10 or abs(gt[4]) > 1e-10:
        raise RuntimeError("Atskaitos rastras turi pasuktą tinklelį")

    width = reference.RasterXSize
    height = reference.RasterYSize

    bounds = (
        gt[0],
        gt[3] + height * gt[5],
        gt[0] + width * gt[1],
        gt[3],
    )

    dataset = gdal.Warp(
        "",
        str(path),
        format="VRT",
        dstSRS=reference.GetProjection(),
        outputBounds=bounds,
        width=width,
        height=height,
        resampleAlg=gdal.GRA_Bilinear,
        srcNodata=NODATA,
        dstNodata=NODATA,
        outputType=gdal.GDT_Float32,
        multithread=True,
    )

    if dataset is None:
        raise RuntimeError(f"Nepavyko sulygiuoti: {path}")

    return dataset


def calculate_index(name, bands):
    blue = bands.get("B02_10m")
    red = bands.get("B04_10m")
    nir = bands.get("B08_10m")
    swir = bands.get("B11_20m")

    if name == "NDVI":
        numerator = nir - red
        denominator = nir + red

    elif name == "NDMI":
        numerator = nir - swir
        denominator = nir + swir

    elif name == "BSI":
        numerator = (swir + red) - (nir + blue)
        denominator = (swir + red) + (nir + blue)

    else:
        raise ValueError(f"Nežinomas indeksas: {name}")

    valid = (
        np.isfinite(numerator)
        & np.isfinite(denominator)
        & (np.abs(denominator) > 1e-8)
    )

    result = np.full(
        numerator.shape,
        NODATA,
        dtype=np.float32,
    )

    with np.errstate(divide="ignore", invalid="ignore"):
        np.divide(
            numerator,
            denominator,
            out=result,
            where=valid,
        )

    valid &= np.isfinite(result)
    valid &= (result >= -1.00001)
    valid &= (result <= 1.00001)

    result[~valid] = NODATA

    return result, valid


def generate_indices(date_dir, selected_indices=None):
    total_started = perf_counter()
    date_dir = Path(date_dir)
    processed_dir = date_dir / "processed"
    indices_dir = date_dir / "indices"

    if selected_indices is None:
        selected_indices = list(INDEX_REQUIREMENTS)

    selected_indices = list(dict.fromkeys(selected_indices))

    unknown = set(selected_indices) - set(INDEX_REQUIREMENTS)
    if unknown:
        raise ValueError(f"Nežinomi indeksai: {sorted(unknown)}")

    if not selected_indices:
        print("Indeksai nepasirinkti.")
        return True

    required = set()
    for name in selected_indices:
        required.update(INDEX_REQUIREMENTS[name])

    paths = {
        name: processed_dir / f"{name}_LT.tif"
        for name in required
    }

    for name, path in paths.items():
        if not path.is_file():
            raise FileNotFoundError(
                f"Trūksta juostos {name}: {path}"
            )

    reference_name = (
        "B08_10m" if "B08_10m" in required
        else sorted(required)[0]
    )

    reference = gdal.Open(
        str(paths[reference_name]), gdal.GA_ReadOnly
    )

    if reference is None:
        raise RuntimeError("Nepavyko atidaryti atskaitos rastrio")

    datasets = {}
    indices_dir.mkdir(parents=True, exist_ok=True)

    try:
        for name in sorted(required):
            alignment_started = perf_counter()

            print(
                f"[START] Sulygiuojama: {name}",
                flush=True,
            )

            datasets[name] = aligned_dataset(
                paths[name], reference
            )

            print(
                f"[OK] {name}: virtualus tinklelis paruoštas "
                f"({perf_counter() - alignment_started:.2f} s)",
                flush=True,
            )

        driver = gdal.GetDriverByName("GTiff")

        for index_name in selected_indices:
            index_started = perf_counter()

            print(
                f"[TASK] START {index_name}",
                flush=True,
            )

            print(
                f"[START] Skaičiuojamas {index_name}...",
                flush=True,
            )

            output_path = indices_dir / f"{index_name}.tif"
            temp_path = indices_dir / f"{index_name}.tmp.tif"
            signature_path = Path(
                str(output_path) + ".signature"
            )

            signature = get_index_signature(
                date_dir, index_name
            )

            if (
                output_path.is_file()
                and output_path.stat().st_size > 0
                and signature_path.is_file()
            ):
                if signature_path.read_text(
                    encoding="utf-8"
                ).strip() == signature:
                    print(
                        f"[SKIP] {index_name} jau sugeneruotas",
                        flush=True
                    )

                    print(
                        f"[TASK] DONE {index_name}",
                        flush=True,
                    )

                    continue

            if temp_path.exists():
                temp_path.unlink()

            output = driver.Create(
                str(temp_path),
                reference.RasterXSize,
                reference.RasterYSize,
                1,
                gdal.GDT_Float32,
                options=[
                    "TILED=YES",
                    "COMPRESS=LZW",
                    "BIGTIFF=IF_SAFER",
                ],
            )

            if output is None:
                raise RuntimeError(
                    f"Nepavyko sukurti {temp_path}"
                )

            try:
                output.SetGeoTransform(
                    reference.GetGeoTransform()
                )
                output.SetProjection(
                    reference.GetProjection()
                )

                output_band = output.GetRasterBand(1)
                output_band.SetNoDataValue(NODATA)

                total_blocks = (
                    (reference.RasterXSize + BLOCK_SIZE - 1)
                    // BLOCK_SIZE
                ) * (
                    (reference.RasterYSize + BLOCK_SIZE - 1)
                    // BLOCK_SIZE
                )

                completed_blocks = 0
                next_progress = 10

                print(
                    f"[INFO] {index_name}: "
                    f"pikselių blokų skaičius: {total_blocks}",
                    flush=True,
                )

                for y in range(
                    0, reference.RasterYSize, BLOCK_SIZE
                ):
                    rows = min(
                        BLOCK_SIZE, reference.RasterYSize - y
                    )

                    for x in range(
                        0, reference.RasterXSize, BLOCK_SIZE
                    ):
                        cols = min(
                            BLOCK_SIZE, reference.RasterXSize - x
                        )

                        arrays = {}
                        combined_mask = np.ones(
                            (rows, cols), dtype=bool
                        )

                        for band_name in INDEX_REQUIREMENTS[index_name]:
                            band = datasets[band_name].GetRasterBand(1)

                            values = band.ReadAsArray(
                                x, y, cols, rows
                            ).astype(np.float32)

                            mask = (
                                band.GetMaskBand().ReadAsArray(
                                    x, y, cols, rows
                                ) != 0
                            )

                            nodata = band.GetNoDataValue()

                            if nodata is not None:
                                mask &= values != nodata

                            mask &= np.isfinite(values)

                            arrays[band_name] = values
                            combined_mask &= mask

                        result, valid = calculate_index(
                            index_name, arrays
                        )

                        valid &= combined_mask
                        result[~valid] = NODATA

                        output_band.WriteArray(
                            result, x, y
                        )
                        completed_blocks += 1

                        percent = int(
                            completed_blocks * 100 / total_blocks
                        )

                        if percent >= next_progress:
                            print(
                                f"[PROGRESS] {index_name}: "
                                f"{percent}% "
                                f"({completed_blocks}/{total_blocks} blokų)",
                                flush=True,
                            )

                            next_progress = (
                                percent // 10 + 1
                            ) * 10

                output_band.FlushCache()
                output.FlushCache()

            finally:
                output = None

            os.replace(temp_path, output_path)

            signature_temp = Path(
                str(signature_path) + ".tmp"
            )
            signature_temp.write_text(
                signature, encoding="utf-8"
            )
            os.replace(signature_temp, signature_path)
            print(
                f"[TASK] DONE {index_name}",
                flush=True,
            )

            print(
                f"[OK] {index_name} sugeneruotas | "
                f"Trukmė: {perf_counter() - index_started:.2f} s",
                flush=True,
            )

            print(
                f"[INFO] Išsaugota: {output_path}",
                flush=True,
            )

    finally:
        datasets.clear()
        reference = None

    print(
        "[OK] Indeksų generavimo etapas baigtas | "
        f"Trukmė: {perf_counter() - total_started:.2f} s",
        flush=True,
    )
    return True

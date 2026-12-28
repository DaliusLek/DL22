import numpy as np
import pytest
from osgeo import gdal, osr

from index_processing import (
    calculate_index,
    generate_indices,
    get_index_signature,
    NODATA
)


@pytest.fixture
def raster_data(tmp_path):
    processed = tmp_path / "processed"
    processed.mkdir()

    values = {
        "B02_10m": 0.1,
        "B04_10m": 0.2,
        "B08_10m": 0.6,
        "B11_20m": 0.3
    }

    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32635)

    for name, value in values.items():
        path = processed / f"{name}_LT.tif"

        ds = gdal.GetDriverByName("GTiff").Create(
            str(path), 2, 2, 1, gdal.GDT_Float32
        )

        ds.SetGeoTransform(
            (500000, 10, 0, 6100000, 0, -10)
        )
        ds.SetProjection(srs.ExportToWkt())

        band = ds.GetRasterBand(1)
        band.SetNoDataValue(NODATA)
        band.WriteArray(
            np.full((2, 2), value, dtype=np.float32)
        )

        band = None
        ds = None

        for suffix in (
            ".aoi.sha256",
            ".products.sha256"
        ):
            (processed / (path.name + suffix)).write_text(
                "test-signature"
            )

    return tmp_path

#ndmi ir bsi testai
def test_ndmi(): 
    bands = {
        "B08_10m": np.array([0.6]),
        "B11_20m": np.array([0.3])
    }

    result, valid = calculate_index("NDMI", bands)

    assert valid.all()
    assert np.allclose(result, [1 / 3], atol=1e-6)


def test_bsi():
    bands = {
        "B02_10m": np.array([0.1]),
        "B04_10m": np.array([0.2]),
        "B08_10m": np.array([0.6]),
        "B11_20m": np.array([0.3])
    }

    result, valid = calculate_index("BSI", bands)

    assert valid.all()
    assert np.allclose(result, [-1 / 6], atol=1e-6)

# klaidu apdorojimo testas
def test_unknown_index():
    with pytest.raises(ValueError):
        calculate_index("UNKNOWN", {})


def test_no_indices(tmp_path):
    assert generate_indices(tmp_path, []) is True


def test_unknown_generation(tmp_path):
    with pytest.raises(ValueError):
        generate_indices(tmp_path, ["UNKNOWN"])

# klaidu apdorojimo testas
def test_missing_raster(tmp_path):
    with pytest.raises(FileNotFoundError):
        generate_indices(tmp_path, ["NDVI"])


def test_unknown_signature(tmp_path):
    with pytest.raises(ValueError):
        get_index_signature(tmp_path, "UNKNOWN")

#klaidu apdorojimo testas
def test_missing_signature(raster_data):
    path = (
        raster_data / "processed"
        / "B04_10m_LT.tif.aoi.sha256"
    )

    path.unlink()

    with pytest.raises(FileNotFoundError):
        get_index_signature(raster_data, "NDVI")

#indeksu generavimo testas
def test_generate_all_indices(raster_data):
    assert generate_indices(raster_data) is True

    expected = {
        "NDVI": 0.5,
        "NDMI": 1 / 3,
        "BSI": -1 / 6
    }

    for name, value in expected.items():
        path = raster_data / "indices" / f"{name}.tif"

        assert path.exists()

        ds = gdal.Open(str(path))
        result = ds.ReadAsArray()

        assert np.allclose(result, value, atol=1e-6)

        ds = None

#pakartotinio naudojimo testas
def test_cached_indices(raster_data):
    assert generate_indices(
        raster_data, ["NDVI"]
    ) is True

    path = raster_data / "indices" / "NDVI.tif"
    previous_time = path.stat().st_mtime_ns

    assert generate_indices(
        raster_data, ["NDVI"]
    ) is True

    assert path.stat().st_mtime_ns == previous_time
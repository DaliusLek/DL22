"""ND2: unit tests for the existing behavior before and after refactoring."""
import importlib
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
import settings
import download
import cleanup


def test_settings_valid():
    data = settings.DEFAULT_SETTINGS.copy()
    assert settings.validate_settings(data) is data


@pytest.mark.parametrize("key,value,message", [
    ("start_date", "bad", "Netinkama datos"),
    ("end_date", None, "Netinkama datos"),
    ("start_date", "2027-01-01", "Pradzios data"),
    ("max_cloud", True, "turi buti skaicius"),
    ("min_coverage", "90", "turi buti skaicius"),
    ("max_cloud_over_lt", -1, "intervale"),
    ("max_cloud", 101, "intervale"),
    ("aoi_file", " ", "netuscias kelias"),
    ("aoi_file", None, "netuscias kelias"),
    ("download_base_dir", 42, "turi buti tekstas"),
])
def test_settings_invalid(key, value, message):
    data = settings.DEFAULT_SETTINGS.copy()
    data[key] = value
    with pytest.raises(settings.SettingsError, match=message):
        settings.validate_settings(data)


def test_settings_missing():
    data = settings.DEFAULT_SETTINGS.copy()
    del data["max_cloud"]
    with pytest.raises(settings.SettingsError, match="Truksta nustatymo"):
        settings.validate_settings(data)


def test_settings_not_dict():
    with pytest.raises(settings.SettingsError, match="JSON objektas"):
        settings.validate_settings([])


def test_settings_boundaries():
    data = settings.DEFAULT_SETTINGS.copy()
    data.update(max_cloud=0, min_coverage=100, max_cloud_over_lt=12.5)
    assert settings.validate_settings(data) == data


def response(status, data=b"", content_range=None):
    result = requests.Response()
    result.status_code = status
    result.url = "https://example.invalid/test.zip"
    result.headers["Content-Length"] = str(len(data))
    if content_range is not None:
        result.headers["Content-Range"] = content_range
    result._content = data
    result._content_consumed = True
    result.iter_content = Mock(return_value=iter([b"", data]))
    return result


@pytest.fixture
def downloader(tmp_path, monkeypatch):
    session = Mock()
    session.headers = {}
    token = Mock(return_value="test-token")
    monkeypatch.setattr(download, "get_download_token", token)
    monkeypatch.setattr(download.time, "sleep", lambda seconds: None)
    report = Mock()
    part = tmp_path / "test.zip.part"
    def run(cancel=lambda: False, retries=2):
        return download.download_with_retry(
            session, "https://example.invalid/test.zip", part,
            "test", 1, 1, report, cancel, max_retries=retries,
        )
    return session, token, report, part, run


@pytest.mark.parametrize("scenario", ["ok", "timeout", "connection", "503", "401", "resume", "restart", "interrupted", "unknown_length"])
def test_download_success(downloader, scenario):
    session, token, report, part, run = downloader
    data = b"abcdef"
    success = response(200, data)
    answers = [success]
    if scenario == "timeout":
        answers.insert(0, requests.exceptions.Timeout("timeout"))
    elif scenario == "connection":
        answers.insert(0, requests.exceptions.ConnectionError("offline"))
    elif scenario == "503":
        answers.insert(0, response(503))
    elif scenario == "401":
        answers.insert(0, response(401))
    elif scenario == "resume":
        part.write_bytes(data[:3])
        answers = [response(206, data[3:], "bytes 3-5/6")]
    elif scenario == "restart":
        part.write_bytes(b"old")
    elif scenario == "interrupted":
        broken = response(200, data)
        def stream():
            yield data[:3]
            raise requests.exceptions.ChunkedEncodingError("interrupted")
        broken.iter_content = Mock(side_effect=lambda **kw: stream())
        answers = [broken, response(206, data[3:], "bytes 3-5/6")]
    elif scenario == "unknown_length":
        success.headers.pop("Content-Length")
    session.get.side_effect = answers
    assert run() is True
    assert part.read_bytes() == data
    assert session.get.call_count == len(answers)
    events = [call.kwargs.get("event") for call in report.call_args_list]
    assert "progress" in events
    if scenario in ("resume", "interrupted"):
        assert session.get.call_args.kwargs["headers"]["Range"] == "bytes=3-"
        assert "resume" in events
    if scenario == "restart":
        assert "restart" in events
    if scenario == "401":
        token.assert_any_call(force_refresh=True)
    if scenario in ("timeout", "connection", "503", "interrupted"):
        assert "retry" in events


@pytest.mark.parametrize("status,data,content_range,error", [
    (404, b"", None, requests.exceptions.HTTPError),
    (503, b"", None, requests.exceptions.HTTPError),
    (206, b"x", "invalid", RuntimeError),
    (206, b"x", "bytes 1-1/2", RuntimeError),
    (200, b"", None, RuntimeError),
    (204, b"", None, RuntimeError),
])
def test_download_error(downloader, status, data, content_range, error):
    session, _, _, _, run = downloader
    session.get.return_value = response(status, data, content_range)
    with pytest.raises(error):
        run(retries=0)


def test_download_incomplete(downloader):
    session, _, _, _, run = downloader
    result = response(200, b"abc")
    result.headers["Content-Length"] = "6"
    session.get.return_value = result
    with pytest.raises(requests.exceptions.ConnectionError):
        run(retries=0)


@pytest.mark.parametrize("when", ["before", "during", "retry"])
def test_download_cancel(downloader, when):
    session, _, _, part, run = downloader
    if when == "before":
        assert run(cancel=lambda: True) is False
        session.get.assert_not_called()
    elif when == "during":
        session.get.return_value = response(200, b"abc")
        cancel = Mock(side_effect=[False, True])
        assert run(cancel=cancel) is False
        assert part.read_bytes() == b""
    else:
        session.get.side_effect = requests.exceptions.Timeout("timeout")
        cancel = Mock(side_effect=[False, False, True])
        assert run(cancel=cancel) is False


@pytest.fixture
def raster_env(tmp_path, monkeypatch):
    raster = importlib.import_module("raster_processing")
    monkeypatch.setattr(raster.config, "DOWNLOAD_BASE_DIR", str(tmp_path))
    monkeypatch.setattr(raster.config, "AOI_FILE", str(tmp_path / "aoi.geojson"))
    monkeypatch.setattr(raster, "get_target_crs", lambda: "EPSG:32635")
    monkeypatch.setattr(raster, "aoi_signature", lambda crs: "aoi-test")
    monkeypatch.setattr(raster, "get_product_signature", lambda date: "product-test")
    src = tmp_path / "source.jp2"
    src.write_bytes(b"input")
    monkeypatch.setattr(raster, "find_files", lambda *args: [str(src)])
    monkeypatch.setattr(raster, "is_valid_raster", lambda path: Path(path).is_file() and Path(path).stat().st_size > 0)
    monkeypatch.setattr(raster, "get_raster_crs", lambda path: "EPSG:32635")
    def reflectance(input_file, name, output_file, target_crs):
        Path(output_file).write_bytes(b"reflectance")
    monkeypatch.setattr(raster, "prepare_reflectance_raster", reflectance)
    def processing_run(algorithm, params):
        Path(params["OUTPUT"]).write_bytes(b"result")
    runner = Mock(side_effect=processing_run)
    monkeypatch.setattr(raster.processing, "run", runner)
    output = tmp_path / "2026-11-15" / "processed"
    return raster, runner, src, output


@pytest.mark.parametrize("name,source_crs", [("B04_10m", "EPSG:32635"), ("SCL_20m", "EPSG:32635"), ("TCI_10m", "EPSG:32634")])
def test_raster_success(raster_env, monkeypatch, name, source_crs):
    raster, runner, _, output = raster_env
    monkeypatch.setattr(raster, "get_raster_crs", lambda path: source_crs)
    assert raster.process_raster("2026-11-15", name, "*.jp2") is True
    result = output / f"{name}_LT.tif"
    assert result.read_bytes() == b"result"
    assert Path(str(result) + ".aoi.sha256").read_text() == "aoi-test"
    assert Path(str(result) + ".products.sha256").read_text() == "product-test"
    assert Path(str(result) + ".algorithm").read_text() == (raster.RASTER_ALGORITHM_VERSION if name.startswith("B") else "standard-v1")
    algorithms = [call.args[0] for call in runner.call_args_list]
    assert algorithms[-2:] == ["gdal:buildvirtualraster", "gdal:cliprasterbymasklayer"]
    assert ("gdal:warpreproject" in algorithms) == (source_crs != "EPSG:32635")
    clip = runner.call_args.args[1]
    assert clip["NODATA"] == (-9999 if name.startswith("B") else None if name == "TCI_10m" else 0)
    assert clip["ALPHA_BAND"] == (name == "TCI_10m")
    runner.reset_mock()
    assert raster.process_raster("2026-11-15", name, "*.jp2") is True
    runner.assert_not_called()


@pytest.mark.parametrize("scenario", ["missing", "invalid", "warp_error", "clip_error", "empty_clip"])
def test_raster_failure(raster_env, monkeypatch, scenario):
    raster, runner, src, output = raster_env
    if scenario == "missing":
        monkeypatch.setattr(raster, "find_files", lambda *args: [])
    elif scenario == "invalid":
        src.unlink()
    elif scenario == "warp_error":
        monkeypatch.setattr(raster, "get_raster_crs", lambda path: "EPSG:32634")
        runner.side_effect = RuntimeError("warp error")
    elif scenario == "clip_error":
        runner.side_effect = RuntimeError("processing error")
    elif scenario == "empty_clip":
        runner.side_effect = lambda algorithm, params: None
    assert raster.process_raster("2026-11-15", "SCL_20m", "*.jp2") is False
    assert not (output / "SCL_20m_LT.tif").exists()


@pytest.fixture
def cleanup_env(tmp_path):
    day = tmp_path / "2026-11-15"
    processed = day / "processed"
    processed.mkdir(parents=True)
    metadata = {"validated": True, "dataset_id": "test", "geometry_hash": "geometry", "product_signature": "signature"}
    meta = day / "metadata.json"
    meta.write_text(json.dumps(metadata), encoding="utf-8")
    (day / "aoi.geojson").write_text("{}", encoding="utf-8")
    for name in ("B04_10m", "B08_10m"):
        raster = processed / f"{name}_LT.tif"
        raster.write_bytes(b"raster")
        Path(str(raster) + ".aoi.sha256").write_text("aoi", encoding="utf-8")
        Path(str(raster) + ".products.sha256").write_text("signature", encoding="utf-8")
    (day / "indices").mkdir()
    (day / "indices" / "NDVI.tif").write_bytes(b"index")
    (day / "source.zip").write_bytes(b"zip")
    (day / "source.SAFE").mkdir()
    (day / "source.SAFE" / "data").write_bytes(b"safe")
    for name in ("temp_reprojected", "vrt"):
        (processed / name).mkdir()
        (processed / name / "data").write_bytes(b"tmp")
    def run(date=day.name, rasters=("B04_10m",), indices=("NDVI",)):
        return cleanup.cleanup_processed_date(date, tmp_path, rasters, indices)
    return day, processed, meta, metadata, run


def test_cleanup_success(cleanup_env):
    day, processed, meta, _, run = cleanup_env
    result = run()
    assert result == {"zip_deleted": 1, "safe_deleted": 3, "freed_bytes": 13, "errors": []}
    assert not (day / "source.zip").exists()
    assert not (day / "source.SAFE").exists()
    assert (processed / "B04_10m_LT.tif").exists()
    assert (day / "indices" / "NDVI.tif").exists()
    assert json.loads(meta.read_text(encoding="utf-8"))["cleanup_complete"] is True
    assert run()["freed_bytes"] == 0


@pytest.mark.parametrize("scenario,message", [
    ("no_metadata", "Nerastas metadata"), ("not_validated", "validavimo"),
    ("no_processed", "processed katalogas"), ("no_aoi", "aoi.geojson"),
    ("bad_selection", "pasirinkimai"), ("no_raster", "galutinių rastrų"),
    ("empty_raster", "galutinių rastrų"), ("no_dataset", "dataset_id"),
    ("no_geometry", "geometry_hash"), ("no_signature", "product_signature"),
    ("no_aoi_signature", "AOI parašo"), ("no_product_signature", "produktų parašo"),
    ("bad_signature", "parašas nesutampa"), ("no_index", "indekso rezultato"),
    ("invalid_date", "datos formatas"), ("outside", "Nesaugus"),
])
def test_cleanup_refuses_unsafe_data(cleanup_env, scenario, message):
    day, processed, meta, metadata, run = cleanup_env
    raster = processed / "B04_10m_LT.tif"
    args = {}
    if scenario == "no_metadata": meta.unlink()
    elif scenario == "not_validated": metadata["validated"] = False
    elif scenario == "no_processed": processed.rename(day / "other")
    elif scenario == "no_aoi": (day / "aoi.geojson").unlink()
    elif scenario == "bad_selection": args["rasters"] = ("UNKNOWN",)
    elif scenario == "no_raster": raster.unlink()
    elif scenario == "empty_raster": raster.write_bytes(b"")
    elif scenario == "no_dataset": metadata.pop("dataset_id")
    elif scenario == "no_geometry": metadata.pop("geometry_hash")
    elif scenario == "no_signature": metadata.pop("product_signature")
    elif scenario == "no_aoi_signature": Path(str(raster) + ".aoi.sha256").unlink()
    elif scenario == "no_product_signature": Path(str(raster) + ".products.sha256").unlink()
    elif scenario == "bad_signature": Path(str(raster) + ".products.sha256").write_text("wrong")
    elif scenario == "no_index": (day / "indices" / "NDVI.tif").unlink()
    elif scenario == "invalid_date":
        other = day.with_name("invalid")
        day.rename(other)
        day, meta = other, other / "metadata.json"
        args["date"] = "invalid"
    elif scenario == "outside": args["date"] = ".."
    if meta.exists():
        meta.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(RuntimeError, match=message):
        run(**args)
    assert (day / "source.zip").exists()
    assert (day / "source.SAFE").exists()

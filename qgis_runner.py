import json
import os
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path

from metadata import set_validation_status

QGIS_ROOT = r"C:\Program Files\QGIS 3.44.12"
QGIS_PYTHON = os.path.join(QGIS_ROOT, "bin", "python.exe")
PYTHON_HOME = os.path.join(QGIS_ROOT, "apps", "Python312")
QGIS_PREFIX = os.path.join(QGIS_ROOT, "apps", "qgis-ltr")
QGIS_PYTHON_PATH = os.path.join(QGIS_PREFIX, "python")


def get_qgis_script_path():
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)
        candidates = [base / "qgis_runtime" / "qgis_process.py"]
    else:
        base = Path(__file__).resolve().parent
        candidates = [base / "qgis_process.py"]
    for path in candidates:
        if path.is_file():
            return str(path)
    raise FileNotFoundError("Nerastas QGIS skriptas: " + ", ".join(map(str, candidates)))


def _log_path():
    directory = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "SentinelLT" / "logs"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "qgis_last_run.log"


def _write_log(mode, date, command=None, result=None, error=None):
    try:
        with _log_path().open("w", encoding="utf-8") as file:
            file.write(f"Time: {datetime.now().isoformat(timespec='seconds')}\n")
            file.write(f"Mode: {mode}\nDate: {date}\nQGIS Python: {QGIS_PYTHON}\n")
            file.write(f"QGIS script: {command[1] if command else '(not started)'}\n")
            if result is not None:
                file.write(f"Return code: {result.returncode}\n")
                file.write("\n=== STDOUT ===\n" + (result.stdout or "(tuščia)\n"))
                file.write("\n=== STDERR ===\n" + (result.stderr or "(tuščia)\n"))
            if error is not None:
                file.write("\n=== ERROR ===\n" + str(error) + "\n")
    except Exception as error:
        print(f"Diagnostikos klaida: {error}", flush=True)


def _clean_external_path(original_path):
    if not getattr(sys, "frozen", False):
        return original_path
    roots = [sys._MEIPASS, str(Path(sys.executable).resolve().parent)]
    roots = [os.path.normcase(os.path.normpath(p)) for p in roots]
    result = []
    for part in original_path.split(os.pathsep):
        if not part:
            continue
        normalized = os.path.normcase(os.path.normpath(part))
        if not any(normalized == root or normalized.startswith(root + os.sep) for root in roots):
            result.append(part)
    return os.pathsep.join(result)


def _build_environment(script_path, data_dir, territory_file, selected_rasters, selected_indices):
    env = os.environ.copy()
    env.update(QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    for key, value in (
        ("SENTINEL_SELECTED_RASTERS", selected_rasters),
        ("SENTINEL_SELECTED_INDICES", selected_indices),
    ):
        if value is None:
            env.pop(key, None)
        else:
            env[key] = json.dumps(value)
    for key, value in (
        ("SENTINEL_DOWNLOAD_BASE_DIR", data_dir),
        ("SENTINEL_AOI_FILE", territory_file),
    ):
        if value:
            env[key] = os.path.abspath(value)
        else:
            env.pop(key, None)
    env["PYTHONHOME"] = PYTHON_HOME
    env["QGIS_PREFIX_PATH"] = QGIS_PREFIX
    env["PYTHONPATH"] = os.pathsep.join([
        os.path.dirname(script_path), QGIS_PYTHON_PATH,
        os.path.join(QGIS_PYTHON_PATH, "plugins"),
    ])
    qt_plugins = os.path.join(QGIS_ROOT, "apps", "qt5", "plugins")
    env["QT_PLUGIN_PATH"] = qt_plugins
    env["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(qt_plugins, "platforms")
    env["GDAL_DATA"] = os.path.join(QGIS_ROOT, "apps", "gdal", "share", "gdal")
    env["PATH"] = os.pathsep.join([
        os.path.join(QGIS_ROOT, "bin"), PYTHON_HOME,
        os.path.join(PYTHON_HOME, "Scripts"), os.path.join(QGIS_PREFIX, "bin"),
        os.path.join(QGIS_ROOT, "apps", "qt5", "bin"),
        _clean_external_path(env.get("PATH", "")),
    ])
    return env


def _execute_qgis(date, mode, data_dir, territory_file, selected_rasters, selected_indices):
    command = None
    try:
        for label, path in (("QGIS Python", QGIS_PYTHON), ("Python HOME", PYTHON_HOME), ("QGIS moduliai", QGIS_PYTHON_PATH)):
            if not os.path.exists(path):
                raise FileNotFoundError(f"{label} nerastas: {path}")
        script_path = get_qgis_script_path()
        command = [QGIS_PYTHON, script_path, str(date), "validate" if mode == "validation" else "process"]
        env = _build_environment(script_path, data_dir, territory_file, selected_rasters, selected_indices)
        kwargs = dict(env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                      encoding="utf-8", errors="replace")
        if os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        if os.name == "nt" and getattr(sys, "frozen", False):
            import ctypes
            kernel = ctypes.windll.kernel32
            if not kernel.SetDllDirectoryW(None):
                raise OSError("Nepavyko atstatyti DLL paieškos katalogo")
            try:
                process = subprocess.Popen(command, **kwargs)
            finally:
                kernel.SetDllDirectoryW(str(sys._MEIPASS))
        else:
            process = subprocess.Popen(command, **kwargs)
        stdout, stderr = process.communicate()
        result = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        _write_log(mode, date, command=command, result=result)
        if stdout:
            print(stdout, flush=True)
        if stderr:
            print(stderr, flush=True)
        return result.returncode == 0
    except Exception:
        error = traceback.format_exc()
        _write_log(mode, date, command=command, error=error)
        print(error, flush=True)
        return False


def run_qgis_processing(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):
    if not set_validation_status(date, False, data_dir=data_dir):
        _write_log("processing", date, error="Nepavyko anuliuoti validavimo statuso.")
        return False
    return _execute_qgis(date, "processing", data_dir, territory_file, selected_rasters, selected_indices)


def run_qgis_validation(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):
    success = _execute_qgis(date, "validation", data_dir, territory_file, selected_rasters, selected_indices)
    if success:
        return bool(set_validation_status(date, True, data_dir=data_dir))
    set_validation_status(date, False, data_dir=data_dir)
    return False

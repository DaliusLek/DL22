import json
import os
import subprocess
import sys
import traceback
from datetime import datetime
from pathlib import Path
import logging
from app_logging import log_exception
import threading
logger = logging.getLogger("DL.qgis")
from metadata import set_validation_status

# QGIS_ROOT = r"C:\Program Files\QGIS 3.44.12"
# QGIS_PYTHON = os.path.join(QGIS_ROOT, "bin", "python.exe")
# PYTHON_HOME = os.path.join(QGIS_ROOT, "apps", "Python312")
# QGIS_PREFIX = os.path.join(QGIS_ROOT, "apps", "qgis-ltr")
# QGIS_PYTHON_PATH = os.path.join(QGIS_PREFIX, "python")

from qgis_environment import detect_qgis, build_qgis_environment
from external_process import external_popen
from app_paths import (
    LOGS_DIR,
    resolve_aoi_path,
    resolve_data_path,
)

QGIS_ENVIRONMENT = None

QGIS_ROOT = None
QGIS_PYTHON = None
PYTHON_HOME = None
QGIS_PREFIX = None
QGIS_PYTHON_PATH = None
QGIS_QT_ROOT = None
QGIS_QT_PLUGINS = None
QGIS_GDAL_DATA = None


def initialize_qgis():
    global QGIS_ENVIRONMENT
    global QGIS_ROOT
    global QGIS_PYTHON
    global PYTHON_HOME
    global QGIS_PREFIX
    global QGIS_PYTHON_PATH
    global QGIS_QT_ROOT
    global QGIS_QT_PLUGINS
    global QGIS_GDAL_DATA

    if QGIS_ENVIRONMENT is not None:
        return True

    environment = detect_qgis()

    if environment is None:
        # print("Nerasta veikianti QGIS aplinka.", flush=True)
        logger.warning("Nerasta veikianti QGIS aplinka")
        return False

    QGIS_ROOT = str(environment.root)
    QGIS_PYTHON = str(environment.python)
    PYTHON_HOME = str(environment.python_home)
    QGIS_PREFIX = str(environment.prefix)
    QGIS_PYTHON_PATH = str(environment.python_path)
    QGIS_QT_ROOT = str(environment.qt_root)
    QGIS_QT_PLUGINS = str(environment.qt_plugins)
    QGIS_GDAL_DATA = str(environment.gdal_data)

    QGIS_ENVIRONMENT = environment

    # print(f"Naudojama QGIS aplinka: {QGIS_ROOT}", flush=True)

    logger.info(
        "Naudojama QGIS aplinka: %s",
        QGIS_ROOT,
    )
    return True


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


def _log_path(mode=None):

    LOGS_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    filenames = {
        "processing": "qgis_processing.log",
        "validation": "qgis_validation.log",
        "processing_validation": "qgis_processing_validation.log",
    }

    return LOGS_DIR / filenames.get(
        mode,
        "qgis_last_run.log",
    )



def _write_log(
    mode,
    date,
    command=None,
    result=None,
    error=None,
):
    try:
        lines = [
            f"Time: {datetime.now().isoformat(timespec='seconds')}",
            f"Mode: {mode}",
            f"Date: {date}",
            f"QGIS Python: {QGIS_PYTHON}",
            f"QGIS script: {command[2] if command else '(not started)'}",
        ]

        if result is not None:
            lines.extend([
                f"Return code: {result.returncode}",
                "\n=== STDOUT ===",
                result.stdout or "(tuščia)",
                "\n=== STDERR ===",
                result.stderr or "(tuščia)",
            ])

        if error is not None:
            lines.extend([
                "\n=== ERROR ===",
                str(error),
            ])

        content = "\n".join(lines) + "\n"

        _log_path(mode).write_text(
            content,
            encoding="utf-8",
        )

        _log_path().write_text(
            content,
            encoding="utf-8",
        )

    except Exception:
        log_exception("QGIS diagnostikos failo rašymo klaida")



# def _clean_external_path(original_path):
#     if not getattr(sys, "frozen", False):
#         return original_path
#     roots = [sys._MEIPASS, str(Path(sys.executable).resolve().parent)]
#     roots = [os.path.normcase(os.path.normpath(p)) for p in roots]
#     result = []
#     for part in original_path.split(os.pathsep):
#         if not part:
#             continue
#         normalized = os.path.normcase(os.path.normpath(part))
#         if not any(normalized == root or normalized.startswith(root + os.sep) for root in roots):
#             result.append(part)
#     return os.pathsep.join(result)



# def _build_environment(script_path, data_dir, territory_file, selected_rasters, selected_indices):
#     env = os.environ.copy()
#     env.update(QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
#     for key, value in (
#         ("SENTINEL_SELECTED_RASTERS", selected_rasters),
#         ("SENTINEL_SELECTED_INDICES", selected_indices),
#     ):
#         if value is None:
#             env.pop(key, None)
#         else:
#             env[key] = json.dumps(value)
#     for key, value in (
#         ("SENTINEL_DOWNLOAD_BASE_DIR", data_dir),
#         ("SENTINEL_AOI_FILE", territory_file),
#     ):
#         if value:
#             env[key] = os.path.abspath(value)
#         else:
#             env.pop(key, None)
#     env["PYTHONHOME"] = PYTHON_HOME
#     env["QGIS_PREFIX_PATH"] = QGIS_PREFIX
#     env["PYTHONPATH"] = os.pathsep.join([
#         os.path.dirname(script_path), QGIS_PYTHON_PATH,
#         os.path.join(QGIS_PYTHON_PATH, "plugins"),
#     ])
#     # qt_plugins = os.path.join(QGIS_ROOT, "apps", "qt5", "plugins")
#     qt_plugins = QGIS_QT_PLUGINS
#     env["QT_PLUGIN_PATH"] = qt_plugins
#     env["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(qt_plugins, "platforms")
#     # env["GDAL_DATA"] = os.path.join(QGIS_ROOT, "apps", "gdal", "share", "gdal")
#     env["GDAL_DATA"] = QGIS_GDAL_DATA
#     env["PATH"] = os.pathsep.join([
#         os.path.join(QGIS_ROOT, "bin"), PYTHON_HOME,
#         os.path.join(PYTHON_HOME, "Scripts"), os.path.join(QGIS_PREFIX, "bin"),
#         # os.path.join(QGIS_ROOT, "apps", "qt5", "bin"),
#         os.path.join(QGIS_QT_ROOT, "bin"),
#         _clean_external_path(env.get("PATH", "")),
#     ])
#     return env



def _build_environment(
    script_path,
    data_dir,
    territory_file,
    selected_rasters,
    selected_indices,
):
    env = build_qgis_environment(QGIS_ENVIRONMENT)

    for key, value in (
        ("SENTINEL_SELECTED_RASTERS", selected_rasters),
        ("SENTINEL_SELECTED_INDICES", selected_indices),
    ):
        if value is None:
            env.pop(key, None)
        else:
            env[key] = json.dumps(value)

    for key, value, resolver in (
        (
            "SENTINEL_DOWNLOAD_BASE_DIR",
            data_dir,
            resolve_data_path,
        ),
        (
            "SENTINEL_AOI_FILE",
            territory_file,
            resolve_aoi_path,
        ),
    ):
        if value:
            env[key] = resolver(value)
        else:
            env.pop(key, None)

    env["PYTHONPATH"] = os.pathsep.join([
        os.path.dirname(script_path),
        env["PYTHONPATH"],
    ])

    return env

def _read_process_output(stream, lines, callback, source):
    try:
        for raw_line in stream:
            lines.append(raw_line)

            message = raw_line.rstrip()

            if not message.strip():
                continue

            if callback is not None:
                try:
                    callback(
                        f"[{source}] {message}"
                    )
                except Exception:
                    log_exception(
                        "QGIS pranešimo perdavimo klaida"
                    )
    finally:
        stream.close()

def _execute_qgis(date, mode, data_dir, territory_file, selected_rasters, selected_indices, log_callback=None):
    command = None
    try:
        if not initialize_qgis():
            raise RuntimeError(
                "Nerasta suderinama QGIS aplinka."
            )
        for label, path in (("QGIS Python", QGIS_PYTHON), ("Python HOME", PYTHON_HOME), ("QGIS moduliai", QGIS_PYTHON_PATH)):
            if not os.path.exists(path):
                raise FileNotFoundError(f"{label} nerastas: {path}")
        script_path = get_qgis_script_path()
        # command = [QGIS_PYTHON, script_path, str(date), "validate" if mode == "validation" else "process"]
        action = {
            "processing": "process",
            "validation": "validate",
            "processing_validation": "process_validate",
        }[mode]

        command = [
            QGIS_PYTHON,
            "-u",
            script_path,
            str(date),
            action,
        ]
        env = _build_environment(script_path, data_dir, territory_file, selected_rasters, selected_indices)
        kwargs = dict(env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                      encoding="utf-8", errors="replace")
        logger.info(
            "Paleidžiamas QGIS. Režimas: %s, data: %s",
            mode,
            date,
        )
        stdout_lines = []
        stderr_lines = []

        with external_popen(command, **kwargs) as process:

            stdout_thread = threading.Thread(
                target=_read_process_output,
                args=(
                    process.stdout,
                    stdout_lines,
                    log_callback,
                    "QGIS",
                ),
                name="QGIS-stdout",
            )

            stderr_thread = threading.Thread(
                target=_read_process_output,
                args=(
                    process.stderr,
                    stderr_lines,
                    log_callback,
                    "STDERR",
                ),
                name="QGIS-stderr",
            )

            stdout_thread.start()
            stderr_thread.start()

            return_code = process.wait()

            stdout_thread.join()
            stderr_thread.join()

            result = subprocess.CompletedProcess(
                command,
                return_code,
                "".join(stdout_lines),
                "".join(stderr_lines),
            )
        _write_log(mode, date, command=command, result=result)
        logger.log(
            logging.INFO
            if result.returncode == 0
            else logging.ERROR,
            "QGIS baigtas. Režimas: %s, grąžinimo kodas: %s",
            mode,
            result.returncode,
        )
        # if stdout:
        #     print(stdout, flush=True)
        # if stderr:
        #     print(stderr, flush=True)
        return result.returncode == 0
    except Exception:
        log_exception("QGIS proceso vykdymo klaida")
        error = traceback.format_exc()
        _write_log(mode, date, command=command, error=error)
        # print(error, flush=True)
        return False


# def run_qgis_processing(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):
#     if not set_validation_status(date, False, data_dir=data_dir):
#         _write_log("processing", date, error="Nepavyko anuliuoti validavimo statuso.")
#         return False
#     return _execute_qgis(date, "processing", data_dir, territory_file, selected_rasters, selected_indices)


# def run_qgis_validation(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):
#     success = _execute_qgis(date, "validation", data_dir, territory_file, selected_rasters, selected_indices)
#     if success:
#         return bool(set_validation_status(date, True, data_dir=data_dir))
#     set_validation_status(date, False, data_dir=data_dir)
#     return False

def run_qgis_processing(
    date,
    data_dir=None,
    territory_file=None,
    selected_rasters=None,
    selected_indices=None,
    log_callback=None,
):
    if not set_validation_status(
        date, False, data_dir=data_dir
    ):
        _write_log(
            "processing",
            date,
            error="Nepavyko anuliuoti validavimo statuso.",
        )
        return False

    return _execute_qgis(
        date,
        "processing",
        data_dir,
        territory_file,
        selected_rasters,
        selected_indices,
        log_callback=log_callback,
    )


def run_qgis_validation(
    date,
    data_dir=None,
    territory_file=None,
    selected_rasters=None,
    selected_indices=None,
    log_callback=None,
):
    success = _execute_qgis(
        date,
        "validation",
        data_dir,
        territory_file,
        selected_rasters,
        selected_indices,
        log_callback=log_callback,
    )

    if success:
        return bool(
            set_validation_status(
                date, True, data_dir=data_dir
            )
        )

    set_validation_status(
        date, False, data_dir=data_dir
    )
    return False

def run_qgis_processing_and_validation(
    date,
    data_dir=None,
    territory_file=None,
    selected_rasters=None,
    selected_indices=None,
    log_callback=None,
):

    if not set_validation_status(
        date,
        False,
        data_dir=data_dir,
    ):
        _write_log(
            "processing_validation",
            date,
            error="Nepavyko anuliuoti validavimo statuso.",
        )

        return False

    success = _execute_qgis(
        date,
        "processing_validation",
        data_dir,
        territory_file,
        selected_rasters,
        selected_indices,
        log_callback=log_callback,
    )

    if not success:
        return False

    if not set_validation_status(
        date,
        True,
        data_dir=data_dir,
    ):
        logger.error(
            "Nepavyko išsaugoti validavimo statuso."
        )

        return False

    return True
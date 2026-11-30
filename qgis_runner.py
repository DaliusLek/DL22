# import json
# import os
# import subprocess
# import sys
# if hasattr(sys.stdout, "reconfigure"):
#     sys.stdout.reconfigure(
#         encoding="utf-8",
#         errors="replace"
#     )

# if hasattr(sys.stderr, "reconfigure"):
#     sys.stderr.reconfigure(
#         encoding="utf-8",
#         errors="replace"
#     )
# import traceback
# from datetime import datetime
# from pathlib import Path

# from metadata import set_validation_status

# QGIS_ROOT = r"C:\Program Files\QGIS 3.44.12"
# QGIS_PYTHON = os.path.join(QGIS_ROOT, "bin", "python.exe")
# PYTHON_HOME = os.path.join(QGIS_ROOT, "apps", "Python312")
# QGIS_PREFIX = os.path.join(QGIS_ROOT, "apps", "qgis-ltr")
# QGIS_PYTHON_PATH = os.path.join(QGIS_PREFIX, "python")


# def get_qgis_script_path():
#     """Suranda QGIS apdorojimo skriptą Python ir EXE aplinkose."""

#     if getattr(sys, "frozen", False):
#         base_dir = Path(sys._MEIPASS)
#     else:
#         base_dir = Path(__file__).resolve().parent

#     candidates = [
#         base_dir / "qgis_runtime" / "qgis_process.py",
#         base_dir / "qgis_process.py",
#     ]

#     for path in candidates:
#         if path.is_file():
#             return str(path)

#     raise FileNotFoundError(
#         "Nerastas qgis_process.py. Patikrinti keliai:\n"
#         + "\n".join(str(path) for path in candidates)
#     )

# def _log_path():
#     base = os.environ.get("LOCALAPPDATA") or str(Path.home())
#     directory = Path(base) / "SentinelLT" / "logs"
#     directory.mkdir(parents=True, exist_ok=True)
#     return directory / "qgis_last_run.log"


# def _write_log(mode, date, command=None, result=None, error=None):
#     """Diagnostika įrašoma ir tuomet, kai procesas apskritai nepasileidžia."""
#     try:
#         path = _log_path()
#         with path.open("w", encoding="utf-8") as file:
#             file.write(f"Time: {datetime.now().isoformat(timespec='seconds')}\n")
#             file.write(f"Mode: {mode}\nDate: {date}\n")
#             file.write(f"QGIS Python: {QGIS_PYTHON}\n")
#             file.write(f"QGIS script: {command[1] if command else '(not started)'}\n")
#             if result is not None:
#                 file.write(f"Return code: {result.returncode}\n")
#                 file.write("\n=== STDOUT ===\n")
#                 file.write(result.stdout or "(tuščia)\n")
#                 file.write("\n=== STDERR ===\n")
#                 file.write(result.stderr or "(tuščia)\n")
#             if error is not None:
#                 file.write("\n=== ERROR ===\n")
#                 file.write(str(error) + "\n")
#         print(f"QGIS diagnostikos failas: {path}", flush=True)
#     except Exception as log_error:
#         print(f"Nepavyko išsaugoti QGIS diagnostikos: {log_error}", flush=True)


# def _script_path():
#     resource_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
#     if getattr(sys, "frozen", False):
#         resource_dir = resource_dir / "qgis_runtime"
#     return str(resource_dir / "qgis_process.py")


# def _clean_external_path(original_path):
#     """Iš PATH pašalinami PyInstaller įterpti katalogai.

#     Taip atskiras QGIS Python neturėtų pasiimti EXE aplinkos DLL.
#     """
#     if not getattr(sys, "frozen", False):
#         return original_path

#     frozen_dirs = [getattr(sys, "_MEIPASS", ""), str(Path(sys.executable).resolve().parent)]
#     frozen_dirs = [os.path.normcase(os.path.normpath(p)) for p in frozen_dirs if p]

#     result = []
#     for part in original_path.split(os.pathsep):
#         if not part:
#             continue
#         normalized = os.path.normcase(os.path.normpath(part))
#         if any(normalized == root or normalized.startswith(root + os.sep) for root in frozen_dirs):
#             continue
#         result.append(part)
#     return os.pathsep.join(result)


# def _build_environment(data_dir, territory_file, selected_rasters, selected_indices):
#     env = os.environ.copy()

#     if getattr(sys, "frozen", False) and os.name == "nt":
#         try:
#             import ctypes
#             ctypes.windll.kernel32.SetDllDirectoryW(None)
#         except (AttributeError, OSError) as error:
#             print(f"Įspėjimas: nepavyko atstatyti DLL katalogo: {error}", flush=True)

#     env["QT_QPA_PLATFORM"] = "offscreen"
#     # UTF-8 koduotė QGIS Python procesui
#     env["PYTHONIOENCODING"] = "utf-8"
#     env["PYTHONUTF8"] = "1"

#     if selected_rasters is not None:
#         env["SENTINEL_SELECTED_RASTERS"] = json.dumps(selected_rasters)
#     else:
#         env.pop("SENTINEL_SELECTED_RASTERS", None)

#     if selected_indices is not None:
#         env["SENTINEL_SELECTED_INDICES"] = json.dumps(selected_indices)
#     else:
#         env.pop("SENTINEL_SELECTED_INDICES", None)

#     if data_dir:
#         env["SENTINEL_DOWNLOAD_BASE_DIR"] = os.path.abspath(data_dir)
#     else:
#         env.pop("SENTINEL_DOWNLOAD_BASE_DIR", None)

#     if territory_file:
#         env["SENTINEL_AOI_FILE"] = os.path.abspath(territory_file)
#     else:
#         env.pop("SENTINEL_AOI_FILE", None)

#     env["PYTHONHOME"] = PYTHON_HOME
#     env["QGIS_PREFIX_PATH"] = QGIS_PREFIX
#     env["PYTHONPATH"] = os.pathsep.join([
#         QGIS_PYTHON_PATH,
#         os.path.join(QGIS_PYTHON_PATH, "plugins"),
#     ])

#     qt_plugins = os.path.join(QGIS_ROOT, "apps", "qt5", "plugins")
#     env["QT_PLUGIN_PATH"] = qt_plugins
#     env["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(qt_plugins, "platforms")
#     env["GDAL_DATA"] = os.path.join(QGIS_ROOT, "apps", "gdal", "share", "gdal")

#     base_path = _clean_external_path(env.get("PATH", ""))
#     env["PATH"] = os.pathsep.join([
#         os.path.join(QGIS_ROOT, "bin"),
#         PYTHON_HOME,
#         os.path.join(PYTHON_HOME, "Scripts"),
#         os.path.join(QGIS_PREFIX, "bin"),
#         os.path.join(QGIS_ROOT, "apps", "qt5", "bin"),
#         base_path,
#     ])
#     return env


# def _execute_qgis(date, mode, data_dir, territory_file, selected_rasters, selected_indices):
#     for label, path in (
#         ("QGIS Python", QGIS_PYTHON),
#         ("QGIS Python HOME", PYTHON_HOME),
#         ("QGIS Python moduliai", QGIS_PYTHON_PATH),
#     ):
#         if not os.path.exists(path):
#             message = f"KLAIDA: {label} nerastas. Ieškota: {path}"
#             print(message, flush=True)
#             _write_log(mode, date, error=message)
#             return False

#     script_dir = os.path.dirname(os.path.abspath(__file__))

#     if getattr(sys, "frozen", False):
#         script_dir = os.path.join(sys._MEIPASS, "qgis_runtime")

#     script_path = os.path.join(script_dir, "qgis_process.py")
#     if not os.path.isfile(script_path):
#         message = f"KLAIDA: qgis_process.py nerastas. Ieškota: {script_path}"
#         print(message, flush=True)
#         _write_log(mode, date, error=message)
#         return False

#     command = [QGIS_PYTHON, script_path, str(date)]
#     if mode == "validation":
#         command.append("validate")

#     try:
#         env = _build_environment(data_dir, territory_file, selected_rasters, selected_indices)
#         print("\n==============================================", flush=True)
#         print("PALEIDŽIAMA RASTERIŲ PATIKRA" if mode == "validation" else "PALEIDŽIAMAS QGIS PROCESSING", flush=True)
#         print("==============================================", flush=True)
#         print(f"Data: {date}", flush=True)

#         result = subprocess.run(
#             command,
#             env=env,
#             capture_output=True,
#             text=True,
#             errors="replace",
#         )
#         _write_log(mode, date, command=command, result=result)
#         if result.stdout:
#             print(result.stdout, flush=True)
#         if result.stderr:
#             print("QGIS STDERR:\n" + result.stderr, flush=True)
#         print(f"QGIS return code: {result.returncode}", flush=True)
#         return result.returncode == 0
#     except Exception:
#         error = traceback.format_exc()
#         print("Nepavyko paleisti QGIS:\n" + error, flush=True)
#         _write_log(mode, date, command=command, error=error)
#         return False


# def run_qgis_processing(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):
#     # Kaip ir ankstesnėje versijoje, prieš apdorojimą panaikiname validavimo statusą.
#     if not set_validation_status(date, False, data_dir=data_dir):
#         message = "KLAIDA: nepavyko anuliuoti ankstesnio validavimo statuso."
#         print(message, flush=True)
#         _write_log("processing", date, error=message)
#         return False

#     success = _execute_qgis(
#         date, "processing", data_dir, territory_file, selected_rasters, selected_indices
#     )
#     print("QGIS apdorojimas baigtas." if success else "QGIS procesas baigėsi su klaida.", flush=True)
#     return success


# def run_qgis_validation(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):
#     success = _execute_qgis(
#         date, "validation", data_dir, territory_file, selected_rasters, selected_indices
#     )
#     if success:
#         saved = set_validation_status(date, True, data_dir=data_dir)
#         if not saved:
#             print("KLAIDA: nepavyko išsaugoti validavimo būsenos.", flush=True)
#             return False
#         print("Patikra baigta sėkmingai. Validacijos statusas išsaugotas.", flush=True)
#         return True

#     set_validation_status(date, False, data_dir=data_dir)
#     print("Patikros metu rasta problemų.", flush=True)
#     return False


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
        # Reset PyInstaller's DLL search directory only while spawning the child.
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

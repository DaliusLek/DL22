from external_process import (clean_external_environment, external_run,)
import os
import re
from pathlib import Path
from dataclasses import dataclass
import subprocess
import sys


@dataclass(frozen=True)
class QgisEnvironment:
    root: Path
    python: Path
    python_home: Path
    prefix: Path
    python_path: Path
    qt_root: Path
    qt_plugins: Path
    gdal_data: Path


def version_key(path):
    return tuple(
        int(number)
        for number in re.findall(r"\d+", path.name)
    )


def find_qgis_roots():
    candidates = []

    custom_root = os.environ.get("SENTINELLT_QGIS_ROOT")

    if custom_root:
        candidates.append(Path(custom_root))

    for variable in ("ProgramW6432", "ProgramFiles"):
        directory = os.environ.get(variable)

        if directory:
            candidates.extend(
                sorted(
                    Path(directory).glob("QGIS*"),
                    key=version_key,
                    reverse=True,
                )
            )

    system_drive = os.environ.get("SystemDrive", "C:")

    candidates.extend([
        Path(system_drive + "/OSGeo4W"),
        Path(system_drive + "/OSGeo4W64"),
    ])

    seen = set()

    for candidate in candidates:
        if not candidate.is_dir():
            continue

        candidate = candidate.resolve()
        key = os.path.normcase(str(candidate))

        if key not in seen:
            seen.add(key)
            yield candidate


def inspect_qgis_root(root):
    root = Path(root)
    apps = root / "apps"
    python = root / "bin" / "python.exe"

    if not python.is_file():
        return None

    python_homes = sorted(
        apps.glob("Python*"),
        key=version_key,
        reverse=True,
    )

    python_homes = [
        path for path in python_homes
        if (path / "Lib" / "os.py").is_file()
    ]

    prefixes = [
        apps / "qgis-ltr",
        apps / "qgis",
    ]

    qt_roots = [
        apps / "qt5",
        apps / "qt6",
    ]

    gdal_data = apps / "gdal" / "share" / "gdal"

    if not gdal_data.is_dir():
        return None

    for prefix in prefixes:
        python_path = prefix / "python"

        if not (python_path / "qgis").is_dir():
            continue

        for python_home in python_homes:
            for qt_root in qt_roots:
                qt_plugins = qt_root / "plugins"

                if not (qt_plugins / "platforms").is_dir():
                    continue

                if not (qt_root / "bin").is_dir():
                    continue

                return QgisEnvironment(
                    root=root,
                    python=python,
                    python_home=python_home,
                    prefix=prefix,
                    python_path=python_path,
                    qt_root=qt_root,
                    qt_plugins=qt_plugins,
                    gdal_data=gdal_data,
                )

    return None


def build_qgis_environment(environment):
    # env = os.environ.copy()

    # env.pop("PYTHONPATH", None)
    # env.pop("PYTHONHOME", None)
    env = clean_external_environment()

    env["PYTHONHOME"] = str(environment.python_home)
    env["QGIS_PREFIX_PATH"] = str(environment.prefix)

    env["PYTHONPATH"] = os.pathsep.join([
        str(environment.python_path),
        str(environment.python_path / "plugins"),
    ])

    env["QT_PLUGIN_PATH"] = str(environment.qt_plugins)

    env["QT_QPA_PLATFORM_PLUGIN_PATH"] = str(
        environment.qt_plugins / "platforms"
    )

    env["QT_QPA_PLATFORM"] = "offscreen"
    env["GDAL_DATA"] = str(environment.gdal_data)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"

    env["PATH"] = os.pathsep.join([
        str(environment.root / "bin"),
        str(environment.python_home),
        str(environment.python_home / "Scripts"),
        str(environment.prefix / "bin"),
        str(environment.qt_root / "bin"),
        env.get("PATH", ""),
    ])

    return env


def test_qgis_environment(environment):
    script = """
import sys
import os
import numpy

from osgeo import gdal
from qgis.core import QgsApplication, Qgis
from qgis.PyQt.QtCore import QT_VERSION_STR

print("Python:", sys.version.split()[0], flush=True)
print("NumPy:", numpy.__version__, flush=True)
print("GDAL:", gdal.VersionInfo("RELEASE_NAME"), flush=True)
print("QGIS:", Qgis.QGIS_VERSION, flush=True)
print("Qt:", QT_VERSION_STR, flush=True)

QgsApplication.setPrefixPath(
    os.environ["QGIS_PREFIX_PATH"], True
)

app = QgsApplication([], False)
app.initQgis()

import processing
from processing.core.Processing import Processing

Processing.initialize()

algorithms = QgsApplication.processingRegistry().algorithms()

print("Processing algoritmu:", len(algorithms), flush=True)

if not algorithms:
    raise RuntimeError("Nerasta apdorojimo algoritmu")

if gdal.GetDriverByName("GTiff") is None:
    raise RuntimeError("Nerasta GeoTIFF tvarkykle")

print("GeoTIFF: OK", flush=True)
print("QGIS_TEST_OK", flush=True)
"""

    try:
        result = external_run(
            [str(environment.python), "-c", script],
            env=build_qgis_environment(environment),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            creationflags=(
                subprocess.CREATE_NO_WINDOW
                if os.name == "nt" else 0
            ),
        )

        success = (
            result.returncode == 0
            and "QGIS_TEST_OK" in result.stdout
        )

        details = result.stdout + "\n" + result.stderr

        return success, details.strip()

    except Exception as error:
        return False, str(error)

def detect_qgis():
    for root in find_qgis_roots():
        print(f"Tikrinama QGIS aplinka: {root}", flush=True)

        environment = inspect_qgis_root(root)

        if environment is None:
            print("Netinkama katalogu struktura.", flush=True)
            continue

        success, details = test_qgis_environment(environment)

        print(details, flush=True)

        if success:
            print("Pasirinkta veikianti QGIS aplinka.", flush=True)
            return environment

        print("QGIS aplinka netinkama. Ieskoma toliau.", flush=True)

    return None


if __name__ == "__main__":
    environment = detect_qgis()

    print("=== DL: QGIS aplinkos patikra ===")

    if environment is None:
        print("QGIS aplinka nerasta.")
    else:
        print("QGIS aplinka rasta!")
        print()
        print("QGIS ROOT:   ", environment.root)
        print("PYTHON:      ", environment.python)
        print("PYTHON HOME: ", environment.python_home)
        print("QGIS PREFIX: ", environment.prefix)
        print("PYTHON PATH: ", environment.python_path)
        print("QT ROOT:     ", environment.qt_root)
        print("QT PLUGINS:  ", environment.qt_plugins)
        print("GDAL DATA:   ", environment.gdal_data)
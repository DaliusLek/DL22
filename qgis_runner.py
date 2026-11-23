import os
import subprocess
import json
from metadata import set_validation_status


QGIS_ROOT = r"C:\Program Files\QGIS 3.44.12"

QGIS_PYTHON = os.path.join(
    QGIS_ROOT,
    "bin",
    "python.exe"
)

PYTHON_HOME = os.path.join(
    QGIS_ROOT,
    "apps",
    "Python312"
)

QGIS_PREFIX = os.path.join(
    QGIS_ROOT,
    "apps",
    "qgis-ltr"
)

QGIS_PYTHON_PATH = os.path.join(
    QGIS_PREFIX,
    "python"
)


def run_qgis_processing(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):

    if not os.path.exists(QGIS_PYTHON):

        print()
        print("KLAIDA: QGIS Python nerastas.")
        print(f"Ieškota: {QGIS_PYTHON}")

        return False

    if not os.path.exists(PYTHON_HOME):

        print()
        print("KLAIDA: QGIS Python HOME nerastas.")
        print(f"Ieškota: {PYTHON_HOME}")

        return False

    if not os.path.exists(QGIS_PYTHON_PATH):

        print()
        print("KLAIDA: QGIS Python moduliai nerasti.")
        print(f"Ieškota: {QGIS_PYTHON_PATH}")

        return False

    script_dir = os.path.dirname(
        os.path.abspath(__file__)
    )

    script_path = os.path.join(
        script_dir,
        "qgis_process.py"
    )

    if not os.path.exists(script_path):

        print()
        print("KLAIDA: qgis_process.py nerastas.")
        print(f"Ieškota: {script_path}")

        return False

    

    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"

    if selected_rasters is not None:
        env["SENTINEL_SELECTED_RASTERS"] = json.dumps(
            selected_rasters
        )
    else:
        env.pop("SENTINEL_SELECTED_RASTERS", None)

    if selected_indices is not None:
        env["SENTINEL_SELECTED_INDICES"] = json.dumps(
            selected_indices
        )
    else:
        env.pop("SENTINEL_SELECTED_INDICES", None)

    if data_dir:
        env["SENTINEL_DOWNLOAD_BASE_DIR"] = os.path.abspath(data_dir)

    if territory_file:
        env["SENTINEL_AOI_FILE"] = os.path.abspath(territory_file)
    else:
        env.pop("SENTINEL_AOI_FILE", None)

    env["PYTHONHOME"] = PYTHON_HOME
    env["QGIS_PREFIX_PATH"] = QGIS_PREFIX

    python_paths = [
        QGIS_PYTHON_PATH,
        os.path.join(
            QGIS_PREFIX,
            "python",
            "plugins"
        )
    ]

    env["PYTHONPATH"] = os.pathsep.join(python_paths)

    # Qt pluginai
    QT_PLUGIN_PATH = os.path.join(
        QGIS_ROOT,
        "apps",
        "qt5",
        "plugins"
    )

    QT_PLATFORM_PLUGIN_PATH = os.path.join(
        QT_PLUGIN_PATH,
        "platforms"
    )

    env["QT_PLUGIN_PATH"] = QT_PLUGIN_PATH
    env["QT_QPA_PLATFORM_PLUGIN_PATH"] = QT_PLATFORM_PLUGIN_PATH


    GDAL_DATA = os.path.join(
        QGIS_ROOT,
        "apps",
        "gdal",
        "share",
        "gdal"
    )

    env["GDAL_DATA"] = GDAL_DATA

    path_parts = [
        os.path.join(
            QGIS_ROOT,
            "bin"
        ),

        os.path.join(
            PYTHON_HOME
        ),

        os.path.join(
            PYTHON_HOME,
            "Scripts"
        ),

        os.path.join(
            QGIS_PREFIX,
            "bin"
        ),

        os.path.join(
            QGIS_ROOT,
            "apps",
            "qt5",
            "bin"
        ),

        env.get(
            "PATH",
            ""
        )
    ]

    env["PATH"] = os.pathsep.join(
        path_parts
    )

    print()
    print("==============================================")
    print("PALEIDŽIAMAS QGIS PROCESSING")
    print("==============================================")

    print(f"Data: {date}")
    # print(f"Python: {QGIS_PYTHON}")
    # print(f"Python home: {PYTHON_HOME}")
    # print(f"QGIS prefix: {QGIS_PREFIX}")
    # print(f"QGIS Python: {QGIS_PYTHON_PATH}")

    print()


    if not set_validation_status(
        date,
        False,
        data_dir=data_dir
    ):
        print(
            "KLAIDA: nepavyko anuliuoti "
            "ankstesnio validavimo statuso."
        )
        return False

    try:

        result = subprocess.run(
            [
                QGIS_PYTHON,
                script_path,
                date
            ],
            env=env
        )

        print()

        if result.returncode == 0:

            print(
                "QGIS apdorojimas baigtas."
            )

            return True

        print(
            "QGIS procesas baigėsi su klaida."
        )

        print(
            f"Return code: "
            f"{result.returncode}"
        )

        return False

    except Exception as error:

        print()
        print(
            f"Nepavyko paleisti QGIS: "
            f"{error}"
        )

        return False

def run_qgis_validation(date, data_dir=None, territory_file=None, selected_rasters=None, selected_indices=None):

    if not os.path.exists(QGIS_PYTHON):
        print("KLAIDA: QGIS Python nerastas.")
        return False

    script_dir = os.path.dirname(
        os.path.abspath(__file__)
    )

    script_path = os.path.join(
        script_dir,
        "qgis_process.py"
    )

    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"

    env.pop("SENTINEL_SELECTED_RASTERS", None)
    env.pop("SENTINEL_SELECTED_INDICES", None)

    if selected_rasters is not None:
        env["SENTINEL_SELECTED_RASTERS"] = json.dumps(
            selected_rasters
        )

    if selected_indices is not None:
        env["SENTINEL_SELECTED_INDICES"] = json.dumps(
            selected_indices
        )

    if data_dir:
        env["SENTINEL_DOWNLOAD_BASE_DIR"] = os.path.abspath(data_dir)

    if territory_file:
        env["SENTINEL_AOI_FILE"] = os.path.abspath(territory_file)
    else:
        env.pop("SENTINEL_AOI_FILE", None)

    env["PYTHONHOME"] = PYTHON_HOME
    env["QGIS_PREFIX_PATH"] = QGIS_PREFIX

    env["PYTHONPATH"] = os.pathsep.join([
        QGIS_PYTHON_PATH,
        os.path.join(
            QGIS_PREFIX,
            "python",
            "plugins"
        )
    ])

    qt_plugin_path = os.path.join(
        QGIS_ROOT,
        "apps",
        "qt5",
        "plugins"
    )

    env["QT_PLUGIN_PATH"] = qt_plugin_path

    env["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(
        qt_plugin_path,
        "platforms"
    )

    env["GDAL_DATA"] = os.path.join(
        QGIS_ROOT,
        "apps",
        "gdal",
        "share",
        "gdal"
    )

    env["PATH"] = os.pathsep.join([
        os.path.join(QGIS_ROOT, "bin"),
        PYTHON_HOME,
        os.path.join(PYTHON_HOME, "Scripts"),
        os.path.join(QGIS_PREFIX, "bin"),
        os.path.join(QGIS_ROOT, "apps", "qt5", "bin"),
        env.get("PATH", "")
    ])

    print()
    print("==============================================")
    print("PALEIDŽIAMA RASTERIŲ PATIKRA")
    print("==============================================")
    print(f"Data: {date}")
    print()

    try:

        result = subprocess.run(
            [
                QGIS_PYTHON,
                script_path,
                date,
                "validate"
            ],
            env=env
        )

        print()

        if result.returncode == 0:

            saved = set_validation_status(
                date,
                True,
                data_dir=data_dir
            )

            if not saved:
                print("KLAIDA: nepavyko išsaugoti validavimo būsenos.")
                return False

            print("Patikra baigta sėkmingai.")
            print("Validacijos statusas išsaugotas.")

            return True

        set_validation_status(
            date,
            False,
            data_dir=data_dir
        )

        print("Patikros metu rasta problemų.")

        return False

    except Exception as error:

        print(
            f"Nepavyko paleisti patikros: {error}"
        )

        set_validation_status(
            date,
            False,
            data_dir=data_dir
        )

        return False
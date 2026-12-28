from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve()

datas = [
    (str(ROOT / "gui" / "main_window.ui"), "gui"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "settings.json"), "."),
    (str(ROOT / "LR Teritorija.geojson"), "."),
]

binaries = []
hiddenimports = [
    "gui_app",
    "api_settings_dialog",
    "credentials",
    "keyring.backends.Windows",
]
# GIS bibliotekos
for package in ("geopandas", "pyogrio", "keyring"):
    package_datas, package_binaries, package_imports = collect_all(
        package
    )

    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_imports


# Skriptai, kuriuos vykdys atskiras QGIS Python
qgis_runtime_files = [
    "qgis_process.py",
    "raster_processing.py",
    "index_processing.py",
    "sentinel_metadata.py",
    "validation.py",
    "config.py",
    "settings.py",
    "app_paths.py",
    "settings.json",
    "LR Teritorija.geojson",
]

for filename in qgis_runtime_files:
    source = ROOT / filename

    if not source.is_file():
        raise FileNotFoundError(source)

    datas.append(
        (str(source), "qgis_runtime")
    )


a = Analysis(
    [str(ROOT / "sentinellt_launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "pylint",
        "radon",
        "complexipy",
        "qgis",
        "osgeo",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DL",
    debug=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="DL",
)

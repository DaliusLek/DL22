"""SentinelLT portable preparation diagnostic. Run on Windows: py check_environment.py"""
from pathlib import Path
import importlib.util
import os
import platform
import sys

ROOT = Path(__file__).resolve().parent
QGIS = Path(os.environ.get('SENTINELLT_QGIS_ROOT', r'C:\Program Files\QGIS 3.44.12'))
print('=== SentinelLT: portable readiness ===')
print('OS:', platform.platform())
print('Python:', sys.version.split()[0], sys.executable)
print('Project:', ROOT)
for name in ('PySide6', 'requests', 'numpy', 'osgeo', 'qgis', 'openpyxl', 'shapely'):
    try:
        found = importlib.util.find_spec(name) is not None
    except (ImportError, ValueError, ModuleNotFoundError):
        found = False
    print(f'{name:12}', 'OK' if found else 'NOT IN CURRENT PYTHON (may be in QGIS Python)')
for label, path in (
    ('QGIS Python', QGIS / 'bin' / 'python.exe'),
    ('QGIS Python home', QGIS / 'apps' / 'Python312'),
    ('QGIS modules', QGIS / 'apps' / 'qgis-ltr' / 'python'),
    ('QGIS Qt plugins', QGIS / 'apps' / 'qt5' / 'plugins'),
    ('QGIS GDAL data', QGIS / 'apps' / 'gdal' / 'share' / 'gdal'),
    ('Main UI', ROOT / 'gui' / 'main_window.ui'),
    ('QGIS subprocess script', ROOT / 'qgis_process.py'),
):
    print(f'{label:22}', 'OK' if path.exists() else 'MISSING', path)
print('\nNOTE: This is a diagnostic, not a portable build or a proof of compatibility.')

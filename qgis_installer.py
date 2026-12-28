import json
import os
import hashlib
import re
import shutil
import subprocess
from pathlib import Path
import ctypes
from ctypes import wintypes
import requests
from external_process import (
    clean_external_environment,
    external_run,
    external_dll_context,
)


QGIS_VERSION = "3.44.12"

INSTALLER_NAME = f"QGIS-OSGeo4W-{QGIS_VERSION}-1.msi"

BASE_URL = "https://download.osgeo.org/qgis/windows"

INSTALLER_URL = f"{BASE_URL}/{INSTALLER_NAME}"

CHECKSUM_URL = (
    f"{BASE_URL}/QGIS-OSGeo4W-{QGIS_VERSION}-1.sha256sum"
)


def get_installer_directory():
    directory = (
        Path(os.environ.get("LOCALAPPDATA") or Path.home())
        / "DL"
        / "installers"
    )

    directory.mkdir(parents=True, exist_ok=True)

    return directory


def get_expected_checksum():
    response = requests.get(
        CHECKSUM_URL,
        timeout=30,
    )

    response.raise_for_status()

    match = re.search(
        r"\b[a-fA-F0-9]{64}\b",
        response.text,
    )

    if not match:
        raise RuntimeError(
            "Nepavyko gauti oficialios SHA-256 kontrolinės sumos."
        )

    return match.group(0).lower()


def calculate_checksum(path):
    sha256 = hashlib.sha256()

    with open(path, "rb") as file:
        while chunk := file.read(1024 * 1024):
            sha256.update(chunk)

    return sha256.hexdigest()


def download_qgis(progress_callback=None, cancel_callback=None):
    directory = get_installer_directory()

    installer = directory / INSTALLER_NAME

    part_file = directory / (INSTALLER_NAME + ".part")

    expected_checksum = get_expected_checksum()

    # Jeigu paketas jau atsisiųstas, tikriname jo vientisumą.
    if installer.is_file():
        if calculate_checksum(installer) == expected_checksum:
            if progress_callback:
                progress_callback(100)

            return installer

        installer.unlink()

    try:
        with requests.get(
            INSTALLER_URL,
            stream=True,
            timeout=(15, 120),
            headers={"Accept-Encoding": "identity"},
        ) as response:

            response.raise_for_status()

            total = int(
                response.headers.get("Content-Length", 0)
            )

            free_space = shutil.disk_usage(directory).free

            if free_space < max(total, 700 * 1024 * 1024):
                raise RuntimeError(
                    "Nepakanka vietos diegimo paketui atsisiųsti."
                )

            downloaded = 0
            last_percent = -1

            with part_file.open("wb") as file:
                for chunk in response.iter_content(
                    chunk_size=1024 * 1024
                ):
                    if cancel_callback and cancel_callback():
                        raise InterruptedError(
                            "Atsisiuntimas atšauktas."
                        )

                    if not chunk:
                        continue

                    file.write(chunk)
                    downloaded += len(chunk)

                    if total:
                        percent = min(
                            99,
                            int(downloaded * 100 / total),
                        )

                        if percent != last_percent:
                            last_percent = percent

                            if progress_callback:
                                progress_callback(percent)

            if total and downloaded != total:
                raise RuntimeError(
                    "Diegimo failas atsisiųstas nevisiškai."
                )

        print("Tikrinama SHA-256 kontrolinė suma...", flush=True)

        if calculate_checksum(part_file) != expected_checksum:
            raise RuntimeError(
                "Diegimo failo SHA-256 nesutampa."
            )

        os.replace(part_file, installer)

        if progress_callback:
            progress_callback(100)

        return installer

    finally:
        if part_file.exists():
            part_file.unlink()

def verify_installer_signature(installer):
    installer = Path(installer).resolve()

    if not installer.is_file():
        raise FileNotFoundError(installer)

    env = clean_external_environment()
    env["DL_INSTALLER_PATH"] = str(installer)

    script = """
    $ErrorActionPreference = 'Stop'

    $signature = Get-AuthenticodeSignature `
        -LiteralPath $env:DL_INSTALLER_PATH

    [PSCustomObject]@{
        Status = $signature.Status.ToString()
        Publisher = $signature.SignerCertificate.Subject
    } | ConvertTo-Json -Compress
    """

    powershell = (
        Path(os.environ["SystemRoot"])
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )

    result = external_run(
        [
            str(powershell),
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            script,
        ],
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=120,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Nepavyko patikrinti skaitmeninio parašo: "
            + result.stderr
        )

    details = json.loads(result.stdout)

    status = details.get("Status", "")
    publisher = details.get("Publisher") or ""

    if status != "Valid":
        raise RuntimeError(
            f"Negaliojantis skaitmeninis parašas: {status}"
        )

    expected = "THE OPEN SOURCE GEOSPATIAL FOUNDATION"

    subject_parts = [
        part.strip().upper()
        for part in publisher.split(",")
    ]

    if (
        f"CN={expected}" not in subject_parts
        or f"O={expected}" not in subject_parts
    ):
        raise RuntimeError(
            f"Neatpažintas diegimo paketo leidėjas: {publisher}"
        )

    print("Skaitmeninis parašas: OK", flush=True)
    print(f"Leidėjas: {publisher}", flush=True)

    return True


def run_elevated(executable, arguments):
    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("fMask", wintypes.ULONG),
            ("hwnd", wintypes.HWND),
            ("lpVerb", wintypes.LPCWSTR),
            ("lpFile", wintypes.LPCWSTR),
            ("lpParameters", wintypes.LPCWSTR),
            ("lpDirectory", wintypes.LPCWSTR),
            ("nShow", ctypes.c_int),
            ("hInstApp", wintypes.HINSTANCE),
            ("lpIDList", ctypes.c_void_p),
            ("lpClass", wintypes.LPCWSTR),
            ("hkeyClass", wintypes.HKEY),
            ("dwHotKey", wintypes.DWORD),
            ("hIcon", wintypes.HANDLE),
            ("hProcess", wintypes.HANDLE),
        ]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    shell32.ShellExecuteExW.argtypes = [
        ctypes.POINTER(SHELLEXECUTEINFOW)
    ]
    shell32.ShellExecuteExW.restype = wintypes.BOOL

    kernel32.WaitForSingleObject.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
    ]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD

    kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    info = SHELLEXECUTEINFOW()

    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040
    info.lpVerb = "runas"
    info.lpFile = str(executable)
    info.lpParameters = subprocess.list2cmdline(
        [str(arg) for arg in arguments]
    )
    info.nShow = 1

    with external_dll_context():
        launched = shell32.ShellExecuteExW(
            ctypes.byref(info)
        )
        error = ctypes.get_last_error()

    if not launched:
        # error = ctypes.get_last_error()

        if error == 1223:
            raise InterruptedError(
                "Naudotojas nesuteikė administratoriaus teisių."
            )

        raise ctypes.WinError(error)

    if not info.hProcess:
        raise RuntimeError(
            "Nepavyko gauti paleisto proceso."
        )

    try:
        wait_result = kernel32.WaitForSingleObject(
            info.hProcess,
            0xFFFFFFFF,
        )

        if wait_result != 0:
            raise RuntimeError(
                "Nepavyko sulaukti proceso pabaigos."
            )

        exit_code = wintypes.DWORD()

        if not kernel32.GetExitCodeProcess(
            info.hProcess,
            ctypes.byref(exit_code),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        return exit_code.value

    finally:
        kernel32.CloseHandle(info.hProcess)

def install_qgis(installer):
    if os.name != "nt":
        raise RuntimeError(
            "Automatinis diegimas skirtas Windows sistemai."
        )

    installer = Path(installer).resolve()

    if not installer.is_file():
        raise FileNotFoundError(installer)

    if calculate_checksum(installer) != get_expected_checksum():
        raise RuntimeError(
            "Diegimo failo vientisumo patikra nepavyko."
        )
    verify_installer_signature(installer)
    log_file = get_installer_directory() / "qgis_install.log"

    msiexec = (
        Path(os.environ["SystemRoot"])
        / "System32"
        / "msiexec.exe"
    )

    command = [
        str(msiexec),
        "/i",
        str(installer),
        "/passive",
        "/norestart",
        "/L*v",
        str(log_file),
    ]

    # result = subprocess.run(command)
    return_code = run_elevated(
        command[0],
        command[1:],
    )

    if return_code == 0:
        return True

    if return_code in (3010, 1641):
        raise RuntimeError(
            "Diegimas baigtas, tačiau reikia perkrauti kompiuterį."
        )

    if return_code == 1602:
        raise InterruptedError(
            "QGIS diegimas atšauktas."
        )

    raise RuntimeError(
        f"QGIS diegimo klaida: {return_code}. "
        f"Žurnalas: {log_file}"
    )


if __name__ == "__main__":
    print("=== DL: QGIS DIEGIMO MODULIS ===")
    print("Versija:", QGIS_VERSION)
    print("Diegimo URL:", INSTALLER_URL)
    print("Saugojimo katalogas:", get_installer_directory())

    print("\nTikrinamas oficialus šaltinis...")

    checksum = get_expected_checksum()

    print("SHA-256:", checksum)
    print("Oficiali kontrolinė suma gauta.")

    print("\nTESTAS BAIGTAS.")
    print("QGIS nebuvo atsisiųstas ar įdiegtas.")

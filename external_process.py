import os
import sys
import ctypes
import subprocess
import threading

from pathlib import Path
from contextlib import contextmanager


_process_lock = threading.RLock()


def clean_external_path(original_path):
    if not getattr(sys, "frozen", False):
        return original_path

    roots = [
        str(sys._MEIPASS),
        str(Path(sys.executable).resolve().parent),
    ]

    roots = [
        os.path.normcase(os.path.normpath(root))
        for root in roots
    ]

    result = []

    for part in original_path.split(os.pathsep):
        if not part:
            continue

        normalized = os.path.normcase(
            os.path.normpath(part.strip('"'))
        )

        if not any(
            normalized == root
            or normalized.startswith(root + os.sep)
            for root in roots
        ):
            result.append(part)

    return os.pathsep.join(result)


def clean_external_environment():
    env = os.environ.copy()

    env["PATH"] = clean_external_path(
        env.get("PATH", "")
    )

    for key in (
        "PYTHONHOME",
        "PYTHONPATH",
        "QT_PLUGIN_PATH",
        "QT_QPA_PLATFORM_PLUGIN_PATH",
        "QML2_IMPORT_PATH",
        "QML_IMPORT_PATH",
        "QT_QPA_PLATFORM",
        "QGIS_PREFIX_PATH",
        "GDAL_DATA",
        "GDAL_DRIVER_PATH",
        "PROJ_LIB",
        "PROJ_DATA",
    ):
        env.pop(key, None)

    return env


@contextmanager
def external_dll_context():
    if (
        os.name != "nt"
        or not getattr(sys, "frozen", False)
    ):
        yield
        return

    with _process_lock:
        kernel32 = ctypes.WinDLL(
            "kernel32",
            use_last_error=True,
        )

        set_directory = kernel32.SetDllDirectoryW

        set_directory.argtypes = [ctypes.c_wchar_p]
        set_directory.restype = ctypes.c_int

        if not set_directory(None):
            raise ctypes.WinError(
                ctypes.get_last_error()
            )

        try:
            yield

        finally:
            if not set_directory(str(sys._MEIPASS)):
                raise ctypes.WinError(
                    ctypes.get_last_error()
                )


def external_popen(command, **kwargs):
    if kwargs.get("env") is None:
        kwargs["env"] = clean_external_environment()

    if os.name == "nt":
        kwargs["creationflags"] = (
            kwargs.get("creationflags", 0)
            | subprocess.CREATE_NO_WINDOW
        )

    with external_dll_context():
        return subprocess.Popen(
            command,
            **kwargs,
        )


def external_run(
    command,
    *,
    timeout=None,
    capture_output=False,
    **kwargs,
):
    if capture_output:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.PIPE

    with external_popen(command, **kwargs) as process:
        try:
            stdout, stderr = process.communicate(
                timeout=timeout
            )

        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise

        return subprocess.CompletedProcess(
            command,
            process.returncode,
            stdout,
            stderr,
        )

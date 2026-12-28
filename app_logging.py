import logging
import platform
import sys
import threading
import traceback

from logging.handlers import RotatingFileHandler

from app_paths import LOGS_DIR, ensure_app_directories


LOGGER = logging.getLogger("DL")


def exception_details(exc_type, exc_value, exc_traceback):
    frames = "".join(
        traceback.format_tb(exc_traceback)
    )

    return f"{frames}{exc_type.__name__}"


def log_exception(operation):
    exc_type, exc_value, exc_traceback = sys.exc_info()

    if exc_type is None:
        LOGGER.error("%s", operation)
        return

    LOGGER.error(
        "%s\n%s",
        operation,
        exception_details(
            exc_type,
            exc_value,
            exc_traceback,
        ),
    )


def handle_exception(exc_type, exc_value, exc_traceback):
    LOGGER.critical(
        "Neapdorota programos klaida:\n%s",
        exception_details(
            exc_type,
            exc_value,
            exc_traceback,
        ),
    )


def handle_thread_exception(args):
    handle_exception(
        args.exc_type,
        args.exc_value,
        args.exc_traceback,
    )


def setup_logging():

    if LOGGER.handlers:
        return LOGGER

    ensure_app_directories()

    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | "
        "%(threadName)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        LOGS_DIR / "app.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )

    file_handler.setFormatter(formatter)
    LOGGER.addHandler(file_handler)

    if sys.stdout is not None:
        console_handler = logging.StreamHandler(
            sys.stdout
        )
        console_handler.setFormatter(formatter)
        LOGGER.addHandler(console_handler)

    sys.excepthook = handle_exception
    threading.excepthook = handle_thread_exception

    return LOGGER


def log_startup(app_name, app_version):

    startup_logger = logging.getLogger("DL.startup")
    startup_logger.setLevel(logging.INFO)

    if not startup_logger.handlers:
        handler = RotatingFileHandler(
            LOGS_DIR / "startup.log",
            maxBytes=1024 * 1024,
            backupCount=2,
            encoding="utf-8",
        )

        handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s"
        ))

        startup_logger.addHandler(handler)

    startup_logger.info("=" * 50)
    startup_logger.info(
        "Paleidžiama %s v%s",
        app_name,
        app_version,
    )
    startup_logger.info(
        "OS: %s", platform.platform()
    )
    startup_logger.info(
        "Python: %s", platform.python_version()
    )
    startup_logger.info(
        "Architektūra: %s", platform.machine()
    )
    startup_logger.info(
        "EXE režimas: %s",
        getattr(sys, "frozen", False),
    )

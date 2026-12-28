"""SentinelLT startup launcher. Use as PyInstaller entry point."""
import sys
import traceback
import os
if sys.stdout is None:
    sys.stdout = open(
        os.devnull,
        "w",
        encoding="utf-8",
    )

if sys.stderr is None:
    sys.stderr = open(
        os.devnull,
        "w",
        encoding="utf-8",
    )

from app_logging import (
    setup_logging,
    log_startup,
    log_exception,
    exception_details,
)

from version import APP_NAME, APP_VERSION

logger = setup_logging()
log_startup(APP_NAME, APP_VERSION)

from qgis_setup_dialog import QgisSetupDialog

os.environ["PYTHONIOENCODING"] = "utf-8"
os.environ["PYTHONUTF8"] = "1"

for stream in (sys.stdout, sys.stderr):
    if stream is not None and hasattr(stream, "reconfigure"):
        stream.reconfigure(
            encoding="utf-8",
            errors="replace",
        )

from PySide6.QtCore import Qt, QThread, Signal, QTimer, QEasingCurve, QPropertyAnimation, QRect
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QMessageBox

FORCE_QGIS_SETUP_TEST = False

# class ImportWorker(QThread):
#     imported = Signal()
#     failed = Signal(str)

#     def run(self):
#         try:
#             import gui_app  # noqa: F401; do not create Qt widgets in this thread
#             self.imported.emit()
#         except Exception:
#             self.failed.emit(traceback.format_exc())

class ImportWorker(QThread):
    imported = Signal()
    failed = Signal(str)
    status = Signal(str)
    environment_checked = Signal(bool)

    def run(self):
        try:
            logger.info("Pradedamas aplinkos tikrinimas")

            self.status.emit(
                "Tikrinama QGIS aplinka..."
            )

            from qgis_runner import initialize_qgis

            if FORCE_QGIS_SETUP_TEST:
                qgis_ready = False
            else:
                qgis_ready = initialize_qgis()

            self.environment_checked.emit(qgis_ready)

            logger.info(
                "QGIS aplinka paruošta: %s",
                qgis_ready,
            )

            self.status.emit(
                "Įkeliami programos moduliai..."
            )

            import gui_app
            logger.info("GUI moduliai sėkmingai įkelti")

            self.imported.emit()

        except Exception:
            log_exception("Programos modulių įkėlimo klaida")
            self.failed.emit(traceback.format_exc())


class MovingBar(QWidget):
    """Indeterminate progress: a short bar moving continuously left to right."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(7)
        self.setStyleSheet("background: #293a54; border-radius: 3px;")
        self.segment = QWidget(self)
        self.segment.setStyleSheet("background: #38bdf8; border-radius: 3px;")
        self.animation = QPropertyAnimation(self.segment, b"geometry", self)
        self.animation.setDuration(1150)
        self.animation.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.animation.setLoopCount(-1)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        width = max(1, self.width())
        segment_width = max(24, round(width * 0.24))
        self.animation.stop()
        self.animation.setStartValue(QRect(-segment_width, 0, segment_width, self.height()))
        self.animation.setEndValue(QRect(width, 0, segment_width, self.height()))
        self.animation.start()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    logger.info("QApplication sukurta")

    app.aboutToQuit.connect(
        lambda: logger.info("Programa uždaroma")
    )
    splash = QWidget(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
    splash.setObjectName("splash")
    splash.setFixedSize(390, 175)
    splash.setStyleSheet("""
        QWidget#splash { background: #101b30; border: 1px solid #31445f; border-radius: 14px; }
        QLabel#title { color: white; font-size: 24px; font-weight: 700; }
        QLabel#subtitle { color: #b8c9df; font-size: 12px; }
        QLabel#hint { color: #7890ad; font-size: 11px; }
    """)

    layout = QVBoxLayout(splash)
    layout.setContentsMargins(28, 22, 28, 22)
    layout.setSpacing(12)

    title = QLabel("DL")
    title.setObjectName("title")
    subtitle = QLabel("Paleidžiama programa...")
    subtitle.setObjectName("subtitle")
    hint = QLabel("Ruošiama darbo aplinka")
    hint.setObjectName("hint")
    bar = MovingBar()

    layout.addWidget(title)
    layout.addWidget(subtitle)
    layout.addSpacing(6)
    layout.addWidget(bar)
    layout.addWidget(hint)

    splash.show()
    screen = app.primaryScreen()
    if screen:
        area = screen.availableGeometry()
        splash.move(area.center() - splash.rect().center())

    worker = ImportWorker()
    app._import_worker = worker  # prevent premature garbage collection

    app.qgis_ready = False

    def save_environment_status(ready):
        app.qgis_ready = ready


    def show_error(details):

        logger.error(
            "Nepavyko paleisti pagrindinės sąsajos"
        )

        bar.animation.stop()
        splash.close()

        QMessageBox.critical(
            None,
            "Programos paleidimo klaida",
            details,
        )

        app.quit()

    # def open_main_window():
    #     try:
    #         subtitle.setText("Ruošiama pagrindinė sąsaja...")
    #         # Qt widgets must be created in the main thread.
    #         import gui_app
    #         window = gui_app.load_window()
    #         controller = gui_app.MainWindowController(window)
    #         window._controller = controller
    #         app._main_window = window
    #         window.show()
    #         bar.animation.stop()
    #         splash.close()
    #         if not app.qgis_ready:
    #             QMessageBox.warning(
    #                 window,
    #                 "Trūksta komponentų",
    #                 "Kompiuteryje nerasta suderinama QGIS aplinka.\n\n"
    #                 "Duomenų paieška ir atsisiuntimas galimi, "
    #                 "tačiau apdorojimui reikalinga QGIS."
    #             )
    #     except Exception:
    #         show_error(traceback.format_exc())
    def open_main_window():
        try:
            subtitle.setText(
                "Atidaroma programa..."
            )

            if not app.qgis_ready:
                bar.animation.stop()
                splash.hide()

                setup_dialog = QgisSetupDialog(
                    test_mode=FORCE_QGIS_SETUP_TEST
                )

                setup_dialog.exec()

                app.qgis_ready = setup_dialog.qgis_ready

                logger.info(
                    "QGIS konfigūravimas baigtas. Paruošta: %s",
                    app.qgis_ready,
                )

            import gui_app

            window = gui_app.load_window()

            controller = gui_app.MainWindowController(
                window
            )

            window._controller = controller
            app._main_window = window

            window.show()
            logger.info("Pagrindinis programos langas atidarytas")

            bar.animation.stop()
            splash.close()

            if not app.qgis_ready:
                QMessageBox.warning(
                    window,
                    "Trūksta komponentų",
                    "Kompiuteryje nerasta suderinama "
                    "QGIS aplinka.\n\n"
                    "Duomenų paieška ir atsisiuntimas "
                    "galimi, tačiau apdorojimui "
                    "reikalinga QGIS."
                )

        except Exception:
            log_exception("Pagrindinės sąsajos paleidimo klaida")
            show_error(traceback.format_exc())


    worker.status.connect(subtitle.setText)
    worker.environment_checked.connect(save_environment_status)
    # worker.imported.connect(open_main_window)
    worker.imported.connect(
        open_main_window,
        Qt.ConnectionType.QueuedConnection,
    )
    worker.failed.connect(show_error)
    QTimer.singleShot(50, worker.start)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

"""SentinelLT startup launcher. Use as PyInstaller entry point."""
import sys
import traceback

from PySide6.QtCore import Qt, QThread, Signal, QTimer, QEasingCurve, QPropertyAnimation, QRect
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QMessageBox


class ImportWorker(QThread):
    imported = Signal()
    failed = Signal(str)

    def run(self):
        try:
            import gui_app  # noqa: F401; do not create Qt widgets in this thread
            self.imported.emit()
        except Exception:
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
    app.setApplicationName("DL")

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

    def show_error(details):
        bar.animation.stop()
        splash.close()
        QMessageBox.critical(None, "app'so paleidimo klaida", details)
        app.quit()

    def open_main_window():
        try:
            subtitle.setText("Ruošiama pagrindinė sąsaja...")
            # Qt widgets must be created in the main thread.
            import gui_app
            window = gui_app.load_window()
            controller = gui_app.MainWindowController(window)
            window._controller = controller
            app._main_window = window
            window.show()
            bar.animation.stop()
            splash.close()
        except Exception:
            show_error(traceback.format_exc())

    worker.imported.connect(open_main_window)
    worker.failed.connect(show_error)
    QTimer.singleShot(50, worker.start)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

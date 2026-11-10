from pathlib import Path

from PySide6.QtWidgets import QMainWindow
from PySide6.QtUiTools import QUiLoader
from PySide6.QtCore import QFile


UI_FILE = Path(__file__).with_name("main_window.ui")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        ui_file = QFile(str(UI_FILE))
        if not ui_file.open(QFile.OpenModeFlag.ReadOnly):
            raise RuntimeError(
                f"Nepavyko atidaryti UI failo: {UI_FILE}"
            )

        loader = QUiLoader()
        loaded_window = loader.load(ui_file)
        ui_file.close()

        if loaded_window is None:
            raise RuntimeError("Nepavyko įkelti main_window.ui")

        self.setWindowTitle(loaded_window.windowTitle())
        self.resize(loaded_window.size())

        self.ui = loaded_window

# import sys
# from pathlib import Path

# from PySide6.QtWidgets import QApplication
# from PySide6.QtUiTools import QUiLoader
# from PySide6.QtCore import QFile


# app = QApplication(sys.argv)

# # Randame .ui faila projekto kataloge
# base_dir = Path(__file__).resolve().parent
# ui_path = base_dir / "gui" / "main_window.ui"

# ui_file = QFile(str(ui_path))

# if not ui_file.open(QFile.ReadOnly):
#     raise RuntimeError("Nepavyko atidaryti GUI failo.")

# loader = QUiLoader()
# window = loader.load(ui_file)
# ui_file.close()

# if window is None:
#     raise RuntimeError(loader.errorString())


# # Susirandame Qt Designer sukurtus elementus
# btn_search = window.findChild(
#     __import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton,
#     "btnSearch"
# )
# btn_data = window.findChild(
#     __import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton,
#     "btnData"
# )
# btn_settings = window.findChild(
#     __import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton,
#     "btnSettings"
# )

# from PySide6.QtWidgets import QStackedWidget

# pages = window.findChild(QStackedWidget, "pages")

# if any(x is None for x in (btn_search, btn_data, btn_settings, pages)):
#     raise RuntimeError(
#         "Nerasti GUI elementai. Patikrink objectName Qt Designer."
#     )

# # Mygtukai perjungia puslapius
# btn_search.clicked.connect(lambda: pages.setCurrentIndex(0))
# btn_data.clicked.connect(lambda: pages.setCurrentIndex(1))
# btn_settings.clicked.connect(lambda: pages.setCurrentIndex(2))

# pages.setCurrentIndex(0)

# window.show()

# sys.exit(app.exec())









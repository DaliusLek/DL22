
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGridLayout,
    QCheckBox, QLabel, QPushButton,
    QGroupBox, QHBoxLayout
)


RASTERS = [
    "B01_60m", "B02_10m", "B03_10m",
    "B04_10m", "B05_20m", "B06_20m",
    "B07_20m", "B08_10m", "B8A_20m",
    "B09_60m", "B11_20m", "B12_20m",
    "SCL_20m", "TCI_10m",
    "AOT_10m", "WVP_10m"
]

INDEX_REQUIREMENTS = {
    "NDVI": {"B04_10m", "B08_10m"},
    "NDMI": {"B08_10m", "B11_20m"},
    "BSI": {
        "B02_10m", "B04_10m",
        "B08_10m", "B11_20m"
    }
}


class ProcessingOptionsWidget(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.band_checks = {}
        self.index_checks = {}

        layout = QVBoxLayout(self)

        title = QLabel("Apdorojimo pasirinkimai")
        title.setStyleSheet(
            "font-size: 16px; font-weight: bold;"
        )
        layout.addWidget(title)

        # Indeksai
        indices_group = QGroupBox("Spektriniai indeksai")
        indices_layout = QHBoxLayout(indices_group)

        for name in INDEX_REQUIREMENTS:
            checkbox = QCheckBox(name)
            checkbox.setChecked(True)
            checkbox.toggled.connect(
                self.update_dependencies
            )

            self.index_checks[name] = checkbox
            indices_layout.addWidget(checkbox)

        layout.addWidget(indices_group)

        # Juostos
        bands_group = QGroupBox("Rastrai ir juostos")
        bands_layout = QGridLayout(bands_group)

        for index, name in enumerate(RASTERS):
            checkbox = QCheckBox(name)
            checkbox.setChecked(True)

            self.band_checks[name] = checkbox

            row = index // 2
            col = index % 2

            bands_layout.addWidget(
                checkbox, row, col
            )

        layout.addWidget(bands_group)

        # Valdymo mygtukai
        buttons = QHBoxLayout()

        select_all = QPushButton("Pažymėti viską")
        select_all.clicked.connect(self.select_all)

        clear_all = QPushButton("Nuimti visus")
        clear_all.clicked.connect(self.clear_all)

        buttons.addWidget(select_all)
        buttons.addWidget(clear_all)

        layout.addLayout(buttons)

        self.info_label = QLabel()
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)

        self.update_dependencies()

    def update_dependencies(self):
        required = set()

        for name, checkbox in self.index_checks.items():
            if checkbox.isChecked():
                required.update(
                    INDEX_REQUIREMENTS[name]
                )

        for name, checkbox in self.band_checks.items():
            if name in required:
                checkbox.setChecked(True)
                checkbox.setEnabled(False)
                checkbox.setToolTip(
                    "Ši juosta reikalinga pasirinktam indeksui."
                )
            else:
                checkbox.setEnabled(True)
                checkbox.setToolTip("")

        if required:
            self.info_label.setText(
                "Automatiškai užrakintos juostos: "
                + ", ".join(sorted(required))
            )
        else:
            self.info_label.setText(
                "Privalomų juostų nėra."
            )

    def select_all(self):
        for checkbox in self.band_checks.values():
            checkbox.setChecked(True)

        for checkbox in self.index_checks.values():
            checkbox.setChecked(True)

        self.update_dependencies()

    def clear_all(self):
        for checkbox in self.index_checks.values():
            checkbox.setChecked(False)

        for checkbox in self.band_checks.values():
            checkbox.setChecked(False)

        self.update_dependencies()

    def get_selection(self):
        selected_rasters = [
            name
            for name, checkbox in self.band_checks.items()
            if checkbox.isChecked()
        ]

        selected_indices = [
            name
            for name, checkbox in self.index_checks.items()
            if checkbox.isChecked()
        ]

        return {
            "rasters": selected_rasters,
            "indices": selected_indices
        }

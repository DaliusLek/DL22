import threading

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QProgressBar,
    QTextEdit,
    QMessageBox,
)

from qgis_installer import (
    download_qgis,
    install_qgis,
    QGIS_VERSION,
)

from qgis_runner import initialize_qgis


class QgisInstallWorker(QThread):
    progress = Signal(int)
    status = Signal(str)
    log = Signal(str)
    installing = Signal()
    succeeded = Signal()
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, parent=None, test_mode=False):
        super().__init__(parent)

        self.test_mode = test_mode
        self.cancel_event = threading.Event()

    def request_cancel(self):
        self.cancel_event.set()

    def run(self):
        try:
            self.status.emit(
                "Atsisiunčiamas QGIS diegimo paketas..."
            )

            self.log.emit(
                f"[START] QGIS {QGIS_VERSION} atsisiuntimas"
            )

            installer = download_qgis(
                progress_callback=self.progress.emit,
                cancel_callback=self.cancel_event.is_set,
            )

            if self.cancel_event.is_set():
                self.cancelled.emit()
                return

            self.log.emit(
                "[OK] Diegimo paketas atsisiųstas"
            )

            self.log.emit(
                "[OK] SHA-256 kontrolinė suma sutampa"
            )

            self.installing.emit()

            self.status.emit(
                "Tikrinamas paketas ir diegiama QGIS..."
            )

            self.progress.emit(-1)

            if self.test_mode:
                from qgis_installer import (
                    verify_installer_signature
                )

                verify_installer_signature(installer)

                self.log.emit(
                    "[TEST] MSI diegimas praleistas"
                )

            else:
                install_qgis(installer)

                self.log.emit(
                    "[OK] QGIS diegimas baigtas"
                )

            self.status.emit(
                "Tikrinama QGIS aplinka..."
            )

            if not initialize_qgis():
                raise RuntimeError(
                    "Nerasta veikianti QGIS aplinka."
                )

            self.log.emit(
                "[OK] QGIS aplinka veikia"
            )

            self.progress.emit(100)
            self.succeeded.emit()

        except InterruptedError:
            self.cancelled.emit()

        except Exception as error:
            self.failed.emit(str(error))


class QgisSetupDialog(QDialog):
    def __init__(self, parent=None, test_mode=False):
        super().__init__(parent)

        self.test_mode = test_mode
        self.worker = None
        self.qgis_ready = False
        self.installation_started = False

        self.setWindowTitle(
            "DL – Darbo aplinkos paruošimas"
        )

        self.setMinimumSize(520, 380)

        self.setStyleSheet("""
            QDialog {
                background: #f5f7fa;
            }

            QLabel {
                color: #172033;
                font-size: 13px;
            }

            QPushButton {
                padding: 9px 16px;
                border-radius: 6px;
                border: 1px solid #cbd5e1;
                background: white;
                color: #172033;
            }

            QPushButton#installButton {
                background: #1677b8;
                color: white;
                border: none;
            }

            QPushButton:disabled {
                background: #e2e8f0;
                color: #94a3b8;
            }

            QProgressBar {
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                background: #e2e8f0;
                text-align: center;
                min-height: 19px;
            }

            QProgressBar::chunk {
                background: #1677b8;
                border-radius: 4px;
            }

            QTextEdit {
                background: white;
                color: #334155;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                font-family: Consolas;
                font-size: 11px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        title = QLabel("Reikalingi komponentai")
        title.setStyleSheet(
            "font-size: 22px; font-weight: bold;"
        )

        layout.addWidget(title)

        description = QLabel(
            f"Palydovinių duomenų apdorojimui "
            f"reikalinga QGIS {QGIS_VERSION} aplinka.\n\n"
            "Programa automatiškai atsisiųs, patikrins "
            "ir įdiegs reikalingus komponentus.\n\n"
            "Diegimui gali reikėti administratoriaus teisių."
        )

        description.setWordWrap(True)
        layout.addWidget(description)

        if self.test_mode:
            test_label = QLabel(
                "TESTAVIMO REŽIMAS – QGIS nebus diegiama."
            )

            test_label.setStyleSheet(
                "color: #b45309; font-weight: bold;"
            )

            layout.addWidget(test_label)

        self.status_label = QLabel(
            "Laukiama naudotojo patvirtinimo."
        )

        self.status_label.setWordWrap(True)

        layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)

        layout.addWidget(self.progress_bar)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)

        layout.addWidget(self.log_box)

        buttons = QHBoxLayout()

        self.skip_button = QPushButton("Praleisti")

        self.install_button = QPushButton("Įdiegti")
        self.install_button.setObjectName(
            "installButton"
        )

        self.skip_button.clicked.connect(
            self.skip_or_cancel
        )

        self.install_button.clicked.connect(
            self.start_installation
        )

        buttons.addStretch()
        buttons.addWidget(self.skip_button)
        buttons.addWidget(self.install_button)

        layout.addLayout(buttons)

    def start_installation(self):
        if self.worker and self.worker.isRunning():
            return

        self.installation_started = False

        self.install_button.setEnabled(False)
        self.skip_button.setEnabled(True)
        self.skip_button.setText("Atšaukti")

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)

        self.log_box.clear()

        self.worker = QgisInstallWorker(
            self,
            test_mode=self.test_mode,
        )

        self.worker.progress.connect(
            self.update_progress
        )

        self.worker.status.connect(
            self.status_label.setText
        )

        self.worker.log.connect(
            self.log_box.append
        )

        self.worker.installing.connect(
            self.on_installing
        )

        self.worker.succeeded.connect(
            self.on_success
        )

        self.worker.failed.connect(
            self.on_error
        )

        self.worker.cancelled.connect(
            self.on_cancelled
        )

        self.worker.finished.connect(
            self.on_worker_finished
        )

        self.worker.start()

    def update_progress(self, value):
        if value < 0:
            self.progress_bar.setRange(0, 0)
        else:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(value)

    def on_installing(self):
        self.installation_started = True
        self.skip_button.setEnabled(False)

    def on_success(self):
        self.qgis_ready = True

        self.status_label.setText(
            "Visi reikalingi komponentai paruošti."
        )

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)

    def on_error(self, message):
        self.status_label.setText(
            "Nepavyko paruošti QGIS aplinkos."
        )

        self.log_box.append(
            f"[ERROR] {message}"
        )

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)

    def on_cancelled(self):
        # self.status_label.setText(
        #     "Atsisiuntimas atšauktas."
        # )
        self.status_label.setText(
            "Operacija atšaukta."
        )

        self.log_box.append(
            "[STOP] Operacija atšaukta"
        )

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)

    def on_worker_finished(self):
        worker = self.worker
        self.worker = None

        if worker:
            worker.deleteLater()

        self.installation_started = False

        if self.qgis_ready:
            self.skip_button.setEnabled(False)

            self.install_button.setText("Tęsti")
            self.install_button.setEnabled(True)

            self.install_button.clicked.disconnect(
                self.start_installation
            )

            self.install_button.clicked.connect(
                self.accept
            )

        else:
            self.install_button.setText(
                "Bandyti dar kartą"
            )

            self.install_button.setEnabled(True)
            self.skip_button.setText("Praleisti")
            self.skip_button.setEnabled(True)

    def skip_or_cancel(self):
        if self.worker and self.worker.isRunning():
            if self.installation_started:
                return

            self.worker.request_cancel()

            self.skip_button.setEnabled(False)

            self.status_label.setText(
                "Atšaukiamas atsisiuntimas..."
            )

        else:
            self.reject()

    def reject(self):
        if self.worker and self.worker.isRunning():
            return

        super().reject()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            event.ignore()
            return

        super().closeEvent(event)


if __name__ == "__main__":
    import sys

    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)

    dialog = QgisSetupDialog(test_mode=True)

    dialog.exec()

    print(
        "QGIS paruošta:",
        dialog.qgis_ready,
        flush=True,
    )

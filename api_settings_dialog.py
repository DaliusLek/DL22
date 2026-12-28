from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout,
    QFormLayout, QLineEdit, QLabel,
    QPushButton, QCheckBox, QMessageBox,
)

from credentials import (
    load_api_credentials,
    save_api_credentials,
    delete_api_credentials,
)

from auth import (
    test_api_credentials,
    clear_api_session,
)


class ApiTestWorker(QThread):

    succeeded = Signal()
    failed = Signal(str)

    def __init__(self, client_id, client_secret, parent=None):
        super().__init__(parent)
        self.client_id = client_id
        self.client_secret = client_secret

    def run(self):
        try:
            test_api_credentials(
                self.client_id,
                self.client_secret,
            )
            self.succeeded.emit()

        except Exception as exc:
            self.failed.emit(str(exc))

        finally:
            self.client_secret = None


class ApiSettingsDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setWindowTitle("Copernicus API nustatymai")
        self.setMinimumWidth(520)

        self.worker = None
        self.save_after_test = False

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        description = QLabel(
            "Sentinel Hub API raktai reikalingi "
            "debesuotumui pasirinktoje teritorijoje apskaičiuoti."
        )
        description.setWordWrap(True)
        layout.addWidget(description)

        form = QFormLayout()

        self.client_id = QLineEdit()
        self.client_id.setPlaceholderText("Client ID")

        self.client_secret = QLineEdit()
        self.client_secret.setPlaceholderText("Client Secret")
        self.client_secret.setEchoMode(
            QLineEdit.EchoMode.Password
        )

        form.addRow("Client ID:", self.client_id)
        form.addRow("Client Secret:", self.client_secret)

        layout.addLayout(form)

        self.show_secret = QCheckBox(
            "Rodyti slaptąjį raktą"
        )
        self.show_secret.toggled.connect(
            self.toggle_secret
        )
        layout.addWidget(self.show_secret)

        self.status = QLabel(
            "Raktai saugomi Windows Credential Manager."
        )
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.btn_test = QPushButton("Patikrinti ryšį")
        self.btn_delete = QPushButton("Pašalinti raktus")
        self.btn_save = QPushButton("Išsaugoti")
        self.btn_cancel = QPushButton("Atšaukti")

        self.btn_save.setStyleSheet("""
            QPushButton {
                background-color: #1769E8;
                color: white;
                border: none;
                border-radius: 7px;
                padding: 10px 16px;
                font-weight: 600;
            }
            QPushButton:disabled {
                background-color: #A8B7CB;
            }
        """)

        actions = QHBoxLayout()
        actions.addWidget(self.btn_test)
        actions.addWidget(self.btn_delete)
        layout.addLayout(actions)

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(self.btn_cancel)
        buttons.addWidget(self.btn_save)
        layout.addLayout(buttons)

        self.btn_test.clicked.connect(
            lambda: self.start_test(False)
        )
        self.btn_save.clicked.connect(
            lambda: self.start_test(True)
        )
        self.btn_delete.clicked.connect(
            self.remove_credentials
        )
        self.btn_cancel.clicked.connect(self.reject)

        try:
            credentials = load_api_credentials()

            if credentials:
                self.client_id.setText(credentials[0])
                self.client_secret.setText(credentials[1])
                self.status.setText(
                    "API raktai išsaugoti."
                )

        except Exception:
            self.status.setText(
                "Nepavyko nuskaityti išsaugotų API raktų."
            )

    def toggle_secret(self, checked):
        self.client_secret.setEchoMode(
            QLineEdit.EchoMode.Normal
            if checked
            else QLineEdit.EchoMode.Password
        )

    def set_busy(self, busy):
        for widget in (
            self.client_id,
            self.client_secret,
            self.show_secret,
            self.btn_test,
            self.btn_save,
            self.btn_delete,
            self.btn_cancel,
        ):
            widget.setEnabled(not busy)

    def start_test(self, save_after_test):

        if self.worker is not None:
            return

        client_id = self.client_id.text().strip()
        client_secret = self.client_secret.text().strip()

        if not client_id:
            self.status.setText("Įveskite Client ID.")
            self.client_id.setFocus()
            return

        if not client_secret:
            self.status.setText("Įveskite Client Secret.")
            self.client_secret.setFocus()
            return

        self.save_after_test = save_after_test
        self.set_busy(True)

        self.status.setStyleSheet("color: #64748B;")
        self.status.setText(
            "Tikrinamas prisijungimas prie Copernicus..."
        )

        self.worker = ApiTestWorker(
            client_id,
            client_secret,
            self,
        )

        self.worker.succeeded.connect(self.test_success)
        self.worker.failed.connect(self.test_failed)
        self.worker.finished.connect(self.test_finished)

        self.worker.start()

    def test_success(self):
        self.status.setStyleSheet("color: #15803D;")
        self.status.setText(
            "Prisijungimas sėkmingas."
        )

    def test_failed(self, message):
        self.save_after_test = False
        self.status.setStyleSheet("color: #B91C1C;")
        self.status.setText(message)

    def test_finished(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()

        self.set_busy(False)

        if not self.save_after_test:
            return

        self.save_after_test = False

        try:
            save_api_credentials(
                self.client_id.text(),
                self.client_secret.text(),
            )

            clear_api_session()

        except Exception:
            self.status.setStyleSheet("color: #B91C1C;")
            self.status.setText(
                "Nepavyko išsaugoti API raktų."
            )
            return

        self.accept()

    def remove_credentials(self):

        answer = QMessageBox.question(
            self,
            "Pašalinti API raktus?",
            "Ar tikrai norite pašalinti "
            "išsaugotus Copernicus API raktus?",
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            delete_api_credentials()
            clear_api_session()

        except Exception:
            self.status.setStyleSheet("color: #B91C1C;")
            self.status.setText(
                "Nepavyko pašalinti API raktų."
            )
            return

        self.client_id.clear()
        self.client_secret.clear()

        self.status.setStyleSheet("color: #64748B;")
        self.status.setText("API raktai pašalinti.")

    def reject(self):
        if self.worker is not None:
            return

        super().reject()

    def closeEvent(self, event):
        if self.worker is not None:
            event.ignore()
            return

        super().closeEvent(event)
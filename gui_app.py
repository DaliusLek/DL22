"""Grafinė Sentinel-2 LT sąsaja (PySide6).

Integruoja esamus projekto servisus. Nustatymai saugomi atskirame JSON faile;
Copernicus prisijungimo duomenys ten nekopijuojami.
"""
from __future__ import annotations
from api_settings_dialog import ApiSettingsDialog
from credentials import has_api_credentials
import inspect
import json
import sys
import os
import traceback
import threading
import copy
from datetime import date, datetime
from auth import is_logged_in
from pathlib import Path
import logging
from app_logging import log_exception
from processing_options import ProcessingOptionsWidget

from PySide6.QtCore import (
    QObject, QThread, Signal, Slot, QFile, QUrl,
    QDate, QSignalBlocker, Qt, QSize, QEvent,
    QTimer, QElapsedTimer
)
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QPainter, QColor, QLinearGradient
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QApplication, QWidget, QPushButton, QStackedWidget, QMessageBox, QInputDialog,
    QTableWidget, QTableWidgetItem, QProgressBar, QLabel, QFileDialog, QWidgetAction,
    QLineEdit, QCheckBox, QDateEdit, QSpinBox, QComboBox, QHeaderView, QFrame, QMenu,
    QAbstractItemView, QDialog, QFormLayout, QDialogButtonBox, QVBoxLayout, QHBoxLayout, QPlainTextEdit,
)

from search_service import run_search
from download_service import prepare_date_download, start_date_download, save_date_metadata, territory_registry_lock
from local_data import get_downloaded_dates
import config
from download import DownloadControl
from app_paths import (
    GUI_SETTINGS_PATH,
    LOGS_DIR,
    write_json_atomic,
)
BASE_DIR = Path(__file__).resolve().parent
SETTINGS_PATH = GUI_SETTINGS_PATH
logger = logging.getLogger("DL.gui")

def _set_existing_attrs(module, names, value):
    """Atnaujina konfigūracijos reikšmes ir moduliuose, kurie jas importavo tiesiogiai."""
    if module is None:
        return
    for name in names:
        if hasattr(module, name):
            try:
                setattr(module, name, value)
            except Exception:
                pass


def apply_backend_settings(settings):
    """Perduoda GUI reikšmes esamiems projekto moduliams nekeičiant jų API."""
    start = settings.get("start_date")
    end = settings.get("end_date")
    min_cov = int(settings.get("min_coverage", getattr(config, "MIN_COVERAGE", 0)))
    max_cloud = int(settings.get("max_cloud", getattr(config, "MAX_CLOUD", 100)))
    data_dir = str(settings.get("data_directory", "")).strip()
    territory = str(settings.get("territory_file", "")).strip()

    _set_existing_attrs(config, ("START_DATE", "DATE_FROM", "SEARCH_START_DATE"), start)
    _set_existing_attrs(config, ("END_DATE", "DATE_TO", "SEARCH_END_DATE"), end)
    _set_existing_attrs(config, ("MIN_COVERAGE", "MIN_COVERAGE_PERCENT"), min_cov)
    _set_existing_attrs(config, ("MAX_CLOUD_OVER_LT",), max_cloud)
    _set_existing_attrs(config, ("DOWNLOAD_BASE_DIR", "DOWNLOAD_DIR", "DATA_DIRECTORY"), data_dir)
    for module_name, module in list(sys.modules.items()):
        if module is None:
            continue
        if module_name in {"config", "gui_app"}:
            continue
        _set_existing_attrs(module, ("START_DATE", "DATE_FROM", "SEARCH_START_DATE"), start)
        _set_existing_attrs(module, ("END_DATE", "DATE_TO", "SEARCH_END_DATE"), end)
        _set_existing_attrs(module, ("MIN_COVERAGE", "MIN_COVERAGE_PERCENT"), min_cov)
        _set_existing_attrs(module, ("MAX_CLOUD_OVER_LT",), max_cloud)
        _set_existing_attrs(module, ("DOWNLOAD_BASE_DIR", "DOWNLOAD_DIR", "DATA_DIRECTORY"), data_dir)
        # if territory:
        #     _set_existing_attrs(module, ("AOI_FILE", "TERRITORY_FILE"), territory)


def call_search(settings, progress_callback, cancel_event=None):
    """Palaiko run_search(progress=...) ir, jei yra, tiesioginius filtrų parametrus."""
    signature = inspect.signature(run_search)
    params = signature.parameters
    kwargs = {}
    if "progress" in params:
        kwargs["progress"] = progress_callback
    if "cancel_event" in params:
        kwargs["cancel_event"] = cancel_event
    aliases = {
        "start_date": settings.get("start_date"),
        "end_date": settings.get("end_date"),
        "min_coverage": settings.get("min_coverage"),
        "max_cloud": settings.get("max_cloud"),
        "territory_file": settings.get("territory_file") or None,
    }
    for key, value in aliases.items():
        if key in params:
            kwargs[key] = value
    return run_search(**kwargs)


class LoginDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Copernicus prisijungimas")
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.username = QLineEdit()
        self.username.setPlaceholderText("El. paštas")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Slaptažodis")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)

        form.addRow("El. paštas:", self.username)
        form.addRow("Slaptažodis:", self.password)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def credentials(self):
        return self.username.text().strip(), self.password.text()


class DownloadProgressDialog(QDialog):
    stop_requested = Signal()
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("atsisiuntimas")
        self.setMinimumSize(600, 420)

        layout = QVBoxLayout(self)

        self.status_label = QLabel("Ruošiamasi atsisiuntimui…")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.document().setMaximumBlockCount(1500)

        layout.addWidget(self.status_label)
        layout.addWidget(self.progress)
        layout.addWidget(QLabel("Proceso eiga:"))
        layout.addWidget(self.log)

        self.stop_button = QPushButton("Sustabdyti atsisiuntimą")
        self.stop_button.clicked.connect(self.stop_requested.emit)
        layout.addWidget(self.stop_button)

        self.hide_button = QPushButton("Paslėpti")
        self.hide_button.clicked.connect(self.hide)
        layout.addWidget(self.hide_button)

        self.close_button = QPushButton("Uždaryti")
        self.close_button.setEnabled(False)
        self.close_button.clicked.connect(self.accept)
        layout.addWidget(self.close_button)

    @Slot(str, object)
    def add_event(self, message, details):
        event = details.get("event", "")
        if event != "progress":
            logger.info("Atsisiuntimo etapas: %s", event)

        if event == "progress":
            index = details.get("index", 0)
            total = details.get("total", 0)
            product = details.get("product", "")
            percent = details.get("percent")
            downloaded = details.get("downloaded", 0)
            total_bytes = details.get("total_bytes", 0)

            downloaded_mb = downloaded / (1024 * 1024)
            total_mb = total_bytes / (1024 * 1024)

            self.status_label.setText(
                f"Siunčiama [{index}/{total}]: {product}\n"
                f"{downloaded_mb:.1f} MB"
                + (f" / {total_mb:.1f} MB" if total_bytes else "")
            )

            if percent is not None and total:
                overall = ((index - 1) + percent / 100) / total * 100
                self.progress.setValue(int(overall))

            return

        self.log.appendPlainText(message)

        if event == "product_start":
            self.status_label.setText(
                f"Pradedama [{details.get('index')}/{details.get('total')}]: "
                f"{details.get('product', '')}"
            )

        elif event == "product_complete":
            index = details.get("index", 0)
            total = details.get("total", 0)

            if total:
                self.progress.setValue(int(index / total * 100))

            self.status_label.setText(
                f"Baigta [{index}/{total}]: {details.get('product', '')}"
            )

        elif event == "skipped":
            self.status_label.setText(message)

        elif event in ("auth", "prepare", "start"):
            self.status_label.setText(message)

        elif event == "product_failed":
            self.status_label.setText(message)

        elif event == "complete":
            summary = details.get("summary", {})

            if summary.get("complete"):
                self.progress.setValue(100)

            self.status_label.setText(
                f"Atsisiuntimas baigtas. "
                f"Nepavyko: {len(summary.get('failed', []))}"
            )

            self.stop_button.setEnabled(False)

        elif event == "cancelled":

            self.status_label.setText(
                "Atsisiuntimas sustabdytas."
            )

            self.stop_button.setEnabled(False)

        self.log.verticalScrollBar().setValue(
            self.log.verticalScrollBar().maximum()
        )

    def reject(self):
        if not self.close_button.isEnabled():
            self.hide()
        else:
            super().reject()

    def finish(self):
        self.close_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    


class SearchWorker(QObject):
    progress = Signal(str, object)
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, settings):
        super().__init__()
        self.settings = dict(settings)
        self.cancel_event = threading.Event()

    def request_stop(self):
        self.cancel_event.set()

    @Slot()
    def run(self):
        try:
            logger.info("Pradedama produktų paieška")
            apply_backend_settings(self.settings)
            result = call_search(self.settings, lambda event, **details: self.progress.emit(event, details), cancel_event=self.cancel_event)
            logger.info(
                "Paieška baigta. Rezultatų: %s. Sustabdyta: %s",
                len(result.get("results", [])),
                result.get("cancelled", False),
            )
            self.succeeded.emit(result)
        except Exception as exc:
            log_exception("Produktų paieškos klaida")
            self.failed.emit(f"{exc}\n\n{traceback.format_exc()}")
        finally:
            self.finished.emit()


class DownloadWorker(QObject):
    progress = Signal(str, object)
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, products, selected, geometry, settings,
                 username, password, cancel_control, territory_name):
        super().__init__()
        self.products = products
        self.selected = selected
        self.geometry = geometry
        self.settings = dict(settings)
        self.username = username
        self.password = password
        self.cancel_control = cancel_control
        self.territory_name = territory_name

    @Slot()
    def run(self):
        try:
            logger.info("Pradedamas produktų atsisiuntimas")
            self.progress.emit(
                "Ruošiamas produktų atsisiuntimo planas…",
                {"event": "prepare"},
            )

            plan = prepare_date_download(
                self.products, self.selected, self.geometry, self.territory_name, data_directory=self.settings["data_directory"]
            )

            save_date_metadata(plan)

            summary = start_date_download(
                plan,
                username=self.username,
                password=self.password,
                progress_callback=lambda message, details=None:
                    self.progress.emit(message, details or {}),
                cancel_control=self.cancel_control,
            )
            logger.info(
                "Atsisiuntimas baigtas. "
                "Atsisiųsta: %s, praleista: %s, "
                "nepavyko: %s, sustabdyta: %s",
                len(summary.get("successful", [])),
                len(summary.get("skipped", [])),
                len(summary.get("failed", [])),
                summary.get("cancelled", False),
            )
            self.succeeded.emit(summary)

        except Exception as exc:
            log_exception("Produktų atsisiuntimo klaida")
            self.failed.emit(f"{exc}\n\n{traceback.format_exc()}")

        finally:
            self.password = None
            self.finished.emit()

class DownloadJob(QObject):

    def __init__(
        self, controller, key, name,
        date_text, worker, control
    ):
        super().__init__(controller)

        self.controller = controller
        self.key = key
        self.name = name
        self.date = date_text

        self.worker = worker
        self.control = control
        self.state = "running"

        self.thread = QThread(self)

        self.dialog = DownloadProgressDialog(
            controller.window
        )

        self.dialog.setWindowTitle(
            f"Atsisiuntimas – {name} – {date_text}"
        )

        self.dialog.stop_requested.connect(
            self.stop
        )

        self.dialog.finished.connect(
            self.closed
        )

        self.dialog.progress.valueChanged.connect(
            controller.refresh_download_list
        )

        worker.moveToThread(self.thread)

        self.thread.started.connect(worker.run)

        worker.progress.connect(
            self.dialog.add_event
        )

        worker.succeeded.connect(self.success)
        worker.failed.connect(self.error)

        worker.finished.connect(self.thread.quit)

        self.thread.finished.connect(
            worker.deleteLater
        )

        self.thread.finished.connect(
            self.thread_done
        )

    @Slot()
    def stop(self):
        self.controller.confirm_stop_download(self)

    @Slot(object)
    def success(self, summary):

        if summary.get("cancelled"):
            self.state = "cancelled"
            heading = "Atsisiuntimas sustabdytas."

        elif summary.get("complete"):
            self.state = "success"
            heading = "Atsisiuntimas baigtas."

        else:
            self.state = "error"
            heading = "Atsisiuntimas baigtas su klaidomis."

        message = (
            f"{heading}\n\n"
            f"Naujai atsisiųsta: "
            f"{len(summary.get('successful', []))}\n"
            f"Jau buvo: "
            f"{len(summary.get('skipped', []))}\n"
            f"Nepavyko: "
            f"{len(summary.get('failed', []))}\n"
            f"Ištrinta: "
            f"{len(summary.get('deleted', []))}\n\n"
            f"Katalogas: "
            f"{summary.get('directory', '—')}"
        )

        self.dialog.log.appendPlainText(message)
        self.dialog.status_label.setText(heading)
        self.dialog.stop_button.setEnabled(False)

        if self.state == "success":
            self.dialog.progress.setValue(100)

        self.controller.download_jobs_changed()

    @Slot(str)
    def error(self, message):

        self.state = "error"

        self.dialog.log.appendPlainText(
            f"[KLAIDA] {message}"
        )

        self.dialog.status_label.setText(
            "Atsisiuntimas nepavyko."
        )

        self.dialog.stop_button.setEnabled(False)

        self.controller.download_jobs_changed()

    @Slot()
    def thread_done(self):

        self.worker = None

        self.thread.deleteLater()
        self.thread = None

        self.dialog.finish()

        self.controller.download_jobs_changed()
        self.controller.refresh_data()

    @Slot(int)
    def closed(self, result):

        if self.thread is not None:
            return

        self.controller.download_jobs.pop(
            self.key, None
        )

        self.dialog.deleteLater()

        self.controller.download_jobs_changed()

        self.deleteLater()

class ProcessingWorker(QObject):
    progress = Signal(int, str, str)
    log = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    def __init__(
        self, date_text, data_dir,
        territory_file, cleanup_temp,
        selected_rasters, selected_indices
    ):
        super().__init__()
        self.date_text = date_text
        self.data_dir = data_dir
        self.territory_file = territory_file
        self.cleanup_temp = cleanup_temp
        self.selected_rasters = list(selected_rasters)
        self.selected_indices = list(selected_indices)

    @Slot()
    def run(self):
        try:
            logger.info(
                "Pradedamas rastrų apdorojimas. Data: %s",
                self.date_text,
            )
            from extract import extract_products
            import qgis_runner

            date_text = self.date_text

            self.progress.emit(
                5, "Išarchyvavimas",
                "Ruošiami Sentinel-2 produktai"
            )
            self.log.emit(
                f"[START] Išarchyvuojami {date_text} produktai"
            )

            dataset_dir = os.path.join(
                self.data_dir,
                date_text
            )

            import json
            with open(os.path.join(dataset_dir, "metadata.json"), encoding="utf-8") as fh:
                dataset_metadata = json.load(fh)
            expected_products = int(dataset_metadata.get("selected_products", 0))
            available_zip = sum(
                name.lower().endswith(".zip")
                and os.path.isfile(os.path.join(dataset_dir, name))
                for name in os.listdir(dataset_dir)
            )
            if expected_products < 1 or available_zip < expected_products:
                raise RuntimeError(
                    f"Nepilnas atsisiuntimas: ZIP {available_zip}/{expected_products}. "
                    "Pirma užbaikite atsisiuntimą."
                )

            extraction = extract_products(
                date_text,
                dataset_dir=dataset_dir
            )

            self.log.emit(
                f"[OK] ZIP failų: {extraction['total']}, "
                f"išarchyvuota: {extraction['extracted']}, "
                f"praleista: {extraction['skipped']}"
            )

            self.progress.emit(
                15, "QGIS apdorojimas",
                "Apdorojami ir apkarpomi rastrai"
            )
            self.log.emit("[START] Paleidžiamas QGIS apdorojimas")

            process_fn = getattr(
                qgis_runner, "run_qgis_processing", None
            )

            if not callable(process_fn):
                raise RuntimeError(
                    "Nerasta run_qgis_processing funkcija."
                )

            process_result = process_fn(
                date_text,
                data_dir=self.data_dir,
                territory_file=self.territory_file,
                selected_rasters=self.selected_rasters,
                selected_indices=self.selected_indices
            )

            if process_result is False:
                log_path = LOGS_DIR / "qgis_last_run.log"

                if log_path.exists():
                    details = log_path.read_text(
                        encoding="utf-8",
                        errors="replace"
                    )

                    raise RuntimeError(
                        f"QGIS apdorojimas nepavyko.\n\n{details}"
                    )

                raise RuntimeError(
                    "QGIS apdorojimas nepavyko. "
                    "Diagnostikos failas nerastas."
                )

            self.log.emit("[OK] QGIS apdorojimas baigtas")

            self.progress.emit(
                90, "Validavimas",  
                "Tikrinami sugeneruoti rastrai"
            )
            self.log.emit("[START] Paleidžiamas validavimas")

            validate_fn = getattr(
                qgis_runner, "run_qgis_validation", None
            )

            if not callable(validate_fn):
                raise RuntimeError(
                    "Nerasta run_qgis_validation funkcija."
                )

            validation_result = validate_fn(
                date_text,
                data_dir=self.data_dir,
                territory_file=self.territory_file,
                selected_rasters=self.selected_rasters,
                selected_indices=self.selected_indices
            )

            if validation_result is not True:
                raise RuntimeError("Rastrų validavimas nepavyko.")

            self.log.emit("[OK] Validavimas baigtas")



            self.progress.emit(
                100, "Baigta",
                "Visi apdorojimo etapai užbaigti"
            )

            self.succeeded.emit({
                "date": date_text,
                "extraction": extraction,
                "data_dir": self.data_dir,
                "selected_rasters": self.selected_rasters,
                "selected_indices": self.selected_indices,
                "cleanup_temp": self.cleanup_temp,
            })

        except Exception as exc:
            log_exception("Rastrų apdorojimo klaida")
            self.failed.emit(
                f"{exc}\n\n{traceback.format_exc()}"
            )

        finally:
            self.finished.emit()


class SatelliteBanner(QObject):
    def __init__(self, frame, image_path):
        super().__init__(frame)

        self.frame = frame
        self.image = QPixmap(str(image_path))

        self.background = QLabel(frame)
        self.background.setObjectName("satelliteBannerBackground")
        self.background.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        self.background.lower()

        self.frame.installEventFilter(self)
        self.update_background()

    def eventFilter(self, watched, event):
        if (
            watched is self.frame
            and event.type() == QEvent.Type.Resize
        ):
            self.update_background()

        return super().eventFilter(watched, event)

    def update_background(self):
        width = self.frame.width()
        height = self.frame.height()

        if width <= 0 or height <= 0:
            return

        canvas = QPixmap(width, height)
        canvas.fill(QColor("#F3F6FB"))

        if not self.image.isNull():
            painter = QPainter(canvas)

            scaled = self.image.scaled(
                width,
                height,
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation
            )

            x = (width - scaled.width()) // 2
            y = (height - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)

            gradient = QLinearGradient(0, 0, width, 0)
            gradient.setColorAt(0.0, QColor(243, 246, 251, 255))
            gradient.setColorAt(0.38, QColor(243, 246, 251, 255))
            gradient.setColorAt(0.72, QColor(243, 246, 251, 120))
            gradient.setColorAt(1.0, QColor(243, 246, 251, 0))

            painter.fillRect(canvas.rect(), gradient)
            painter.end()

        self.background.setGeometry(0, 0, width, height)
        self.background.setPixmap(canvas)
        self.background.lower()



class MainWindowController(QObject):

    def set_download_state(self, state):
        self.download_blink_timer.stop()
        self.download_state = state
        self.btn_nav_downloads.setVisible(state != "idle")
        self.download_blink_phase = False

        labels = {
            "idle": "Atsisiuntimai",
            "running": "Siunčiama...",
            "success": "Atsisiųsta!",
            "error": "Siuntimo klaida!",
            "cancelled": "Sustabdyta",
        }

        self.btn_nav_downloads.setText(labels[state])

        self.blink_download_button()

        if state in ("success", "error", "cancelled"):
            self.download_blink_timer.start()


    def blink_download_button(self):
        state = self.download_state

        colors = {
            "idle": ("#192636", "#192636"),
            "running": ("#1769E8", "#1769E8"),
            "success": ("#15803D", "#22C55E"),
            "error": ("#B91C1C", "#EF4444"),
            "cancelled": ("#B45309", "#D97706"),
        }

        self.download_blink_phase = (
            not self.download_blink_phase
        )

        color = colors[state][
            int(self.download_blink_phase)
        ]

        self.btn_nav_downloads.setStyleSheet(
            f"""
            QPushButton#btnNavDownloads {{
                background-color: {color};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 14px 16px;
                text-align: left;
                font-size: 14px;
                font-weight: 600;
            }}
            QPushButton#btnNavDownloads:hover {{
                border: 1px solid #94A3B8;
            }}
            """
        )
    
    def update_active_navigation(self, index):
        buttons = [
            self.btn_nav_search,
            self.btn_nav_data,
            self.btn_nav_settings,
        ]

        for button_index, button in enumerate(buttons):
            button.setChecked(button_index == index)

    def setup_data_table_hover(self):
        table = self.find(QTableWidget, "tableLocalProducts")

        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        table.viewport().setCursor(
            Qt.CursorShape.PointingHandCursor
        )

        table.setMouseTracking(True)
        table.viewport().setMouseTracking(True)

        self.hovered_data_row = -1

        table.cellEntered.connect(self.on_data_table_hover)
        table.viewport().installEventFilter(self)

        table.setStyleSheet(table.styleSheet() + """
            QTableWidget::item:selected {
                background-color: #C7DEFF;
                color: #10243D;
            }
        """)


    def on_data_table_hover(self, row, column):
        table = self.data_table

        if self.hovered_data_row == row:
            return

        self.hovered_data_row = row

        for r in range(table.rowCount()):
            for c in range(table.columnCount()):
                item = table.item(r, c)

                if item is None:
                    continue

                if r == row and not item.isSelected():
                    item.setBackground(QColor("#E8EDF3"))
                else:
                    item.setBackground(QColor("transparent"))
    
    def setup_data_page_style(self):
        # antrastes
        title = self.find(QLabel, "lblDataTitle")
        subtitle = self.find(QLabel, "lblDataSubtitle")

        title.setStyleSheet("""
            color: #14243C;
            font-size: 28px;
            font-weight: bold;
        """)

        subtitle.setStyleSheet("""
            color: #50647D;
            font-size: 12px;
        """)

        card_names = [
            "frameDataProductCount",
            "frameDataDiskUsage",
            "frameDataProcessedCount",
        ]

        for name in card_names:
            card = self.find(QFrame, name)
            card.setStyleSheet("""
                QFrame {
                    background-color: #F7FAFF;
                    border: 1px solid #DCE6F3;
                    border-radius: 10px;
                }
                QLabel {
                    background: transparent;
                    border: none;
                    color: #17263D;
                }
            """)

        for name in [
            "lblDataProductCount",
            "lblDataDiskUsage",
            "lblDataProcessedCount",
        ]:
            label = self.find(QLabel, name)
            label.setStyleSheet("""
                color: #1769E8;
                font-size: 28px;
                font-weight: bold;
                background: transparent;
                border: none;
            """)

        primary_buttons = [
            "btnProcessSelected",
        ]

        secondary_buttons = [
            "btnRefreshData",
            "btnOpenDataFolder",
        ]

        for name in primary_buttons:
            button = self.find(QPushButton, name)
            button.setStyleSheet("""
                QPushButton {
                    background-color: #1769E8;
                    color: white;
                    border: none;
                    border-radius: 7px;
                    padding: 10px 16px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background-color: #0E58CE;
                }
                QPushButton:disabled {
                    background-color: #A8B7CB;
                }
            """)

        for name in secondary_buttons:
            button = self.find(QPushButton, name)
            button.setStyleSheet("""
                QPushButton {
                    background-color: #EDF4FF;
                    color: #1769E8;
                    border: 1px solid #C7DBF7;
                    border-radius: 7px;
                    padding: 10px 16px;
                    font-weight: 600;
                }
                QPushButton:hover {
                    background-color: #DCEBFF;
                }
            """)

        table = self.find(QTableWidget, "tableLocalProducts")

        table.setShowGrid(False)
        table.setAlternatingRowColors(True)

        table.setStyleSheet("""
            QTableWidget {
                background-color: #FFFFFF;
                alternate-background-color: #F5F8FD;
                color: #17263D;
                border: 1px solid #DFE7F0;
                border-radius: 7px;
                gridline-color: transparent;
                selection-background-color: #C7DEFF;
                selection-color: #10243D;
                font-size: 12px;
                outline: none;
            }

            QTableWidget::item {
                padding: 5px;
                border: none;
                margin: 0px;
            }

            QTableWidget::item:selected {
                background-color: #C7DEFF;
                color: #10243D;
                border: none;
                margin: 0px;
            }

            QHeaderView::section {
                background-color: #EDF3FA;
                color: #17263D;
                border: none;
                border-right: 1px solid #DFE7F0;
                border-bottom: 1px solid #DFE7F0;
                padding: 8px;
                font-weight: bold;
            }
        """)
        for name in ["lblDataListTitle"]:
            label = self.find(QLabel, name)
            label.setStyleSheet("""
                color: #14243C;
                font-size: 18px;
                font-weight: bold;
                background: transparent;
                border: none;
            """)


    def setup_api_settings(self):

        settings_layout = self.find(
            QVBoxLayout,
            "settingsPageLayout"
        )

        frame = QFrame()
        frame.setObjectName("frameApiSettings")

        frame.setStyleSheet("""
            QFrame#frameApiSettings {
                background-color: #FFFFFF;
                border: 1px solid #DCE3ED;
                border-radius: 10px;
            }

            QLabel {
                background: transparent;
                border: none;
            }

            QPushButton {
                background-color: #EDF4FF;
                color: #1769E8;
                border: 1px solid #C7DBF7;
                border-radius: 7px;
                padding: 10px 14px;
                font-weight: 600;
            }

            QPushButton:hover {
                background-color: #DCEBFF;
            }
        """)

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        title = QLabel("Copernicus API")
        title.setStyleSheet("""
            font-size: 18px;
            font-weight: bold;
            color: #14243C;
        """)

        description = QLabel(
            "Sentinel Hub API autentifikavimas, "
            "reikalingas teritorijos debesuotumo analizei."
        )
        description.setWordWrap(True)
        description.setStyleSheet("""
            color: #64748B;
            font-size: 12px;
        """)

        self.api_status = QLabel()

        self.btn_api_settings = QPushButton(
            "Konfigūruoti API"
        )

        self.btn_api_help = QPushButton(
            "Kaip gauti raktus?"
        )

        buttons = QHBoxLayout()
        buttons.addWidget(self.btn_api_settings)
        buttons.addWidget(self.btn_api_help)
        buttons.addStretch()

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addWidget(self.api_status)
        layout.addLayout(buttons)

        processing_frame = self.find(
            QFrame,
            "frameSettingsProcessing"
        )

        index = settings_layout.indexOf(
            processing_frame
        )

        settings_layout.insertWidget(
            index + 1,
            frame
        )

        self.btn_api_settings.clicked.connect(
            self.open_api_settings
        )

        self.btn_api_help.clicked.connect(
            lambda: QDesktopServices.openUrl(
                QUrl(
                    "https://documentation.dataspace.copernicus.eu/"
                    "APIs/SentinelHub/Overview/Authentication.html"
                )
            )
        )

        self.refresh_api_status()


    def refresh_api_status(self):

        try:
            configured = has_api_credentials()

        except Exception:
            self.api_status.setText(
                "Nepavyko nuskaityti API raktų."
            )
            self.api_status.setStyleSheet(
                "color: #B91C1C;"
            )
            return

        if configured:
            self.api_status.setText(
                "API raktai sukonfigūruoti"
            )
            self.api_status.setStyleSheet(
                "color: #15803D; font-weight: 600;"
            )

        else:
            self.api_status.setText(
                "API raktai nesukonfigūruoti"
            )
            self.api_status.setStyleSheet(
                "color: #B45309; font-weight: 600;"
            )


    def open_api_settings(self):

        if self.search_thread and self.search_thread.isRunning():
            QMessageBox.warning(
                self.window,
                "Vyksta paieška",
                "Prieš keisdami API raktus "
                "užbaikite arba sustabdykite paiešką."
            )
            return

        dialog = ApiSettingsDialog(self.window)
        dialog.exec()

        self.refresh_api_status()

    
    def setup_settings_page_style(self):
        title = self.find(QLabel, "lblSettingsTitle")
        subtitle = self.find(QLabel, "lblSettingsSubtitle")

        title.setStyleSheet("""
            color: #14243C;
            font-size: 28px;
            font-weight: bold;
            background: transparent;
        """)

        subtitle.setStyleSheet("""
            color: #50647D;
            font-size: 12px;
            background: transparent;
        """)

        for name in [
            "frameSettingsPaths",
            "frameSettingsProcessing",
        ]:
            frame = self.find(QFrame, name)
            frame.setStyleSheet("""
                QFrame {
                    background-color: #FFFFFF;
                    border: 1px solid #DCE3ED;
                    border-radius: 10px;
                }
            """)

        for name in [
            "lblSettingsPathsTitle",
            "lblSettingsProcessingTitle",
        ]:
            label = self.find(QLabel, name)
            label.setStyleSheet("""
                color: #14243C;
                font-size: 18px;
                font-weight: bold;
                background: transparent;
                border: none;
            """)

        for name in [
            "lblSettingsDataDirectoryCaption",
            "lblTerritoryCaption",
        ]:
            label = self.find(QLabel, name)
            label.setStyleSheet("""
                color: #17263D;
                font-size: 13px;
                font-weight: 500;
                background: transparent;
                border: none;
            """)

        for name in [
            "editDataDirectory",
            "editTerritoryFile",
        ]:
            field = self.find(QLineEdit, name)
            field.setMinimumHeight(38)
            field.setStyleSheet("""
                QLineEdit {
                    background-color: #F8FAFD;
                    color: #17263D;
                    border: 1px solid #DCE6F3;
                    border-radius: 7px;
                    padding: 8px 12px;
                    selection-background-color: #C7DEFF;
                    selection-color: #10243D;
                }

                QLineEdit:focus {
                    background-color: #FFFFFF;
                    border: 1px solid #1769E8;
                }

                QLineEdit:disabled {
                    background-color: #EFF2F6;
                    color: #94A3B8;
                }
            """)

        for name in [
            "btnBrowseDataDirectory",
            "btnBrowseTerritoryFile",
        ]:
            button = self.find(QPushButton, name)
            button.setMinimumHeight(38)
            button.setStyleSheet("""
                QPushButton {
                    background-color: #EDF4FF;
                    color: #1769E8;
                    border: 1px solid #C7DBF7;
                    border-radius: 7px;
                    padding: 8px 14px;
                    font-weight: 600;
                }

                QPushButton:hover {
                    background-color: #DCEBFF;
                }

                QPushButton:pressed {
                    background-color: #C7DEFF;
                }

                QPushButton:disabled {
                    background-color: #EFF2F6;
                    color: #94A3B8;
                }
            """)

        button = self.find(
            QPushButton, "btnClearTerritoryFile"
        )

        button.setMinimumHeight(38)
        button.setStyleSheet("""
            QPushButton {
                background-color: #1769E8;
                color: white;
                border: none;
                border-radius: 7px;
                padding: 8px 14px;
                font-weight: 600;
            }

            QPushButton:hover {
                background-color: #0E58CE;
            }

            QPushButton:pressed {
                background-color: #0946A6;
            }

            QPushButton:disabled {
                background-color: #A8B7CB;
            }
        """)

        checkbox = self.find(
            QCheckBox, "chkCleanupTemp"
        )

        checkbox.setStyleSheet("""
            QCheckBox {
                color: #17263D;
                font-size: 13px;
                spacing: 10px;
                background: transparent;
                border: none;
            }

            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }

            QCheckBox::indicator:unchecked {
                background-color: #FFFFFF;
                border: 1px solid #B8C7D9;
                border-radius: 4px;
            }

            QCheckBox::indicator:checked {
                background-color: #1769E8;
                border: 1px solid #1769E8;
                border-radius: 4px;
                image: none;
            }
        """)

        for name in [
            "lblTerritoryHint",
            "lblCleanupHint",
        ]:
            label = self.find(QLabel, name)
            label.setStyleSheet("""
                color: #64748B;
                font-size: 12px;
                background: transparent;
                border: none;
            """)


    def setup_processing_options(self):
        self.processing_options = ProcessingOptionsWidget()

        self.processing_menu = QMenu(self.window)
        self.processing_menu.setStyleSheet("""
            QMenu {
                background: #FFFFFF;
                border: 1px solid #DCE6F3;
                border-radius: 10px;
                padding: 8px;
            }
        """)

        action = QWidgetAction(self.processing_menu)
        action.setDefaultWidget(self.processing_options)
        self.processing_menu.addAction(action)

        self.btn_processing_options = QPushButton(
            "⚙ Pasirinkimai",
            self.btn_process.parentWidget()
        )

        self.btn_processing_options.setStyleSheet("""
            QPushButton {
                background: #EDF4FF;
                color: #1769E8;
                border: 1px solid #C7DBF7;
                border-radius: 7px;
                padding: 10px 14px;
                font-weight: 600;
            }
            QPushButton:hover {
                background: #DCEBFF;
            }
        """)

        
        buttons_layout = self.window.findChild(
            QHBoxLayout,
            "horizontalLayout_7"
        )

        if buttons_layout is None:
            raise RuntimeError(
                "Nerastas horizontalLayout_7 išdėstymas."
            )

        index = buttons_layout.indexOf(self.btn_process)

        if index < 0:
            raise RuntimeError(
                "btnProcessSelected nerastas horizontalLayout_7."
            )

        buttons_layout.insertWidget(
            index,
            self.btn_processing_options
        )


        self.btn_processing_options.clicked.connect(
            self.show_processing_options
        )

    def show_processing_options(self):
        position = self.btn_processing_options.mapToGlobal(
            self.btn_processing_options.rect().bottomLeft()
        )
        self.processing_menu.popup(position)

    def eventFilter(self, watched, event):
        if (
            watched is self.window
            and event.type() == QEvent.Type.Close
        ):

            active_count = sum(
                job.thread is not None
                for job in self.download_jobs.values()
            )

            if active_count > 0:

                QMessageBox.warning(
                    self.window,
                    "Vyksta atsisiuntimai",
                    f"Aktyvių atsisiuntimų: {active_count}.\n\n"
                    "Prieš uždarydami programą užbaikite "
                    "arba sustabdykite atsisiuntimus."
                )

                event.ignore()
                return True
            
        if (
            # watched is self.data_table.viewport()
            getattr(self, "data_table", None) is not None
            and watched is self.data_table.viewport()
            and event.type() == QEvent.Type.Leave
        ):
            self.hovered_data_row = -1

            for row in range(self.data_table.rowCount()):
                for col in range(self.data_table.columnCount()):
                    item = self.data_table.item(row, col)

                    if item:
                        item.setBackground(QColor("transparent"))

        return super().eventFilter(watched, event)


    def __init__(self, window):
        super().__init__(window)
        self.download_jobs = {}
        self.download_list = None
        self.download_rows = []
        self.territory_name = ""
        self.window = window
        self.search_thread = self.search_worker = None
        # self.download_thread = self.download_worker = None
        self.processing_thread = None
        self.processing_dataset_path = None
        self.processing_worker = None
        self.processing_elapsed = QElapsedTimer()
        self.processing_timer = QTimer(self)
        self.processing_timer.timeout.connect(self.update_processing_elapsed)
        self.search_thread = self.search_worker = None
        self.last_search = None
        self.results = []
        self.search_stop_requested = False
        self._settings = self.load_settings()
        self.territory_name = self._settings.get(
            "territory_name", ""
        )

        self.pages = self.find(QStackedWidget, "pages")
        self.btn_nav_search = self.find(QPushButton, "btnNavSearch")
        self.btn_nav_data = self.find(QPushButton, "btnNavData")
        self.btn_nav_settings = self.find(QPushButton, "btnNavSettings")
        self.btn_nav_downloads = self.find(
            QPushButton, "btnNavDownloads"
        )

        self.btn_nav_downloads.clicked.connect(
            self.show_download_progress
        )

        self.download_state = "idle"
        self.download_blink_phase = False
        self.btn_nav_downloads.hide()
        self.window.installEventFilter(self)

        self.download_blink_timer = QTimer(self.window)
        self.download_blink_timer.setInterval(650)
        self.download_blink_timer.timeout.connect(
            self.blink_download_button
        )
        self.btn_search = self.find(QPushButton, "btnSearch")
        self.btn_stop_search = QPushButton("■ Sustabdyti paiešką", self.btn_search.parentWidget())
        self.btn_stop_search.setObjectName("btnStopSearch")
        self.btn_stop_search.setStyleSheet("""
            QPushButton { background: #FEE2E2; color: #991B1B;
                border: 1px solid #FECACA; border-radius: 7px;
                padding: 9px 14px; font-weight: 600; }
            QPushButton:hover { background: #FECACA; }
            QPushButton:disabled { background: #F3F4F6; color: #9CA3AF; }
        """)
        search_layout = self.btn_search.parentWidget().layout()
        if search_layout is None:
            raise RuntimeError("Paieškos mygtuko tėvinis elementas neturi išdėstymo")
        def insert_next_to_search(layout):
            for i in range(layout.count()):
                item = layout.itemAt(i)
                if item.widget() is self.btn_search:
                    layout.insertWidget(i + 1, self.btn_stop_search)
                    return True
                child = item.layout()
                if child is not None and insert_next_to_search(child):
                    return True
            return False
        if not insert_next_to_search(search_layout):
            raise RuntimeError("Paieškos mygtukas nerastas jo išdėstyme")
        self.btn_stop_search.hide()
        self.btn_stop_search.clicked.connect(self.stop_search)
        self.btn_download = self.find(QPushButton, "btnDownloadSelected")
        self.btn_refresh_data = self.find(QPushButton, "btnRefreshData")
        self.btn_open_data_folder = self.find(QPushButton, "btnOpenDataFolder")
        self.btn_browse_data_dir = self.find(QPushButton, "btnBrowseDataDirectory")
        self.btn_browse_territory = self.find(QPushButton, "btnBrowseTerritoryFile")
        self.btn_clear_territory = self.find(QPushButton, "btnClearTerritoryFile")
        self.btn_process = self.find(QPushButton, "btnProcessSelected")
        self.setup_processing_options()

        self.processing_frame = self.find(QFrame, "frameProcessingProgress")
        self.processing_bar = self.find(QProgressBar, "progressProcessing")
        self.processing_status = self.find(QLabel, "lblProcessingStatus")
        self.processing_date = self.find(QLabel, "lblProcessingDate")
        self.processing_stage = self.find(QLabel, "lblProcessingStage")
        self.processing_layer = self.find(QLabel, "lblProcessingLayer")
        self.processing_percent = self.find(QLabel, "lblProcessingPercent")
        self.processing_layers = self.find(QLabel, "lblProcessingLayers")
        self.processing_elapsed_label = self.find(QLabel, "lblProcessingElapsed")
        self.processing_logs = self.find(QPlainTextEdit, "txtProcessingLogs")
        self.btn_processing_logs = self.find(QPushButton, "btnProcessingLogs")
        self.edit_data_dir = self.find(QLineEdit, "editDataDirectory")
        self.edit_territory = self.find(QLineEdit, "editTerritoryFile")
        self.date_start = self.find(QDateEdit, "dateStart")
        self.date_end = self.find(QDateEdit, "dateEnd")
        self.spin_min_coverage = self.find(QSpinBox, "spinMinCoverage")
        self.spin_max_cloud = self.find(QSpinBox, "spinMaxClouds")
        self.progress = self.find(QProgressBar, "progressSearch")
        self.lbl_product_count = self.find(QLabel, "lblProductCount")
        self.lbl_search_date = self.find(QLabel, "lblSearchDate")
        self.search_table = self.find(QTableWidget, "tableSearchResults")
        self.search_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.data_table = self.find(QTableWidget, "tableLocalProducts")
        self.dataset_actions = self.find(
            QWidget, "widgetDatasetActions"
        )

        self.btn_rename_dataset = self.find(
            QPushButton, "btnRenameDataset"
        )

        self.btn_open_dataset = self.find(
            QPushButton, "btnOpenDatasetFolder"
        )

        if self.dataset_actions:
            self.dataset_actions.hide()
        self.data_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.combo_sort = self.find(QComboBox, "comboSortResults")
        self.lbl_selected_count = self.find(QLabel, "lblSelectedCount")
        self.cleanup_checkbox = self.find(QCheckBox, "chkCleanupTemp")

        required = [self.pages, self.btn_nav_search, self.btn_nav_data, self.btn_nav_settings,
                    self.btn_search, self.search_table, self.date_start, self.date_end]
        if any(x is None for x in required):
            raise RuntimeError("Nerasti būtini GUI elementai. Patikrink .ui failo objectName reikšmes.")

        self.setup_defaults_and_settings()
        icon_dir = BASE_DIR / "assets" / "icons"

        nav_icons = [
            (self.btn_nav_search, "search.svg"),
            (self.btn_nav_data, "database.svg"),
            (self.btn_nav_settings, "settings.svg"),
        ]


        self.lbl_lithuania_map = self.find(
            QLabel, "lblLithuaniaMap"
        )

        map_path = BASE_DIR / "assets" / "images" / "lithuania.png"

        
        if map_path.is_file():
            pixmap = QPixmap(str(map_path))

            if not pixmap.isNull():
                colored = QPixmap(pixmap.size())
                colored.fill(Qt.GlobalColor.transparent)

                painter = QPainter(colored)
                painter.drawPixmap(0, 0, pixmap)
                painter.setCompositionMode(
                    QPainter.CompositionMode.CompositionMode_SourceIn
                )
                painter.fillRect(
                    colored.rect(),
                    QColor("#DCEBFF")
                )
                painter.end()

                self.lbl_lithuania_map.setPixmap(
                    colored.scaled(
                        170, 115,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation
                    )
                )

        banner_frame = self.find(QFrame, "frameSearchBanner")

        banner_path = (
            BASE_DIR / "assets" / "images" / "satellite_banner.jpg"
        )

        self.satellite_banner = SatelliteBanner(
            banner_frame,
            banner_path
        )


        self.setup_data_page_style()
        self.setup_settings_page_style()
        self.setup_api_settings()
        if self.processing_frame is None:
            raise RuntimeError(
                "Nerastas frameProcessingProgress. "
                "Patikrink, ar įkeltas atnaujintas main_window.ui."
            )

        self.processing_frame.hide()

        self.processing_bar.setRange(0, 100)
        self.processing_bar.setValue(0)

        self.processing_logs.setReadOnly(True)
        self.processing_logs.document().setMaximumBlockCount(2000)
        self.processing_logs.hide()

        self.btn_processing_logs.clicked.connect(
            self.toggle_processing_logs
        )

        self.data_table.itemSelectionChanged.connect(
            self.update_dataset_actions
        )

        if self.btn_rename_dataset:
            self.btn_rename_dataset.clicked.connect(
                self.rename_selected_dataset
            )

        if self.btn_open_dataset:
            self.btn_open_dataset.clicked.connect(
                self.open_selected_dataset_folder
            )




        for button, filename in nav_icons:
            icon_path = icon_dir / filename

            if icon_path.is_file():
                button.setIcon(QIcon(str(icon_path)))
                button.setIconSize(QSize(24, 24))
        self.pages.currentChanged.connect(
            self.update_active_navigation
        )

        self.update_active_navigation(
            self.pages.currentIndex()
        )
        self.btn_nav_search.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        self.btn_nav_data.clicked.connect(self.show_data_page)
        self.btn_nav_settings.clicked.connect(self.show_settings_page)
        self.btn_search.clicked.connect(self.start_search)
        if self.btn_download:
            self.btn_download.clicked.connect(self.download_selected)
        if self.btn_refresh_data:
            self.btn_refresh_data.clicked.connect(self.refresh_data)
        if self.btn_open_data_folder:
            self.btn_open_data_folder.clicked.connect(self.open_data_folder)
        if self.btn_browse_data_dir:
            self.btn_browse_data_dir.clicked.connect(self.choose_data_directory)
        if self.btn_browse_territory:
            self.btn_browse_territory.clicked.connect(self.choose_territory_file)
        if self.btn_clear_territory:
            self.btn_clear_territory.clicked.connect(self.clear_territory_file)
        if self.combo_sort:
            self.combo_sort.hide()
        if self.search_table:
            self.search_table.itemSelectionChanged.connect(self.update_selection_count)
        if self.btn_process:
            self.btn_process.clicked.connect(self.process_selected)
        apply_backend_settings(self.current_settings())
        self.refresh_data()
        for widget_type in (QPushButton, QCheckBox, QComboBox):
            for widget in self.window.findChildren(widget_type):
                widget.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setup_data_table_hover()

    # def confirm_stop_download(self):
    #     if not getattr(self, "download_control", None):
    #         return

    #     dialog = QMessageBox(self.window)
    #     dialog.setWindowTitle("Sustabdyti atsisiuntimą?")
    #     dialog.setText("Ką norėtum daryti su atsisiųstais failais?")
    #     dialog.setIcon(QMessageBox.Icon.Question)

    #     continue_button = dialog.addButton(
    #         "Tęsti atsisiuntimą",
    #         QMessageBox.ButtonRole.RejectRole,
    #     )
    #     keep_button = dialog.addButton(
    #         "Sustabdyti ir palikti failus",
    #         QMessageBox.ButtonRole.AcceptRole,
    #     )
    #     delete_button = dialog.addButton(
    #         "Sustabdyti ir ištrinti atsisiųstus failus",
    #         QMessageBox.ButtonRole.DestructiveRole,
    #     )

    #     dialog.exec()
    #     clicked = dialog.clickedButton()

    #     if clicked == continue_button:
    #         return

    #     if clicked == keep_button:
    #         self.download_control.request_cancel(delete_downloaded=False)
    #         self.download_dialog.status_label.setText(
    #             "Stabdomas atsisiuntimas…"
    #         )

    #     elif clicked == delete_button:
    #         self.download_control.request_cancel(delete_downloaded=True)
    #         self.download_dialog.status_label.setText(
    #             "Stabdomas atsisiuntimas ir šalinami nauji failai…"
    #         )

    def confirm_stop_download(self, job):

        if job.state != "running" or job.thread is None:
            return

        dialog = QMessageBox(job.dialog)

        dialog.setWindowTitle(
            "Sustabdyti atsisiuntimą?"
        )

        dialog.setText(
            f"Teritorija: {job.name}\n"
            f"Data: {job.date}\n\n"
            "Ką norėtum daryti su atsisiųstais failais?"
        )

        dialog.setIcon(QMessageBox.Icon.Question)

        continue_button = dialog.addButton(
            "Tęsti atsisiuntimą",
            QMessageBox.ButtonRole.RejectRole
        )

        keep_button = dialog.addButton(
            "Sustabdyti ir palikti failus",
            QMessageBox.ButtonRole.AcceptRole
        )

        delete_button = dialog.addButton(
            "Sustabdyti ir ištrinti atsisiųstus failus",
            QMessageBox.ButtonRole.DestructiveRole
        )

        dialog.exec()

        clicked = dialog.clickedButton()

        if job.state != "running" or job.thread is None:
            return

        if clicked == continue_button:
            return

        if clicked == keep_button:

            job.control.request_cancel(
                delete_downloaded=False
            )

            job.dialog.stop_button.setEnabled(False)

            job.dialog.status_label.setText(
                "Stabdomas atsisiuntimas…"
            )

        elif clicked == delete_button:

            job.control.request_cancel(
                delete_downloaded=True
            )

            job.dialog.stop_button.setEnabled(False)

            job.dialog.status_label.setText(
                "Stabdomas atsisiuntimas ir "
                "šalinami nauji failai…"
            )

    def find(self, cls, name):
        return self.window.findChild(cls, name)

    def load_settings(self):
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def current_settings(self):
        start = self.date_start.date().toString("yyyy-MM-dd")
        end = self.date_end.date().toString("yyyy-MM-dd")
        return {
            "start_date": start,
            "end_date": end,
            "min_coverage": self.spin_min_coverage.value() if self.spin_min_coverage else int(getattr(config, "MIN_COVERAGE", 0)),
            "max_cloud": self.spin_max_cloud.value() if self.spin_max_cloud else int(getattr(config, "MAX_CLOUD_OVER_LT", 20)),
            "data_directory": self.edit_data_dir.text().strip() if self.edit_data_dir else "",
            "territory_file": self.edit_territory.text().strip() if self.edit_territory else "",
            "cleanup_temp": self.cleanup_checkbox.isChecked() if self.cleanup_checkbox else True,
            "territory_name": self.territory_name,
        }

    def save_settings(self):
        self._settings = self.current_settings()

        try:
            write_json_atomic(
                SETTINGS_PATH,
                self._settings,
            )

        except OSError as exc:
            self.set_status(
                f"Nepavyko išsaugoti nustatymų: {exc}"
            )

        apply_backend_settings(self._settings)


    def setup_defaults_and_settings(self):
        today = QDate.currentDate()
        one_month_ago = today.addMonths(-1)
        self.date_start.setCalendarPopup(True)
        self.date_end.setCalendarPopup(True)
        self.date_start.setDisplayFormat("yyyy-MM-dd")
        self.date_end.setDisplayFormat("yyyy-MM-dd")
        self.date_start.setDate(one_month_ago)
        self.date_end.setDate(today)
        self.date_start.setMaximumDate(today)
        self.date_end.setMaximumDate(today)
        if self.spin_min_coverage:
            self.spin_min_coverage.setRange(0, 100)
            self.spin_min_coverage.setValue(int(getattr(config, "MIN_COVERAGE", 0)))
        if self.spin_max_cloud:
            self.spin_max_cloud.setRange(0, 100)
            self.spin_max_cloud.setValue(int(getattr(config, "MAX_CLOUD_OVER_LT", 20)))
        s = self._settings
        try:
            if s.get("start_date"):
                self.date_start.setDate(QDate.fromString(s["start_date"], "yyyy-MM-dd"))
            if s.get("end_date"):
                self.date_end.setDate(QDate.fromString(s["end_date"], "yyyy-MM-dd"))
        except Exception:
            pass
        if self.spin_min_coverage and "min_coverage" in s:
            self.spin_min_coverage.setValue(max(0, min(100, int(s["min_coverage"]))))
        if self.spin_max_cloud and "max_cloud" in s:
            self.spin_max_cloud.setValue(max(0, min(100, int(s["max_cloud"]))))
        if self.edit_data_dir:
            self.edit_data_dir.setText(s.get("data_directory") or "")
            # self.edit_data_dir.setText(str(s.get("data_directory") or getattr(config, "DOWNLOAD_BASE_DIR", "")))
        if self.edit_territory:
            self.edit_territory.setText(str(s.get("territory_file") or ""))
        if self.cleanup_checkbox and "cleanup_temp" in s:
            self.cleanup_checkbox.setChecked(bool(s["cleanup_temp"]))
        self.date_start.dateChanged.connect(self.validate_dates)
        self.date_end.dateChanged.connect(self.validate_dates)

    def validate_dates(self, *_):
        if self.date_start.date() > self.date_end.date():
            self.btn_search.setEnabled(False)
            self.set_status("Pradžios data negali būti vėlesnė už pabaigos datą.")
        else:
            self.btn_search.setEnabled(not (self.search_thread and self.search_thread.isRunning()))

    def set_status(self, message):
        status = self.window.statusBar()
        if status:
            status.showMessage(message)

    def start_search(self):
        if self.search_thread and self.search_thread.isRunning():
            return

        try:
            configured = has_api_credentials()

        except Exception:
            QMessageBox.warning(
                self.window,
                "Copernicus API",
                "Nepavyko nuskaityti API raktų."
            )
            return

        if not configured:

            QMessageBox.information(
                self.window,
                "Copernicus API",
                "Prieš atliekant paiešką reikia "
                "sukonfigūruoti Copernicus API raktus."
            )

            self.open_api_settings()

            try:
                if not has_api_credentials():
                    return

            except Exception:
                QMessageBox.warning(
                    self.window,
                    "Copernicus API",
                    "Nepavyko nuskaityti API raktų."
                )
                return

        settings = self.current_settings()
        if settings["start_date"] > settings["end_date"]:
            QMessageBox.warning(self.window, "Datos neteisingos", "Pradžios data turi būti ankstesnė arba lygi pabaigos datai.")
            return
        territory = settings["territory_file"]
        if territory and not Path(territory).is_file():
            QMessageBox.warning(self.window, "Teritorijos failas", "Pasirinktas teritorijos failas neegzistuoja. Patikrink kelią nustatymuose.")
            self.show_settings_page(highlight="territory")
            return
        self.save_settings()
        self.search_stop_requested = False
        self.results = []
        self.search_territory_name = (
            self.territory_name or "Lietuva"
        )
        self.last_search = None
        self.btn_search.setEnabled(False)
        self.btn_stop_search.setEnabled(True)
        self.btn_stop_search.show()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.lbl_product_count.setText("Rasta produktų: —")
        self.lbl_search_date.setText("Tikrinama data: —")
        self.search_table.setRowCount(0)
        self.set_status(f"Vykdoma Sentinel-2 paieška: {settings['start_date']} – {settings['end_date']}…")

        self.search_thread = QThread(self.window)
        self.search_worker = SearchWorker(settings)
        self.search_worker.moveToThread(self.search_thread)
        self.search_thread.started.connect(self.search_worker.run)
        self.search_worker.progress.connect(self.on_search_progress)
        self.search_worker.succeeded.connect(self.on_search_success)
        self.search_worker.failed.connect(self.on_worker_error)
        self.search_worker.finished.connect(self.search_thread.quit)
        self.search_thread.finished.connect(self.search_worker.deleteLater)
        self.search_thread.finished.connect(self.on_search_finished)
        self.search_thread.start()

    @Slot(str, object)
    def on_search_progress(self, event, details):
        if event != "search_page":
            logger.info("Paieškos etapas: %s", event)
        messages = {
            "loading_aoi": "Įkeliama analizuojama teritorija…",
            "searching_products": "Ieškoma Sentinel-2 produktų…",
            "calculating_coverage": "Skaičiuojamas teritorijos padengimas…",
            "authenticating": "Jungiamasi prie Copernicus…",
            "preparing_geometry": "Paruošiama teritorijos geometrija…",
            "search_complete": "Paieška baigta.",
        }
        self.set_status(messages.get(event, event.replace("_", " ").capitalize()))
        if event == "search_page":
            page = details.get("page", 0)
            count = details.get("count", 0)

            self.lbl_product_count.setText(
                f"Rasta produktų: {count}"
            )

            self.lbl_search_date.setText(
                f"Ieškoma produktų... Gauta puslapių: {page}"
            )

            self.set_status(
                f"Copernicus paieška: puslapis {page} | "
                f"Rasta produktų: {count}"
            )
        if event == "result_found":
            item = details.get("result")
            if isinstance(item, dict):
                self.results = [r for r in self.results if r.get("date") != item.get("date")]
                self.results.append(item)
                self.populate_search_table()
                self.set_status(f"Patikrinta tinkamų datų: {len(self.results)}")
        if event == "searching_products":
            self.progress.setRange(0, 0)

        elif event == "products_found":
            self.progress.setRange(0, 100)
            self.progress.setValue(15)
            self.lbl_product_count.setText(f"Rasta produktų: {details.get('count', 0)}")
        elif event == "coverage_calculated":
            self.progress.setValue(30)
        elif event == "checking_clouds":
            total = max(1, int(details.get("total", 1)))
            index = int(details.get("index", 0))
            self.lbl_search_date.setText(f"Tikrinama data: {details.get('date', '—')} ({index}/{total})")
            self.progress.setValue(min(95, 30 + int(65 * index / total)))
        elif event == "clouds_calculated":
            self.lbl_search_date.setText(f"Tikrinama data: {details.get('date', '—')} · debesuotumas {details.get('cloud', 0):.1f}%")

    @Slot(object)
    def on_search_success(self, result):
        self.last_search = result
        min_cov = self.spin_min_coverage.value() if self.spin_min_coverage else 0
        max_cloud = self.spin_max_cloud.value() if self.spin_max_cloud else 100
        raw_results = list(result.get("results", []) or [])
        self.results = [r for r in raw_results
                        if float(r.get("coverage", 0) or 0) >= min_cov
                        and float(r.get("cloud", 0) or 0) <= max_cloud]
        self.populate_search_table()
        self.progress.setValue(100)
        cancelled = bool(result.get("cancelled"))
        if cancelled:
            self.set_status(f"Paieška sustabdyta. Išsaugota tinkamų datų: {len(self.results)}.")
        else:
            if not self.results:
                QMessageBox.information(self.window, "Paieška baigta", "Pagal pasirinktą laikotarpį ir filtrus tinkamų datų nerasta.")
            self.set_status(f"Paieška baigta. Tinkamų datų: {len(self.results)} iš {len(raw_results)}.")

    @Slot(str)
    def on_worker_error(self, message):
        self.set_status("Operacija nepavyko.")
        QMessageBox.critical(self.window, "Klaida", message)

    @Slot()
    def stop_search(self):
        if self.search_worker is None:
            return
        self.search_stop_requested = True
        self.search_worker.request_stop()
        self.btn_stop_search.setEnabled(False)
        self.set_status("Stabdoma paieška... Laukiama vykdomos užklausos pabaigos.")

    @Slot()
    def on_search_finished(self):
        if self.search_thread:
            self.search_thread.deleteLater()
        self.search_thread = None
        self.search_worker = None
        self.btn_stop_search.hide()
        self.btn_search.setEnabled(self.date_start.date() <= self.date_end.date())

    def populate_search_table(self, *_):
        table = self.search_table

        if table is None:
            return

        rows = list(self.results)

        header = table.horizontalHeader()

        sort_column = header.sortIndicatorSection()
        sort_order = header.sortIndicatorOrder()

        if not table.isSortingEnabled():
            sort_column = 3
            sort_order = Qt.SortOrder.AscendingOrder

        table.setUpdatesEnabled(False)
        table.setSortingEnabled(False)

        blocker = QSignalBlocker(table)

        try:
            table.clearSelection()
            table.setRowCount(len(rows))

            for i, item in enumerate(rows):

                product_count = item.get("products", 0)

                if isinstance(product_count, (list, tuple, set)):
                    product_count = len(product_count)

                values = [
                    i + 1,
                    str(item.get("date", "")),
                    round(float(item.get("coverage", 0) or 0), 2),
                    round(float(item.get("cloud", 0) or 0), 2),
                    product_count,
                ]

                for j, value in enumerate(values):

                    cell = QTableWidgetItem()

                    cell.setData(
                        Qt.ItemDataRole.DisplayRole,
                        value
                    )

                    table.setItem(i, j, cell)

        finally:
            del blocker
            table.setSortingEnabled(True)

            if 0 <= sort_column < table.columnCount():
                table.sortItems(sort_column, sort_order)

            table.setUpdatesEnabled(True)
            table.viewport().update()

        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        header.setSectionsClickable(True)
        header.setSortIndicatorShown(True)

        self.update_selection_count()

    def update_selection_count(self):
        selected_rows = len({idx.row() for idx in self.search_table.selectionModel().selectedRows()}) if self.search_table else 0
        if self.lbl_selected_count:
            self.lbl_selected_count.setText(f"Pasirinkta: {selected_rows}")

    def require_download_directory(self):
        directory = self.edit_data_dir.text().strip()

        if directory and Path(directory).is_dir():
            return True

        QMessageBox.warning(
            self.window,
            "Nepasirinktas katalogas",
            "Nepasirinktas duomenų saugojimo katalogas.\n\n"
            "Pasirinkite katalogą, kuriame bus saugomi "
            "palydoviniai duomenys."
        )

        directory = QFileDialog.getExistingDirectory(
            self.window,
            "Pasirinkite duomenų saugojimo katalogą"
        )

        if not directory:
            return False

        self.edit_data_dir.setText(directory)
        self.save_settings()

        return True

    def download_selected(self):
        if not self.last_search or not self.results:
            QMessageBox.information(self.window, "Atsisiuntimas", "Pirmiausia atlik paiešką ir pasirink rezultatų lentelės eilutę.")
            return
        if not self.require_download_directory():
            return
        selected_rows = self.search_table.selectionModel().selectedRows()
        if len(selected_rows) != 1:
            QMessageBox.information(self.window, "Atsisiuntimas", "Pasirink vieną datą rezultatų lentelėje.")
            return
        row = selected_rows[0].row()
        date_text = self.search_table.item(row, 1).text()
        selected = next((r for r in self.results if str(r.get("date", "")) == date_text), None)
        if selected is None:
            QMessageBox.warning(self.window, "Atsisiuntimas", "Nepavyko rasti pasirinktos datos duomenų.")
            return
        answer = QMessageBox.question(self.window, "Patvirtinti atsisiuntimą",
            f"Paruošti ir atsisiųsti Sentinel-2 produktus datai {date_text}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if answer != QMessageBox.StandardButton.Yes:
            return
        
        # login = LoginDialog(self.window)

        # if login.exec() != QDialog.DialogCode.Accepted:
        #     return

        # username, password = login.credentials()

        # if not username or not password:
        #     QMessageBox.warning(
        #         self.window,
        #         "Prisijungimas",
        #         "Įvesk el. paštą ir slaptažodį.",
        #     )
        #     return


        username = None
        password = None

        if not is_logged_in():
            login = LoginDialog(self.window)

            if login.exec() != QDialog.DialogCode.Accepted:
                return

            username, password = login.credentials()

            if not username or not password:
                QMessageBox.warning(
                    self.window,
                    "Prisijungimas",
                    "Įvesk Copernicus el. paštą ir slaptažodį."
                )
                return


        from dataset_paths import geometry_id

        settings = self.current_settings()

        root = str(
            Path(settings["data_directory"]).resolve()
        )

        settings["data_directory"] = root

        geometry = copy.deepcopy(
            self.last_search["geometry"]
        )

        key = (
            os.path.normcase(root),
            geometry_id(geometry),
            date_text
        )

        if (
            self.processing_thread is not None
            and self.processing_dataset_path
        ):

            if self.dataset_key(
                self.processing_dataset_path
            ) == key:

                QMessageBox.warning(
                    self.window,
                    "Atsisiuntimas",
                    "Šis duomenų rinkinys šiuo metu apdorojamas."
                )

                return

        if key in self.download_jobs:
            QMessageBox.information(
                self.window,
                "Atsisiuntimai",
                "Šis duomenų rinkinys jau yra "
                "atsisiuntimų sąraše."
            )
            return

        active_count = sum(
            job.thread is not None
            for job in self.download_jobs.values()
        )

        if active_count >= 3:
            QMessageBox.information(
                self.window,
                "Atsisiuntimai",
                "Vienu metu leidžiami 3 atsisiuntimai."
            )
            return

        territory_name = getattr(
            self,
            "search_territory_name",
            self.territory_name
        ) or "Lietuva"

        control = DownloadControl()

        worker = DownloadWorker(
            copy.deepcopy(self.last_search["products"]),
            copy.deepcopy(selected),
            geometry,
            settings,
            username,
            password,
            control,
            territory_name
        )

        job = DownloadJob(
            self,
            key,
            territory_name,
            date_text,
            worker,
            control
        )

        password = None

        self.download_jobs[key] = job

        self.save_settings()

        self.download_jobs_changed()

        job.dialog.show()

        job.thread.start()

    # @Slot(str)
    # def on_download_error(self, message):
    #     dialog = self.download_dialog

    #     if dialog is not None:
    #         dialog.log.appendPlainText(
    #             f"[KLAIDA] {message}"
    #         )

    #         dialog.status_label.setText(
    #             "Atsisiuntimas nepavyko."
    #         )

    #         dialog.finish()

    #     self.set_status("Atsisiuntimas nepavyko.")
    #     self.set_download_state("error")
    #     self.refresh_data()

    #     if dialog is not None and dialog.isVisible():
    #         self.download_blink_timer.stop()

    # @Slot(object)
    # def on_download_success(self, summary):
    #     failed = summary.get("failed", [])
    #     skipped = summary.get("skipped", [])
    #     successful = summary.get("successful", [])
    #     cancelled = summary.get("cancelled", False)

    #     dialog = self.download_dialog

    #     if cancelled:
    #         state = "cancelled"
    #         heading = "Atsisiuntimas sustabdytas."
    #     elif failed or not summary.get("complete"):
    #         state = "error"
    #         heading = "Atsisiuntimas baigtas su klaidomis."
    #     else:
    #         state = "success"
    #         heading = "Atsisiuntimas sėkmingai baigtas."

    #     message = (
    #         f"{heading}\n\n"
    #         f"Naujai atsisiųsta: {len(successful)}\n"
    #         f"Jau buvo: {len(skipped)}\n"
    #         f"Nepavyko: {len(failed)}\n"
    #         f"Ištrinta: {len(summary.get('deleted', []))}\n\n"
    #         f"Katalogas: {summary.get('directory', '—')}"
    #     )

    #     visible = dialog.isVisible() and not dialog.isMinimized()

    #     dialog.add_event(
    #         message,
    #         {
    #             "event": "cancelled" if cancelled else "complete",
    #             "summary": summary
    #         }
    #     )

    #     dialog.finish()
    #     dialog.status_label.setText(heading)

    #     self.set_status(heading)
    #     self.refresh_data()
    #     self.set_download_state(state)

    #     if visible:
    #         self.download_blink_timer.stop()

    #         if state == "success":
    #             dialog.accept()

    #             QMessageBox.information(
    #                 self.window,
    #                 "Atsisiuntimo rezultatas",
    #                 message
    #             )


    # def show_download_progress(self):
    #     dialog = getattr(self, "download_dialog", None)

    #     if dialog is None:
    #         QMessageBox.information(
    #             self.window,
    #             "Atsisiuntimai",
    #             "Šiuo metu atsisiuntimų nėra."
    #         )
    #         return

    #     dialog.showNormal()
    #     dialog.raise_()
    #     dialog.activateWindow()

    #     self.download_blink_timer.stop()

    # def on_download_dialog_closed(self, result):
    #     if self.download_state == "running":
    #         return

    #     dialog = getattr(self, "download_dialog", None)

    #     self.download_dialog = None
    #     self.set_download_state("idle")

    #     if dialog is not None:
    #         dialog.deleteLater()

    #     if self.download_thread is None:
    #         self.btn_download.setEnabled(True)
    

    # @Slot()
    # def on_download_finished(self):
    #     if self.download_thread:
    #         self.download_thread.deleteLater()

    #     self.download_thread = None
    #     self.download_worker = None
    #     self.download_control = None

    #     if self.btn_download:
    #         self.btn_download.setEnabled(
    #             self.download_state == "idle"
    #         )

    def download_jobs_changed(self):

        jobs = list(self.download_jobs.values())

        active_count = sum(
            job.thread is not None
            for job in jobs
        )

        states = {job.state for job in jobs}

        if "error" in states:
            state = "error"

        elif "cancelled" in states:
            state = "cancelled"

        elif "success" in states:
            state = "success"

        elif jobs:
            state = "running"

        else:
            state = "idle"

        if state != self.download_state:
            self.set_download_state(state)

        self.btn_nav_downloads.setText(
            f"Atsisiuntimai ({len(jobs)})"
        )

        self.btn_nav_downloads.setVisible(
            bool(jobs)
        )

        self.btn_download.setEnabled(
            active_count < 3
        )

        self.refresh_download_list()

    def show_download_progress(self):

        if not self.download_jobs:
            return

        if self.download_list is None:

            self.download_list = QDialog(
                self.window
            )

            self.download_list.setWindowTitle(
                "Atsisiuntimai"
            )

            self.download_list.resize(700, 350)

            layout = QVBoxLayout(
                self.download_list
            )

            self.download_table = QTableWidget(
                0, 4
            )

            self.download_table.setHorizontalHeaderLabels([
                "Teritorija",
                "Data",
                "Progresas",
                "Būsena"
            ])

            self.download_table.horizontalHeader().setSectionResizeMode(
                QHeaderView.ResizeMode.Stretch
            )

            self.download_table.setEditTriggers(
                QAbstractItemView.EditTrigger.NoEditTriggers
            )

            self.download_table.setSelectionBehavior(
                QAbstractItemView.SelectionBehavior.SelectRows
            )

            self.download_table.setSelectionMode(
                QAbstractItemView.SelectionMode.SingleSelection
            )

            self.download_table.cellDoubleClicked.connect(
                self.open_download_row
            )

            layout.addWidget(self.download_table)

            open_button = QPushButton(
                "Atidaryti pasirinktą atsisiuntimą"
            )

            open_button.clicked.connect(
                lambda: self.open_download_row(
                    self.download_table.currentRow(),
                    0
                )
            )

            layout.addWidget(open_button)

            hide_button = QPushButton("Paslėpti")

            hide_button.clicked.connect(
                self.download_list.hide
            )

            layout.addWidget(hide_button)

        self.refresh_download_list()

        self.download_list.showNormal()
        self.download_list.raise_()
        self.download_list.activateWindow()

    def refresh_download_list(self, *_):

        if self.download_list is None:
            return

        table = self.download_table

        jobs = list(
            self.download_jobs.values()
        )

        self.download_rows = jobs

        table.setRowCount(len(jobs))

        labels = {
            "running": "Siunčiama",
            "success": "Atsisiųsta",
            "error": "Klaida",
            "cancelled": "Sustabdyta"
        }

        for row, job in enumerate(jobs):

            values = [
                job.name,
                job.date,
                f"{job.dialog.progress.value()}%",
                labels[job.state]
            ]

            for column, value in enumerate(values):

                item = table.item(row, column)

                if item is None:

                    table.setItem(
                        row,
                        column,
                        QTableWidgetItem(value)
                    )

                elif item.text() != value:

                    item.setText(value)

        if not jobs:
            self.download_list.hide()

    def open_download_row(self, row, column):

        if 0 <= row < len(self.download_rows):

            job = self.download_rows[row]

            dialog = job.dialog

            dialog.showNormal()
            dialog.raise_()
            dialog.activateWindow()

    def dataset_key(self, dataset_path):

        try:

            path = Path(dataset_path).resolve()

            metadata = json.loads(
                (path / "metadata.json").read_text(
                    encoding="utf-8"
                )
            )

            return (
                os.path.normcase(str(path.parents[2])),
                metadata["geometry_hash"],
                metadata["date"]
            )

        except (OSError, ValueError, KeyError, IndexError):

            return None


    def dataset_is_downloading(self, dataset_path):

        key = self.dataset_key(dataset_path)

        return any(
            job.thread is not None
            and job.key == key
            for job in self.download_jobs.values()
        )

    def show_data_page(self):
        self.pages.setCurrentIndex(1)
        self.refresh_data()

    
    def selected_dataset_path(self):
        if not self.data_table:
            return None

        rows = self.data_table.selectionModel().selectedRows()

        if len(rows) != 1:
            return None

        item = self.data_table.item(rows[0].row(), 4)

        if item is None:
            return None

        path = Path(item.text())

        if not path.is_dir():
            return None

        return path


    def update_dataset_actions(self):
        selected = self.selected_dataset_path() is not None

        if self.dataset_actions:
            self.dataset_actions.setVisible(selected)


    def rename_selected_dataset(self):
        dataset_path = self.selected_dataset_path()

        if dataset_path is None:
            return

        metadata_path = dataset_path / "metadata.json"

        try:
            with metadata_path.open("r", encoding="utf-8") as file:
                metadata = json.load(file)

            if not isinstance(metadata, dict):
                raise ValueError("Netinkamas metadata.json formatas.")

            current_name = (
                metadata.get("territory_name")
                or dataset_path.parent.name.split("__")[0]
            )

            new_name, ok = QInputDialog.getText(
                self.window,
                "Pervadinti teritoriją",
                "Naujas teritorijos pavadinimas:",
                text=current_name
            )

            if not ok:
                return

            new_name = new_name.strip()

            if not new_name:
                QMessageBox.warning(
                    self.window,
                    "Pavadinimas",
                    "Pavadinimas negali būti tuščias."
                )
                return

            if len(new_name) > 100:
                QMessageBox.warning(
                    self.window,
                    "Pavadinimas",
                    "Pavadinimas negali viršyti 100 simbolių."
                )
                return

            metadata["territory_name"] = new_name

            temp_path = metadata_path.with_name(
                "metadata.json.tmp"
            )

            try:
                with temp_path.open("w", encoding="utf-8") as file:
                    json.dump(
                        metadata,
                        file,
                        indent=4,
                        ensure_ascii=False
                    )

                os.replace(temp_path, metadata_path)

            finally:
                if temp_path.exists():
                    temp_path.unlink()

            self.refresh_data()

            self.set_status(
                f"Teritorija pervadinta: {new_name}"
            )

        except Exception as error:
            QMessageBox.warning(
                self.window,
                "Pervadinimo klaida",
                str(error)
            )


    def open_selected_dataset_folder(self):
        dataset_path = self.selected_dataset_path()

        if dataset_path is None:
            QMessageBox.warning(
                self.window,
                "Katalogas",
                "Pasirinkto katalogo nepavyko rasti."
            )
            return

        QDesktopServices.openUrl(
            QUrl.fromLocalFile(str(dataset_path.resolve()))
        )


    def refresh_data(self):
        if not self.edit_data_dir.text().strip():
            if self.data_table:
                self.data_table.setRowCount(0)
            return
        try:
            dates = get_downloaded_dates()
        except Exception as exc:
            self.set_status(f"Nepavyko nuskaityti vietinių duomenų: {exc}")
            return
        if not self.data_table:
            return
        table = self.data_table

        header = table.horizontalHeader()
        sort_column = header.sortIndicatorSection()
        sort_order = header.sortIndicatorOrder()

        table.setSortingEnabled(False)
        table.setUpdatesEnabled(False)
        try:
            table.setColumnCount(6)
            table.setRowCount(len(dates))
            product_count = processed_count = 0
            for row, item in enumerate(dates):
                count = int(item.get("selected_products", 0) or 0)
                product_count += count
                processed_count += int(item.get("processed_count", 0) or 0)
                status = "Apdorota" if item.get("process_complete") else ("Atsisiųsta" if item.get("download_complete") else "Nepilna")
                                
                dataset_path = str(
                    item.get("directory", item.get("path", "—"))
                )

                territory_name = item.get("territory_name")

                if not territory_name:
                    folder_name = Path(dataset_path).parent.name
                    territory_name = folder_name.split("__")[0]

                downloaded_at = item.get("downloaded_at")
                downloaded_text = "—"

                if downloaded_at:
                    try:
                        downloaded_text = (
                            datetime.fromisoformat(downloaded_at)
                            .astimezone()
                            .strftime("%Y-%m-%d %H:%M")
                        )
                    except (ValueError, TypeError):
                        pass

                values = [
                    str(territory_name),
                    str(item.get("date", "")),
                    str(count),
                    status,
                    dataset_path,
                    downloaded_text
                ]

                for col, value in enumerate(values):
                    if col == 2:
                        cell = QTableWidgetItem()
                        cell.setData(
                            Qt.ItemDataRole.DisplayRole,
                            count
                        )
                    else:
                        cell = QTableWidgetItem(value)

                    if col == 0:
                        cell.setToolTip(
                            f"Teritorija: {territory_name}\n"
                            f"Katalogas: {dataset_path}"
                        )

                    table.setItem(row, col, cell)

                # table.item(row, 0).setText(territory_name)
                # table.item(row, 0).setToolTip(
                #     str(item.get("directory", ""))
                # )
        finally:
            table.setUpdatesEnabled(True)
            table.viewport().update()
        # table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        table.setHorizontalHeaderLabels([
            "Teritorija",
            "Data",
            "Produktai",
            "Būsena",
            "Katalogas",
            "Atsisiųsta"
        ])

        table.setColumnHidden(4, True)
        table.setColumnHidden(5, False)

        table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )

        table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        table.setSortingEnabled(True)

        if 0 <= sort_column < table.columnCount():
            table.sortItems(sort_column, sort_order)
        else:
            table.sortItems(
                1, Qt.SortOrder.DescendingOrder
            )
        self.update_dataset_actions()

        for name, value in (("lblDataProductCount", product_count), ("lblDataProcessedCount", processed_count)):
            label = self.find(QLabel, name)
            if label:
                label.setText(str(value))
        label = self.find(QLabel, "lblDataDiskUsage")
        if label:
            try:
                root = Path(self.edit_data_dir.text().strip()) if self.edit_data_dir and self.edit_data_dir.text().strip() else Path(getattr(config, "DOWNLOAD_BASE_DIR", ""))
                size = sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) if root.exists() else 0
                label.setText(self.format_bytes(size))
            except (OSError, PermissionError):
                label.setText("—")

    @staticmethod
    def format_bytes(value):
        amount = float(value)
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if amount < 1024 or unit == "TB":
                return f"{amount:.1f} {unit}"
            amount /= 1024

    def choose_data_directory(self):
        current = self.edit_data_dir.text().strip() if self.edit_data_dir else ""
        folder = QFileDialog.getExistingDirectory(self.window, "Pasirinkti duomenų katalogą", current or str(Path.home()))
        if folder and self.edit_data_dir:
            self.edit_data_dir.setText(folder)
            self.save_settings()
            self.clear_highlight(self.edit_data_dir)
            self.set_status(f"Duomenų katalogas nustatytas: {folder}")

    
    
    
    def choose_territory_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            "Pasirinkti teritorijos failą",
            "",
            "Vektoriniai failai (*.gpkg *.geojson *.json *.shp)"
        )

        if not path:
            return

        try:
            from aoi import load_aoi, get_aoi_info
            from dataset_paths import (
                geometry_id,
                find_territory_name,
                save_territory_name
            )
            from aoi import load_aoi

            geometry = load_aoi(path)
            geometry_hash = geometry_id(geometry)

            data_root = (
                self.edit_data_dir.text().strip()
                or config.DOWNLOAD_BASE_DIR
            )

            with territory_registry_lock:

                existing_name = (
                    find_territory_name(
                        data_root, geometry_hash
                    )
                    if data_root else None
                )

            info = get_aoi_info(path)

        except Exception as error:
            QMessageBox.warning(
                self.window,
                "Netinkamas teritorijos failas",
                f"Nepavyko įkelti teritorijos:\n\n{error}"
            )
            return

        if existing_name:
            territory_name = existing_name

        else:
            territory_name, ok = QInputDialog.getText(
                self.window,
                "Teritorijos pavadinimas",
                "Kaip pavadinti šią teritoriją?",
                text=Path(path).stem
            )

            if not ok:
                return

            territory_name = territory_name.strip()

            if not territory_name or len(territory_name) > 100:
                QMessageBox.warning(
                    self.window,
                    "Pavadinimas",
                    "Pavadinimas turi būti 1–100 simbolių."
                )
                return

            try:
                if data_root:

                    with territory_registry_lock:

                        save_territory_name(
                            data_root,
                            geometry_hash,
                            territory_name
                        )

            except Exception as error:
                QMessageBox.warning(
                    self.window,
                    "Teritorijos įrašymas",
                    str(error)
                )
                return

        self.territory_name = territory_name
        self.edit_territory.setText(path)
        self.save_settings()

        QMessageBox.information(
            self.window,
            "Teritorija įkelta",
            f"Pavadinimas: {territory_name}\n"
            f"Failas: {Path(path).name}\n"
            f"Sklypų skaičius: {info['polygon_count']}\n"
            f"Pradinis CRS: {info['crs']}\n"
            f"Paieškos CRS: {info['target_crs']}\n\n"
            "Teritorija parengta Sentinel-2 paieškai."
        )

        self.set_status(
            f"Teritorija įkelta: {territory_name}"
        )



    def clear_territory_file(self):
        if self.edit_territory:
            self.edit_territory.clear()
            self.territory_name = ""
            self.save_settings()
            self.set_status(
                "Naudojamas numatytasis teritorijos failas iš config.py."
            )

    @staticmethod
    def clear_highlight(widget):
        if widget:
            widget.setStyleSheet("")

    def show_settings_page(self, highlight=None):
        self.pages.setCurrentIndex(2)
        target = self.edit_data_dir if highlight == "directory" else self.edit_territory if highlight == "territory" else None
        if target:
            target.setStyleSheet("QLineEdit { border: 2px solid #e0a020; background: #fff8e6; }")
            target.setFocus()
            target.selectAll()
            self.set_status("Užpildyk pažymėtą lauką ir pasirink saugojimo katalogą." if highlight == "directory" else "Patikrink pažymėtą teritorijos failą.")

    def open_data_folder(self):
        path = self.edit_data_dir.text().strip() if self.edit_data_dir and self.edit_data_dir.text().strip() else str(getattr(config, "DOWNLOAD_BASE_DIR", ""))
        if path and Path(path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))
        else:
            QMessageBox.warning(self.window, "Katalogas nerastas", f"Nerastas katalogas:\n{path or '(nenustatytas)'}")
            self.show_settings_page(highlight="directory")

    # def process_selected(self):
    #     selected = self.data_table.selectionModel().selectedRows() if self.data_table else []
    #     if len(selected) != 1:
    #         QMessageBox.information(self.window, "Apdorojimas", "Pasirink vieną atsisiųstą datą lentelėje.")
    #         return
    #     date_text = self.data_table.item(selected[0].row(), 1).text()
    #     try:
    #         import qgis_runner
    #         fn = getattr(qgis_runner, "run_qgis_processing", None)
    #         if not callable(fn):
    #             raise RuntimeError("qgis_runner.run_qgis_processing funkcija nerasta.")
    #         params = inspect.signature(fn).parameters
    #         if len(params) == 0:
    #             fn()
    #         elif "date" in params:
    #             fn(date=date_text)
    #         else:
    #             fn(date_text)
    #         QMessageBox.information(self.window, "Apdorojimas", f"Apdorojimo funkcija baigė darbą datai {date_text}. Patikrink rezultatų būseną.")
    #         self.refresh_data()
    #     except Exception as exc:
    #         QMessageBox.critical(self.window, "Apdorojimo klaida", f"Nepavyko paleisti apdorojimo:\n{exc}\n\n{traceback.format_exc()}")



    def toggle_processing_logs(self):
        visible = not self.processing_logs.isVisible()
        self.processing_logs.setVisible(visible)

        self.btn_processing_logs.setText(
            "Slėpti žurnalą" if visible
            else "Rodyti žurnalą"
        )

    def update_processing_elapsed(self):
        seconds = self.processing_elapsed.elapsed() // 1000
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)

        self.processing_elapsed_label.setText(
            f"Praėjęs laikas: "
            f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        )

    @Slot(int, str, str)
    def on_processing_progress(self, percent, stage, detail):
        self.processing_bar.setValue(percent)
        self.processing_percent.setText(f"{percent}%")
        self.processing_stage.setText(stage)
        self.processing_layer.setText(detail)
        self.processing_status.setText("Vykdoma")

        self.set_status(f"{stage}: {detail}")

    @Slot(str)
    def on_processing_log(self, message):

        if message.startswith("[ERROR]"):
            logger.error("Apdorojimo arba valymo klaida")
        else:
            logger.info("Apdorojimas: %s", message)

        self.processing_logs.appendPlainText(message)

        scrollbar = self.processing_logs.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    @Slot(object)
    def on_processing_success(self, result):
        self.processing_timer.stop()
        self.processing_bar.setValue(100)
        self.processing_percent.setText("100%")
        self.processing_status.setText("Sėkmingai baigta")
        self.processing_stage.setText("Apdorojimas baigtas")
        self.processing_layer.setText("Apdorojimas ir validacija baigti")
        self.processing_layers.setText("Validacija sėkminga")
        self.on_processing_log("[OK] Apdorojimas ir validacija sėkmingi")

        from local_data import EXPECTED_RASTERS
        all_rasters = {Path(name).name.removesuffix("_LT.tif") for name in EXPECTED_RASTERS}
        selected = set(result["selected_rasters"])
        partial = (
            selected != all_rasters
            or set(result["selected_indices"]) != {"NDVI", "NDMI", "BSI"}
        )
        should_cleanup = bool(result["cleanup_temp"])

        if partial:
            dialog = QMessageBox(self.window)
            dialog.setIcon(QMessageBox.Icon.Warning)
            dialog.setWindowTitle("Pradinių duomenų pašalinimas")
            dialog.setText("Apdorojimas ir validacija sėkmingai baigti.")
            dialog.setInformativeText(
                "Pasirinkote apdoroti ne visus Sentinel-2 rastrus.\n\n"
                "Ar norite pašalinti pradinius ZIP ir SAFE duomenis, "
                "paliekant apdorotus rastrus, indeksus ir metaduomenis?\n\n"
                "Jeigu vėliau prireiks kitų juostų, gali tekti "
                "atsisiųsti pradinius duomenis iš naujo."
            )
            keep_button = dialog.addButton(
                "Palikti pradinius", QMessageBox.ButtonRole.RejectRole
            )
            delete_button = dialog.addButton(
                "Pašalinti pradinius", QMessageBox.ButtonRole.DestructiveRole
            )
            dialog.setDefaultButton(keep_button)
            dialog.exec()
            should_cleanup = dialog.clickedButton() == delete_button

        if should_cleanup:
            try:
                from cleanup import cleanup_processed_date
                self.processing_stage.setText("Valymas")
                self.processing_layer.setText("Šalinami pradiniai ir laikini failai")
                QApplication.processEvents()
                cleanup_result = cleanup_processed_date(
                    result["date"],
                    result["data_dir"],
                    selected_rasters=result["selected_rasters"],
                    selected_indices=result["selected_indices"],
                )
                if cleanup_result["errors"]:
                    raise RuntimeError("; ".join(cleanup_result["errors"]))
                self.on_processing_log(
                    f"[OK] Pašalinta ZIP: {cleanup_result['zip_deleted']}, "
                    f"SAFE: {cleanup_result['safe_deleted']}"
                )
                self.processing_layer.setText("Pradiniai failai pašalinti")
            except Exception as exc:
                self.on_processing_log(f"[ERROR] Valymas: {exc}")
                QMessageBox.warning(
                    self.window, "Valymo klaida",
                    "Apdorojimas ir validacija pavyko, tačiau valymas "
                    f"nebuvo užbaigtas:\n{exc}"
                )
                self.processing_layer.setText("Apdorota; valymas nepavyko")
        else:
            self.on_processing_log("[OK] Pradiniai duomenys palikti")
            self.processing_layer.setText("Pradiniai duomenys išsaugoti")

        self.refresh_data()
        extraction = result["extraction"]
        QMessageBox.information(
            self.window,
            "Apdorojimas baigtas",
            f"Data: {result['date']}\n\n"
            f"ZIP failų: {extraction['total']}\n"
            f"Išarchyvuota: {extraction['extracted']}\n"
            f"Praleista: {extraction['skipped']}\n\n"
            "QGIS apdorojimas ir validacija baigti."
        )

    @Slot(str)
    def on_processing_error(self, message):
        self.processing_timer.stop()

        self.processing_status.setText("Klaida")
        self.processing_stage.setText(
            "Apdorojimas nepavyko"
        )

        self.on_processing_log(
            f"[ERROR] {message}"
        )

        self.refresh_data()

        QMessageBox.critical(
            self.window,
            "Apdorojimo klaida",
            message
        )

    @Slot()
    def on_processing_finished(self):
        if self.processing_thread:
            self.processing_thread.deleteLater()

        self.processing_thread = None
        self.processing_worker = None

        self.btn_process.setEnabled(True)
        self.processing_timer.stop()


    
    def process_selected(self):
        if (
            self.processing_thread is not None
            and self.processing_thread.isRunning()
        ):
            return

        selected = (
            self.data_table.selectionModel().selectedRows()
            if self.data_table else []
        )

        if len(selected) != 1:
            QMessageBox.information(
                self.window,
                "Apdorojimas",
                "Pasirink vieną datą vietinių duomenų lentelėje."
            )
            return

        date_text = self.data_table.item(
            selected[0].row(), 1
        ).text()


        dataset_path = self.data_table.item(
            selected[0].row(), 4
        ).text()

        dataset_path = os.path.abspath(dataset_path)

        if self.dataset_is_downloading(dataset_path):

            QMessageBox.warning(
                self.window,
                "Apdorojimas",
                "Šis duomenų rinkinys dar siunčiamas."
            )

            return

        metadata_path = os.path.join(
            dataset_path,
            "metadata.json"
        )

        aoi_path = os.path.join(
            dataset_path,
            "aoi.geojson"
        )

        if not os.path.isfile(metadata_path):
            QMessageBox.warning(
                self.window,
                "Duomenų rinkinys",
                "Pasirinkto rinkinio metadata.json nerastas."
            )
            return

        if not os.path.isfile(aoi_path):
            QMessageBox.warning(
                self.window,
                "Teritorija",
                "Pasirinkto rinkinio aoi.geojson nerastas."
            )
            return

        if os.path.basename(dataset_path) != date_text:
            QMessageBox.warning(
                self.window,
                "Duomenų rinkinys",
                "Rinkinio katalogas neatitinka pasirinktos datos."
            )
            return

        settings = self.current_settings()

        selection = self.processing_options.get_selection()

        selected_rasters = selection["rasters"]
        selected_indices = selection["indices"]

        if not selected_rasters and not selected_indices:
            QMessageBox.warning(
                self.window,
                "Apdorojimo pasirinkimai",
                "Pasirink bent vieną rastrą arba indeksą."
            )
            return

        data_dir = os.path.dirname(dataset_path)
        territory_file = aoi_path

        data_dir = os.path.normpath(data_dir)

        territory_file = aoi_path

        if territory_file and not os.path.isfile(territory_file):
            QMessageBox.warning(
                self.window,
                "Teritorijos failas",
                "Pasirinktas teritorijos failas neegzistuoja."
            )
            return

        apply_backend_settings(settings)

        self.processing_frame.show()
        self.processing_bar.setValue(0)
        self.processing_percent.setText("0%")
        self.processing_status.setText("Pradedama")
        self.processing_date.setText(f"Data: {date_text}")
        self.processing_stage.setText("Ruošiama")
        self.processing_layer.setText(
            "Inicijuojamas apdorojimas"
        )
        self.processing_layers.setText(
            "Laukiama QGIS rezultatų"
        )
        self.processing_logs.clear()
        self.processing_logs.hide()
        self.btn_processing_logs.setText("Rodyti žurnalą")

        self.processing_elapsed.start()
        self.processing_timer.start(1000)
        self.update_processing_elapsed()

        self.btn_process.setEnabled(False)

        self.processing_dataset_path = dataset_path

        self.processing_thread = QThread(self.window)

        self.processing_worker = ProcessingWorker(
            date_text,
            data_dir,
            territory_file,
            settings.get("cleanup_temp", False),
            selected_rasters,
            selected_indices
        )

        self.processing_worker.moveToThread(
            self.processing_thread
        )

        self.processing_thread.started.connect(
            self.processing_worker.run
        )

        self.processing_worker.progress.connect(
            self.on_processing_progress
        )
        self.processing_worker.log.connect(
            self.on_processing_log
        )
        self.processing_worker.succeeded.connect(
            self.on_processing_success
        )
        self.processing_worker.failed.connect(
            self.on_processing_error
        )

        self.processing_worker.finished.connect(
            self.processing_thread.quit
        )
        self.processing_thread.finished.connect(
            self.processing_worker.deleteLater
        )
        self.processing_thread.finished.connect(
            self.on_processing_finished
        )

        self.processing_thread.start()

        self.set_status(
            f"Pradėtas {date_text} apdorojimas"
        )





def load_window():
    candidates = [BASE_DIR / "gui" / "main_window.ui", BASE_DIR / "main_window.ui",
                  BASE_DIR / "gui" / "main_window_responsive.ui", BASE_DIR / "main_window_responsive.ui"]
    ui_path = next((p for p in candidates if p.is_file()), None)
    if ui_path is None:
        raise FileNotFoundError("Nerastas .ui failas. Įdėk jį į gui/main_window.ui arba šalia gui_app.py.")
    ui_file = QFile(str(ui_path))
    if not ui_file.open(QFile.OpenModeFlag.ReadOnly):
        raise RuntimeError(f"Nepavyko atidaryti GUI failo: {ui_path}")
    loader = QUiLoader()
    window = loader.load(ui_file)
    ui_file.close()
    if window is None:
        raise RuntimeError(loader.errorString())
    return window


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("DL")
    try:
        window = load_window()
        controller = MainWindowController(window)
        window._controller = controller
        window.show()
        return app.exec()
    except Exception as exc:
        QMessageBox.critical(None, "app'so paleidimo klaida", str(exc))
        raise


if __name__ == "__main__":
    sys.exit(main())

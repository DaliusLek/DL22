"""Grafinė Sentinel-2 LT sąsaja (PySide6)."""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot, QFile, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import (
    QApplication, QWidget, QPushButton, QStackedWidget, QMessageBox,
    QTableWidget, QTableWidgetItem, QProgressBar, QLabel, QFileDialog,
    QLineEdit, QCheckBox, QDateEdit, QSpinBox, QComboBox, QHeaderView,
)

from search_service import run_search
from download_service import prepare_date_download, start_date_download, save_date_metadata
from download import print_download_plan
from local_data import get_downloaded_dates
from excel_export import export_dates_to_excel
import config


class SearchWorker(QObject):
    progress = Signal(str, object)
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()

    @Slot()
    def run(self):
        try:
            result = run_search(progress=lambda event, **details: self.progress.emit(event, details))
            self.succeeded.emit(result)
        except Exception as exc:
            self.failed.emit(f"{exc}\n\n{traceback.format_exc()}")
        finally:
            self.finished.emit()


class DownloadWorker(QObject):
    succeeded = Signal(str)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, products, selected, geometry):
        super().__init__()
        self.products = products
        self.selected = selected
        self.geometry = geometry

    @Slot()
    def run(self):
        try:
            plan = prepare_date_download(self.products, self.selected, self.geometry)
            save_date_metadata(plan)
            start_date_download(plan)
            self.succeeded.emit(f"Datos {plan['date']} atsisiuntimas baigtas arba procesas baigėsi.")
        except Exception as exc:
            self.failed.emit(f"{exc}\n\n{traceback.format_exc()}")
        finally:
            self.finished.emit()


class MainWindowController:
    def __init__(self, window):
        self.window = window
        self.search_thread = None
        self.search_worker = None
        self.download_thread = None
        self.download_worker = None
        self.last_search = None
        self.results = []

        self.pages = self.find(QStackedWidget, "pages")
        self.btn_nav_search = self.find(QPushButton, "btnNavSearch")
        self.btn_nav_data = self.find(QPushButton, "btnNavData")
        self.btn_nav_settings = self.find(QPushButton, "btnNavSettings")
        self.btn_search = self.find(QPushButton, "btnSearch")
        self.btn_download = self.find(QPushButton, "btnDownloadSelected")
        self.btn_refresh_data = self.find(QPushButton, "btnRefreshData")
        self.btn_open_data_folder = self.find(QPushButton, "btnOpenDataFolder")
        self.btn_browse_data_dir = self.find(QPushButton, "btnBrowseDataDirectory")
        self.btn_browse_territory = self.find(QPushButton, "btnBrowseTerritoryFile")
        self.btn_clear_territory = self.find(QPushButton, "btnClearTerritoryFile")
        self.edit_data_dir = self.find(QLineEdit, "editDataDirectory")
        self.edit_territory = self.find(QLineEdit, "editTerritoryFile")
        self.progress = self.find(QProgressBar, "progressSearch")
        self.lbl_product_count = self.find(QLabel, "lblProductCount")
        self.lbl_search_date = self.find(QLabel, "lblSearchDate")
        self.search_table = self.find(QTableWidget, "tableSearchResults")
        self.data_table = self.find(QTableWidget, "tableLocalProducts")
        self.combo_sort = self.find(QComboBox, "comboSortResults")
        self.lbl_selected_count = self.find(QLabel, "lblSelectedCount")
        self.cleanup_checkbox = self.find(QCheckBox, "chkCleanupTemp")

        required = [self.pages, self.btn_nav_search, self.btn_nav_data,
                    self.btn_nav_settings, self.btn_search, self.search_table]
        if any(x is None for x in required):
            raise RuntimeError("Nerasti būtini GUI elementai. Patikrink .ui failo objectName reikšmes.")

        self.btn_nav_search.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        self.btn_nav_data.clicked.connect(self.show_data_page)
        self.btn_nav_settings.clicked.connect(lambda: self.pages.setCurrentIndex(2))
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
            self.btn_clear_territory.clicked.connect(lambda: self.edit_territory.clear())
        if self.combo_sort:
            self.combo_sort.currentIndexChanged.connect(self.populate_search_table)
        if self.search_table:
            self.search_table.itemSelectionChanged.connect(self.update_selection_count)
        self.refresh_data()

    def find(self, cls, name):
        return self.window.findChild(cls, name)

    def set_status(self, message):
        status = self.window.statusBar()
        if status:
            status.showMessage(message)

    def start_search(self):
        if self.search_thread and self.search_thread.isRunning():
            return
        self.btn_search.setEnabled(False)
        self.progress.setValue(0)
        self.lbl_product_count.setText("Rasta produktų: —")
        self.lbl_search_date.setText("Tikrinama data: —")
        self.set_status("Vykdoma Sentinel-2 paieška…")

        self.search_thread = QThread(self.window)
        self.search_worker = SearchWorker()
        self.search_worker.moveToThread(self.search_thread)
        self.search_thread.started.connect(self.search_worker.run)
        self.search_worker.progress.connect(self.on_search_progress)
        self.search_worker.succeeded.connect(self.on_search_success)
        self.search_worker.failed.connect(self.on_worker_error)
        self.search_worker.finished.connect(self.search_thread.quit)
        self.search_worker.finished.connect(self.search_worker.deleteLater)
        self.search_thread.finished.connect(self.on_search_finished)
        self.search_thread.start()

    @Slot(str, object)
    def on_search_progress(self, event, details):
        messages = {
            "loading_aoi": "Įkeliama analizuojama teritorija…",
            "searching_products": "Ieškoma Sentinel-2 produktų…",
            "calculating_coverage": "Skaičiuojamas teritorijos padengimas…",
            "authenticating": "Jungiamasi prie Copernicus…",
            "preparing_geometry": "Paruošiama teritorijos geometrija…",
            "search_complete": "Paieška baigta.",
        }
        self.set_status(messages.get(event, event.replace("_", " ").capitalize()))
        if event == "products_found":
            self.lbl_product_count.setText(f"Rasta produktų: {details.get('count', 0)}")
            self.progress.setValue(15)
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
        self.results = list(result.get("results", []))
        self.populate_search_table()
        self.progress.setValue(100)
        if not self.results:
            QMessageBox.information(self.window, "Paieška baigta", "Pagal dabartinius kriterijus tinkamų datų nerasta.")
        self.set_status(f"Paieška baigta. Tinkamų datų: {len(self.results)}")

    @Slot(str)
    def on_worker_error(self, message):
        self.set_status("Operacija nepavyko.")
        QMessageBox.critical(self.window, "Klaida", message)

    @Slot()
    def on_search_finished(self):
        self.btn_search.setEnabled(True)
        if self.search_thread:
            self.search_thread.deleteLater()
        self.search_thread = None
        self.search_worker = None

    def populate_search_table(self, *_):
        if not self.search_table:
            return
        rows = list(self.results)
        sort_index = self.combo_sort.currentIndex() if self.combo_sort else 0
        if sort_index == 0:
            rows.sort(key=lambda r: r.get("cloud", 0))
        elif sort_index == 1:
            rows.sort(key=lambda r: r.get("cloud", 0), reverse=True)
        elif sort_index == 2:
            rows.sort(key=lambda r: r.get("coverage", 0))
        elif sort_index == 3:
            rows.sort(key=lambda r: r.get("coverage", 0), reverse=True)
        elif sort_index == 4:
            rows.sort(key=lambda r: r.get("date", ""), reverse=True)
        else:
            rows.sort(key=lambda r: r.get("date", ""))
        self.search_table.setRowCount(len(rows))
        for i, item in enumerate(rows):
            values = [str(i + 1), str(item.get("date", "")), f"{item.get('coverage', 0):.2f}", f"{item.get('cloud', 0):.2f}", str(item.get("products", "—"))]
            for j, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if j == 0:
                    cell.setData(32, item.get("date", ""))
                self.search_table.setItem(i, j, cell)
        self.search_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.search_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.update_selection_count()

    def update_selection_count(self):
        selected_rows = len({idx.row() for idx in self.search_table.selectionModel().selectedRows()}) if self.search_table else 0
        if self.lbl_selected_count:
            self.lbl_selected_count.setText(f"Pasirinkta: {selected_rows}")

    def download_selected(self):
        if not self.last_search or not self.results:
            QMessageBox.information(self.window, "Atsisiuntimas", "Pirmiausia atlik paiešką ir pasirink rezultatų lentelės eilutę.")
            return
        selected_rows = self.search_table.selectionModel().selectedRows()
        if len(selected_rows) != 1:
            QMessageBox.information(self.window, "Atsisiuntimas", "Pasirink vieną datą lentelėje.")
            return
        row = selected_rows[0].row()
        date = self.search_table.item(row, 1).text()
        selected = next((r for r in self.results if r.get("date") == date), None)
        if selected is None:
            QMessageBox.warning(self.window, "Atsisiuntimas", "Nepavyko rasti pasirinktos datos duomenų.")
            return
        answer = QMessageBox.question(self.window, "Patvirtinti atsisiuntimą", f"Paruošti ir atsisiųsti Sentinel-2 produktus datai {date}?")
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.btn_download.setEnabled(False)
        self.set_status(f"Ruošiamas {date} atsisiuntimas…")
        self.download_thread = QThread(self.window)
        self.download_worker = DownloadWorker(self.last_search["products"], selected, self.last_search["geometry"])
        self.download_worker.moveToThread(self.download_thread)
        self.download_thread.started.connect(self.download_worker.run)
        self.download_worker.succeeded.connect(self.on_download_success)
        self.download_worker.failed.connect(self.on_worker_error)
        self.download_worker.finished.connect(self.download_thread.quit)
        self.download_worker.finished.connect(self.download_worker.deleteLater)
        self.download_thread.finished.connect(self.on_download_finished)
        self.download_thread.start()

    @Slot(str)
    def on_download_success(self, message):
        QMessageBox.information(self.window, "Atsisiuntimas", message)
        self.refresh_data()
        self.set_status(message)

    @Slot()
    def on_download_finished(self):
        if self.btn_download:
            self.btn_download.setEnabled(True)
        if self.download_thread:
            self.download_thread.deleteLater()
        self.download_thread = None
        self.download_worker = None

    def show_data_page(self):
        self.pages.setCurrentIndex(1)
        self.refresh_data()

    def refresh_data(self):
        try:
            dates = get_downloaded_dates()
        except Exception as exc:
            self.set_status(f"Nepavyko nuskaityti vietinių duomenų: {exc}")
            return
        if not self.data_table:
            return
        self.data_table.setRowCount(len(dates))
        product_count = 0
        processed_count = 0
        for row, item in enumerate(dates):
            count = int(item.get("selected_products", 0) or 0)
            product_count += count
            processed_count += int(item.get("processed_count", 0) or 0)
            status = "Apdorota" if item.get("process_complete") else ("Atsisiųsta" if item.get("download_complete") else "Nepilna")
            values = [str(row + 1), str(item.get("date", "")), str(count), status, str(item.get("directory", item.get("path", "—")))]
            for col, value in enumerate(values):
                self.data_table.setItem(row, col, QTableWidgetItem(value))
        self.data_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        label = self.find(QLabel, "lblDataProductCount")
        if label:
            label.setText(str(product_count))
        label = self.find(QLabel, "lblDataProcessedCount")
        if label:
            label.setText(str(processed_count))
        label = self.find(QLabel, "lblDataDiskUsage")
        if label:
            label.setText("—")  # Disk usage is not exposed by current local_data service.

    def choose_data_directory(self):
        current = self.edit_data_dir.text().strip() if self.edit_data_dir else ""
        folder = QFileDialog.getExistingDirectory(self.window, "Pasirinkti duomenų katalogą", current)
        if folder and self.edit_data_dir:
            self.edit_data_dir.setText(folder)
            QMessageBox.information(self.window, "Katalogas pasirinktas", "Katalogas įrašytas į sąsajos lauką. Norint, kad jis pakeistų atsisiuntimo vietą, reikės prijungti jį prie config.py.")

    def choose_territory_file(self):
        path, _ = QFileDialog.getOpenFileName(self.window, "Pasirinkti teritorijos failą", "", "Vektoriniai failai (*.gpkg *.geojson *.json *.shp);;Visi failai (*.*)")
        if path and self.edit_territory:
            self.edit_territory.setText(path)
            QMessageBox.information(self.window, "Teritorija pasirinkta", "Failas pasirinktas sąsajoje. Dabartinis search_service vis dar naudoja aoi.load_aoi() numatytąją teritoriją, todėl šis failas dar neapriboja paieškos.")

    def open_data_folder(self):
        path = self.edit_data_dir.text().strip() if self.edit_data_dir and self.edit_data_dir.text().strip() else str(getattr(config, "DOWNLOAD_BASE_DIR", ""))
        if path and Path(path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).resolve())))
        else:
            QMessageBox.warning(self.window, "Katalogas nerastas", f"Nerastas katalogas:\n{path or '(nenustatytas)'}")


def load_window():
    base_dir = Path(__file__).resolve().parent
    candidates = [base_dir / "gui" / "main_window.ui", base_dir / "main_window.ui", base_dir / "gui" / "main_window_responsive.ui", base_dir / "main_window_responsive.ui"]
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
    try:
        window = load_window()
        controller = MainWindowController(window)
        window._controller = controller  # keep controller alive
        window.show()
        return app.exec()
    except Exception as exc:
        QMessageBox.critical(None, "Sentinel-2 LT paleidimo klaida", str(exc))
        raise


if __name__ == "__main__":
    sys.exit(main())

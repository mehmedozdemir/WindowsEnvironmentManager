from __future__ import annotations

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QInputDialog, QMessageBox, QFileDialog, QMenu,
)
from PyQt6.QtCore import Qt, pyqtSignal

from ..core.models import Profile
from ..core.profile_manager import ProfileManager


class ProfilePanel(QWidget):
    apply_requested = pyqtSignal(object)  # Profile
    save_current = pyqtSignal(str)        # profile name

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mgr = ProfileManager()
        self.setMaximumWidth(220)
        self.setMinimumWidth(180)
        self._setup_ui()
        self._reload()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        title = QLabel("Profiles")
        title.setStyleSheet("font-weight:bold;font-size:13px;padding:2px 0;")
        layout.addWidget(title)

        self.list = QListWidget()
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.itemDoubleClicked.connect(self._apply_item)
        layout.addWidget(self.list)

        row1 = QHBoxLayout()
        save_btn = QPushButton("Save Current")
        save_btn.setToolTip("Snapshot current scope as a profile")
        save_btn.clicked.connect(self._save)
        apply_btn = QPushButton("Apply")
        apply_btn.setToolTip("Apply selected profile")
        apply_btn.clicked.connect(lambda: self._apply_item(self.list.currentItem()))
        row1.addWidget(save_btn)
        row1.addWidget(apply_btn)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        imp_btn = QPushButton("Import")
        imp_btn.clicked.connect(self._import)
        exp_btn = QPushButton("Export")
        exp_btn.clicked.connect(self._export)
        row2.addWidget(imp_btn)
        row2.addWidget(exp_btn)
        layout.addLayout(row2)

    def _reload(self) -> None:
        self.list.clear()
        for profile in self._mgr.list_profiles():
            item = QListWidgetItem(profile.name)
            item.setData(Qt.ItemDataRole.UserRole, profile)
            item.setToolTip(
                f"{profile.name}\nCreated: {profile.created_at}\n{len(profile.variables)} variables"
            )
            self.list.addItem(item)

    def add_profile(self, profile: Profile) -> None:
        self._mgr.save_profile(profile)
        self._reload()

    def _save(self) -> None:
        name, ok = QInputDialog.getText(self, "Save Profile", "Profile name:", text="New Profile")
        if ok and name.strip():
            self.save_current.emit(name.strip())

    def _apply_item(self, item) -> None:
        if not item:
            return
        profile: Profile = item.data(Qt.ItemDataRole.UserRole)
        if not profile:
            return
        reply = QMessageBox.question(
            self, "Apply Profile",
            f"Apply profile '{profile.name}'?\n\nThis will set {len(profile.variables)} variable(s).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.apply_requested.emit(profile)

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Profile", "", "JSON Files (*.json);;All Files (*)"
        )
        if path:
            try:
                profile = self._mgr.import_profile(path)
                self._mgr.save_profile(profile)
                self._reload()
            except Exception as exc:
                QMessageBox.critical(self, "Import Error", str(exc))

    def _export(self) -> None:
        item = self.list.currentItem()
        if not item:
            QMessageBox.information(self, "Export", "Select a profile first.")
            return
        profile: Profile = item.data(Qt.ItemDataRole.UserRole)
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Profile", f"{profile.name}.json",
            "JSON Files (*.json);;All Files (*)"
        )
        if path:
            try:
                self._mgr.export_profile(profile, path)
            except Exception as exc:
                QMessageBox.critical(self, "Export Error", str(exc))

    def _context_menu(self, pos) -> None:
        item = self.list.currentItem()
        if not item:
            return
        menu = QMenu(self)
        menu.addAction("Apply").triggered.connect(lambda: self._apply_item(item))
        menu.addSeparator()
        menu.addAction("Delete").triggered.connect(lambda: self._delete(item))
        menu.exec(self.list.mapToGlobal(pos))

    def _delete(self, item) -> None:
        profile: Profile = item.data(Qt.ItemDataRole.UserRole)
        reply = QMessageBox.question(
            self, "Delete Profile", f"Delete '{profile.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._mgr.delete_profile(profile.name)
            self._reload()

from __future__ import annotations
import json
import sys
import ctypes
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QTabWidget,
    QStatusBar, QToolBar, QLabel, QDockWidget, QMessageBox,
    QFileDialog, QApplication, QDialog,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QSize
from PyQt6.QtGui import QAction, QKeySequence

from ..core.env_manager import EnvManager, EnvManagerError
from ..core.models import EnvVariable, VarScope, VarType, Profile
from ..core.profile_manager import ProfileManager
from .env_table import EnvTableView
from .variable_dialog import VariableDialog
from .path_editor import PathEditorDialog
from .profile_panel import ProfilePanel


# ── background loader ──────────────────────────────────────────────────────────

class _Loader(QThread):
    loaded = pyqtSignal(list, list)
    failed = pyqtSignal(str)

    def __init__(self, manager: EnvManager):
        super().__init__()
        self._mgr = manager

    def run(self) -> None:
        try:
            user = self._mgr.get_variables(VarScope.USER)
            try:
                system = self._mgr.get_variables(VarScope.SYSTEM)
            except EnvManagerError:
                system = []
            self.loaded.emit(user, system)
        except Exception as exc:
            self.failed.emit(str(exc))


# ── stylesheet ─────────────────────────────────────────────────────────────────

_STYLE = """
QMainWindow, QWidget {
    background:#1e1e1e; color:#d4d4d4;
    font-family:'Segoe UI',sans-serif; font-size:12px;
}
QTabWidget::pane { border:1px solid #3c3c3c; background:#1e1e1e; }
QTabBar::tab {
    background:#2d2d2d; color:#ccc;
    padding:6px 18px; border:1px solid #3c3c3c; border-bottom:none;
}
QTabBar::tab:selected { background:#1e1e1e; color:#fff; border-bottom:2px solid #0e639c; }
QTableView {
    background:#1e1e1e; alternate-background-color:#252526;
    color:#d4d4d4; selection-background-color:#094771;
    selection-color:#fff; border:none; gridline-color:#2d2d2d;
}
QHeaderView::section {
    background:#2d2d2d; color:#ccc; padding:4px 8px;
    border:none; border-right:1px solid #3c3c3c; border-bottom:1px solid #3c3c3c;
    font-weight:bold;
}
QToolBar {
    background:#2d2d2d; border-bottom:1px solid #3c3c3c;
    spacing:4px; padding:2px 4px;
}
QToolButton {
    background:transparent; border:1px solid transparent;
    border-radius:3px; padding:4px 10px; color:#ccc;
}
QToolButton:hover { background:#3c3c3c; border-color:#555; }
QToolButton:pressed { background:#094771; }
QPushButton {
    background:#0e639c; color:#fff; border:none;
    border-radius:3px; padding:5px 14px; min-width:70px;
}
QPushButton:hover { background:#1177bb; }
QPushButton:pressed { background:#0d5a8e; }
QPushButton:disabled { background:#3c3c3c; color:#888; }
QLineEdit, QTextEdit, QComboBox {
    background:#3c3c3c; color:#d4d4d4;
    border:1px solid #555; border-radius:3px; padding:4px;
}
QLineEdit:focus, QTextEdit:focus { border-color:#0e639c; }
QComboBox::drop-down { border:none; }
QListWidget {
    background:#252526; color:#d4d4d4;
    border:1px solid #3c3c3c; alternate-background-color:#2d2d2d;
}
QListWidget::item:selected { background:#094771; }
QListWidget::item:hover { background:#2a2d2e; }
QDockWidget::title {
    background:#2d2d2d; padding:5px 8px;
    border-bottom:1px solid #3c3c3c; font-weight:bold;
}
QStatusBar { background:#007acc; color:#fff; font-size:11px; }
QStatusBar::item { border:none; }
QMenuBar { background:#2d2d2d; color:#ccc; }
QMenuBar::item:selected { background:#094771; }
QMenu { background:#252526; color:#d4d4d4; border:1px solid #3c3c3c; }
QMenu::item:selected { background:#094771; }
QMenu::separator { height:1px; background:#3c3c3c; margin:2px 0; }
QScrollBar:vertical { background:#1e1e1e; width:10px; border:none; }
QScrollBar::handle:vertical { background:#424242; border-radius:5px; min-height:20px; }
QScrollBar::handle:vertical:hover { background:#555; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QDialog { background:#252526; }
QSplitter::handle { background:#3c3c3c; }
"""


# ── main window ────────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self._mgr = EnvManager()
        self._profile_mgr = ProfileManager()
        self._user_vars: list[EnvVariable] = []
        self._system_vars: list[EnvVariable] = []
        self._is_admin = self._mgr.is_admin()
        self._loader: _Loader | None = None

        self.setWindowTitle(
            "Windows Environment Manager"
            + ("  [Administrator]" if self._is_admin else "")
        )
        self.setMinimumSize(900, 600)
        self.resize(1200, 750)
        self.setStyleSheet(_STYLE)

        self._build_ui()
        self._build_menus()
        self._build_toolbar()
        self._build_statusbar()
        self._load()

    # ── UI construction ────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        QHBoxLayout(central).setContentsMargins(0, 0, 0, 0)

        # Profiles dock
        self._profiles = ProfilePanel()
        self._profiles.apply_requested.connect(self._apply_profile)
        self._profiles.save_current.connect(self._save_as_profile)
        dock = QDockWidget("Profiles", self)
        dock.setWidget(self._profiles)
        dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetClosable
        )
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, dock)

        # Tabs
        self._tabs = QTabWidget()
        self._tabs.setDocumentMode(True)

        self._user_view = EnvTableView(VarScope.USER)
        self._sys_view = EnvTableView(VarScope.SYSTEM)

        for view in (self._user_view, self._sys_view):
            view.edit_requested.connect(self._edit_variable)
            view.delete_requested.connect(self._delete_variable)
            view.variable_selected.connect(self._on_select)

        self._tabs.addTab(self._user_view, "User Variables")
        self._tabs.addTab(self._sys_view, "System Variables")
        self._tabs.currentChanged.connect(lambda _: self._on_select(None))

        self.setCentralWidget(self._tabs)

    def _build_menus(self) -> None:
        mb = self.menuBar()

        # File
        fm = mb.addMenu("File")
        self._add_action(fm, "Backup Variables…", self._backup, "Ctrl+B")
        self._add_action(fm, "Restore from Backup…", self._restore)
        fm.addSeparator()
        self._add_action(fm, "Import .env File…", self._import_env)
        self._add_action(fm, "Export as .env File…", self._export_env)
        fm.addSeparator()
        self._add_action(fm, "Exit", self.close, "Alt+F4")

        # Edit
        em = mb.addMenu("Edit")
        self._add_action(em, "New Variable…", self._new_variable, "Ctrl+N")
        self._add_action(em, "Edit Variable…", self._edit_selected, "Return")
        self._add_action(em, "Delete Variable", self._delete_selected, "Delete")
        em.addSeparator()
        self._add_action(em, "Refresh", self._load, "F5")

        # View
        vm = mb.addMenu("View")
        self._add_action(vm, "User Variables", lambda: self._tabs.setCurrentIndex(0), "Ctrl+1")
        self._add_action(vm, "System Variables", lambda: self._tabs.setCurrentIndex(1), "Ctrl+2")

        # Tools
        tm = mb.addMenu("Tools")
        self._add_action(tm, "PATH Editor…", self._path_editor)
        tm.addSeparator()
        self._add_action(tm, "Run as Administrator…", self._elevate)

        # Help
        hm = mb.addMenu("Help")
        self._add_action(hm, "About", self._about)

    def _build_toolbar(self) -> None:
        tb = QToolBar("Main")
        tb.setMovable(False)
        self.addToolBar(tb)

        tb.addAction("+ New", self._new_variable).setToolTip("New variable  Ctrl+N")

        self._act_edit = QAction("✎ Edit", self)
        self._act_edit.setToolTip("Edit selected  Enter")
        self._act_edit.setEnabled(False)
        self._act_edit.triggered.connect(self._edit_selected)
        tb.addAction(self._act_edit)

        self._act_del = QAction("✕ Delete", self)
        self._act_del.setToolTip("Delete selected  Del")
        self._act_del.setEnabled(False)
        self._act_del.triggered.connect(self._delete_selected)
        tb.addAction(self._act_del)

        tb.addSeparator()
        tb.addAction("↻ Refresh", self._load).setToolTip("Refresh  F5")
        tb.addSeparator()
        tb.addAction("📁 PATH Editor", self._path_editor).setToolTip("Edit PATH variable")
        tb.addSeparator()
        tb.addAction("💾 Backup", self._backup).setToolTip("Backup to JSON")

    def _build_statusbar(self) -> None:
        sb = QStatusBar()
        self.setStatusBar(sb)
        self._lbl_admin = QLabel()
        self._lbl_counts = QLabel()
        sb.addPermanentWidget(self._lbl_admin)
        sb.addPermanentWidget(QLabel("  |  "))
        sb.addPermanentWidget(self._lbl_counts)
        self._refresh_status()

    # ── helpers ────────────────────────────────────────────────────────────────

    def _add_action(self, menu, label: str, slot, shortcut: str = "") -> QAction:
        act = QAction(label, self)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
        act.triggered.connect(slot)
        menu.addAction(act)
        return act

    def _current_view(self) -> EnvTableView:
        return self._user_view if self._tabs.currentIndex() == 0 else self._sys_view

    def _current_scope(self) -> VarScope:
        return VarScope.USER if self._tabs.currentIndex() == 0 else VarScope.SYSTEM

    def _refresh_status(self) -> None:
        self._lbl_admin.setText(
            "🔐 Administrator" if self._is_admin else "👤 Standard User"
        )
        self._lbl_counts.setText(
            f"User: {len(self._user_vars)}  |  System: {len(self._system_vars)}"
        )

    # ── data loading ───────────────────────────────────────────────────────────

    def _load(self) -> None:
        self.statusBar().showMessage("Loading…")
        self._loader = _Loader(self._mgr)
        self._loader.loaded.connect(self._on_loaded)
        self._loader.failed.connect(lambda e: self.statusBar().showMessage(f"Error: {e}", 5000))
        self._loader.start()

    def _on_loaded(self, user: list, system: list) -> None:
        self._user_vars = user
        self._system_vars = system
        self._user_view.refresh(user)
        self._sys_view.refresh(system)
        self._refresh_status()
        self.statusBar().showMessage("Ready", 3000)

    # ── selection ──────────────────────────────────────────────────────────────

    def _on_select(self, var) -> None:
        has = var is not None
        self._act_edit.setEnabled(has)
        self._act_del.setEnabled(has)

    # ── CRUD ───────────────────────────────────────────────────────────────────

    def _new_variable(self) -> None:
        scope = self._current_scope()
        if scope == VarScope.SYSTEM and not self._is_admin and not self._warn_no_admin():
            return
        dlg = VariableDialog(scope, is_admin=self._is_admin, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._persist(dlg.get_variable())

    def _edit_variable(self, var: EnvVariable) -> None:
        if var.is_path_like:
            dlg = PathEditorDialog(var, is_admin=self._is_admin, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                new = EnvVariable(var.name, dlg.get_value(), var.scope, var.var_type)
                self._persist(new, old_name=var.name)
        else:
            dlg = VariableDialog(var.scope, variable=var, is_admin=self._is_admin, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self._persist(dlg.get_variable(), old_name=var.name)

    def _edit_selected(self) -> None:
        var = self._current_view().get_selected_variable()
        if var:
            self._edit_variable(var)

    def _delete_variable(self, var: EnvVariable) -> None:
        preview = var.value[:80] + ("…" if len(var.value) > 80 else "")
        reply = QMessageBox.question(
            self, "Delete Variable",
            f"Delete <b>{var.name}</b> from {var.scope.value} variables?<br><br>"
            f"<span style='color:#888'>{preview}</span>",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._mgr.delete_variable(var.name, var.scope)
            self._mgr.broadcast_changes()
            self._load()
            self.statusBar().showMessage(f"Deleted: {var.name}", 3000)
        except EnvManagerError as exc:
            QMessageBox.critical(self, "Error", str(exc))

    def _delete_selected(self) -> None:
        var = self._current_view().get_selected_variable()
        if var:
            self._delete_variable(var)

    def _persist(self, var: EnvVariable, old_name: str | None = None) -> None:
        try:
            if old_name and old_name.lower() != var.name.lower():
                self._mgr.rename_variable(old_name, var)
            else:
                self._mgr.set_variable(var)
            self._mgr.broadcast_changes()
            self._load()
            self.statusBar().showMessage(f"Saved: {var.name}", 3000)
            QTimer.singleShot(400, lambda: self._current_view().select_variable(var.name))
        except EnvManagerError as exc:
            QMessageBox.critical(self, "Error", str(exc))

    # ── PATH editor shortcut ───────────────────────────────────────────────────

    def _path_editor(self) -> None:
        var = self._current_view().get_selected_variable()
        if var and var.is_path_like:
            self._edit_variable(var)
            return
        scope = self._current_scope()
        pool = self._user_vars if scope == VarScope.USER else self._system_vars
        path_var = next((v for v in pool if v.name.upper() == "PATH"), None)
        if path_var:
            self._edit_variable(path_var)
        else:
            QMessageBox.information(
                self, "PATH Editor",
                "No PATH variable found in the current scope.\n"
                "Select a PATH-like variable first, or switch scope."
            )

    # ── backup / restore ───────────────────────────────────────────────────────

    def _backup(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Backup Environment Variables",
            f"env_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            "JSON Files (*.json);;All Files (*)",
        )
        if not path:
            return
        data = {
            "backup_date": datetime.now().isoformat(),
            "user_variables": [
                {"name": v.name, "value": v.value, "var_type": v.var_type.value}
                for v in self._user_vars
            ],
            "system_variables": [
                {"name": v.name, "value": v.value, "var_type": v.var_type.value}
                for v in self._system_vars
            ],
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self.statusBar().showMessage(f"Backup saved → {path}", 5000)
        except Exception as exc:
            QMessageBox.critical(self, "Backup Error", str(exc))

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Restore from Backup", "",
            "JSON Files (*.json);;All Files (*)"
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            QMessageBox.critical(self, "Restore Error", f"Cannot read file:\n{exc}")
            return

        backup_date = data.get("backup_date", "unknown")
        u = len(data.get("user_variables", []))
        s = len(data.get("system_variables", []))

        reply = QMessageBox.question(
            self, "Restore Variables",
            f"Restore from backup?\n\n"
            f"Date: {backup_date}\n"
            f"User variables: {u}\n"
            f"System variables: {s}\n\n"
            f"Existing variables with matching names will be overwritten.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        errors: list[str] = []
        for entry in data.get("user_variables", []):
            try:
                self._mgr.set_variable(EnvVariable(
                    name=entry["name"], value=entry["value"],
                    scope=VarScope.USER,
                    var_type=VarType(entry.get("var_type", "REG_SZ")),
                ))
            except Exception as exc:
                errors.append(f"{entry.get('name','?')}: {exc}")

        if errors:
            QMessageBox.warning(
                self, "Restore Warnings",
                "Some variables could not be restored:\n\n" + "\n".join(errors[:10])
            )
        self._mgr.broadcast_changes()
        self._load()
        self.statusBar().showMessage("Restore complete.", 5000)

    # ── .env import / export ───────────────────────────────────────────────────

    def _import_env(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import .env File", "", ".env Files (*.env);;All Files (*)"
        )
        if not path:
            return
        scope = self._current_scope()
        try:
            variables = self._profile_mgr.import_env_file(path, scope)
        except Exception as exc:
            QMessageBox.critical(self, "Import Error", str(exc))
            return
        reply = QMessageBox.question(
            self, "Import .env",
            f"Import {len(variables)} variable(s) to {scope.value}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        for var in variables:
            try:
                self._mgr.set_variable(var)
            except EnvManagerError as exc:
                QMessageBox.warning(self, "Import Warning", str(exc))
        self._mgr.broadcast_changes()
        self._load()

    def _export_env(self) -> None:
        scope = self._current_scope()
        pool = self._user_vars if scope == VarScope.USER else self._system_vars
        path, _ = QFileDialog.getSaveFileName(
            self, "Export as .env", f"{scope.value.lower()}.env",
            ".env Files (*.env);;All Files (*)"
        )
        if path:
            try:
                self._profile_mgr.export_env_file(pool, path)
                self.statusBar().showMessage(f"Exported → {path}", 5000)
            except Exception as exc:
                QMessageBox.critical(self, "Export Error", str(exc))

    # ── profiles ───────────────────────────────────────────────────────────────

    def _save_as_profile(self, name: str) -> None:
        scope = self._current_scope()
        pool = self._user_vars if scope == VarScope.USER else self._system_vars
        profile = Profile(name=name, variables=list(pool))
        self._profiles.add_profile(profile)
        self.statusBar().showMessage(
            f"Profile '{name}' saved ({len(pool)} variables).", 3000
        )

    def _apply_profile(self, profile: Profile) -> None:
        errors: list[str] = []
        for var in profile.variables:
            try:
                self._mgr.set_variable(var)
            except EnvManagerError as exc:
                errors.append(f"{var.name}: {exc}")
        if errors:
            QMessageBox.warning(
                self, "Apply Profile",
                "Some variables could not be set:\n\n" + "\n".join(errors[:10])
            )
        self._mgr.broadcast_changes()
        self._load()
        self.statusBar().showMessage(f"Profile '{profile.name}' applied.", 3000)

    # ── admin elevation ────────────────────────────────────────────────────────

    def _warn_no_admin(self) -> bool:
        reply = QMessageBox.question(
            self, "System Variables",
            "Editing system variables requires administrator privileges.\n\n"
            "You may get an 'Access denied' error.\n\nContinue anyway?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _elevate(self) -> None:
        if self._is_admin:
            QMessageBox.information(self, "Administrator", "Already running as Administrator.")
            return
        reply = QMessageBox.question(
            self, "Restart as Administrator",
            "Restart the application with administrator privileges?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, " ".join(sys.argv), None, 1
            )
            QApplication.quit()

    # ── about ──────────────────────────────────────────────────────────────────

    def _about(self) -> None:
        QMessageBox.about(
            self, "About Windows Environment Manager",
            "<h3>Windows Environment Manager</h3>"
            "<p><b>Version 1.0.0</b></p>"
            "<p>A modern desktop tool for managing Windows environment variables.</p>"
            "<hr>"
            "<b>Features</b><ul>"
            "<li>User &amp; System variable editing</li>"
            "<li>Visual PATH editor with path validation</li>"
            "<li>Variable profiles (save / apply snapshots)</li>"
            "<li>Backup &amp; restore to JSON</li>"
            "<li>Import / export .env files</li>"
            "<li>Broadcasts changes to all running applications</li>"
            "</ul>",
        )

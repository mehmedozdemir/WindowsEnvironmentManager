from __future__ import annotations
from typing import Optional

from PyQt6.QtCore import (
    QAbstractTableModel, QModelIndex, Qt, QSortFilterProxyModel, pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QBrush
from PyQt6.QtWidgets import (
    QTableView, QHeaderView, QAbstractItemView, QMenu, QWidget,
    QVBoxLayout, QHBoxLayout, QLineEdit, QLabel, QApplication,
)

from ..core.models import EnvVariable, VarScope


_COLOR_PATH = QColor("#4EC9B0")
_COLOR_BAD = QColor("#F48771")
_COLOR_TYPE = QColor("#9CDCFE")
_COLOR_MODIFIED = QColor("#DCDCAA")


class EnvTableModel(QAbstractTableModel):
    COLUMNS = ["Name", "Value", "Type"]

    def __init__(self, variables: list[EnvVariable], parent=None):
        super().__init__(parent)
        self._all: list[EnvVariable] = variables
        self._modified: set[str] = set()

    def rowCount(self, parent=QModelIndex()) -> int:
        return len(self._all)

    def columnCount(self, parent=QModelIndex()) -> int:
        return len(self.COLUMNS)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._all):
            return None
        var = self._all[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            return [var.name, var.value, var.var_type.display_name()][col]

        if role == Qt.ItemDataRole.ForegroundRole:
            if var.name in self._modified:
                return QBrush(_COLOR_MODIFIED)
            if col == 0 and var.is_path_like:
                return QBrush(_COLOR_PATH)
            if col == 2:
                return QBrush(_COLOR_TYPE)

        if role == Qt.ItemDataRole.FontRole and col == 0:
            f = QFont()
            f.setBold(True)
            return f

        if role == Qt.ItemDataRole.ToolTipRole and col == 1:
            return var.value

        if role == Qt.ItemDataRole.UserRole:
            return var

        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.COLUMNS[section]
        return None

    def refresh(self, variables: list[EnvVariable]) -> None:
        self.beginResetModel()
        self._all = variables
        self.endResetModel()

    def get_variable(self, row: int) -> Optional[EnvVariable]:
        return self._all[row] if 0 <= row < len(self._all) else None

    def mark_modified(self, name: str) -> None:
        self._modified.add(name)
        self.layoutChanged.emit()

    def clear_modified(self) -> None:
        self._modified.clear()
        self.layoutChanged.emit()


class EnvTableView(QWidget):
    variable_selected = pyqtSignal(object)
    edit_requested = pyqtSignal(object)
    delete_requested = pyqtSignal(object)

    def __init__(self, scope: VarScope, parent=None):
        super().__init__(parent)
        self.scope = scope
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        search_row = QHBoxLayout()
        search_row.setContentsMargins(6, 6, 6, 0)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search by name or value…")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._filter)
        self.count_label = QLabel()
        self.count_label.setStyleSheet("color:#888;font-size:11px;")
        search_row.addWidget(QLabel("🔍"))
        search_row.addWidget(self.search_input)
        search_row.addWidget(self.count_label)
        layout.addLayout(search_row)

        self.model = EnvTableModel([])
        self.proxy = QSortFilterProxyModel()
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.proxy.setFilterKeyColumn(-1)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self._on_double_click)
        self.table.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(26)

        layout.addWidget(self.table)
        self._update_count()

    def refresh(self, variables: list[EnvVariable]) -> None:
        self.model.refresh(variables)
        self._update_count()

    def get_selected_variable(self) -> Optional[EnvVariable]:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        return self.model.get_variable(self.proxy.mapToSource(rows[0]).row())

    def select_variable(self, name: str) -> None:
        for row in range(self.model.rowCount()):
            var = self.model.get_variable(row)
            if var and var.name == name:
                px = self.proxy.mapFromSource(self.model.index(row, 0))
                if px.isValid():
                    self.table.selectRow(px.row())
                    self.table.scrollTo(px)
                break

    def _filter(self, text: str) -> None:
        self.proxy.setFilterFixedString(text)
        self._update_count()

    def _update_count(self) -> None:
        total = self.model.rowCount()
        shown = self.proxy.rowCount()
        self.count_label.setText(
            f"{total} variables" if total == shown else f"{shown} of {total}"
        )

    def _on_double_click(self, index: QModelIndex) -> None:
        var = self.model.get_variable(self.proxy.mapToSource(index).row())
        if var:
            self.edit_requested.emit(var)

    def _on_selection_changed(self) -> None:
        self.variable_selected.emit(self.get_selected_variable())

    def _context_menu(self, pos) -> None:
        var = self.get_selected_variable()
        menu = QMenu(self)
        if var:
            menu.addAction("✎  Edit Variable").triggered.connect(
                lambda: self.edit_requested.emit(var)
            )
            if var.is_path_like:
                menu.addAction("📁  Edit as PATH").triggered.connect(
                    lambda: self.edit_requested.emit(var)
                )
            menu.addSeparator()
            menu.addAction("📋  Copy Name").triggered.connect(
                lambda: QApplication.clipboard().setText(var.name)
            )
            menu.addAction("📋  Copy Value").triggered.connect(
                lambda: QApplication.clipboard().setText(var.value)
            )
            menu.addSeparator()
            menu.addAction("✕  Delete Variable").triggered.connect(
                lambda: self.delete_requested.emit(var)
            )
        menu.exec(self.table.mapToGlobal(pos))

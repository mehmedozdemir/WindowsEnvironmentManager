from __future__ import annotations
import os

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget,
    QListWidgetItem, QLineEdit, QLabel, QDialogButtonBox, QFileDialog, QFrame,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor

from ..core.models import EnvVariable


class _PathItem(QListWidgetItem):
    def __init__(self, path: str):
        super().__init__(path)
        self.path = path
        self._refresh_color()

    def _refresh_color(self) -> None:
        if self.path.startswith("#"):
            self.setForeground(QColor("#888888"))
            self.setToolTip("Disabled")
        elif os.path.exists(os.path.expandvars(self.path)):
            self.setForeground(QColor("#4EC9B0"))
            self.setToolTip("Path exists")
        else:
            self.setForeground(QColor("#F48771"))
            self.setToolTip(f"Not found: {self.path}")


class PathEditorDialog(QDialog):
    def __init__(self, var: EnvVariable, is_admin: bool = False, parent=None):
        super().__init__(parent)
        self.var = var
        self.setWindowTitle(f"PATH Editor — {var.name}  [{var.scope.value}]")
        self.setMinimumSize(720, 520)
        self._setup_ui()
        self._load()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)

        header = QLabel(
            f"<b>{self.var.name}</b> "
            f"<span style='color:#888'>({self.var.scope.value})</span>"
        )
        header.setStyleSheet("font-size:13px;padding:4px;")
        root.addWidget(header)

        legend = QLabel("🟢 Exists   🔴 Not found   ⚫ Disabled   Drag rows to reorder")
        legend.setStyleSheet("color:#888;font-size:11px;padding:2px 4px;")
        root.addWidget(legend)

        mid = QHBoxLayout()

        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.list.setAlternatingRowColors(True)
        self.list.currentItemChanged.connect(self._on_select)
        left.addWidget(self.list)

        entry_row = QHBoxLayout()
        self.entry_edit = QLineEdit()
        self.entry_edit.setPlaceholderText("Enter path…")
        browse_btn = QPushButton("Browse…")
        browse_btn.clicked.connect(self._browse)
        entry_row.addWidget(self.entry_edit)
        entry_row.addWidget(browse_btn)
        left.addLayout(entry_row)
        mid.addLayout(left, 1)

        btns = QVBoxLayout()
        btns.setAlignment(Qt.AlignmentFlag.AlignTop)
        btns.setSpacing(4)
        btns.addSpacing(8)

        self.add_btn = QPushButton("Add")
        self.add_btn.clicked.connect(self._add)
        self.update_btn = QPushButton("Update")
        self.update_btn.clicked.connect(self._update)
        self.update_btn.setEnabled(False)
        self.del_btn = QPushButton("Delete")
        self.del_btn.clicked.connect(self._delete)
        self.del_btn.setEnabled(False)
        self.toggle_btn = QPushButton("Disable")
        self.toggle_btn.clicked.connect(self._toggle)
        self.toggle_btn.setEnabled(False)
        self.up_btn = QPushButton("↑  Up")
        self.up_btn.clicked.connect(self._move_up)
        self.down_btn = QPushButton("↓  Down")
        self.down_btn.clicked.connect(self._move_down)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)

        for w in (self.add_btn, self.update_btn, self.del_btn, sep,
                  self.toggle_btn, self.up_btn, self.down_btn):
            btns.addWidget(w)
        btns.addStretch()

        self.stats = QLabel()
        self.stats.setStyleSheet("color:#888;font-size:10px;")
        btns.addWidget(self.stats)
        mid.addLayout(btns)
        root.addLayout(mid)

        dlg_btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        dlg_btns.accepted.connect(self.accept)
        dlg_btns.rejected.connect(self.reject)
        root.addWidget(dlg_btns)

    def _load(self) -> None:
        self.list.clear()
        for p in self.var.value.split(";"):
            p = p.strip()
            if p:
                self.list.addItem(_PathItem(p))
        self._refresh_stats()

    def _refresh_stats(self) -> None:
        n = self.list.count()
        valid = sum(
            1 for i in range(n)
            if isinstance(self.list.item(i), _PathItem)
            and not self.list.item(i).path.startswith("#")  # type: ignore[union-attr]
            and os.path.exists(os.path.expandvars(self.list.item(i).path))  # type: ignore[union-attr]
        )
        self.stats.setText(f"{n} entries, {valid} valid")

    def _on_select(self, cur, _prev) -> None:
        has = cur is not None
        self.update_btn.setEnabled(has)
        self.del_btn.setEnabled(has)
        self.toggle_btn.setEnabled(has)
        if has and isinstance(cur, _PathItem):
            self.entry_edit.setText(cur.path.lstrip("#"))
            self.toggle_btn.setText("Enable" if cur.path.startswith("#") else "Disable")

    def _add(self) -> None:
        text = self.entry_edit.text().strip()
        if text:
            self.list.addItem(_PathItem(text))
            self.entry_edit.clear()
            self._refresh_stats()

    def _update(self) -> None:
        item = self.list.currentItem()
        text = self.entry_edit.text().strip()
        if item and text:
            row = self.list.row(item)
            self.list.takeItem(row)
            new = _PathItem(text)
            self.list.insertItem(row, new)
            self.list.setCurrentItem(new)
            self._refresh_stats()

    def _delete(self) -> None:
        row = self.list.currentRow()
        if row >= 0:
            self.list.takeItem(row)
            self._refresh_stats()

    def _toggle(self) -> None:
        item = self.list.currentItem()
        if not isinstance(item, _PathItem):
            return
        row = self.list.row(item)
        new_path = item.path[1:] if item.path.startswith("#") else "#" + item.path
        new_item = _PathItem(new_path)
        self.list.takeItem(row)
        self.list.insertItem(row, new_item)
        self.list.setCurrentItem(new_item)
        self.toggle_btn.setText("Enable" if new_path.startswith("#") else "Disable")

    def _move_up(self) -> None:
        row = self.list.currentRow()
        if row > 0:
            item = self.list.takeItem(row)
            self.list.insertItem(row - 1, item)
            self.list.setCurrentRow(row - 1)

    def _move_down(self) -> None:
        row = self.list.currentRow()
        if row < self.list.count() - 1:
            item = self.list.takeItem(row)
            self.list.insertItem(row + 1, item)
            self.list.setCurrentRow(row + 1)

    def _browse(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select Directory")
        if path:
            self.entry_edit.setText(path)

    def get_value(self) -> str:
        parts = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item:
                parts.append(item.text())
        return ";".join(parts)

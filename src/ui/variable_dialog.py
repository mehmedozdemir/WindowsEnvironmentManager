from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QLineEdit, QTextEdit,
    QComboBox, QDialogButtonBox, QLabel,
)
from PyQt6.QtCore import Qt

from ..core.models import EnvVariable, VarScope, VarType


class VariableDialog(QDialog):
    def __init__(
        self,
        scope: VarScope,
        variable: EnvVariable | None = None,
        is_admin: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.scope = scope
        self._original = variable

        self.setWindowTitle(
            ("Edit" if variable else "New") + f" Variable — {scope.value}"
        )
        self.setMinimumWidth(560)
        self._setup_ui()
        if variable:
            self._populate(variable)

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        scope_note = QLabel(
            f"Scope: <b>{self.scope.value}</b>"
        )
        scope_note.setStyleSheet("padding:4px;background:#2d2d2d;border-radius:4px;")
        layout.addWidget(scope_note)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setSpacing(8)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. MY_VAR")
        form.addRow("Name:", self.name_edit)

        self.value_edit = QTextEdit()
        self.value_edit.setPlaceholderText("Variable value")
        self.value_edit.setMaximumHeight(110)
        self.value_edit.setAcceptRichText(False)
        form.addRow("Value:", self.value_edit)

        self.type_combo = QComboBox()
        for vt in VarType:
            self.type_combo.addItem(vt.display_name(), vt)
        form.addRow("Type:", self.type_combo)

        layout.addLayout(form)

        self.hint = QLabel()
        self.hint.setStyleSheet("color:#888;font-size:11px;padding:2px;")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.name_edit.textChanged.connect(self._update_hint)
        self.type_combo.currentIndexChanged.connect(self._update_hint)
        self._update_hint()

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.button(QDialogButtonBox.StandardButton.Ok).setText("Save")
        btns.accepted.connect(self._accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _populate(self, var: EnvVariable) -> None:
        self.name_edit.setText(var.name)
        self.value_edit.setPlainText(var.value)
        idx = self.type_combo.findData(var.var_type)
        if idx >= 0:
            self.type_combo.setCurrentIndex(idx)

    def _update_hint(self) -> None:
        vtype: VarType = self.type_combo.currentData()
        hints = []
        if vtype == VarType.EXPAND_SZ:
            hints.append("Use %VARIABLE% syntax for references (e.g. %SystemRoot%\\System32)")
        if self.name_edit.text().upper() in ("PATH", "PATHEXT", "PSMODULEPATH"):
            hints.append("💡 Use the PATH editor (double-click or toolbar) for easier management")
        self.hint.setText("  ".join(hints))

    def _accept(self) -> None:
        if not self.name_edit.text().strip():
            self.name_edit.setStyleSheet("border:1px solid #F48771;")
            self.name_edit.setFocus()
            return
        self.name_edit.setStyleSheet("")
        self.accept()

    def get_variable(self) -> EnvVariable:
        return EnvVariable(
            name=self.name_edit.text().strip(),
            value=self.value_edit.toPlainText(),
            scope=self.scope,
            var_type=self.type_combo.currentData(),
        )

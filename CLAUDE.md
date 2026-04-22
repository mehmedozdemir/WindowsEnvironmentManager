# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Setup & Running

```bash
pip install -r requirements.txt
python main.py
```

The app is Windows-only — it uses `winreg` and `ctypes.windll` directly; there is no cross-platform shim.

There are no automated tests or lint configuration. To do a quick syntax check across all source files:

```bash
python -c "import ast, pathlib; [ast.parse(p.read_text(encoding='utf-8')) for p in pathlib.Path('src').rglob('*.py')]"
```

## Architecture

```
main.py                   Entry point — creates QApplication and MainWindow
src/
  core/
    models.py             EnvVariable, Profile, VarScope (USER/SYSTEM), VarType (REG_SZ/EXPAND_SZ/MULTI_SZ)
    env_manager.py        Registry read/write via winreg; broadcast WM_SETTINGCHANGE after changes
    profile_manager.py    Save/load profiles as JSON under ~/.wem/profiles/
  ui/
    main_window.py        MainWindow: toolbar, menus, tab widget, status bar; _Loader QThread for async load
    env_table.py          EnvTableModel (QAbstractTableModel) + EnvTableView widget (search + QTableView + proxy)
    path_editor.py        PathEditorDialog — visual list editor for PATH-like vars; drag-reorder, disable (#prefix), browse
    variable_dialog.py    VariableDialog — add/edit a single variable (name, value, type)
    profile_panel.py      ProfilePanel — left dock; save/apply/import/export profiles
  utils/                  Reserved package (currently empty); intended for future shared helpers
```

### Key data flow

1. `MainWindow._load()` spawns `_Loader` thread → emits `loaded(user_vars, system_vars)`.
2. Each `EnvTableView` wraps `EnvTableModel` behind a `QSortFilterProxyModel` for search.
3. Edits go through `MainWindow._persist()` → `EnvManager.set_variable()` → `broadcast_changes()` → reload.
4. PATH-like variables (`PATH`, `PATHEXT`, `PSMODULEPATH`) open `PathEditorDialog` instead of `VariableDialog`.

### Registry paths

| Scope  | Root                  | Key                                                             |
|--------|-----------------------|-----------------------------------------------------------------|
| User   | HKEY_CURRENT_USER     | `Environment`                                                   |
| System | HKEY_LOCAL_MACHINE    | `SYSTEM\CurrentControlSet\Control\Session Manager\Environment`  |

System variables require Administrator privileges. The app prompts to re-launch elevated via `ShellExecuteW` with `"runas"`.

### PATH disable convention

`PathEditorDialog` marks disabled entries by prepending `#` to the path string (e.g. `#C:\old\bin`). These are stored verbatim in the registry value; Windows silently ignores them because no such path exists. Re-enabling strips the `#`. Do not change this to a separate storage mechanism without updating `_PathItem._refresh_color()` and `_toggle()`.

### Profiles

Stored as JSON files in `~/.wem/profiles/`. Each file contains a serialised `Profile` dict with a `variables` list. `ProfileManager` handles all I/O; filenames are sanitised versions of the profile name.

## Extending

- Add a new dialog: subclass `QDialog`, follow `VariableDialog` pattern.
- Add a new registry-backed feature: add methods to `EnvManager`; always call `broadcast_changes()` after writes.
- Dark theme is an inline QSS string `_STYLE` in `main_window.py`.

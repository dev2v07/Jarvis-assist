"""Composer «+» → «ИНСТРУМЕНТЫ И ИНТЕГРАЦИИ» dialogs.

* Контроль ПК / Контроль браузера: the commands Jarvis really executes
  (backend ``app_command_service``), so the user knows what to say or type.
* Подключение к Figma: live MCP status from ``GET /figma/status``.
* Плагины: list from ``GET /plugins`` with on/off switches.
Network calls go through the owner's ``_run_network_operation`` so the GUI
thread never blocks.
"""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

PC_COMMANDS = (
    "«Открой телеграм» / «закрой телеграм»",
    "«Найди окно дискорд», «переключись на хром»",
    "«Сверни телеграм», «сверни все окна», «разверни хром»",
    "«Хром на весь экран», «переведи браузер в оконный режим»",
    "«Напиши в блокнот: текст» (без отправки)",
    "«Сделай скриншот» → «Выполнено, сэр» и папка со снимком",
    "«Выключи звук», «громкость 30», «диспетчер задач»",
)
BROWSER_COMMANDS = (
    "«Открой сайт youtube.com»",
    "«Найди в интернете рецепт борща», «загугли погоду»",
    "«Новая вкладка», «закрой вкладку», «обнови страницу»",
    "«Назад в браузере», «вперёд в браузере»",
    "«Хром на весь экран» / «оконный режим»",
)
FIGMA_HELP = (
    "Откройте Figma Desktop → Preferences → «Enable Dev Mode MCP Server».",
    "Команды: «фигма статус», «что выделено в фигме», «скриншот из фигмы».",
)


def _dialog(owner, title):
    dialog = QDialog(owner)
    dialog.setWindowTitle(title)
    dialog.setModal(False)
    dialog.resize(440, 360)
    dialog.setStyleSheet(owner.dialog_stylesheet())
    layout = QVBoxLayout(dialog)
    heading = QLabel(title)
    heading.setObjectName("settingsTitle")
    layout.addWidget(heading)
    return dialog, layout


def _hint(text):
    label = QLabel(text)
    label.setObjectName("settingsHint")
    label.setWordWrap(True)
    return label


def _finish(owner, dialog, layout):
    layout.addStretch(1)
    close_button = QPushButton("ЗАКРЫТЬ")
    close_button.clicked.connect(dialog.close)
    layout.addWidget(close_button)
    dialog.show()
    owner._panel_dialog = dialog


def show_composer_tool(owner, tool):
    if tool == "control_windows":
        dialog, layout = _dialog(owner, "КОНТРОЛЬ ПК")
        layout.addWidget(_hint("Скажите в Voice Mode или напишите в чат:"))
        for item in PC_COMMANDS:
            layout.addWidget(_hint(f"• {item}"))
        _finish(owner, dialog, layout)
    elif tool == "browser":
        dialog, layout = _dialog(owner, "КОНТРОЛЬ БРАУЗЕРА")
        layout.addWidget(_hint("Сайты открываются в вашем обычном браузере:"))
        for item in BROWSER_COMMANDS:
            layout.addWidget(_hint(f"• {item}"))
        _finish(owner, dialog, layout)
    elif tool == "figma":
        show_figma_dialog(owner)
    elif tool == "plugins":
        show_plugins_dialog(owner)
    else:
        owner.show_panel_dialog("ИНСТРУМЕНТЫ", ["Инструмент недоступен"])


def show_figma_dialog(owner):
    dialog, layout = _dialog(owner, "FIGMA (MCP)")
    status = _hint("Проверяю подключение…")
    layout.addWidget(status)
    for item in FIGMA_HELP:
        layout.addWidget(_hint(f"• {item}"))
    retry = QPushButton("ПРОВЕРИТЬ СНОВА")
    layout.addWidget(retry)

    def done(data):
        if data.get("connected"):
            tools = ", ".join(data.get("tools") or []) or "—"
            status.setText(f"Подключено: {data.get('server') or 'Figma'}.\nИнструменты: {tools}")
        else:
            status.setText(f"Не подключено. {data.get('error') or ''}".strip())

    def failed(message):
        status.setText(f"Backend недоступен: {message}")

    def check():
        status.setText("Проверяю подключение…")
        owner._run_network_operation("figma-status", done, failed)

    retry.clicked.connect(check)
    _finish(owner, dialog, layout)
    check()


def show_plugins_dialog(owner):
    dialog, layout = _dialog(owner, "ПЛАГИНЫ")
    status = _hint("Загружаю список…")
    layout.addWidget(status)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    host = QWidget()
    rows = QVBoxLayout(host)
    rows.setAlignment(Qt.AlignmentFlag.AlignTop)
    scroll.setWidget(host)
    # QScrollArea paints a light Windows palette by default; keep the dialog's
    # dark glass look (same fix as the Settings scroll area).
    host.setAutoFillBackground(False)
    scroll.viewport().setAutoFillBackground(False)
    host.setStyleSheet("background: transparent;")
    scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    layout.addWidget(scroll, 1)
    folder_button = QPushButton("ОТКРЫТЬ ПАПКУ ПЛАГИНОВ")
    folder_button.setEnabled(False)
    layout.addWidget(folder_button)
    state = {"folder": ""}

    def open_folder():
        if state["folder"]:
            os.makedirs(state["folder"], exist_ok=True)
            os.startfile(state["folder"])

    folder_button.clicked.connect(open_folder)

    def toggled(plugin_id, check, enabled):
        check.setEnabled(False)

        def ok(_data):
            check.setEnabled(True)

        def fail(message):
            check.blockSignals(True)
            check.setChecked(not enabled)
            check.blockSignals(False)
            check.setEnabled(True)
            status.setText(f"Не удалось переключить: {message}")

        owner._run_network_operation(
            "plugin-toggle", ok, fail, params={"id": plugin_id, "enabled": enabled}
        )

    def loaded(data):
        state["folder"] = str(data.get("folder") or "")
        folder_button.setEnabled(bool(state["folder"]))
        plugins = data.get("plugins") or []
        status.setText(
            f"Папка: {state['folder']}" if plugins else
            f"Плагинов нет. Положите .py файл в папку {state['folder']}"
        )
        for plugin in plugins:
            check = QCheckBox(str(plugin.get("name") or plugin.get("id")))
            check.setChecked(bool(plugin.get("enabled")))
            rows.addWidget(check)
            details = plugin.get("error") and f"Ошибка: {plugin['error']}" or (
                f"{plugin.get('description') or ''} ({plugin.get('file')})"
            )
            rows.addWidget(_hint(details))
            if plugin.get("error"):
                check.setEnabled(False)
            check.toggled.connect(
                lambda enabled, pid=plugin.get("id"), box=check: toggled(pid, box, enabled)
            )

    def failed(message):
        status.setText(f"Backend недоступен: {message}")

    _finish(owner, dialog, layout)
    owner._run_network_operation("plugins", loaded, failed)

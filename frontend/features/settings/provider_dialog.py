"""AI provider/model settings dialog."""

from __future__ import annotations

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app import network


class AIProviderDialog(QDialog):
    def __init__(self, owner, provider_id=None):
        super().__init__(owner)
        self.owner = owner
        self.initial_provider = str(provider_id or "").strip().lower()
        self._provider_jobs = []
        self.setWindowTitle("AI-ПРОВАЙДЕРЫ И МОДЕЛИ")
        # One shared geometry for every provider: the dialog keeps its size no
        # matter how long the model catalogue text is.
        self.setMinimumSize(560, 430)
        self.resize(680, 500)
        self.setModal(False)
        self.setAttribute(Qt.WA_TranslucentBackground, owner.visual_settings["transparent_background"])
        self.setWindowOpacity(owner.visual_settings["window_opacity"] / 100.0)
        self.setStyleSheet(owner.dialog_stylesheet())
        root = QVBoxLayout(self)
        title = QLabel("ПРОВАЙДЕРЫ И МОДЕЛИ AI")
        title.setObjectName("settingsTitle")
        root.addWidget(title)
        form = QFormLayout()
        self.provider = QComboBox()
        self.provider.addItems(["ollama", "openai", "openai_compatible", "codex", "claude", "freellmapi"])
        self.provider.setCurrentText("ollama")
        self.base = QLineEdit("http://127.0.0.1:11434")
        self.model = QComboBox()
        self.model.setEditable(False)
        self.model.setEnabled(False)
        self.model.setPlaceholderText("Сначала получите список моделей")
        # Long provider ids must be elided inside the dialog, never widen it.
        self.model.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.model.setMinimumContentsLength(26)
        self.model.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        form.addRow("Провайдер", self.provider)
        form.addRow("Base URL", self.base)
        form.addRow("Модель", self.model)
        form.addRow("API key", self.key)
        root.addLayout(form)
        self.status = QLabel("Получение текущей конфигурации…")
        self.status.setObjectName("settingsHint")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(34)
        self.status.setMaximumHeight(62)
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        root.addWidget(self.status)
        actions = QHBoxLayout()
        models = QPushButton("ПОЛУЧИТЬ МОДЕЛИ")
        models.clicked.connect(self.fetch_models)
        test = QPushButton("ПРОВЕРИТЬ")
        test.clicked.connect(self.test_provider)
        save = QPushButton("СОХРАНИТЬ")
        save.clicked.connect(self.save_provider)
        save.setEnabled(False)
        self.save_button = save
        for button in (models, test, save):
            actions.addWidget(button)
        root.addLayout(actions)
        self.provider.currentTextChanged.connect(self.update_defaults)
        # Own the one-shot timer so destroying the dialog also cancels the
        # deferred load; a static singleShot could call into a deleted C++
        # dialog during a later event-loop turn.
        self._load_timer = QTimer(self)
        self._load_timer.setSingleShot(True)
        self._load_timer.timeout.connect(self.load_current)
        self._load_timer.start(0)

    def _run_provider_operation(self, operation, *, payload=None, params=None, callback=None):
        """Keep provider I/O off the Qt GUI thread."""
        network.start_network_operation(
            self,
            operation,
            callback,
            self._provider_operation_failed,
            self._provider_jobs,
            payload=payload,
            params=params,
        )

    def _provider_operation_failed(self, error):
        """Never let a failed config load leave the dialog on the Ollama default."""
        self._config_loaded = False
        self.save_button.setEnabled(False)
        self.status.setText(f"Операция не выполнена: {str(error)[:200]}")

    def load_current(self):
        self.status.setText("Загрузка конфигурации…")
        self._run_provider_operation("load", callback=self._apply_current_config)

    def _apply_current_config(self, data):
        provider = self.initial_provider or data.get("provider", "ollama")
        self.provider.setCurrentText(provider)
        config = data.get("config", {})
        fields = {
            "ollama": ("HEL_OLLAMA_BASE_URL", "HEL_OLLAMA_MODEL", ""),
            "openai": ("HEL_OPENAI_BASE_URL", "HEL_OPENAI_MODEL", "HEL_OPENAI_API_KEY"),
            "openai_compatible": ("HEL_OPENAI_BASE_URL", "HEL_OPENAI_MODEL", "HEL_OPENAI_API_KEY"),
            "codex": ("HEL_CODEX_BASE_URL", "HEL_CODEX_MODEL", "HEL_CODEX_API_KEY"),
            "claude": ("HEL_ANTHROPIC_BASE_URL", "HEL_ANTHROPIC_MODEL", "HEL_ANTHROPIC_API_KEY"),
            "freellmapi": ("HEL_FREELLMAPI_BASE_URL", "HEL_FREELLMAPI_MODEL", "HEL_FREELLMAPI_API_KEY"),
        }
        base_key, model_key, secret_key = fields.get(provider, fields["ollama"])
        self.base.setText(str(config.get(base_key) or ""))
        self.base.setPlaceholderText(
            "http://127.0.0.1:31415/v1" if provider == "freellmapi" else ""
        )
        selected_model = str(config.get(model_key) or "").strip()
        self._set_model_choices([selected_model] if selected_model else [], selected_model)
        self._config_loaded = True
        self.save_button.setEnabled(True)
        self.key.clear()
        self.key.setEnabled(bool(secret_key))
        if secret_key and config.get(secret_key):
            self.key.setPlaceholderText("Сохранённый ключ скрыт; пустое поле его сохранит")
        self.status.setText("Конфигурация загружена. Секреты скрыты.")
        QTimer.singleShot(0, self.fetch_models)

    def _set_model_choices(self, models, selected_model=""):
        """Populate a read-only selector while preserving the saved choice."""
        selected_model = str(selected_model or "").strip()
        options = []
        for model in models:
            model = str(model or "").strip()
            if model and model not in options:
                options.append(model)
        if selected_model and selected_model not in options:
            options.insert(0, selected_model)
        self.model.blockSignals(True)
        try:
            self.model.clear()
            self.model.addItems(options)
            if selected_model:
                index = self.model.findText(selected_model)
                if index >= 0:
                    self.model.setCurrentIndex(index)
            self.model.setEnabled(bool(options))
        finally:
            self.model.blockSignals(False)

    def update_defaults(self, provider):
        defaults = {
            "ollama": ("http://127.0.0.1:11434", "qwen3:8b"),
            "claude": ("https://api.anthropic.com/v1", ""),
            "deepseek": ("https://api.deepseek.com", ""),
            "openai": ("https://api.openai.com/v1", ""),
            "openai_compatible": ("", ""),
            "freellmapi": ("", "AUTO"),
        }
        base_url, default_model = defaults.get(provider, ("", ""))
        self.base.setText(base_url)
        # Show the local FreeLLMAPI address as a hint only; other providers keep
        # their existing defaults untouched.
        self.base.setPlaceholderText(
            "http://127.0.0.1:31415/v1" if provider == "freellmapi" else ""
        )
        self._set_model_choices([default_model] if default_model else [], default_model)
        if getattr(self, "_config_loaded", False):
            QTimer.singleShot(0, self.fetch_models)

    def payload(self):
        key = self.key.text().strip()
        provider = self.provider.currentText().strip().lower()
        value = self.model.currentText().strip()
        base_url = self.base.text().strip()
        payload = {"provider": provider}
        # Jarvis keeps exactly one active provider.  Saving a profile must also
        # rewrite the enabled list, otherwise backend and UI diverge and the
        # panel shows two providers switched on.
        payload["enabled_providers"] = [provider]
        fields = {
            "ollama": ("ollama_base_url", "ollama_model", None),
            "openai": ("openai_base_url", "openai_model", "openai_api_key"),
            "openai_compatible": ("openai_base_url", "openai_model", "openai_api_key"),
            "codex": ("codex_base_url", "codex_model", "codex_api_key"),
            "claude": ("claude_base_url", "claude_model", "claude_api_key"),
            "freellmapi": ("freellmapi_base_url", "freellmapi_model", "freellmapi_api_key"),
        }
        base_key, model_key, secret_key = fields.get(provider, fields["ollama"])
        payload[base_key] = base_url
        payload[model_key] = value
        if secret_key and key:
            payload[secret_key] = key
        return payload

    def fetch_models(self):
        if not self.isVisible():
            # The dialog may close while the deferred fetch is still queued.
            return
        self.status.setText("Получение списка моделей…")
        self._run_provider_operation(
            "models",
            params={"provider": self.provider.currentText(), "base_url": self.base.text().strip(), "api_key": self.key.text().strip()},
            callback=self._apply_models,
        )

    def _apply_models(self, data):
        raw = data.get("models") if isinstance(data, dict) else None
        models = [str(item) for item in raw] if isinstance(raw, list) else []
        if models:
            selected_model = self.model.currentText().strip()
            self._set_model_choices(models, selected_model)
            self.status.setText("Модели получены: " + network.short_model_list(models))
        else:
            message = (
                str(data.get("message") or "Модели не найдены.")
                if isinstance(data, dict)
                else "Некорректный ответ каталога моделей."
            )
            self.status.setText(message[:200])

    def test_provider(self):
        self.status.setText("Проверка подключения…")
        self._run_provider_operation(
            "test",
            payload=self.payload(),
            callback=lambda data: self.status.setText(data.get("message", "Проверка завершена.")),
        )

    def _apply_saved_provider(self, data):
        self._apply_current_config(data)
        selected_model = self.model.currentText().strip() or "не выбрана"
        self.status.setText(f"Конфигурация сохранена. Активная модель: {selected_model}.")
        # Close on success; the panel reloads from the returned bundle.
        self.accept()

    def save_provider(self):
        if not getattr(self, "_config_loaded", False):
            self.status.setText(
                "Конфигурация не загружена. Сохранение отключено, чтобы не активировать Ollama по умолчанию."
            )
            return
        self.status.setText("Сохранение конфигурации…")
        self._run_provider_operation(
            "save",
            payload=self.payload(),
            callback=self._apply_saved_provider,
        )

"""Settings section."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.paths import BASE_DIR




def build_ai_section(
    owner, *, start_network_operation, short_model_list, ProviderSwitch, AIProviderDialog, _ui_trace,
):
    def ai_inline(layout, _edits, _actions=None):
        """Figma's provider panel backed by the existing LLM settings API."""
        provider_specs = (
            ("ollama", "Ollama", "ollama.png", "ollama"),
            ("openai", "OpenAI", "openai.png", "openai"),
            ("codex", "Codex", "codex.png", "codex"),
            ("claude", "Claude", "claude.png", "claude"),
            ("freellmapi", "FreeLLMAPI", "freellmapi.png", "freellmapi"),
            ("openai_compatible", "Подключить свою модель", "custom.png", "openai"),
        )
        labels = {key: label for key, label, _asset, _prefix in provider_specs}
        defaults = {
            "ollama": ("http://127.0.0.1:11434", "qwen3:4b"),
            "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
            "codex": ("", ""),
            "claude": ("https://api.anthropic.com/v1", ""),
            "freellmapi": ("", ""),
            "openai_compatible": ("", ""),
        }
        profiles = {}
        enabled = set()
        active = {"value": "ollama"}
        provider_state = {"loaded": False, "pending": False, "dirty": False, "backend_active": "", "backend_enabled": set()}
        cards = {}
        provider_jobs = []
        status = QLabel("Загрузка профилей…")
        status.setObjectName("settingsHint")
        status.setWordWrap(True)
        status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        panel = QFrame()
        panel.setObjectName("providerModelsPanel")
        # 840x760 is the Figma reference size, not a window minimum.  The
        # panel must shrink when embedded beside the settings navigation;
        # otherwise the shell's fixed 1280x850 size is rejected by Qt.
        panel.setMinimumSize(0, 0)
        panel.setMaximumWidth(960)
        panel.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(22, 24, 22, 20)
        panel_layout.setSpacing(0)

        header = QHBoxLayout()
        header.setSpacing(10)
        title_box = QVBoxLayout()
        title = QLabel("ПРОВАЙДЕРЫ И МОДЕЛИ AI")
        title.setObjectName("providerModelsTitle")
        subtitle = QLabel("Отдельные профили провайдеров с выбором активного")
        subtitle.setObjectName("providerModelsSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)
        saved = QPushButton("SAVED")
        saved.setObjectName("providerSaved")
        saved.setFixedSize(86, 38)
        saved.setEnabled(False)
        header.addWidget(saved, 0, Qt.AlignmentFlag.AlignTop)
        panel_layout.addLayout(header)
        panel_layout.addSpacing(28)

        def profile_for(provider_id):
            base, model = defaults.get(provider_id, ("", ""))
            return profiles.setdefault(provider_id, {
                "base_url": base, "model": model, "api_key_masked": "",
                "active": False, "enabled": provider_id in enabled,
            })

        def provider_payload(provider_id=None):
            provider_id = provider_id or active["value"]
            payload = {"provider": provider_id, "enabled_providers": sorted(enabled)}
            for key, _label, _asset, prefix in provider_specs:
                value = profile_for(key)
                payload[f"{prefix}_base_url"] = str(value.get("base_url") or "").strip()
                payload[f"{prefix}_model"] = str(value.get("model") or "").strip()
            return payload

        def run_operation(operation, payload=None, params=None, callback=None):
            start_network_operation(
                panel,
                operation,
                callback,
                lambda error: operation_failed(operation, error),
                provider_jobs,
                payload=payload,
                params=params,
            )
            if operation == "load":
                QTimer.singleShot(
                    10000,
                    lambda: status.setText(
                        "Не удалось загрузить профили: backend не ответил вовремя."
                        if status.text().startswith("Загрузка профилей") else status.text()
                    ),
                )

        def mark_saved(text="SAVED"):
            provider_state["dirty"] = False
            saved.setText(text)
            saved.setEnabled(False)

        def mark_dirty():
            if provider_state["loaded"] and not provider_state["pending"]:
                provider_state["dirty"] = True
                saved.setText("SAVE")
                saved.setEnabled(True)

        def operation_failed(operation, error):
            if operation == "save":
                provider_state["pending"] = False
                for card in cards.values():
                    card["toggle"].setEnabled(True)
                mark_saved("RETRY")
                # The backend refused the switch: restore the state it last
                # reported instead of showing a provider that is not active.
                backend_active = str(provider_state.get("backend_active") or "")
                if backend_active in cards:
                    active["value"] = backend_active
                    enabled.clear()
                    enabled.update(
                        provider_id
                        for provider_id in (provider_state.get("backend_enabled") or set())
                        if provider_id in cards
                    )
                    enabled.add(backend_active)
                    for key in cards:
                        update_card(key)
            status.setText(f"Операция не выполнена: {error}")

        def update_card(provider_id):
            card = cards.get(provider_id)
            if not card:
                return
            value = profile_for(provider_id)
            profile_status = value.get("status") or {}
            model_text = str(value.get("model") or "").strip()
            if not profile_status.get("ok"):
                model_text = "Не настроен"
            elif not model_text:
                model_text = str(profile_status.get("model") or "Профиль настроен")
            if not model_text:
                model_text = "Не настроен"
            from features import edition

            if not edition.allows_provider(provider_id):
                model_text = f"{edition.LOCK} Jarvis PRO"
            card["model"].setText(model_text)
            card["toggle"].blockSignals(True)
            card["toggle"].setChecked(provider_id in enabled)
            card["toggle"].blockSignals(False)
            border = owner.accent_hex if provider_id == active["value"] else "rgba(166,242,242,33)"
            card["frame"].setStyleSheet(
                "QFrame#providerModelCard {"
                "background:rgba(0,0,0,61);"
                f"border:1px solid {border};"
                "border-radius:13px;}"
            )

        def provider_block_reason(provider_id):
            """Explain why a provider cannot become active, without switching it."""

            from features import edition

            if not edition.allows_provider(provider_id):
                return f"{edition.LOCK} {labels[provider_id]} доступен в Jarvis PRO. {edition.UPGRADE_HINT}"
            profile_status = profile_for(provider_id).get("status") or {}
            if not profile_status.get("implemented", True):
                return f"Провайдер {labels[provider_id]} не реализован в этой сборке."
            if not profile_status.get("ok"):
                missing = ", ".join(profile_status.get("missing") or []) or "конфигурация"
                return f"Провайдер {labels[provider_id]} не настроен: {missing}."
            return ""

        def select_active(provider_id):
            if not provider_state["loaded"] or provider_state["pending"]:
                return
            reason = provider_block_reason(provider_id)
            if reason:
                status.setText(reason)
                return
            if provider_id != active["value"]:
                active["value"] = provider_id
                enabled.clear()
                enabled.add(provider_id)
                for key in cards:
                    update_card(key)
                mark_dirty()

        def save_state(provider_id=None, callback=None):
            if not provider_state["loaded"] or provider_state["pending"] or not provider_state["dirty"]:
                return
            provider_id = provider_id or active["value"]
            payload = provider_payload(provider_id)
            payload["enabled_providers"] = [provider_id]
            saved.setText("SAVING…")
            provider_state["pending"] = True
            for card in cards.values():
                card["toggle"].setEnabled(False)
            status.setText(f"Сохраняю {labels[provider_id]}…")
            def saved_state(data):
                load_data(data)
                active_label = labels[active["value"]]
                status.setText(f"Активный провайдер: {active_label}. Сохранено в backend.")
                if callback:
                    callback(data)
                # The stored configuration is valid at this point; still show
                # whether the service itself answers right now.
                run_operation(
                    "test",
                    payload=provider_payload(active["value"]),
                    callback=lambda result: status.setText(
                        f"Активный провайдер: {active_label}. "
                        + (
                            "Сервер доступен."
                            if result.get("ok")
                            else "Сервер недоступен: "
                            + str(
                                result.get("message")
                                or result.get("error_code")
                                or "нет ответа"
                            )
                        )
                    ),
                )
            run_operation("save", payload=payload, callback=saved_state)

        def toggle_provider(provider_id, checked):
            card_toggle = cards[provider_id]["toggle"]
            if not provider_state["loaded"] or provider_state["pending"]:
                return
            if not checked and provider_id == active["value"]:
                card_toggle.blockSignals(True)
                card_toggle.setChecked(True)
                card_toggle.blockSignals(False)
                status.setText("Нельзя отключить единственный активный профиль. Включите другой.")
                return
            if checked:
                reason = provider_block_reason(provider_id)
                if reason:
                    card_toggle.blockSignals(True)
                    card_toggle.setChecked(False)
                    card_toggle.blockSignals(False)
                    status.setText(reason)
                    return
                active["value"] = provider_id
                enabled.clear()
                enabled.add(provider_id)
                for key in cards:
                    update_card(key)
                mark_dirty()
            else:
                card_toggle.blockSignals(True)
                card_toggle.setChecked(True)
                card_toggle.blockSignals(False)
                status.setText("Оставьте активный профиль включённым или включите другой.")

        def configure(provider_id):
            dialog = AIProviderDialog(owner, provider_id)
            dialog.setWindowTitle(f"НАСТРОЙКА — {labels[provider_id].upper()}")
            dialog.finished.connect(lambda _code: run_operation("load", callback=load_data))
            dialog.show()

        for row, (provider_id, label, asset_name, _prefix) in enumerate(provider_specs):
            frame = QFrame()
            frame.setObjectName("providerModelCard")
            frame.setProperty("active", False)
            frame.setMinimumHeight(66)
            frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            card_layout = QHBoxLayout(frame)
            card_layout.setContentsMargins(17, 7, 16, 7)
            card_layout.setSpacing(16)
            icon = QLabel()
            icon.setFixedSize(50, 50)
            pixmap = QPixmap(str(Path(BASE_DIR) / "assets" / "providers" / asset_name))
            if not pixmap.isNull():
                icon.setPixmap(pixmap.scaled(50, 50, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            else:
                icon.setText(label[:1])
            card_layout.addWidget(icon)
            text_box = QVBoxLayout()
            text_box.setSpacing(1)
            name = QLabel(label)
            name.setObjectName("providerModelName")
            model = QLabel("Не настроен")
            model.setObjectName("providerModelValue")
            text_box.addWidget(name)
            text_box.addWidget(model)
            card_layout.addLayout(text_box, 1)
            toggle = ProviderSwitch()
            toggle.setObjectName("providerModelToggle")
            toggle.setEnabled(False)
            toggle.accent_color = QColor(owner.accent_hex)
            toggle.setCursor(Qt.CursorShape.PointingHandCursor)
            toggle.toggled.connect(lambda checked, key=provider_id: toggle_provider(key, checked))
            card_layout.addWidget(toggle)
            configure_button = QPushButton("Настроить")
            configure_button.setObjectName("providerConfigure")
            configure_button.setFixedSize(84, 32)
            configure_button.clicked.connect(lambda _checked=False, key=provider_id: configure(key))
            card_layout.addWidget(configure_button)
            cards[provider_id] = {"frame": frame, "model": model, "toggle": toggle}
            frame.setCursor(Qt.CursorShape.PointingHandCursor)
            frame.mousePressEvent = lambda _event, key=provider_id: select_active(key)
            panel_layout.addWidget(frame)
            if row < len(provider_specs) - 1:
                panel_layout.addSpacing(20)

        panel_layout.addStretch(1)
        panel_layout.addWidget(status)
        panel_layout.addSpacing(10)
        actions = QHBoxLayout()
        actions.setSpacing(28)
        test_button = QPushButton("ПРОВЕРИТЬ")
        test_button.setObjectName("providerAction")
        test_button.setFixedSize(112, 34)
        models_button = QPushButton("ПОЛУЧИТЬ МОДЕЛИ")
        models_button.setObjectName("providerAction")
        models_button.setFixedSize(170, 34)
        actions.addWidget(test_button)
        actions.addWidget(models_button)
        actions.addStretch(1)
        panel_layout.addLayout(actions)
        layout.addWidget(panel, 1)

        def load_data(data):
            _ui_trace(
                "provider.ui.loaded",
                provider=data.get("provider"),
                profile_count=len(data.get("profiles", []) or []),
                panel_geometry=panel.geometry().getRect(),
            )
            profiles.clear()
            for item in data.get("profiles", []):
                provider_id = str(item.get("id") or "").strip()
                if provider_id in cards:
                    profiles[provider_id] = dict(item)
            enabled.clear()
            active["value"] = str(data.get("provider") or "ollama")
            if active["value"] not in cards:
                active["value"] = "ollama"
            # Jarvis runs one provider at a time.  Deriving the card state
            # from the backend's active provider (instead of unioning it
            # with a possibly stale enabled list) keeps exactly one ON.
            enabled.add(active["value"])
            provider_state["backend_active"] = active["value"]
            provider_state["backend_enabled"] = set(enabled)
            provider_state["loaded"] = True
            provider_state["pending"] = False
            for provider_id in cards:
                update_card(provider_id)
                cards[provider_id]["toggle"].setEnabled(True)
            status.setText("Профили загружены из backend. Состояние карточек актуально.")
            mark_saved()
            owner._sync_chat_model_from_settings(data)

        def test_all():
            provider_id = active["value"]
            status.setText(f"Проверяю {labels[provider_id]}…")
            run_operation("test", payload=provider_payload(provider_id), callback=lambda data: status.setText(str(data.get("message") or "Проверка завершена.")))

        def fetch_all_models():
            provider_id = active["value"]
            value = profile_for(provider_id)
            status.setText(f"Получаю модели {labels[provider_id]}…")
            params = {"provider": provider_id, "base_url": value.get("base_url", ""), "api_key": ""}
            def received(data):
                raw = data.get("models") if isinstance(data, dict) else None
                models = [str(item) for item in raw] if isinstance(raw, list) else []
                if models:
                    status.setText("Модели получены: " + short_model_list(models))
                else:
                    message = (
                        str(data.get("message") or "Каталог моделей не найден.")
                        if isinstance(data, dict)
                        else "Некорректный ответ каталога моделей."
                    )
                    status.setText(message[:200])
            run_operation("models", params=params, callback=received)

        test_button.clicked.connect(test_all)
        models_button.clicked.connect(fetch_all_models)
        saved.clicked.connect(save_state)
        QTimer.singleShot(0, lambda: run_operation("load", callback=load_data))

    ai_page = QWidget()
    ai_page_layout = QVBoxLayout(ai_page)
    ai_page_layout.setContentsMargins(0, 0, 0, 0)
    ai_inline(ai_page_layout, {})
    return ai_page

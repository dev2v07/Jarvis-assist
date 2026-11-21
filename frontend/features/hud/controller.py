"""HUD fallback hit-testing, panel buttons and dialog anchoring."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from app.diagnostics import ui_trace as _ui_trace
from app.paths import BASE_DIR
from jarvis_hud import JarvisHUD
from features.hud.panels import (
    HUD_BOTTOM_PANEL_BUTTONS,
    HUD_TOP_PANEL_BUTTONS,
    HUD_TOP_PANEL_FONT_SIZES,
    PANEL_ASSIGNMENT_KEYS,
    TECH_ACTION_BUTTONS,
)
from features.hud.buttons import AnimatedPanelIconButton, RotatablePanelButton, TechActionButton


class HudMixin:
    """HUD behavior mixed into JarvisUI."""

    def raise_hud_controls(self):
        """Keep HUD controls above the decorative stacked layers."""
        for button in getattr(self, "tech_action_buttons", []):
            button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            button.raise_()
        self.apply_hud_hitbox_offset()

    def apply_hud_hitbox_offset(self):
        """Keep hitboxes at the same coordinates as the rendered HUD artwork."""
        # Do not move the button widgets: their artwork is painted by the same
        # widget that receives the click, so a geometry correction would move
        # the visible button as well. The transparent-mode offset experiment is
        # intentionally disabled until a separate overlay hitbox is introduced.
        offset_y = 0
        for button in getattr(self, "tech_action_buttons", []):
            base_x = button.property("hitboxBaseX")
            base_y = button.property("hitboxBaseY")
            if base_x is not None and base_y is not None:
                button.move(int(base_x), int(base_y) + offset_y)
        for button in getattr(self, "hud_panel_button_map", {}).values():
            base_x = button.property("hitboxBaseX")
            base_y = button.property("hitboxBaseY")
            if base_x is not None and base_y is not None:
                button.move(int(base_x), int(base_y) + offset_y)
        for button in getattr(self, "hud_panel_button_map", {}).values():
            button.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
            button.raise_()

    def create_tech_action_buttons(self, parent):
        """Restore the eight clickable TECH-A image buttons from the Rainmeter skin."""
        assets_dir = os.path.join(BASE_DIR, "assets", "TECH-A")
        buttons = []

        for name, (x, y) in TECH_ACTION_BUTTONS.items():
            path = os.path.join(assets_dir, f"{name}.png")
            sprite = QPixmap(path)
            if sprite.isNull() or sprite.width() % 3:
                continue

            # TECH-A stores three horizontal states in one PNG:
            # static | hover | pressed. Do not render the complete sprite.
            frame_width = sprite.width() // 3
            static_frame = sprite.copy(0, 0, frame_width, sprite.height())
            # Rainmeter order is UP | DOWN | OVER, not UP | OVER | DOWN.
            pressed_frame = sprite.copy(frame_width, 0, frame_width, sprite.height())
            hover_frame = sprite.copy(frame_width * 2, 0, frame_width, sprite.height())

            button = TechActionButton(static_frame, hover_frame, pressed_frame, parent)
            button.setObjectName("techTool")
            hit_padding = 8
            button.setGeometry(
                x - hit_padding,
                y - hit_padding,
                frame_width + hit_padding * 2,
                sprite.height() + hit_padding * 2,
            )
            button.setProperty("hitboxBaseX", x - hit_padding)
            button.setProperty("hitboxBaseY", y - hit_padding)
            button.setToolTip(name)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, key=name: self.handle_tech_action(key))
            button.show()
            button.raise_()
            buttons.append(button)

        return buttons

    def create_hud_panel_buttons(self, parent):
        """Create the upper command labels and lower SVG command icons."""
        buttons = []
        self.hud_panel_button_map = {}
        action_map = self.widget_settings.get("actions", {})
        position_map = self.widget_settings.get("panel_positions_by_mode", {}).get(
            self.panel_calibration_profile,
            self.widget_settings.get("panel_positions", {}),
        )
        if not position_map:
            position_map = self.widget_settings.get("panel_positions", {})

        def safe_position(name, default):
            saved = position_map.get(name, {})
            try:
                x = float(saved.get("x", default[0]))
                y = float(saved.get("y", default[1]))
                # Calibration stores coordinates in the fixed 710x710 HUD.
                # Older builds could leave screen coordinates here; discard
                # those values instead of placing a button outside the ring.
                if not (0 <= x <= JarvisHUD.HUD_SIZE and 0 <= y <= JarvisHUD.HUD_SIZE):
                    raise ValueError
                angle = float(saved.get("angle", 0))
                return {"x": x, "y": y, "angle": angle}
            except (AttributeError, TypeError, ValueError):
                return {"x": default[0], "y": default[1], "angle": 0}

        for name, (x, y) in HUD_TOP_PANEL_BUTTONS.items():
            saved_position = safe_position(name, (x, y))
            x, y = saved_position.get("x", x), saved_position.get("y", y)
            button = RotatablePanelButton(name, parent)
            button.setObjectName("hudPanelTop")
            button.setProperty("actionKey", action_map.get(name, name))
            button.setProperty("panelName", name)
            button.setProperty("panelTextColor", self.text_color_hex)
            button.set_panel_angle(saved_position.get("angle", 0))
            button.set_panel_font_size(
                saved_position.get("font_size", HUD_TOP_PANEL_FONT_SIZES.get(name, 8))
            )
            visual_width = 72 if name != "FUNCTION" else 86
            hit_width, hit_height = visual_width + 18, 44
            button.setProperty("panelAnchorX", x)
            button.setProperty("panelAnchorY", y)
            button.setProperty("panelAnchorOffsetX", (hit_width - visual_width) // 2)
            button.setProperty("panelAnchorOffsetY", (hit_height - 24) // 2)
            button.setGeometry(
                x - (hit_width - visual_width) // 2,
                y - (hit_height - 24) // 2,
                hit_width,
                hit_height,
            )
            button.setProperty("hitboxBaseX", button.x())
            button.setProperty("hitboxBaseY", button.y())
            button.setCursor(Qt.PointingHandCursor)
            # These HUD controls are mouse-driven; keep Qt's keyboard focus
            # frame from adding a visible selection outline around the panel.
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if self.panel_calibration_mode:
                button.setProperty("calibrationEnabled", True)
                button.setToolTip(
                    f"{name}: перетащите мышью, колесо — наклон, Ctrl+колесо — размер текста"
                )
                button.installEventFilter(self)
                button.angleChanged.connect(lambda angle, item=button: self.save_panel_position(item))
                button.fontSizeChanged.connect(lambda size, item=button: self.save_panel_position(item))
            button.clicked.connect(lambda checked=False, item=button: self.handle_hud_panel_action(
                item.property("actionKey"), item.property("panelName")
            ))
            button.show()
            button.raise_()
            buttons.append(button)
            self.hud_panel_button_map[name] = button

        icons_dir = os.path.join(BASE_DIR, "assets", "TECH-A", "panel")
        for name, (x, y) in HUD_BOTTOM_PANEL_BUTTONS.items():
            saved_position = safe_position(name, (x, y))
            x, y = saved_position.get("x", x), saved_position.get("y", y)
            button = AnimatedPanelIconButton(parent)
            button.setObjectName("hudPanelIcon")
            button.setProperty("actionKey", action_map.get(name, name))
            button.setProperty("panelName", name)
            # Keep the artwork at the same visual center while giving the
            # lower-row controls a forgiving invisible hitbox.  The cells
            # deliberately overlap slightly; the application-level router
            # resolves an overlap by nearest center before Qt can select a
            # later decorative sibling. Calibration coordinates remain stable
            # because the anchor offsets move with the larger geometry.
            hit_width, hit_height = 84, 68
            anchor_offset_x, anchor_offset_y = 22, 18
            button.setProperty("panelAnchorX", x)
            button.setProperty("panelAnchorY", y)
            button.setProperty("panelAnchorOffsetX", anchor_offset_x)
            button.setProperty("panelAnchorOffsetY", anchor_offset_y)
            button.setGeometry(x - anchor_offset_x, y - anchor_offset_y, hit_width, hit_height)
            button.setProperty("hitboxBaseX", button.x())
            button.setProperty("hitboxBaseY", button.y())
            button.setIcon(QIcon(os.path.join(icons_dir, f"{name}.svg")))
            button.setIconSize(QSize(18, 18))
            button.setToolTip(name)
            button.setCursor(Qt.PointingHandCursor)
            # Keep the lower HUD icons free of the native focus rectangle too.
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            if self.panel_calibration_mode:
                button.setToolTip(f"{name}: перетащите мышью")
                button.installEventFilter(self)
            button.clicked.connect(lambda checked=False, item=button: self.handle_hud_panel_action(
                item.property("actionKey"), item.property("panelName")
            ))
            button.show()
            button.raise_()
            buttons.append(button)
            self.hud_panel_button_map[name] = button
        return buttons

    def handle_hud_background_release(self, event):
        """Route near-miss clicks on the HUD background to the nearest icon."""
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        point = event.position().toPoint()
        button = self._hud_panel_button_at(point)
        if button is not None:
            self.handle_hud_panel_action(
                button.property("actionKey"), button.property("panelName")
            )
            return True
        return False

    def _hud_panel_button_at(self, point, include_top=True):
        """Return the HUD button whose cell contains point.

        The artwork is drawn by transparent/decorative siblings, so a click
        can arrive on a sibling instead of the QToolButton itself.  Use a
        forgiving rectangular cell around each icon, then resolve overlaps by
        nearest center.  This keeps the hit area aligned with the visible HUD
        cells instead of relying on a small radial approximation.
        """
        candidates = []
        names = []
        if include_top:
            names.extend(HUD_TOP_PANEL_BUTTONS)
        names.extend(HUD_BOTTOM_PANEL_BUTTONS)
        for name in names:
            button = getattr(self, "hud_panel_button_map", {}).get(name)
            if button is None:
                continue
            center = button.geometry().center()
            dx = abs(center.x() - point.x())
            dy = abs(center.y() - point.y())
            if name in HUD_TOP_PANEL_BUTTONS:
                # Use the complete existing top-panel hitbox.  User-calibrated
                # labels can overlap slightly; nearest center resolves that
                # overlap without changing the visible text or coordinates.
                half_width = button.width() / 2
                half_height = button.height() / 2
            else:
                # 84x68 is the native invisible lower cell; the extra margin
                # covers the transparent outline without moving artwork.
                half_width, half_height = 48, 38
            if dx <= half_width and dy <= half_height:
                candidates.append((dx * dx + dy * dy, name, button))
        if not candidates:
            return None
        return min(candidates, key=lambda item: item[0])[2]

    def handle_hud_global_release(self, event):
        """Route a click from any decorative HUD child to its nearest panel."""
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if not self._hud_fallback_enabled():
            return False
        container = getattr(self, "hud_container", None)
        if container is None:
            return False
        global_pos = event.globalPosition().toPoint()
        local = container.mapFromGlobal(global_pos)
        if not container.rect().contains(local):
            return False
        target = QApplication.widgetAt(global_pos)
        buttons = getattr(self, "hud_panel_button_map", {})
        if target is not None and any(
            target is button or button.isAncestorOf(target) for button in buttons.values()
        ):
            return False
        button = self._hud_panel_button_at(local)
        if button is not None:
            self.handle_hud_panel_action(
                button.property("actionKey"), button.property("panelName")
            )
            return True
        return False

    def _hud_fallback_enabled(self) -> bool:
        """Limit the application-wide HUD hit-test to the actual HUD page."""
        pages = getattr(self, "pages", None)
        return pages is not None and pages.currentIndex() == 0

    def handle_hud_global_press(self, event):
        """Activate a HUD cell even when a decorative child owns the press."""
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        if not self._hud_fallback_enabled():
            return False
        container = getattr(self, "hud_container", None)
        if container is None:
            return False
        global_pos = event.globalPosition().toPoint()
        local = container.mapFromGlobal(global_pos)
        if not container.rect().contains(local):
            return False
        target = QApplication.widgetAt(global_pos)
        button = self._hud_panel_button_at(local)
        protected_children = list(getattr(self, "tech_action_buttons", []))
        protected_children.append(getattr(self, "jarvis_button", None))
        if target is not None and any(
            target is child or (child is not None and child.isAncestorOf(target))
            for child in protected_children
        ):
            return False
        # In the normal widget presentation route the whole cell before Qt's
        # child hit-test. This is important where neighboring enlarged cells
        # or calibrated top labels overlap: the nearest visual cell, rather
        # than child z-order, wins.
        if button is not None and not self.panel_calibration_mode:
            self.handle_hud_panel_action(
                button.property("actionKey"), button.property("panelName")
            )
            self._hud_fallback_pressed_button = button
            return True

        clickable_children = list(getattr(self, "hud_panel_button_map", {}).values())
        clickable_children.extend(getattr(self, "tech_action_buttons", []))
        clickable_children.append(getattr(self, "jarvis_button", None))
        if target is not None and any(
            target is child or (child is not None and child.isAncestorOf(target))
            for child in clickable_children
        ):
            return False
        if button is None:
            return False
        self.handle_hud_panel_action(
            button.property("actionKey"), button.property("panelName")
        )
        self._hud_fallback_pressed_button = button
        return True

    def ensure_full_ui(self):
        """Restore the normal Jarvis chrome before opening an application page."""
        # Settings and application pages live in the same main window as the
        # HUD.  Leaving widget_mode enabled only hides the chrome and leaves
        # the settings page looking like a transparent, non-navigable overlay.
        # Use the normal mode transition so opacity, styles and hitboxes are
        # restored together instead of duplicating only part of the change.
        _ui_trace("ensure_full_ui.begin", widget_mode=getattr(self, "widget_mode", None))
        if getattr(self, "widget_mode", False):
            self.toggle_widget_mode()
        else:
            self.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
            self.apply_styles()
        _ui_trace("ensure_full_ui.end", widget_mode=getattr(self, "widget_mode", None))

    def handle_hud_panel_action(self, name, source_key=None):
        """Route the new top/bottom HUD panel commands."""
        if name in {"CHAT", "HISTORY"}:
            self.ensure_full_ui()
        if name == "CUSTOM":
            self.open_custom_target(self.widget_settings.get("targets", {}).get(source_key, ""), source_key)
        elif name in TECH_ACTION_BUTTONS:
            self.handle_tech_action(name)
        elif name == "CHAT":
            self.menu.setCurrentRow(1)
            self.pages.setCurrentIndex(1)
        elif name == "HISTORY":
            self.menu.setCurrentRow(3)
            self.pages.setCurrentIndex(2)
            self._jump_to_settings_section("ИСТОРИЯ ЧАТОВ")
        elif name == "SET":
            self.ensure_full_ui()
            self.open_settings_section(3)
        elif name == "AGENTS":
            self.show_panel_dialog("ДОСТУПНЫЕ АГЕНТЫ", [
                "Main Agent", "Planner", "Executor", "Critic", "File",
                "Network", "Web", "Vision", "Memory", "Performance",
                "Game Coach", "Social", "Policy", "Selfcheck",
            ])
        elif name == "FUNCTION":
            self.ensure_full_ui()
            self.open_settings_section(7)
        elif name == "PROV":
            self.ensure_full_ui()
            self.open_settings_section(5)
        elif name == "MOD":
            self.ensure_full_ui()
            self.open_settings_section(5)
        elif name == "VID":
            self.toggle_widget_mode()
        elif name == "OUT":
            self.toggle_status_widget()

        self.assistant_label.setText(name)

    def show_panel_dialog(self, title, items):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.setModal(False)
        dialog.resize(360, 280)
        dialog.setAttribute(Qt.WA_TranslucentBackground, self.visual_settings["transparent_background"])
        dialog.setWindowOpacity(self.visual_settings["window_opacity"] / 100.0)
        dialog.setStyleSheet(self.dialog_stylesheet())
        layout = QVBoxLayout(dialog)
        heading = QLabel(title)
        heading.setObjectName("settingsTitle")
        layout.addWidget(heading)
        for item in items:
            label = QLabel(f"• {item}")
            label.setObjectName("settingsHint")
            layout.addWidget(label)
        close_button = QPushButton("ЗАКРЫТЬ")
        close_button.clicked.connect(dialog.close)
        layout.addWidget(close_button)
        dialog.show()
        self._panel_dialog = dialog

"""Navigation and settings-page control."""

from __future__ import annotations

import time

from PySide6.QtCore import QPoint, Qt

from app.diagnostics import ui_trace as _ui_trace


class NavigationMixin:
    """Page/section navigation mixed into JarvisUI."""

    def on_menu_row_changed(self, row):
        _ui_trace(
            "menu.row_changed.begin",
            row=row,
            widget_mode=getattr(self, "widget_mode", None),
            pages_index=self.pages.currentIndex() if hasattr(self, "pages") else None,
        )
        self._stop_voice_mode_for_navigation("смене раздела")
        if row != 1 and hasattr(self, "chat_view"):
            self.chat_view.page().runJavaScript(
                "window.stopPolling && window.stopPolling();"
            )
        if row == 1 and hasattr(self, "create_new_chat"):
            # A mouse click emits currentRowChanged and itemClicked.  Remember
            # this timestamp so the shared handler does not create two chats.
            self._last_new_chat_row_change = time.monotonic()
            self.create_new_chat()
            self.set_settings_header_visible(False)
            _ui_trace("menu.row_changed.end", row=row, result="chat")
            return
        if row == 2:
            _ui_trace("menu.row_changed.before_devices")
            self.ensure_full_ui()
            self.pages.setCurrentIndex(3)
            self.set_settings_header_visible(False)
            _ui_trace("menu.row_changed.end", row=row, result="devices")
            return
        if row == 3:
            _ui_trace("menu.row_changed.before_settings_ensure")
            self.ensure_full_ui()
        _ui_trace("menu.row_changed.before_page", target=2 if row == 3 else row)
        self.pages.setCurrentIndex(2 if row == 3 else row)
        self.set_settings_header_visible(row == 3)
        _ui_trace(
            "menu.row_changed.end",
            row=row,
            result="settings" if row == 3 else "page",
            pages_index=self.pages.currentIndex(),
        )

    def on_menu_item_clicked(self, item):
        """Create another chat when the already-selected New Chat row is clicked."""
        if not hasattr(self, "menu"):
            return
        if self.menu.row(item) != 1 or not hasattr(self, "create_new_chat"):
            return
        last = float(getattr(self, "_last_new_chat_row_change", 0.0) or 0.0)
        if time.monotonic() - last < 0.5:
            return
        self._last_new_chat_row_change = time.monotonic()
        self.create_new_chat()
        self.set_settings_header_visible(False)

    def set_settings_header_visible(self, visible):
        """Keep the absolute settings labels in sync with the active page."""
        if not hasattr(self, "settings_title_widget"):
            return
        for widget in (
            self.settings_title_widget,
            self.settings_subtitle_widget,
            self.settings_hub_hint_widget,
        ):
            widget.setVisible(bool(visible))
        if visible:
            self.position_settings_header()

    def open_settings_section(self, index):
        # Settings are a full application page.  Opening them from the HUD
        # must leave transparent widget mode first; otherwise the page is
        # rendered on top of the compact overlay with no normal chrome.
        _ui_trace("settings.open.begin", section=index, widget_mode=getattr(self, "widget_mode", None))
        self.ensure_full_ui()
        _ui_trace("settings.open.after_ensure", widget_mode=getattr(self, "widget_mode", None))
        self.menu.setCurrentRow(3)
        _ui_trace("settings.open.after_menu", pages_index=self.pages.currentIndex())
        if hasattr(self, "settings_nav"):
            self.settings_nav.setCurrentRow(index)
        _ui_trace(
            "settings.open.end",
            section=index,
            settings_index=self.settings_nav.currentRow() if hasattr(self, "settings_nav") else None,
        )

    def _jump_to_settings_section(self, title):
        """Navigate quick links by section text, not fragile numeric indexes."""
        if not hasattr(self, "settings_nav"):
            return
        wanted = str(title).casefold()
        for row in range(self.settings_nav.count()):
            if self.settings_nav.item(row).text().strip().casefold() == wanted:
                self.open_settings_section(row)
                return

    def position_settings_header(self):
        """Place the three settings labels above the cards, aligned with the logo row."""
        if not hasattr(self, "settings_page_widget") or not hasattr(self, "settings_title_widget"):
            return
        host = getattr(self, "settings_header_host", None)
        if host is None:
            return
        origin = self.settings_page_widget.mapTo(host, QPoint(0, 0))
        x = origin.x() + 9
        self.settings_title_widget.setGeometry(x, 19, 600, 42)
        self.settings_subtitle_widget.setGeometry(x, 61, 600, 24)
        self.settings_hub_hint_widget.setGeometry(x, 85, 850, 24)
        for widget in (
            self.settings_title_widget,
            self.settings_subtitle_widget,
            self.settings_hub_hint_widget,
        ):
            widget.raise_()

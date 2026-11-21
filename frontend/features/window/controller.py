"""Application-wide HUD/chat event routing."""

from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtWidgets import QApplication, QWidget

from app.diagnostics import ui_trace as _ui_trace


def handle_event_filter(owner, obj, event):
    if (event.type() == QEvent.Type.MouseButtonPress
            and os.getenv("JARVIS_UI_TRACE")
            and obj is owner.windowHandle()):
        global_pos = event.globalPosition().toPoint()
        hit = QApplication.widgetAt(global_pos)

        def global_bounds(widget):
            if widget is None:
                return None
            origin = widget.mapToGlobal(QPoint(0, 0))
            return (origin.x(), origin.y(), widget.width(), widget.height())

        hit_path = []
        node = hit
        while node is not None and len(hit_path) < 6:
            hit_path.append(f"{type(node).__name__}:{node.objectName()}")
            node = node.parentWidget()
        _ui_trace(
            "input.press",
            receiver=f"{type(obj).__name__}:{obj.objectName()}",
            hit=f"{type(hit).__name__}:{hit.objectName()}" if hit else None,
            hit_path=hit_path,
            global_pos=(global_pos.x(), global_pos.y()),
            window_geometry=owner.geometry().getRect(),
            window_state=int(owner.windowState().value),
            menu_bounds=global_bounds(getattr(owner, "menu", None)),
            settings_nav_bounds=global_bounds(getattr(owner, "settings_nav", None)),
            settings_scroll_bounds=global_bounds(getattr(owner, "settings_scroll", None)),
        )

    # Never route events from a modal dialog through the HUD fallback.
    # The fallback is application-wide and otherwise interprets the
    # color picker's OK click as a click on the underlying VID cell.
    if QApplication.activeModalWidget() is not None:
        return QWidget.eventFilter(owner, obj, event)
    if getattr(getattr(owner, "hud", None), "scale_label_calibration", None) is not None:
        # The calibration overlay owns presses/releases on the HUD while
        # the non-modal IRON panel is open.
        return QWidget.eventFilter(owner, obj, event)

    # QApplication-level fallback catches presses delivered to decorative
    # HUD children instead of the visible panel button.  Activating on
    # press makes the whole cell responsive in transparent widget mode;
    # the matching release is consumed to avoid a second activation.
    if event.type() == QEvent.Type.MouseButtonPress:
        if owner.handle_hud_global_press(event):
            return True
    if event.type() == QEvent.Type.MouseButtonRelease and getattr(
        owner, "_hud_fallback_pressed_button", None
    ) is not None:
        owner._hud_fallback_pressed_button = None
        return True

    # Keep the release fallback for platforms/layers that do not deliver
    # the press to the application filter.
    if (
        event.type() == QEvent.Type.MouseButtonRelease
        and obj not in (
            getattr(owner, "hud", None),
            getattr(owner, "hud_container", None),
        )
        and obj not in getattr(owner, "hud_panel_button_map", {}).values()
    ):
        if owner.handle_hud_global_release(event):
            return True

    if obj in (getattr(owner, "hud", None), getattr(owner, "hud_container", None)):
        if event.type() == QEvent.Type.MouseButtonRelease:
            if owner.handle_hud_background_release(event):
                return True

    if obj in (getattr(owner, "chat_header", None), getattr(owner, "chat_avatar", None),
               getattr(owner, "chat_title", None), getattr(owner, "chat_subtitle", None)):
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            owner.show_chat_profile()
            return True

    if owner.panel_calibration_mode and obj in getattr(owner, "hud_panel_button_map", {}).values():
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            owner._panel_drag = (obj, event.position().toPoint(), obj.pos())
            return True
        if event.type() == QEvent.MouseMove and owner._panel_drag:
            dragged, start, origin = owner._panel_drag
            delta = event.position().toPoint() - start
            dragged.move(origin + delta)
            return True
        if event.type() == QEvent.MouseButtonRelease and owner._panel_drag:
            dragged, start, _ = owner._panel_drag
            owner._panel_drag = None
            delta = event.position().toPoint() - start
            if delta.manhattanLength() <= 6:
                # Calibration consumes the native press/release pair so
                # it can distinguish a drag. Re-emit a stationary click
                # explicitly; otherwise the first click only arms the
                # drag state and the user has to click twice.
                dragged.click()
            else:
                owner.save_panel_position(dragged)
            return True

    chat_viewports = {
        getattr(owner, "pinned_chats_list", None).viewport() if hasattr(owner, "pinned_chats_list") else None,
        getattr(owner, "chats_list", None).viewport() if hasattr(owner, "chats_list") else None,
    }
    if obj in chat_viewports:
        list_widget = obj.parentWidget()

        if event.type() == QEvent.MouseMove:

            pos = event.pos()

            for i in range(list_widget.count()):

                item = list_widget.item(i)
                widget = list_widget.itemWidget(item)

                if not widget or not hasattr(widget, "menu_btn"):
                    continue

                rect = list_widget.visualItemRect(item)

                if rect.contains(pos):
                    widget.menu_btn.show()
                else:
                    widget.menu_btn.hide()

        elif event.type() == QEvent.Leave:

            for i in range(list_widget.count()):

                item = list_widget.item(i)
                widget = list_widget.itemWidget(item)

                if widget and hasattr(widget, "menu_btn"):
                    widget.menu_btn.hide()

    return QWidget.eventFilter(owner, obj, event)

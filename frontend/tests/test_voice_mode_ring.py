"""Voice Mode visual: the glowing tour ring replaces the stone orb (2026-11-24).

Runs offscreen with an isolated UI settings file; never touches the registry.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path


class VoiceModeRingTests(unittest.TestCase):
    ROOT = Path(__file__).resolve().parents[1]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self._env = {k: os.environ.get(k) for k in ("QT_QPA_PLATFORM", "JARVIS_UI_SETTINGS_FILE")}
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
        os.environ["JARVIS_UI_SETTINGS_FILE"] = str(Path(self._tmp.name) / "ui.ini")

    def tearDown(self):
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def _overlay(self):
        from PySide6.QtWidgets import QApplication, QFrame, QWidget
        from voice_mode_overlay import VoiceModeOverlay

        app = QApplication.instance() or QApplication([])
        host = QWidget()
        host.resize(900, 760)
        bounds = QFrame(host)
        bounds.setGeometry(0, 0, 900, 760)
        overlay = VoiceModeOverlay(self.ROOT / "assets" / "CHAT", bounds)
        overlay.set_orb_host(host, bounds)
        host.show()
        return app, host, overlay

    def test_ring_is_the_default_visual_and_follows_state(self):
        app, host, overlay = self._overlay()
        try:
            self.assertEqual(overlay._visual_mode, "ring")
            overlay.show_mode()
            app.processEvents()
            self.assertTrue(overlay.glow_ring.isVisible())
            self.assertTrue(all(label.isHidden() for label, _ in overlay.layers))
            self.assertFalse(overlay.orb_canvas.paint_glow)
            # The orbit decoration of the stone orb is not shown with the ring.
            self.assertFalse(overlay._orb_rings.isVisible())
            self.assertEqual(overlay.glow_ring.geometry().size(), overlay.orb_stage.geometry().size())
            for state in ("processing", "speaking", "waiting"):
                overlay.set_state(state)
                self.assertEqual(overlay.glow_ring._state, state)
            overlay.set_voice_activity(0.8, True)
            self.assertAlmostEqual(overlay.glow_ring._target_level, 0.8)
            overlay.set_voice_activity(0.8, False)
            self.assertEqual(overlay.glow_ring._target_level, 0.0)
            # No missing-PNG message: the ring does not load orb frames.
            self.assertNotIn("Не найден", overlay.detail_label.text())
            self.assertFalse(overlay.glow_ring.grab().isNull())
            overlay.hide_mode()
            self.assertFalse(overlay.glow_ring._timer.isActive())
        finally:
            host.close()
            app.processEvents()

    def test_orb_can_be_restored_with_a_setting(self):
        from PySide6.QtCore import QSettings

        QSettings(os.environ["JARVIS_UI_SETTINGS_FILE"], QSettings.Format.IniFormat).setValue("voice_mode_visual", "orb")
        app, host, overlay = self._overlay()
        try:
            self.assertEqual(overlay._visual_mode, "orb")
            overlay.show_mode()
            app.processEvents()
            self.assertTrue(overlay.glow_ring.isHidden())
            self.assertTrue(overlay.orb_canvas.paint_glow)
            self.assertTrue(overlay._orb_rings.isVisible())
            overlay.hide_mode()
        finally:
            host.close()
            app.processEvents()


if __name__ == "__main__":
    unittest.main()

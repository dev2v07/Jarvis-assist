from __future__ import annotations

import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget

from jarvis_hud import JarvisHUD
from jarvis_ui import WidgetSettingsDialog, resolve_commands_path


class HudLabelCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.hud = JarvisHUD()

    def tearDown(self):
        self.hud.timer.stop()
        self.hud.stats_timer.stop()
        self.hud.close()
        self.hud.deleteLater()

    def test_each_label_is_independent_and_restored(self):
        self.hud.set_scale_label_settings({"50": {"x": 321, "y": 222, "size": 27, "scale": 140}})
        self.assertEqual((self.hud.scale_label_settings["50"]["x"], self.hud.scale_label_settings["50"]["y"]), (321.0, 222.0))
        self.assertEqual(self.hud.scale_label_settings["50"]["size"], 27.0)
        defaults = self.hud.SCALE_LABEL_DEFAULTS
        self.assertEqual(self.hud.scale_label_settings["0"], {k: float(v) for k, v in defaults["0"].items()})
        self.hud.set_scale_label_settings(defaults)
        self.assertEqual(self.hud.scale_label_settings["50"]["x"], float(defaults["50"]["x"]))

    def test_calibration_mode_is_local_and_ends(self):
        self.hud.begin_scale_label_calibration("0")
        self.assertFalse(self.hud.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))
        self.assertEqual(self.hud.scale_label_calibration, "0")
        self.hud.end_scale_label_calibration()
        self.assertIsNone(self.hud.scale_label_calibration)
        self.assertTrue(self.hud.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents))

    def test_iron_dialog_returns_scale_labels(self):
        owner = QWidget()
        owner.hud = self.hud
        dialog = WidgetSettingsDialog(owner, {"scale_labels": {}})
        dialog.scale_label_combo.setCurrentText("100")
        dialog.scale_label_spins["x"].setValue(612)
        dialog.scale_label_spins["y"].setValue(544)
        dialog.scale_label_spins["size"].setValue(18)
        dialog.scale_label_spins["scale"].setValue(125)
        values = dialog.values()["scale_labels"]["100"]
        self.assertEqual(values, {"x": 612, "y": 544, "size": 18, "scale": 125})
        self.assertIn("cpu_dots", dialog.values())
        dialog.reject()

    def test_cpu_dots_are_independent_and_end_calibration(self):
        self.hud.set_cpu_dots_settings({"x": 400, "y": 300, "size": 170, "scale": 120, "opacity": 65})
        self.assertEqual(self.hud.cpu_dots["x"], 400.0)
        self.assertEqual(self.hud.cpu_dots["opacity"], 65.0)
        self.hud.begin_cpu_dots_calibration()
        self.assertTrue(self.hud.cpu_dots_calibration)
        self.hud.end_cpu_dots_calibration()
        self.assertFalse(self.hud.cpu_dots_calibration)

    def test_commands_path_is_a_real_file(self):
        path = resolve_commands_path()
        self.assertTrue(path.is_file(), path)
        self.assertEqual(path.name, "commands.yaml")


if __name__ == "__main__":
    unittest.main()

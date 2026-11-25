"""maps.route contract: full phrase, bare phrase -> needs_slot, then destination."""

from __future__ import annotations

import unittest
from unittest import mock

from services.maps_service import MAPS


class MapsServiceTest(unittest.TestCase):
    def test_full_and_slot(self):
        match = MAPS.parse("построй маршрут до пулково в 2гис")
        self.assertEqual(match.params["destination"], "пулково")
        self.assertEqual(match.params["service"], "2gis")
        bare = MAPS.parse("построй маршрут в гугл картах")
        reply = MAPS.handle(bare)
        self.assertEqual((reply["status"], reply["slot"]), ("needs_slot", "destination"))
        bare.params["destination"] = "эрмитаж"
        with mock.patch("services.app_command_service.webbrowser.open", return_value=True) as opened:
            done = MAPS.handle(bare)
        self.assertEqual(done["status"], "done")
        self.assertIn("google.com/maps/dir", opened.call_args[0][0])

    def test_not_a_route(self):
        self.assertIsNone(MAPS.parse("расскажи про маршрут магеллана"))


if __name__ == "__main__":
    unittest.main()

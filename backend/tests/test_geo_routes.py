"""Route building: geocoded coordinates, user-area bias, slang via model, choice between places."""

from __future__ import annotations

import unittest
from unittest import mock

from services import geo_service
from services.geo_service import GeoService, Place, expand_alias, plan_route, route_url
from services.maps_service import MAPS

HOME = Place("Мурино", 60.05, 30.44)
PULKOVO = Place("Пулково, Санкт-Петербург", 59.80, 30.27)


class FakeGeo(GeoService):
    def __init__(self, table):
        super().__init__(http=None)
        self.table = table

    def home(self):
        return HOME

    def _query(self, query, near, limit=3, bounded=False):
        return list(self.table.get(query.lower(), []))


class GeoRoutesTest(unittest.TestCase):
    def test_url_uses_coordinates_for_all_services(self):
        self.assertIn("rtext=60.050000,30.440000~59.800000,30.270000", route_url("yandex", HOME, PULKOVO))
        self.assertIn("origin=60.050000,30.440000", route_url("google", HOME, PULKOVO))
        self.assertIn("directions/points/30.440000,60.050000%7C30.270000,59.800000", route_url("2gis", HOME, PULKOVO))

    def test_alias_and_area_bias(self):
        self.assertEqual(expand_alias("техноложки"), "станция метро Технологический институт, Санкт-Петербург")
        geo = FakeGeo({"аэропорт пулково, санкт-петербург": [PULKOVO]})
        plan = plan_route("пулково", geo=geo, use_llm=False)
        self.assertEqual((plan.status, plan.destination), ("ok", PULKOVO))
        self.assertEqual(plan.origin, HOME)

    def test_unknown_slang_goes_through_the_model(self):
        theatre = Place("Мариинский театр, Санкт-Петербург", 59.92, 30.29)
        geo = FakeGeo({"мариинский театр, санкт-петербург": [theatre]})
        with mock.patch.object(geo_service, "_llm_official_name", return_value="Мариинский театр, Санкт-Петербург"):
            plan = plan_route("мариинки", geo=geo)
        self.assertEqual(plan.destination, theatre)

    def test_far_apart_candidates_ask_which(self):
        a, b = Place("Аврора, крейсер", 59.955, 30.338), Place("улица Авроры, Ломоносов", 59.90, 29.77)
        geo = FakeGeo({"авроры": [a, b]})
        with mock.patch.object(geo_service, "GEO", geo), mock.patch.object(geo_service, "_llm_official_name", return_value=None):
            match = MAPS.parse("построй маршрут до авроры")
            reply = MAPS.handle(match)
            self.assertEqual((reply["status"], reply["slot"]), ("needs_slot", "choice"))
            match.params["choice"] = "первый"
            with mock.patch("webbrowser.open", return_value=True) as opened:
                done = MAPS.handle(match)
        self.assertIn("Аврора", done["text"])
        self.assertIn("59.955000,30.338000", opened.call_args[0][0])


class HomeAddressTest(unittest.TestCase):
    def test_saved_address_is_route_start_and_house_number_must_match(self):
        import tempfile
        from pathlib import Path

        from services import user_location

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "location.json"
            self.assertEqual(user_location.set_home_address("  Город,  улица Пример 5/2 ", path), "Город, улица Пример 5/2")
            self.assertEqual(user_location.get_home_address(path), "Город, улица Пример 5/2")
            house = Place("5, улица Пример, Город", 60.0, 30.0)
            wrong = Place("Пример-завод, Город", 59.0, 31.0)
            geo = FakeGeo({"город, улица пример 5/2": [wrong], "улица пример 5, город": [house]})
            with mock.patch.object(user_location, "_path", return_value=path):
                self.assertEqual(GeoService.home(geo), house)

    def test_api_saves_and_reports_found_place(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from api.routers.integrations import create_integrations_router
        from services import user_location

        saved = {}
        with mock.patch.object(user_location, "set_home_address", side_effect=lambda a: saved.setdefault("a", a.strip())),                 mock.patch.object(geo_service.GEO, "locate", return_value=Place("5, улица Пример, Город", 1, 2)),                 mock.patch("services.reminder_service.REMINDERS.start_scheduler"):
            app = FastAPI()
            app.include_router(create_integrations_router())
            reply = TestClient(app).post("/settings/home-address", json={"address": "Город, Пример 5"}).json()
        self.assertEqual(reply, {"address": "Город, Пример 5", "found": "5, улица Пример, Город"})


class CityAliasesTest(unittest.TestCase):
    def test_same_slang_means_different_places_by_city(self):
        from services.geo_service import city_for

        astana, novosib = Place("", 51.16, 71.47), Place("", 55.04, 82.93)
        self.assertEqual(city_for(astana), "Астана")
        self.assertEqual(city_for(HOME), "Санкт-Петербург")  # Мурино is next to Petersburg
        self.assertIsNone(city_for(Place("", 48.0, 2.0)))
        self.assertEqual(expand_alias("до меги", city_for(astana)), "Mega Silk Way, Астана")
        self.assertEqual(expand_alias("меги", city_for(novosib)), "МЕГА Новосибирск, Новосибирск")
        self.assertEqual(expand_alias("аэропорта", "Алматы"), "Международный аэропорт Алматы, Алматы")
        # Without a known city an ambiguous word is left for the geocoder / model.
        self.assertEqual(expand_alias("аэропорта"), "аэропорта")

    def test_declined_multiword_names(self):
        self.assertEqual(expand_alias("до московского вокзала", "Санкт-Петербург"), "Московский вокзал Санкт-Петербург, Санкт-Петербург")
        self.assertEqual(expand_alias("старого вокзала", "Астана"), "Астана-1, Астана")
        self.assertEqual(expand_alias("чистых прудов", "Москва"), "Чистые пруды, Москва")
        self.assertEqual(expand_alias("площади ленина", "Новосибирск"), "площадь Ленина, Новосибирск")
        self.assertEqual(expand_alias("большого театра", "Москва"), "Большой театр, Москва")

    def test_city_named_in_the_phrase_wins(self):
        self.assertEqual(expand_alias("медеу в алматы", "Москва"), "Медеу, Алматы")
        self.assertEqual(expand_alias("арбата в москве", "Алматы"), "улица Арбат, Москва")
        self.assertEqual(expand_alias("хан шатыра в астане"), "Хан Шатыр, Астана")
        self.assertEqual(expand_alias("девяткино"), "станция метро Девяткино Мурино, Мурино")
        # Unknown place in a named city still gets the city attached.
        self.assertEqual(expand_alias("кафе ромашка в новосибирске"), "кафе ромашка, Новосибирск")


if __name__ == "__main__":
    unittest.main()

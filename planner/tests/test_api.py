"""The API from request to JSON, with the real station data and a fake internet."""

from itertools import pairwise
from unittest.mock import patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase

from .helpers import NO_ROUTE, NOT_JSON, nominatim, osrm_route, reply

# Rough shapes of two real drives. The distances are the real road distances.
CHICAGO_DALLAS = [
    (41.85, -87.65),
    (38.63, -90.2),
    (35.15, -90.05),
    (34.75, -92.29),
    (32.78, -96.81),
]
CHICAGO_JOLIET = [(41.85, -87.65), (41.53, -88.08)]


class ApiTestCase(SimpleTestCase):
    def setUp(self):
        cache.clear()
        patcher = patch("planner.external.session.get")
        self.internet = patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self, start="Chicago, IL", finish="Dallas, TX", **extra):
        return self.client.get("/api/route/", {"start": start, "finish": finish, **extra})

    def assertError(self, response, status, code):
        self.assertEqual(response.status_code, status, response.content)
        self.assertEqual(response.json()["error"]["code"], code)
        self.assertTrue(response.json()["error"]["message"])


class SuccessTests(ApiTestCase):
    def test_long_trip(self):
        self.internet.return_value = osrm_route(CHICAGO_DALLAS, miles=967)
        data = self.ask().json()
        summary, stops = data["summary"], data["fuel_stops"]

        self.assertEqual(summary["distance_miles"], 967)
        self.assertEqual(summary["fuel_stops"], len(stops))
        self.assertGreaterEqual(len(stops), 2)
        # 10 miles per gallon, and an empty tank at the start, so every gallon is paid for.
        self.assertAlmostEqual(summary["gallons_bought"], 96.7, places=2)
        self.assertAlmostEqual(sum(s["gallons"] for s in stops), 96.7, places=2)
        for stop in stops:
            self.assertEqual(stop["cost_usd"], round(stop["gallons"] * stop["price_per_gallon"], 2))
            self.assertLessEqual(stop["miles_off_route"], 10)
        self.assertAlmostEqual(
            summary["total_fuel_cost_usd"], sum(s["cost_usd"] for s in stops), places=2
        )
        self.assertEqual(data["route"]["coordinates"][0], [-87.65, 41.85])  # GeoJSON: lon, lat
        self.assertEqual(data["route"]["coordinates"][-1], [-96.81, 32.78])
        self.assertIn("/?start=Chicago%2C+IL&finish=Dallas%2C+TX", data["map_url"])

    def test_no_leg_is_longer_than_the_range(self):
        self.internet.return_value = osrm_route(CHICAGO_DALLAS, miles=967)
        data = self.ask().json()
        miles = [s["mile"] for s in data["fuel_stops"]] + [967]
        self.assertEqual(miles[0], 0)
        for here, there in pairwise(miles):
            self.assertLessEqual(there - here, 501)  # positions are rounded to a mile

    def test_one_external_call_then_none(self):
        self.internet.return_value = osrm_route(CHICAGO_DALLAS, miles=967)
        first, second = self.ask().json(), self.ask().json()
        self.assertEqual(self.internet.call_count, 1)
        self.assertEqual(len(first["timing"]["external_calls"]), 1)
        self.assertEqual(second["timing"]["external_calls"], [])
        self.assertEqual(first["fuel_stops"], second["fuel_stops"])

    def test_full_tank_covers_a_short_trip_for_free(self):
        self.internet.return_value = osrm_route(CHICAGO_JOLIET, miles=40)
        data = self.ask(finish="Joliet, IL", start_with_full_tank="true").json()
        self.assertEqual(data["fuel_stops"], [])
        self.assertEqual(data["summary"]["total_fuel_cost_usd"], 0)
        self.assertEqual(data["summary"]["gallons_from_starting_tank"], 4)

    def test_full_tank_on_a_long_trip_pays_for_the_rest(self):
        self.internet.return_value = osrm_route(CHICAGO_DALLAS, miles=967)
        summary = self.ask(start_with_full_tank="true").json()["summary"]
        self.assertAlmostEqual(summary["gallons_bought"], 46.7, places=2)
        self.assertAlmostEqual(summary["gallons_from_starting_tank"], 50, places=2)

    def test_stop_cost_trades_stops_for_money(self):
        self.internet.return_value = osrm_route(CHICAGO_DALLAS, miles=967)
        cheapest = self.ask(stop_cost_usd=0).json()["summary"]
        normal = self.ask().json()["summary"]
        self.assertLess(normal["fuel_stops"], cheapest["fuel_stops"])
        self.assertLessEqual(cheapest["total_fuel_cost_usd"], normal["total_fuel_cost_usd"])

    def test_warns_when_the_start_has_no_station_nearby(self):
        self.internet.return_value = osrm_route([(37.77, -122.42), (34.05, -118.24)], miles=382)
        data = self.ask("San Francisco, CA", "Los Angeles, CA").json()
        self.assertIn("no station within 10 miles of San Francisco", data["warnings"][0])

    def test_address_uses_the_geocoder(self):
        self.internet.side_effect = [
            nominatim("Willis Tower, Chicago, Illinois, United States", 41.8789, -87.6359),
            osrm_route(CHICAGO_DALLAS, miles=967),
        ]
        data = self.ask(start="233 S Wacker Dr, Chicago, IL").json()
        self.assertEqual(data["start"]["lat"], 41.8789)
        self.assertEqual(len(data["timing"]["external_calls"]), 2)

    def test_map_page(self):
        page = self.client.get("/", {"start": "<script>", "finish": "x"})
        self.assertContains(page, "leaflet")
        self.assertNotContains(page, 'value="<script>')


class FailureTests(ApiTestCase):
    def test_bad_input(self):
        for extra in (
            {"start": ""},
            {"finish": "   "},
            {"start": "x" * 201},
            {"start": "Chicago\x00, IL"},
            {"stop_cost_usd": "-1"},
            {"stop_cost_usd": "nan"},
            {"stop_cost_usd": "abc"},
            {"start_with_full_tank": "maybe"},
        ):
            with self.subTest(extra):
                self.assertError(self.ask(**extra), 400, "bad_request")
        self.internet.assert_not_called()

    def test_only_get(self):
        self.assertEqual(self.client.post("/api/route/").status_code, 405)

    def test_same_place(self):
        self.assertError(self.ask(finish="chicago, Illinois"), 400, "same_start_and_finish")
        self.internet.assert_not_called()

    def test_outside_usa(self):
        self.internet.return_value = nominatim("Toronto, Ontario, Canada", 43.65, -79.38, "ca")
        self.assertError(self.ask(finish="Toronto, ON"), 400, "outside_usa")

    def test_unknown_place(self):
        self.internet.return_value = reply([])
        self.assertError(self.ask(finish="Qwertyville, TX"), 404, "place_not_found")

    def test_no_road(self):
        self.internet.return_value = NO_ROUTE
        self.assertError(self.ask("Honolulu, HI", "Denver, CO"), 422, "no_route")

    def test_nearest_road_is_too_far_away(self):
        self.internet.return_value = osrm_route(CHICAGO_DALLAS, 967, snapped_metres=80_000)
        self.assertError(self.ask(), 422, "no_route")

    def test_no_station_in_range(self):
        # Through Canada, where the price list has no US station.
        self.internet.return_value = osrm_route([(61.22, -149.9), (47.61, -122.33)], miles=2270)
        self.assertError(self.ask("Anchorage, AK", "Seattle, WA"), 422, "no_station_in_range")

    def test_map_service_problems(self):
        for problem in (
            {"side_effect": requests.Timeout()},
            {"side_effect": requests.ConnectionError()},
            {"return_value": NOT_JSON},
            {"return_value": reply({"message": "Too Many Requests"}, 429)},
            {"return_value": reply({"code": "InvalidUrl", "message": "URL string malformed"}, 400)},
        ):
            with self.subTest(problem):
                self.internet.configure_mock(**{"side_effect": None, **problem})
                self.assertError(self.ask(), 503, "map_service_unavailable")

    def test_bugs_do_not_leak_details(self):
        self.client.raise_request_exception = False
        self.internet.side_effect = ValueError("secret detail in /some/path")
        with self.assertLogs("django.request", "ERROR"):
            response = self.ask()
        self.assertError(response, 500, "server_error")
        self.assertNotIn("secret", response.content.decode())
        self.assertNotIn("Traceback", response.content.decode())

    def test_unknown_address(self):
        self.assertError(self.client.get("/api/nothing/"), 404, "not_found")

    def test_a_failure_is_not_remembered(self):
        self.internet.side_effect = [requests.Timeout(), osrm_route(CHICAGO_DALLAS, miles=967)]
        self.assertEqual(self.ask().status_code, 503)
        self.assertEqual(self.ask().status_code, 200)

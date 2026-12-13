"""Place names, station data and the geometry helpers."""

import csv
import tempfile

import numpy as np
from django.conf import settings
from django.test import SimpleTestCase

from planner.geo import miles_between
from planner.management.commands.build_data import (
    Place,
    locate,
    read_geonames,
    read_stations,
)
from planner.places import find_place, normalise, split_city_state
from planner.routing import Route, decode_polyline
from planner.stations import load_stations, stations_along

from .helpers import encode_polyline


class PlaceTests(SimpleTestCase):
    def test_accepted_spellings(self):
        for text in ("Chicago, IL", "chicago,il", "Chicago IL", "Chicago, Illinois, USA"):
            self.assertEqual(split_city_state(text)[1], "IL", text)
            self.assertEqual(find_place(text)[0], "Chicago, IL", text)
        self.assertEqual(find_place("New York, NY")[0], "New York City, NY")
        self.assertEqual(find_place("Saint Louis, MO"), find_place("St. Louis, Missouri"))
        self.assertIsNotNone(find_place("Salt Lake City, Utah"))
        self.assertIsNotNone(find_place("Charleston, West Virginia"))

    def test_left_to_the_geocoder(self):
        for text in (
            "Chicago",
            "Toronto, ON",
            "1 Main St, Chicago, IL",
            "40.7,-74.0",
            ", IL",
            "IL",
        ):
            self.assertIsNone(find_place(text), text)

    def test_normalise(self):
        self.assertEqual(normalise("Fort  Worth"), normalise("Ft. Worth"))
        self.assertEqual(normalise("Coeur d'Alene"), "coeurdalene")


class StationDataTests(SimpleTestCase):
    def test_rows_become_stations(self):
        stations, skipped = read_stations(settings.PRICES_CSV)
        self.assertEqual(skipped, 620)
        self.assertEqual(len(stations), 6626)
        dearborn = next(s for s in stations if s["id"] == "65092")  # 3.199 3.579 3.759 4.099
        self.assertEqual(dearborn["price"], 3.669)

    def test_committed_file_is_complete(self):
        stations, _ = load_stations()
        with open(settings.UNMATCHED_CSV, newline="") as file:
            unmatched = len(list(csv.DictReader(file)))
        self.assertEqual(len(stations) + unmatched, 6626)
        self.assertLess(unmatched, 20)
        for s in stations:
            self.assertTrue(18 < s.lat < 72 and -180 < s.lon < -66, s)
            self.assertTrue(2 < s.price < 7, s)

    def test_same_town_name_is_settled_by_rack(self):
        places = {
            ("hillsdale", "PA"): [Place("Hillsdale", 40.0, -80.0, 900)],
            ("liberty", "PA"): [
                Place("Liberty", 41.5, -75.0, 9000),
                Place("Liberty", 40.1, -80.1, 50),
            ],
        }
        base = {"state": "PA", "rack": "7"}
        stations = [
            {"id": "1", "city": "Hillsdale", **base},
            {"id": "2", "city": "Liberty", **base},
        ]
        located, not_found, by_rack = locate(stations, places)
        self.assertEqual((located[1]["lat"], len(not_found), by_rack), (40.1, 0, 1))

    def test_reading_geonames(self):
        def line(name, code, population, state="PA", other_names=""):
            columns = ["1", name, name, other_names, "40.5", "-80.5", "P", code, "US", "", state]
            return "\t".join([*columns, "", "", "", str(population), "", "", "", ""])

        lines = [
            line("Pittsburgh", "PPLA2", 300_000, other_names="PIT,Steel City"),
            line("Township of Derry", "ADM3", 900),
            line("Penn Township", "ADM3", 800),
            line("Old Mill", "PPLH", 0),  # a historical place, no longer there
            line("San Juan", "PPLA", 300_000, state="PR"),
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8") as file:
            file.write("\n".join(lines))
            file.flush()
            places = read_geonames(file.name)
        names = {name for name, _ in places}
        self.assertEqual(names, {"pittsburgh", "pit", "steelcity", "derry", "penn", "penntownship"})


class GeometryTests(SimpleTestCase):
    def test_polyline_example_from_the_format_definition(self):
        lat, lon = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
        np.testing.assert_allclose(lat, [38.5, 40.7, 43.252])
        np.testing.assert_allclose(lon, [-120.2, -120.95, -126.453])

    def test_polyline_round_trip(self):
        points = np.random.default_rng(1).uniform([25, -124], [49, -67], (500, 2)).round(5)
        np.testing.assert_allclose(
            np.column_stack(decode_polyline(encode_polyline(points))), points
        )

    def test_known_distance(self):
        # New York to Los Angeles, great circle, is about 2,446 miles.
        self.assertAlmostEqual(miles_between(40.7128, -74.006, 34.0522, -118.2437), 2446, delta=3)

    def test_station_search_matches_checking_every_pair(self):
        """The spatial index must find the same stations as the slow way."""
        lat, lon = np.linspace(41.9, 39.7, 600), np.linspace(-87.6, -105.0, 600)
        steps = miles_between(lat[:-1], lon[:-1], lat[1:], lon[1:])
        route = Route(lat, lon, np.concatenate([[0], np.cumsum(steps)]), 15)
        found = {c.station.id for c in stations_along(route)}
        fine = np.linspace(0, 599, 20_000)
        fine_lat = np.interp(fine, range(600), lat)
        fine_lon = np.interp(fine, range(600), lon)
        for s in load_stations()[0]:
            distance = miles_between(s.lat, s.lon, fine_lat, fine_lon).min()
            if abs(distance - 10) > 0.05:  # skip the few that sit exactly on the limit
                self.assertEqual(distance < 10, s.id in found, s)

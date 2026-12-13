"""Offline step: give every US fuel station a position and write the two data files the app uses.

Run once, by hand. The results are committed, so a web request never geocodes a station.
Input positions: GeoNames US.txt (https://download.geonames.org/export/dump/US.zip, CC BY 4.0).
"""

import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser

from planner.geo import miles_between
from planner.places import US_STATES, normalise

SAME_PLACE_MILES = 15  # two entries this close are treated as one town
BIG_CITY = 50_000  # only big cities also get their alternative names ("New York")
TOWN_CODES = {"PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLC", "PPLL", "PPLS", "PPLF"}
TOWNSHIP_CODES = {"ADM3", "ADM4"}  # needed for New England towns and NJ/PA townships


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    population: int

    def miles_to(self, lat: float, lon: float) -> float:
        return miles_between(self.lat, self.lon, lat, lon)


PlacesByName = dict[tuple[str, str], list[Place]]


def read_geonames(path: str) -> PlacesByName:
    """Return {(normalised name, state): places}, with real towns preferred over townships."""
    towns, townships, aliases = defaultdict(list), defaultdict(list), defaultdict(list)
    with open(path, encoding="utf-8") as file:
        for line in file:
            col = line.rstrip("\n").split("\t")
            name, other_names, code, state = col[2], col[3], col[7], col[10]
            if state not in US_STATES:
                continue
            if code in TOWN_CODES:
                place = make_place(col)
                towns[normalise(name), state].append(place)
                if place.population >= BIG_CITY:
                    for alias in filter(str.isascii, filter(None, other_names.split(","))):
                        aliases[normalise(alias), state].append(place)
            elif code in TOWNSHIP_CODES:
                for spelling in township_names(name):
                    townships[normalise(spelling), state].append(make_place(col))
    return {**aliases, **townships, **towns}


def make_place(col: list[str]) -> Place:
    return Place(col[2], float(col[4]), float(col[5]), int(col[14] or 0))


def township_names(name: str) -> set[str]:
    """ "Township of Lakewood" is also written "Lakewood"; "Derry Township" is also "Derry"."""
    short = re.sub(r"^(Town|City|Township|Village) of ", "", name)
    return {short, short.removesuffix(" Township")}


def read_stations(path: Path) -> tuple[list[dict], int]:
    """One dict per US station, and the number of rows from outside the USA that were skipped."""
    rows_by_id, skipped = defaultdict(list), 0
    with open(path, newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            if row["State"].strip() in US_STATES:
                rows_by_id[row["OPIS Truckstop ID"]].append(row)
            else:
                skipped += 1
    return [merge_rows(rows) for rows in rows_by_id.values()], skipped


def merge_rows(rows: list[dict]) -> dict:
    """Rows sharing an ID are one station. Its price is the median of its different prices."""
    first = {column: " ".join(text.split()) for column, text in rows[0].items()}
    return {
        "id": first["OPIS Truckstop ID"],
        "name": first["Truckstop Name"],
        "address": first["Address"],
        "city": first["City"],
        "state": first["State"],
        "price": round(median({float(row["Retail Price"]) for row in rows}), 4),
        "rack": first["Rack ID"],
    }


def distinct_towns(candidates: list[Place]) -> list[Place]:
    """Largest first, with near-identical positions merged, and empty hamlets dropped
    whenever a populated town has the same name."""
    distinct = []
    for place in sorted(candidates, key=lambda p: -p.population):
        if all(place.miles_to(p.lat, p.lon) > SAME_PLACE_MILES for p in distinct):
            distinct.append(place)
    return [p for p in distinct if p.population > 0] or distinct


def locate(stations: list[dict], places: PlacesByName) -> tuple[list[dict], list[dict], int]:
    """Add lat/lon to each station. Returns (located, not found, number that needed a decision).

    A state can hold two towns of the same name. The "Rack ID" column is the fuel terminal that
    supplies the station, and stations on one rack sit near each other, so the stations with only
    one possible town show where each rack is, and that settles the rest.
    """
    located, not_found, undecided = [], [], []
    for s in stations:
        towns = distinct_towns(places.get((normalise(s["city"]), s["state"]), []))
        if not towns:
            not_found.append(s)
        elif len(towns) == 1:
            located.append(at(s, towns[0]))
        else:
            undecided.append((s, towns))

    centres = rack_centres(located)
    for s, towns in undecided:
        centre = centres.get(s["rack"])
        by_distance = sorted(towns, key=lambda p: p.miles_to(*centre)) if centre else towns
        located.append(at(s, by_distance[0]))
    return located, not_found, len(undecided)


def at(station: dict, town: Place) -> dict:
    return {**station, "lat": town.lat, "lon": town.lon}


def rack_centres(located: list[dict]) -> dict[str, tuple[float, float]]:
    racks = defaultdict(list)
    for s in located:
        racks[s["rack"]].append(s)
    return {
        rack: (median(s["lat"] for s in group), median(s["lon"] for s in group))
        for rack, group in racks.items()
    }


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


class Command(BaseCommand):
    help = "Build data/stations.csv and data/us_places.csv from the price list and GeoNames."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("geonames_file", help="Path to the unzipped GeoNames US.txt")

    def handle(self, *args: Any, **options: Any) -> None:
        places = read_geonames(options["geonames_file"])
        stations, skipped = read_stations(settings.PRICES_CSV)
        located, not_found, by_rack = locate(stations, places)

        fields = ["id", "name", "address", "city", "state", "price"]
        write_csv(settings.STATIONS_CSV, [*fields, "lat", "lon"], located)
        write_csv(settings.UNMATCHED_CSV, fields, not_found)

        # Start/finish lookup: the largest town for each name and state.
        biggest = {key: max(p, key=lambda x: x.population) for key, p in places.items()}
        write_csv(
            settings.PLACES_CSV,
            ["key", "state", "name", "lat", "lon"],
            [
                {"key": key, "state": state, "name": p.name, "lat": p.lat, "lon": p.lon}
                for (key, state), p in sorted(biggest.items())
                if p.population > 0
            ],
        )
        self.stdout.write(
            f"Skipped {skipped} non-US rows.\n"
            f"{len(stations)} US stations: {len(located)} located, {len(not_found)} not found.\n"
            f"{by_rack} stations had several same-named towns, settled by rack.\n"
            f"Missing by state: {dict(Counter(s['state'] for s in not_found))}"
        )

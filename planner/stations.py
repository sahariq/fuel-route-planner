"""The fuel stations, held in memory, and the search for the ones near a route."""

import csv
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from django.conf import settings
from scipy.spatial import KDTree

from .geo import chord_to_miles, miles_to_chord, to_unit_vectors
from .geocoding import Location
from .routing import Route

SAMPLE_MILES = 0.5


@dataclass(frozen=True)
class Station:
    id: str
    name: str
    address: str
    city: str
    state: str
    price: float
    lat: float
    lon: float


@dataclass(frozen=True)
class Candidate:
    """A station that could be used on this trip."""

    station: Station
    mile: float  # how far along the route it is
    miles_off_route: float


@lru_cache(maxsize=1)
def load_stations() -> tuple[list[Station], np.ndarray]:
    """Read the file once. Returns the stations and their positions as 3D points."""
    with open(settings.STATIONS_CSV, newline="", encoding="utf-8") as file:
        stations = [
            Station(
                **{
                    **row,
                    "price": float(row["price"]),
                    "lat": float(row["lat"]),
                    "lon": float(row["lon"]),
                }
            )
            for row in csv.DictReader(file)
        ]
    points = to_unit_vectors([s.lat for s in stations], [s.lon for s in stations])
    return stations, points


def stations_along(route: Route) -> list[Candidate]:
    """Every station within STATION_RADIUS_MILES of the route, in driving order."""
    stations, points = load_stations()
    # A straight road can have miles between its points, so first put a point every half mile.
    mile = np.linspace(0, route.miles, int(route.miles / SAMPLE_MILES) + 2)
    samples = to_unit_vectors(
        np.interp(mile, route.mile, route.lat), np.interp(mile, route.mile, route.lon)
    )
    limit = miles_to_chord(settings.STATION_RADIUS_MILES)
    distance, nearest = KDTree(samples).query(points, distance_upper_bound=limit)
    found = [
        Candidate(stations[i], float(mile[nearest[i]]), float(chord_to_miles(distance[i])))
        for i in np.flatnonzero(np.isfinite(distance))
    ]
    return sorted(found, key=lambda c: c.mile)


def station_for_departure(start: Location) -> Candidate:
    """The cheapest station within STATION_RADIUS_MILES of the start, else simply the nearest."""
    stations, points = load_stations()
    here = to_unit_vectors([start.lat], [start.lon])[0]
    distance = chord_to_miles(np.linalg.norm(points - here, axis=1))
    close = np.flatnonzero(distance <= settings.STATION_RADIUS_MILES)
    if len(close):
        best = min(close, key=lambda i: (stations[i].price, distance[i]))
    else:
        best = int(np.argmin(distance))
    return Candidate(stations[best], 0.0, float(distance[best]))

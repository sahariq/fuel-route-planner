"""Driving route from OSRM. To use another provider, write another `get_route` with this output."""

from dataclasses import dataclass

import numpy as np
from django.conf import settings

from .errors import NoRoute, ServiceUnavailable
from .external import Call, get_json
from .geo import miles_between
from .geocoding import Location

METRES_PER_MILE = 1609.344
MAX_SNAP_MILES = 10  # OSRM moves each end to the nearest road; further than this is not a trip


@dataclass(frozen=True)
class Route:
    lat: np.ndarray
    lon: np.ndarray
    mile: np.ndarray  # distance from the start at every point
    hours: float

    @property
    def miles(self) -> float:
        return float(self.mile[-1])


def get_route(start: Location, finish: Location, calls: list[Call]) -> Route:
    points = f"{start.lon:.5f},{start.lat:.5f};{finish.lon:.5f},{finish.lat:.5f}"
    data = get_json(
        "routing",
        f"{settings.OSRM_URL}/route/v1/driving/{points}",
        {"overview": "full", "geometries": "polyline"},
        calls,
        accept=(200, 400),  # 400 with a code is how OSRM says "no route"
    )
    code = data.get("code")
    if code in ("NoRoute", "NoSegment") or (code == "Ok" and snapped_miles(data) > MAX_SNAP_MILES):
        raise NoRoute(f"There is no driving route from {start.name} to {finish.name}.")
    if code != "Ok":
        raise ServiceUnavailable("The routing service refused the request. Try again.")
    return read_route(data["routes"][0])


def snapped_miles(data: dict) -> float:
    return max(end["distance"] for end in data["waypoints"]) / METRES_PER_MILE


def read_route(route: dict) -> Route:
    lat, lon = decode_polyline(route["geometry"])
    steps = miles_between(lat[:-1], lon[:-1], lat[1:], lon[1:])
    mile = np.concatenate([[0], np.cumsum(steps)])
    if mile[-1] > 0:  # scale so the last point matches OSRM's own road distance
        mile *= route["distance"] / METRES_PER_MILE / mile[-1]
    return Route(lat, lon, mile, route["duration"] / 3600)


def decode_polyline(text: str) -> tuple[np.ndarray, np.ndarray]:
    """Decode Google's polyline format with numpy (a long route has tens of thousands of points).

    Each number is stored as 5-bit chunks, lowest first; a chunk below 32 ends the number. The
    numbers are differences between neighbouring points, so a running sum gives the positions.
    """
    chunks = np.frombuffer(text.encode(), dtype=np.uint8).astype(np.int64) - 63
    ends = np.flatnonzero(chunks < 32)
    starts = np.concatenate([[0], ends[:-1] + 1])
    position = np.arange(len(chunks)) - np.repeat(starts, ends - starts + 1)
    values = np.add.reduceat((chunks & 31) << (5 * position), starts)
    differences = np.where(values & 1, ~(values >> 1), values >> 1)
    lat, lon = differences.reshape(-1, 2).cumsum(axis=0).T / 1e5
    return lat, lon

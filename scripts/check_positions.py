"""How far off are town-centre positions? A one-time check behind the 10 mile search radius.

Takes the stations whose address is an exit of one interstate, and measures how far their stored
position is from a real route along that interstate. Makes one routing call per route.

    python scripts/check_positions.py
"""

import os
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from django.conf import settings  # noqa: E402

settings.STATION_RADIUS_MILES = 100

from planner.geocoding import resolve  # noqa: E402
from planner.routing import get_route  # noqa: E402
from planner.stations import load_stations, stations_along  # noqa: E402


def is_exit_of(road, station):
    roads = set(re.findall(r"I-\d+", station.address.upper()))
    return roads == {road} and "EXIT" in station.address.upper()


for start, finish, road in [
    ("Teaneck, NJ", "Reno, NV", "I-80"),
    ("Jacksonville, FL", "Indio, CA", "I-10"),
]:
    route = get_route(resolve(start, []), resolve(finish, []), [])

    total = sum(is_exit_of(road, s) for s in load_stations()[0])
    miles = np.array(
        [c.miles_off_route for c in stations_along(route) if is_exit_of(road, c.station)]
    )
    within_5, within_10 = (miles <= 5).sum() / total, (miles <= 10).sum() / total
    print(
        f"{road}: {total} stations, median {np.median(miles):.1f} miles from the route, "
        f"{within_5:.0%} within 5 miles, {within_10:.0%} within 10."
    )

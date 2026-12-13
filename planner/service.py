"""The whole job, step by step: places, route, stations near it, fuel plan."""

from dataclasses import dataclass
from math import ceil

from django.conf import settings

from .errors import SamePlace
from .external import Call
from .geo import miles_between
from .geocoding import Location, resolve
from .optimizer import cheapest_plan
from .routing import Route, get_route
from .stations import Candidate, station_for_departure, stations_along
from .trip_request import TripRequest

SAME_PLACE_MILES = 0.1


@dataclass(frozen=True)
class FuelStop:
    candidate: Candidate
    gallons: float

    @property
    def cost_usd(self) -> float:
        return round(self.gallons * self.candidate.station.price, 2)


@dataclass(frozen=True)
class TripPlan:
    request: TripRequest
    start: Location
    finish: Location
    route: Route
    departure: Candidate
    stops: list[FuelStop]


def plan_trip(request: TripRequest, calls: list[Call]) -> TripPlan:
    """Plan the trip. Every network call that was needed is added to `calls`."""
    start = resolve(request.start, calls)
    finish = resolve(request.finish, calls)
    if miles_between(start.lat, start.lon, finish.lat, finish.lon) < SAME_PLACE_MILES:
        raise SamePlace("Start and finish are the same place.")

    route = get_route(start, finish, calls)
    departure = station_for_departure(start)
    options = [c for c in stations_along(route) if c.station != departure.station]
    if not request.start_with_full_tank:
        options.insert(0, departure)
    stops = choose_stops(options, route.miles, request)
    return TripPlan(request, start, finish, route, departure, stops)


def choose_stops(
    options: list[Candidate], trip_miles: float, request: TripRequest
) -> list[FuelStop]:
    """Run the optimizer, which works in whole miles of fuel, and turn its answer into gallons.

    Stations are only known to their town, so rounding positions to a mile loses nothing real.
    """
    tank_miles = settings.MAX_RANGE_MILES
    plan = cheapest_plan(
        [(int(c.mile), c.station.price / settings.MILES_PER_GALLON) for c in options],
        trip_miles=ceil(trip_miles),
        tank_miles=tank_miles,
        stop_cost=request.stop_cost_usd,
        starting_fuel=tank_miles if request.start_with_full_tank else 0,
    )
    stops = []
    for index, miles_of_fuel in plan:
        if index == plan[-1][0]:  # take back the part mile added by rounding the trip up
            miles_of_fuel -= ceil(trip_miles) - trip_miles
        stops.append(FuelStop(options[index], round(miles_of_fuel / settings.MILES_PER_GALLON, 3)))
    return stops

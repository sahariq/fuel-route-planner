"""Turn a finished plan into the JSON the API returns."""

from dataclasses import asdict
from typing import Any

import numpy as np
from django.conf import settings

from .external import Call
from .routing import Route
from .service import FuelStop, TripPlan

MAX_GEOMETRY_POINTS = 5000


def plan_to_json(plan: TripPlan, map_url: str, total_ms: float, calls: list[Call]) -> dict:
    return {
        "start": asdict(plan.start),
        "finish": asdict(plan.finish),
        "summary": summary(plan),
        "fuel_stops": [stop_to_json(n, stop) for n, stop in enumerate(plan.stops, start=1)],
        "warnings": warnings(plan),
        "assumptions": assumptions(plan),
        "map_url": map_url,
        "timing": timing(total_ms, calls),
        "route": {"type": "LineString", "coordinates": coordinates(plan.route)},
    }


def summary(plan: TripPlan) -> dict[str, Any]:
    used = round(plan.route.miles / settings.MILES_PER_GALLON, 3)
    bought = round(sum(stop.gallons for stop in plan.stops), 3)
    return {
        "distance_miles": round(plan.route.miles, 1),
        "driving_hours": round(plan.route.hours, 1),
        "fuel_stops": len(plan.stops),
        "gallons_used": used,
        "gallons_bought": bought,
        "gallons_from_starting_tank": (
            round(used - bought, 3) if plan.request.start_with_full_tank else 0.0
        ),
        "total_fuel_cost_usd": round(sum(stop.cost_usd for stop in plan.stops), 2),
    }


def stop_to_json(number: int, stop: FuelStop) -> dict[str, Any]:
    station = stop.candidate.station
    return {
        "stop": number,
        "station_id": station.id,
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "lat": station.lat,
        "lon": station.lon,
        "mile": round(stop.candidate.mile, 1),
        "miles_off_route": round(stop.candidate.miles_off_route, 1),
        "price_per_gallon": station.price,
        "gallons": stop.gallons,
        "cost_usd": stop.cost_usd,
    }


def warnings(plan: TripPlan) -> list[str]:
    radius, away = settings.STATION_RADIUS_MILES, plan.departure.miles_off_route
    if plan.request.start_with_full_tank or away <= radius:
        return []
    station = plan.departure.station
    return [
        f"The price list has no station within {radius:g} miles of {plan.start.name}. The first "
        f"fill-up is priced at the nearest one, {station.name} in {station.city}, "
        f"{station.state}, {away:.1f} miles away."
    ]


def assumptions(plan: TripPlan) -> dict[str, Any]:
    return {
        "starting_tank": "full, not charged" if plan.request.start_with_full_tank else "empty",
        "stop_cost_usd": plan.request.stop_cost_usd,
        "max_range_miles": settings.MAX_RANGE_MILES,
        "miles_per_gallon": settings.MILES_PER_GALLON,
        "stations_within_miles_of_route": settings.STATION_RADIUS_MILES,
        "station_positions": "centre of the station's town, not the exact pump",
    }


def timing(total_ms: float, calls: list[Call]) -> dict[str, Any]:
    external_ms = sum(call["ms"] for call in calls)
    return {
        "total_ms": round(total_ms, 1),
        "external_ms": round(external_ms, 1),
        "own_ms": round(total_ms - external_ms, 1),
        "external_calls": calls,
    }


def coordinates(route: Route) -> list[list[float]]:
    """GeoJSON [lon, lat] points, thinned on long routes to keep the answer small."""
    step = int(np.ceil(len(route.lat) / MAX_GEOMETRY_POINTS))
    points = np.column_stack([route.lon, route.lat])
    thinned = np.vstack([points[:-1:step], points[-1]])
    return thinned.round(5).tolist()

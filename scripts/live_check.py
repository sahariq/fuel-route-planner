"""Real requests against a running server and the real map services. Not part of the test suite.

    python manage.py runserver          (a freshly started one, so nothing is cached yet)
    python scripts/live_check.py

Each trip is asked twice, to time it cold and cached, and its numbers are checked again from the
outside. There is a pause between trips to stay polite to the free services.
"""

import sys
import time

import requests

SERVER = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"

TRIPS = [
    {"start": "Chicago, IL", "finish": "Indianapolis, IN"},
    {"start": "Boston, MA", "finish": "New York, NY"},
    {"start": "Chicago, IL", "finish": "Dallas, TX"},
    {"start": "Denver, CO", "finish": "Nashville, TN"},
    {"start": "New York, NY", "finish": "Los Angeles, CA"},
    {"start": "Seattle, WA", "finish": "Miami, FL"},
    {"start": "San Francisco, CA", "finish": "Los Angeles, CA"},
    {"start": "Dallas, TX", "finish": "Houston, TX", "start_with_full_tank": "true"},
    {"start": "Chicago, IL", "finish": "Dallas, TX", "stop_cost_usd": "0"},
    {"start": "1600 Pennsylvania Avenue NW, Washington, DC", "finish": "Atlanta, GA"},
    {"start": "41.8789,-87.6359", "finish": "St. Louis, MO"},
]
FAILURES = [
    ({"start": "Chicago, IL", "finish": "Chicago, Illinois"}, 400, "same_start_and_finish"),
    ({"start": "Chicago, IL"}, 400, "bad_request"),
    ({"start": "Chicago, IL", "finish": "Toronto, ON"}, 400, "outside_usa"),
    ({"start": "Paris, France", "finish": "Dallas, TX"}, 400, "outside_usa"),
    ({"start": "Chicago, IL", "finish": "Xqzvbnville, TX"}, 404, "place_not_found"),
    ({"start": "Honolulu, HI", "finish": "Denver, CO"}, 422, "no_route"),
    ({"start": "Anchorage, AK", "finish": "Seattle, WA"}, 422, "no_station_in_range"),
    ({"start": "San Francisco, CA", "finish": "Seattle, WA"}, 422, "no_station_in_range"),
]


def ask(params):
    began = time.perf_counter()
    response = requests.get(f"{SERVER}/api/route/", params=params, timeout=60)
    return response, (time.perf_counter() - began) * 1000


def problems_in(data, full_tank):
    """Check the answer using only the answer."""
    summary, stops, found = data["summary"], data["fuel_stops"], []
    if abs(sum(s["cost_usd"] for s in stops) - summary["total_fuel_cost_usd"]) > 0.005:
        found.append("total is not the sum of the stops")
    needed = summary["distance_miles"] / 10 - (summary["gallons_from_starting_tank"])
    if abs(summary["gallons_bought"] - needed) > 0.02:
        found.append("gallons do not match the distance at 10 mpg")
    tank, mile = (50 if full_tank else 0), 0
    for stop in stops:
        tank -= (stop["mile"] - mile) / 10
        if tank < -0.2:
            found.append(f"runs dry before stop {stop['stop']}")
        tank, mile = tank + stop["gallons"], stop["mile"]
        if tank > 50.2:
            found.append(f"overfills at stop {stop['stop']}")
    if tank - (summary["distance_miles"] - mile) / 10 < -0.2:
        found.append("runs dry before the finish")
    return found


failed = 0
print(f"{'trip':<58}{'miles':>7}{'stops':>6}{'fuel $':>9} | cold ms: total routing own | cached")
for trip in TRIPS:
    response, cold_ms = ask(trip)
    data = response.json()
    label = " > ".join(list(trip.values())[:2]) + "".join(
        f" [{v}]" for v in list(trip.values())[2:]
    )
    if response.status_code != 200:
        failed += 1
        print(f"{label:<58} FAILED {data}")
        continue
    cached_ms = min(ask(trip)[1] for _ in range(3))
    found = problems_in(data, "start_with_full_tank" in trip)
    failed += bool(found)
    summary, timing = data["summary"], data["timing"]
    print(
        f"{label:<58}{summary['distance_miles']:>7}{summary['fuel_stops']:>6}"
        f"{summary['total_fuel_cost_usd']:>9.2f} | {cold_ms:>13.0f} {timing['external_ms']:>7.0f}"
        f" {timing['own_ms']:>3.0f} | {cached_ms:>5.1f}  calls={len(timing['external_calls'])} "
        f"{'; '.join(found) or 'ok'}"
    )
    time.sleep(1.5)

print()
for params, status, code in FAILURES:
    response, took_ms = ask(params)
    error = response.json().get("error", {})
    good = (response.status_code, error.get("code")) == (status, code)
    failed += not good
    verdict = "ok " if good else "BAD"
    print(f"{verdict} {response.status_code} {error.get('message')} ({took_ms:.0f} ms)")
    time.sleep(1.5)

print(
    f"\n{len(TRIPS) + len(FAILURES) - failed} of {len(TRIPS) + len(FAILURES)} live checks passed."
)
sys.exit(bool(failed))

"""Where to buy fuel, and how much, for the lowest possible cost.

We drive the route once, station by station, and keep a small table:

    cost[f] = the least money that gets us to this point with f miles of fuel in the tank

Driving 30 miles moves every entry 30 places down. Buying fuel moves an entry up, at that
station's price. The smallest entry at the finish is the answer, and because the table holds every
possible fuel level, no better plan exists. This is dynamic programming, and the tests compare it
with trying every combination.

Each stop also adds `stop_cost`. Without it the cheapest plan stops again and again for a fraction
of a gallon to save a few cents. It only steers the choice and is never part of the fuel bill.
"""

import numpy as np

from .errors import FuelGap


def cheapest_plan(
    stops: list[tuple[int, float]],
    trip_miles: int,
    tank_miles: int,
    stop_cost: float = 0.0,
    starting_fuel: int = 0,
) -> list[tuple[int, int]]:
    """Return [(index of the stop, miles of fuel to buy there), ...].

    `stops` is [(mile, price per mile of fuel), ...] in driving order. All distances and fuel
    amounts are whole miles.
    """
    cost = np.full(tank_miles + 1, np.inf)
    cost[starting_fuel] = 0.0
    position = 0
    levels_before = []
    for mile, price in stops:
        cost = drive(cost, position, mile)
        cost, level_before = refuel(cost, price, stop_cost)
        levels_before.append(level_before)
        position = mile
    cost = drive(cost, position, trip_miles)
    return read_back(stops, levels_before, trip_miles, final_fuel=int(np.argmin(cost)))


def refuel(cost: np.ndarray, price: float, stop_cost: float) -> tuple[np.ndarray, np.ndarray]:
    """The table after a station, and for every fuel level the level we had before buying.

    To leave with f miles of fuel, arrive with some lower level g and buy f - g. The best g has
    the smallest cost[g] - g * price, so one running minimum finds it for every f.
    """
    levels = np.arange(len(cost))
    value = cost - levels * price
    best_value = np.minimum.accumulate(value)
    best_level = np.maximum.accumulate(np.where(value == best_value, levels, 0))
    cost_if_buying = best_value + levels * price + stop_cost
    buy = cost_if_buying < cost - 1e-9
    return np.where(buy, cost_if_buying, cost), np.where(buy, best_level, levels)


def read_back(
    stops: list[tuple[int, float]],
    levels_before: list[np.ndarray],
    trip_miles: int,
    final_fuel: int,
) -> list[tuple[int, int]]:
    """Walk from the finish back to the start to see what was bought where."""
    plan = []
    fuel, position = final_fuel, trip_miles
    for index in reversed(range(len(stops))):
        fuel += position - stops[index][0]
        position = stops[index][0]
        before = int(levels_before[index][fuel])
        if before < fuel:
            plan.append((index, fuel - before))
        fuel = before
    return plan[::-1]


def drive(cost: np.ndarray, from_mile: int, to_mile: int) -> np.ndarray:
    """The table after driving: every fuel level drops by the distance covered."""
    distance = to_mile - from_mile
    after = np.full_like(cost, np.inf)
    if distance < len(cost):
        after[: len(cost) - distance] = cost[distance:]
    if np.isinf(after).all():
        raise FuelGap(
            f"The listed fuel stations leave a gap between mile {from_mile} and mile {to_mile} "
            f"of this trip that is too long for one tank."
        )
    return after

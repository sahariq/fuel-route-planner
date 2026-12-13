"""The fuel plan is compared with an exhaustive search on thousands of small random trips."""

import random
from functools import cache
from math import inf

from django.test import SimpleTestCase

from planner.errors import FuelGap
from planner.optimizer import cheapest_plan


def cost_of(plan, stops, stop_cost=0):
    return sum(miles * stops[index][1] + stop_cost for index, miles in plan)


def brute_force_cost(stops, trip_miles, tank_miles, stop_cost, starting_fuel):
    """Try every whole-mile purchase at every stop. Slow, but obviously correct."""

    @cache
    def best(index, tank):  # cheapest way to finish when arriving at this stop with this tank
        mile, price = stops[index]
        next_mile = stops[index + 1][0] if index + 1 < len(stops) else trip_miles
        cheapest = inf
        for bought in range(tank_miles - tank + 1):
            left = tank + bought - (next_mile - mile)
            if left < 0:
                continue
            rest = 0 if index + 1 == len(stops) else best(index + 1, left)
            fee = stop_cost if bought else 0
            cheapest = min(cheapest, bought * price + fee + rest)
        return cheapest

    first_mile = stops[0][0] if stops else trip_miles
    if starting_fuel < first_mile:
        return inf
    return best(0, starting_fuel - first_mile) if stops else 0


class CheapestPlanTests(SimpleTestCase):
    def check_plan_can_be_driven(self, plan, stops, trip_miles, tank_miles, starting_fuel):
        """Follow the plan: never below empty, never above a full tank."""
        tank, position = starting_fuel, 0
        for index, bought in plan:
            tank -= stops[index][0] - position
            position = stops[index][0]
            self.assertGreaterEqual(tank, 0)
            tank += bought
            self.assertLessEqual(tank, tank_miles)
        self.assertGreaterEqual(tank, trip_miles - position)

    def test_matches_brute_force_on_random_trips(self):
        rng = random.Random(7)
        solved = impossible = 0
        for _ in range(3000):
            tank = rng.randint(3, 12)
            trip = rng.randint(1, 40)
            stop_cost = rng.choice([0, 0, 1, 2.5, 6])
            starting_fuel = rng.choice([0, tank])
            miles = sorted(rng.randint(0, trip) for _ in range(rng.randint(0, 9)))
            stops = [(0, rng.randint(1, 6))] * rng.randint(0, 1)
            stops += [(mile, rng.randint(1, 6)) for mile in miles]
            case = (stops, trip, tank, stop_cost, starting_fuel)
            expected = brute_force_cost(*case)
            if expected == inf:
                impossible += 1
                with self.assertRaises(FuelGap, msg=case):
                    cheapest_plan(*case)
                continue
            solved += 1
            plan = cheapest_plan(*case)
            self.assertAlmostEqual(cost_of(plan, stops, stop_cost), expected, msg=case)
            self.check_plan_can_be_driven(plan, stops, trip, tank, starting_fuel)
        # Make sure the random trips really covered both outcomes.
        self.assertGreater(solved, 1000)
        self.assertGreater(impossible, 500)

    def test_short_trip_buys_everything_at_the_start(self):
        self.assertEqual(cheapest_plan([(0, 3.0), (100, 3.5)], 200, 500), [(0, 200)])

    def test_buys_only_enough_to_reach_a_cheaper_station(self):
        self.assertEqual(cheapest_plan([(0, 4.0), (100, 3.0)], 300, 500), [(0, 100), (1, 200)])

    def test_fills_up_before_expensive_stretch(self):
        plan = cheapest_plan([(0, 3.0), (400, 5.0), (500, 4.0)], 700, 500)
        self.assertEqual(plan, [(0, 500), (2, 200)])

    def test_stop_cost_removes_a_stop_that_saves_too_little(self):
        stops = [(0, 0.31), (10, 0.30)]  # stopping again saves 0.01 a mile for 100 miles = $1
        self.assertEqual(len(cheapest_plan(stops, 110, 500, stop_cost=0.5)), 2)
        self.assertEqual(len(cheapest_plan(stops, 110, 500, stop_cost=2)), 1)

    def test_station_exactly_one_tank_away_is_reachable(self):
        self.assertEqual(cheapest_plan([(0, 3.0), (500, 3.0)], 1000, 500), [(0, 500), (1, 500)])

    def test_gap_longer_than_one_tank(self):
        with self.assertRaisesMessage(FuelGap, "between mile 0 and mile 501"):
            cheapest_plan([(0, 3.0), (501, 3.0)], 900, 500)

    def test_full_tank_and_short_trip_buys_nothing(self):
        self.assertEqual(cheapest_plan([(10, 3.0)], 400, 500, starting_fuel=500), [])

# Fuel route planner

A Django API that takes a start and a finish in the USA and returns the driving route, the most
cost-effective places to buy fuel along it, and the money spent on fuel. The same answer can be
opened as a map.

The vehicle has a range of 500 miles and does 10 miles per gallon, so its tank holds 50 gallons.

![Route from New York to Los Angeles with seven fuel stops](screenshots/coast-to-coast.png)

**Live:** [map](https://fuel-route-planner-us.vercel.app/?start=New%20York,NY&finish=Los%20Angeles,CA) ·
[API](https://fuel-route-planner-us.vercel.app/api/route/?start=New%20York,NY&finish=Los%20Angeles,CA).
The first request after a quiet period is slower, because the host has to start the app.

## Run it

Needs Python 3.12 or newer. No database, no API keys, nothing to configure.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

- Map: <http://127.0.0.1:8000/?start=New%20York,NY&finish=Los%20Angeles,CA>
- API: <http://127.0.0.1:8000/api/route/?start=New%20York,NY&finish=Los%20Angeles,CA>
- Postman: import `postman/fuel-route-planner.postman_collection.json`

## API

`GET /api/route/`

| Parameter | Required | Meaning |
|---|---|---|
| `start`, `finish` | yes | `City, ST` is fastest. A street address, a city alone or `lat,lon` also work. |
| `start_with_full_tank` | no | `true` or `false` (default). See Assumptions. |
| `stop_cost_usd` | no | What one more stop must save to be worth it. Default 5. `0` gives the lowest possible fuel bill. |

Shortened answer:

```json
{
  "start": {"name": "Chicago, IL", "lat": 41.85003, "lon": -87.65005},
  "finish": {"name": "Dallas, TX", "lat": 32.78306, "lon": -96.80667},
  "summary": {
    "distance_miles": 966.9,
    "driving_hours": 17.1,
    "fuel_stops": 4,
    "gallons_used": 96.691,
    "gallons_bought": 96.691,
    "gallons_from_starting_tank": 0.0,
    "total_fuel_cost_usd": 292.2
  },
  "fuel_stops": [
    {
      "stop": 3, "name": "HUCKS FOOD & FUEL #379", "city": "Marion", "state": "IL",
      "mile": 316.0, "miles_off_route": 1.4,
      "price_per_gallon": 2.999, "gallons": 48.8, "cost_usd": 146.35
    }
  ],
  "warnings": [],
  "assumptions": {},
  "map_url": "http://127.0.0.1:8000/?start=Chicago%2C+IL&finish=Dallas%2C+TX",
  "timing": {"total_ms": 278.5, "external_ms": 267.5, "own_ms": 11.0, "external_calls": []},
  "route": {"type": "LineString", "coordinates": [[-87.65005, 41.85003]]}
}
```

Errors look like `{"error": {"code": "...", "message": "..."}}`:

| Status | Code | When |
|---|---|---|
| 400 | `bad_request` | a parameter is missing or wrong |
| 400 | `same_start_and_finish` | both are the same place |
| 400 | `outside_usa` | a place was found, but in another country |
| 404 | `place_not_found` | nothing has that name |
| 422 | `no_route` | no road connects the two, for example from Hawaii |
| 422 | `no_station_in_range` | more than 500 miles of the route have no listed station |
| 404 / 500 | `not_found` / `server_error` | a wrong address, or a bug. Details only go to the server log |
| 503 | `map_service_unavailable` | the routing or geocoding service is down, slow or refusing |

## How it works

1. **Places.** `City, ST` is looked up in a file in this repo. Anything else costs one call to
   Nominatim, OpenStreetMap's free geocoder.
2. **Route.** One call to OSRM, the free OpenStreetMap router, returns the full road geometry.
3. **Stations near the route.** The route is sampled every half mile and put in a k-d tree (scipy).
   All 6,613 stations are checked against it in a few milliseconds.
4. **Fuel plan.** Dynamic programming over the stations in driving order (`planner/optimizer.py`).
   A table holds the lowest cost of being at this point with 0, 1, 2 ... 500 miles of fuel left.
   Because it covers every fuel level, the result is the true minimum. The tests compare it with
   trying every possible combination on 3,000 random small trips.

| File | Job |
|---|---|
| `planner/views.py` | thin: request in, JSON out |
| `planner/trip_request.py` | read and check the parameters |
| `planner/service.py` | the steps above in order |
| `planner/response.py` | turn the plan into JSON |
| `planner/places.py`, `geocoding.py` | text to a point in the USA |
| `planner/routing.py` | the OSRM client. Another provider only needs its own `get_route` |
| `planner/external.py` | the only code that uses the network: timeout, cache, errors |
| `planner/stations.py` | station data and the search near a route |
| `planner/optimizer.py` | the fuel plan |
| `planner/management/commands/build_data.py` | the offline step that gives stations a position |

### External calls

| Request | Calls |
|---|---|
| `City, ST` to `City, ST` | 1 |
| one end is an address | 2 |
| both ends are addresses | 3 |
| asked before in the last 24 hours | 0 |

## The price file

- **8,151 rows, 620 of them Canadian.** Those are dropped: both ends of a trip are in the USA.
- **Repeated station IDs.** The remaining 7,531 rows are 6,626 stations. The same ID often appears
  with different prices and nothing says which one is current, so the station gets the **median** of
  its different prices. Taking the lowest would send drivers to exactly the stations whose price is
  most in doubt, and would make the total look better than it is.
- **No coordinates.** Stations are placed ahead of time at the centre of their town, using
  [GeoNames](https://www.geonames.org/) (CC BY 4.0). **6,613 of 6,626 were placed (99.8%).** The other
  13 are listed in `data/stations_unmatched.csv` and are not used.
- **Two towns with one name in a state.** This affected 100 stations. The `Rack ID` column is the fuel
  terminal that serves the station, and stations on one rack are near each other, so the town
  closest to the rest of its rack is chosen.

The US Census Gazetteer was not used because it gives the middle of a city's legal area, which for
San Francisco is in the Pacific Ocean. GeoNames gives the town itself.

To rebuild the files (not needed to run the project):

```bash
curl -O https://download.geonames.org/export/dump/US.zip && unzip US.zip US.txt
python manage.py build_data US.txt
```

## Assumptions

- **The tank is empty at the start**, so every gallon the trip uses is bought and is in the total.
  The first stop is the cheapest station within 10 miles of the start. If there is none, the nearest
  one is used and the answer carries a warning. With `start_with_full_tank=true` the first 50
  gallons are already there and free, so a trip under 500 miles costs nothing.
- **One more stop has to save at least $5.** The brief says optimal *mostly* means cost effective.
  The pure minimum stops 19 times between New York and Los Angeles, sometimes for two gallons. With
  this rule it stops 7 times and costs $856.36 instead of $847.66, about 1% more. The $5 only steers
  the choice and is never in the total.
- **Stations within 10 miles of the route count as on the way.** Town centres are not exits, so the
  limit needs some room. Measured: of 218 stations with an I-80 exit as their address, 99% are
  within 10 miles of the I-80 route and half are within 1.3. For I-10 it is 92% of 212
  (`scripts/check_positions.py`).
- The detour from the road to the pump is not added to the distance.
- Positions along the route are rounded to whole miles for the fuel plan.

## Limits

- A station's position is approximate, usually by a mile or two and sometimes more.
- The price file has few stations in the far west: 8 in California, all in the far south. So San
  Francisco to Seattle correctly answers `no_station_in_range`, and trips that start in San Francisco
  or Los Angeles are priced from a first station far away (Minden, NV, 165 miles and Coachella, CA,
  121 miles) and say so in `warnings`.
- The fastest road between two US cities can cross Canada (Detroit to Buffalo). It is not avoided.
- If a state has two towns with the same name, the larger one is used. The answer says which place
  was used.
- OSRM and Nominatim are public demo servers with no guarantee, and allow about one request per
  second. For real traffic, host them and set `OSRM_URL` and `NOMINATIM_URL`.
- The cache is in memory, so it is per process and empty after a restart.

## Speed

Measured on a MacBook with the development server, 13 December 2026, over a home connection.

| Trip | Miles | Stops | Fuel | First time: total | of which map services | our time | Asked again |
|---|---|---|---|---|---|---|---|
| Boston to New York | 214 | 2 | $79.80 | 474 ms | 448 ms | 10 ms | 9 ms |
| Chicago to Dallas | 967 | 4 | $292.20 | 509 ms | 496 ms | 5 ms | 11 ms |
| Denver to Nashville | 1,157 | 3 | $349.01 | 534 ms | 504 ms | 15 ms | 13 ms |
| New York to Los Angeles | 2,794 | 7 | $856.36 | 726 ms | 681 ms | 29 ms | 18 ms |
| Seattle to Miami | 3,324 | 9 | $1,018.25 | 672 ms | 630 ms | 27 ms | 19 ms |
| Street address to Atlanta | 638 | 3 | $188.70 | 822 ms | 792 ms (2 calls) | 15 ms | 12 ms |

Totals are measured by the client. "Our time" is the planning work; building and sending the JSON is
the small rest. The map services' time is outside this project's control and varies: the same New
York to Los Angeles trip took 1,587 ms in another run.

## Tests

```bash
python manage.py test
```

40 tests, about two seconds, no network. Every module a request passes through is fully covered (see
`coverage` below). They cover the fuel plan against brute force, the station
search against checking every pair, the price file rules, and every error in the table above.

Two more checks use the real services, so they are separate. Start the server first:

```bash
python scripts/live_check.py                # 11 real trips and 8 failure cases

pip install -r requirements-dev.txt && playwright install chromium
python scripts/browser_check.py             # the map page in headless Chromium, with screenshots
```

Code quality, also from `requirements-dev.txt`:

```bash
ruff check . && ruff format --check .
coverage run manage.py test && coverage report
```

## Settings

All optional, read from environment variables. `.env.example` lists them and says how to load it.

| Variable | Default |
|---|---|
| `DJANGO_DEBUG` | `false` |
| `DJANGO_SECRET_KEY` | random at each start (nothing lasting is signed with it) |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` |
| `DJANGO_HTTPS` | `false`. Set to `true` behind an HTTPS proxy: redirects to HTTPS and sends HSTS |
| `STOP_COST_USD` | `5` |
| `STATION_RADIUS_MILES` | `10` |
| `CACHE_SECONDS` | `86400` |
| `HTTP_TIMEOUT_SECONDS` | `15` |
| `OSRM_URL`, `NOMINATIM_URL` | the public servers |
| `HTTP_USER_AGENT` | `fuel-route-planner/1.0` |

With `DJANGO_HTTPS=true`, `python manage.py check --deploy` leaves two warnings on purpose. W005 and
W021 ask to force HTTPS on every subdomain and to join the browsers' preload list. Both affect a whole
domain and are hard to undo, so the domain's owner should decide.

## Credits

Routes and map © OpenStreetMap contributors (ODbL), routing by OSRM, town positions by GeoNames
(CC BY 4.0), map display by Leaflet.

Built with help from AI coding tools.

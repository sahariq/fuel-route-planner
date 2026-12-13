"""A fake internet. Tests replace the one function that does network calls with this."""

from unittest.mock import Mock

import requests


def encode_polyline(points):
    """The reverse of routing.decode_polyline, written the slow textbook way."""
    text, last = "", (0, 0)
    for lat, lon in points:
        current = (round(lat * 1e5), round(lon * 1e5))
        for new, old in zip(current, last, strict=True):
            value = (new - old) << 1
            value = ~value if new < old else value
            while value >= 0x20:
                text += chr((0x20 | (value & 0x1F)) + 63)
                value >>= 5
            text += chr(value + 63)
        last = current
    return text


def reply(data, status=200):
    response = Mock(status_code=status)
    if isinstance(data, Exception):
        response.json.side_effect = data
    else:
        response.json.return_value = data
    return response


def osrm_route(points, miles, hours=10, snapped_metres=5):
    return reply(
        {
            "code": "Ok",
            "routes": [
                {
                    "geometry": encode_polyline(points),
                    "distance": miles * 1609.344,
                    "duration": hours * 3600,
                }
            ],
            "waypoints": [{"distance": snapped_metres}, {"distance": snapped_metres}],
        }
    )


NO_ROUTE = reply({"code": "NoRoute", "message": "Impossible route between points"}, 400)
NOT_JSON = reply(requests.exceptions.JSONDecodeError("bad", "", 0), 502)


def nominatim(name, lat, lon, country="us"):
    found = {"lat": str(lat), "lon": str(lon), "display_name": name}
    return reply([{**found, "address": {"country_code": country}}])

"""Turn the text a user types into a point in the USA."""

from dataclasses import dataclass

from django.conf import settings

from .errors import OutsideUSA, PlaceNotFound
from .external import Call, get_json
from .places import find_place


@dataclass(frozen=True)
class Location:
    name: str
    lat: float
    lon: float


def resolve(text: str, calls: list[Call]) -> Location:
    """A "City, ST" is answered from our own file. Anything else costs one Nominatim call."""
    known = find_place(text)
    if known:
        return Location(*known)

    results = get_json(
        "geocoding",
        f"{settings.NOMINATIM_URL}/search",
        {"q": text, "format": "jsonv2", "addressdetails": 1, "limit": 1, "accept-language": "en"},
        calls,
    )
    if not results:
        raise PlaceNotFound(f'Could not find "{text}". Try the form "City, ST".')
    best = results[0]
    if best.get("address", {}).get("country_code") != "us":
        raise OutsideUSA(f'"{text}" was found at {best["display_name"]}, which is outside the USA.')
    return Location(best["display_name"], float(best["lat"]), float(best["lon"]))

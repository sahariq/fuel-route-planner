"""Look up "City, ST" in a committed list of US places, without any network call."""

import csv
import re
from functools import lru_cache

from django.conf import settings

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}  # fmt: skip
STATE_CODES = {name.lower(): code for code, name in US_STATES.items()}
STATE_CODES |= {code.lower(): code for code in US_STATES}

ABBREVIATIONS = {"saint": "st", "sainte": "ste", "mount": "mt", "fort": "ft"}


def normalise(name: str) -> str:
    """Make spellings comparable: "Saint Louis" and "St. Louis" both become "stlouis"."""
    words = re.findall(r"[a-z0-9]+", name.lower().replace("'", ""))
    return "".join(ABBREVIATIONS.get(word, word) for word in words)


def split_city_state(text: str) -> tuple[str, str] | None:
    """Turn "Chicago, IL", "Chicago IL" or "Chicago, Illinois, USA" into ("Chicago", "IL").

    Returns None when the text does not end in a US state.
    """
    text = re.sub(r"[\s,]+(usa|us|u\.s\.a\.|united states)$", "", text.strip(), flags=re.I)
    if "," in text:
        city, state = text.rsplit(",", 1)
    elif " " in text:
        city, state = text.rsplit(" ", 1)
    else:
        return None
    code = STATE_CODES.get(state.strip(" .").lower())
    # A comma inside the city part means a street address, which needs the geocoder.
    if not code or not city.strip() or "," in city:
        return None
    return city.strip(), code


@lru_cache(maxsize=1)
def load_places() -> dict[tuple[str, str], tuple[str, float, float]]:
    with open(settings.PLACES_CSV, newline="", encoding="utf-8") as file:
        return {
            (row["key"], row["state"]): (row["name"], float(row["lat"]), float(row["lon"]))
            for row in csv.DictReader(file)
        }


def find_place(text: str) -> tuple[str, float, float] | None:
    """Return (label, lat, lon) for a known US city, or None."""
    parts = split_city_state(text)
    if not parts:
        return None
    city, state = parts
    match = load_places().get((normalise(city), state))
    if not match:
        return None
    name, lat, lon = match
    return f"{name}, {state}", lat, lon

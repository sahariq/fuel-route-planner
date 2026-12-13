"""Read and check the query parameters of a request."""

from dataclasses import dataclass

from django.conf import settings
from django.http import QueryDict

from .errors import BadRequest

MAX_PLACE_LENGTH = 200
MAX_STOP_COST = 100


@dataclass(frozen=True)
class TripRequest:
    start: str
    finish: str
    start_with_full_tank: bool
    stop_cost_usd: float

    @classmethod
    def from_query(cls, query: QueryDict) -> "TripRequest":
        return cls(
            start=read_place(query, "start"),
            finish=read_place(query, "finish"),
            start_with_full_tank=read_flag(query, "start_with_full_tank"),
            stop_cost_usd=read_stop_cost(query),
        )


def read_place(query: QueryDict, name: str) -> str:
    text = query.get(name, "").strip()
    if not text:
        raise BadRequest(f'"{name}" is required, for example {name}=Chicago, IL')
    if len(text) > MAX_PLACE_LENGTH:
        raise BadRequest(f'"{name}" is too long (limit {MAX_PLACE_LENGTH} characters).')
    if not text.isprintable():
        raise BadRequest(f'"{name}" contains characters that cannot be part of a place name.')
    return text


def read_flag(query: QueryDict, name: str) -> bool:
    text = query.get(name, "").strip().lower()
    if text not in ("", "true", "false"):
        raise BadRequest(f'"{name}" must be true or false.')
    return text == "true"


def read_stop_cost(query: QueryDict) -> float:
    text = query.get("stop_cost_usd", "").strip()
    if not text:
        return settings.STOP_COST_USD
    try:
        cost = float(text)
    except ValueError:
        cost = -1
    if not 0 <= cost <= MAX_STOP_COST:  # also refuses "nan"
        raise BadRequest(f'"stop_cost_usd" must be a number from 0 to {MAX_STOP_COST}.')
    return cost

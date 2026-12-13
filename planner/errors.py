"""Every problem we expect, each with the HTTP status and code the API returns for it."""


class PlannerError(Exception):
    status = 400
    code = "bad_request"


class BadRequest(PlannerError):
    pass


class PlaceNotFound(PlannerError):
    status = 404
    code = "place_not_found"


class OutsideUSA(PlannerError):
    code = "outside_usa"


class SamePlace(PlannerError):
    code = "same_start_and_finish"


class NoRoute(PlannerError):
    status = 422
    code = "no_route"


class FuelGap(PlannerError):
    status = 422
    code = "no_station_in_range"


class ServiceUnavailable(PlannerError):
    status = 503
    code = "map_service_unavailable"

import time

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from .errors import PlannerError
from .external import Call
from .response import plan_to_json
from .service import plan_trip
from .trip_request import TripRequest


@require_GET
def route_api(request: HttpRequest) -> JsonResponse:
    """GET /api/route/?start=Chicago, IL&finish=Dallas, TX"""
    began = time.perf_counter()
    calls: list[Call] = []
    try:
        plan = plan_trip(TripRequest.from_query(request.GET), calls)
    except PlannerError as error:
        return error_response(error.status, error.code, str(error))

    map_url = request.build_absolute_uri(f"{reverse('map')}?{request.GET.urlencode()}")
    total_ms = (time.perf_counter() - began) * 1000
    return JsonResponse(plan_to_json(plan, map_url, total_ms, calls))


@require_GET
def map_page(request: HttpRequest) -> HttpResponse:
    """The same answer drawn on a map. The page itself calls the API above."""
    return render(request, "planner/map.html")


def not_found(request: HttpRequest, exception: Exception) -> JsonResponse:
    return error_response(404, "not_found", "There is nothing at this address.")


def server_error(request: HttpRequest) -> JsonResponse:
    """For bugs. Details go to the server log and never to the caller."""
    return error_response(500, "server_error", "Something went wrong on our side.")


def error_response(status: int, code: str, message: str) -> JsonResponse:
    return JsonResponse({"error": {"code": code, "message": message}}, status=status)

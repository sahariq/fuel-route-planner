from django.urls import path

from planner import views

urlpatterns = [
    path("", views.map_page, name="map"),
    path("api/route/", views.route_api, name="route-api"),
]

handler404 = "planner.views.not_found"
handler500 = "planner.views.server_error"

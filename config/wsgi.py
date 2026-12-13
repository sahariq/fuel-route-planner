import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

# Load the data files now, so the first request does not pay for it.
from planner.places import load_places  # noqa: E402
from planner.stations import load_stations  # noqa: E402

load_places()
load_stations()
